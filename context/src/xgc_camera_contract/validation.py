"""Shared camera data validation. These functions never open a selection store."""

import copy
import json
import math
import os
import re


class CalibrationError(RuntimeError):
    """Camera data does not meet the declared frame or pose contract."""


CAMERA_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9._-]{0,63}$")


EXTRINSIC_FILENAME_PATTERN = re.compile(
    r"^extrinsics-\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(?:-\d{2,4})?\.yaml$"
)

MAX_REVISION = 2 ** 53 - 1


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


_FRAME = re.compile(r"^[A-Za-z][A-Za-z0-9_/-]{0,127}$")


def closed_object(value, fields, label):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise CalibrationError(label + " has an invalid shape")
    return value


def identifier(value, label):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise CalibrationError(label + " is invalid")
    return value


def finite_vector(value, size, label):
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise CalibrationError(label + " has an invalid size")
    try:
        valid = all(type(v) in (int, float) and math.isfinite(v) for v in value)
    except OverflowError:
        valid = False
    if not valid:
        raise CalibrationError(label + " must contain finite numbers")
    return [float(v) for v in value]


def revision(value):
    if type(value) is not int or not 0 <= value <= MAX_REVISION:
        raise CalibrationError("selection revision is invalid")
    return value


def compact_json(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, OverflowError, RecursionError) as error:
        raise CalibrationError("value is not finite JSON") from error


def strict_json(payload):
    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise CalibrationError("JSON has duplicate object keys")
            result[key] = value
        return result

    def invalid_constant(_):
        raise CalibrationError("JSON contains a non-finite number")

    try:
        return json.loads(payload, object_pairs_hook=object_pairs, parse_constant=invalid_constant)
    except (UnicodeError, ValueError, TypeError, RecursionError) as error:
        raise CalibrationError("JSON is unreadable") from error


def validate_roles(value):
    closed_object(value, {"parentFrame", "opticalFrames"}, "frame roles")
    if value["parentFrame"] != "world":
        raise CalibrationError("extrinsic parent frame must be world")
    frames = closed_object(value["opticalFrames"], {"sim", "phy"}, "optical frame roles")
    if any(not isinstance(frame, str) or not _FRAME.fullmatch(frame) for frame in frames.values()):
        raise CalibrationError("optical frame role is invalid")
    return copy.deepcopy(value)


def validate_target(value):
    closed_object(value, {"frame", "worldOffset"}, "target coordinates")
    if value["frame"] != "world":
        raise CalibrationError("target frame must be world")
    return {"frame": "world", "worldOffset": finite_vector(value["worldOffset"], 3, "target offset")}


def validate_result(value):
    closed_object(value, {"sourceMode", "fileName", "sha256"}, "extrinsic version")
    if value["sourceMode"] not in ("sim", "phy"):
        raise CalibrationError("extrinsic source mode is invalid")
    if not isinstance(value["fileName"], str) or not EXTRINSIC_FILENAME_PATTERN.fullmatch(value["fileName"]):
        raise CalibrationError("extrinsic version must name an immutable result")
    if not isinstance(value["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", value["sha256"]):
        raise CalibrationError("extrinsic version digest is invalid")
    return dict(value)


def validate_storage(root, camera_name):
    try:
        root = os.fspath(root)
    except TypeError as error:
        raise CalibrationError("calibration root must be an explicit absolute directory") from error
    if not isinstance(root, str) or not root.startswith("/") or "\0" in root or any(
        part in (".", "..") for part in root.split("/")
    ) or not [part for part in root.split("/") if part]:
        raise CalibrationError("calibration root must be an explicit absolute directory")
    validate_camera_name(camera_name)
    return root


def validate_camera_name(camera_name):
    if not isinstance(camera_name, str) or not CAMERA_NAME_PATTERN.fullmatch(camera_name):
        raise CalibrationError("camera name must be a stable identifier")
    return camera_name
