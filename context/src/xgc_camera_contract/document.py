"""Read one explicitly named camera extrinsic document, with bounded input."""

import math
import os
from pathlib import Path
import stat
from typing import Any, Dict, Sequence

import numpy as np
import yaml

from .validation import (
    CalibrationError, CAMERA_NAME_PATTERN, EXTRINSIC_FILENAME_PATTERN,
    finite_vector, validate_storage,
)


MAX_RESULT_BYTES = 8 * 1024 * 1024


def _ordered_values(value: Any, names: Sequence[str], field: str) -> np.ndarray:
    if isinstance(value, dict):
        try:
            values = [value[name] for name in names]
        except KeyError as error:
            raise CalibrationError("{} is missing {}".format(field, error.args[0])) from error
    elif isinstance(value, (list, tuple)) and len(value) == len(names):
        values = value
    else:
        raise CalibrationError("{} must contain {}".format(field, ",".join(names)))
    return np.asarray(finite_vector(values, len(names), field), dtype=np.float64)


def validate_extrinsic_document(document: Any) -> Dict[str, Any]:
    if not isinstance(document, dict):
        raise CalibrationError("extrinsic document must be a mapping")
    if document.get("schema") != "xgc2.camera.extrinsic.v1":
        raise CalibrationError("unsupported or missing extrinsic schema")
    if document.get("calibration_mode") not in ("sim", "phy"):
        raise CalibrationError("unsupported or missing calibration mode")
    if not CAMERA_NAME_PATTERN.fullmatch(str(document.get("camera_name", "")).strip()):
        raise CalibrationError("unsupported or missing camera name")
    if document.get("frame_convention") != "parent_T_camera_optical":
        raise CalibrationError("unsupported or missing extrinsic frame convention")
    for field in ("parent_frame", "child_frame"):
        if not isinstance(document.get(field), str) or not document[field].strip():
            raise CalibrationError("{} must be a non-empty string".format(field))
    translation = _ordered_values(document.get("translation"), ("x", "y", "z"), "translation")
    quaternion = _ordered_values(
        document.get("quaternion_xyzw"), ("x", "y", "z", "w"), "quaternion_xyzw"
    )
    norm = float(np.linalg.norm(quaternion))
    if not math.isfinite(norm):
        raise CalibrationError("quaternion norm is not finite")
    if norm < 1e-12:
        raise CalibrationError("quaternion has zero norm")
    document["translation_array"] = translation
    document["quaternion_xyzw_array"] = quaternion / norm
    return document


def _read_regular_file_no_follow(path: Path) -> bytes:
    """Open every component relative to its parent descriptor, never following links."""
    path = path.absolute()
    if ".." in path.parts or not path.name:
        raise CalibrationError("invalid extrinsic path")
    try:
        parent = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        try:
            for part in path.parts[1:-1]:
                child = os.open(part, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY, dir_fd=parent)
                os.close(parent)
                parent = child
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        finally:
            os.close(parent)
        with os.fdopen(fd, "rb") as stream:
            status = os.fstat(fd)
            if not stat.S_ISREG(status.st_mode) or status.st_size > MAX_RESULT_BYTES:
                raise CalibrationError("extrinsic file must be regular and within its size limit")
            data = stream.read(MAX_RESULT_BYTES + 1)
            if len(data) > MAX_RESULT_BYTES:
                raise CalibrationError("extrinsic file exceeds its size limit")
            return data
    except OSError as error:
        raise CalibrationError("selected calibration file is unavailable") from error


def load_extrinsic(path: os.PathLike) -> Dict[str, Any]:
    data = _read_regular_file_no_follow(Path(path).expanduser())
    try:
        document = yaml.safe_load(data.decode("utf-8"))
    except (yaml.YAMLError, UnicodeError, RecursionError) as error:
        raise CalibrationError("invalid extrinsic YAML") from error
    return validate_extrinsic_document(document)


def explicit_extrinsic_path(
    calibration_root: str,
    camera_name: str,
    extrinsic_file: str,
) -> Path:
    """Return one concrete versioned extrinsics file under {root}/{sim|phy}/{camera}/."""

    validate_storage(calibration_root, camera_name)
    authored = Path(str(extrinsic_file).strip()).expanduser()
    if not str(extrinsic_file).strip():
        raise CalibrationError("extrinsic file is required when pose source is file")
    if not authored.is_absolute():
        raise CalibrationError("extrinsic file must be absolute")
    if authored.is_symlink():
        raise CalibrationError("extrinsic file must not be a symbolic link")
    try:
        canonical_root = Path(str(calibration_root)).expanduser().resolve(strict=True)
        selected = authored.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise CalibrationError("extrinsic file must resolve to an existing file") from error
    if authored != selected or canonical_root != Path(calibration_root):
        raise CalibrationError("extrinsic path must not traverse symbolic links or parent directories")
    try:
        relative = selected.relative_to(canonical_root)
    except ValueError as error:
        raise CalibrationError("extrinsic file must be under the calibration root") from error
    identity = str(camera_name).strip()
    parts = relative.parts
    if (
        len(parts) != 3
        or parts[0] not in ("sim", "phy")
        or parts[1] != identity
        or not selected.is_file()
        or not EXTRINSIC_FILENAME_PATTERN.fullmatch(selected.name)
    ):
        raise CalibrationError(
            "extrinsic file must be a concrete versioned extrinsics file under {}/{{sim|phy}}/{}/".format(
                canonical_root.as_posix(), identity
            )
        )
    return selected
