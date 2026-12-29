"""Convert the numeric fields of an existing camera asset to ROS CameraInfo YAML."""
from decimal import Decimal
import json
import math


def numbers(value, size, label):
    if not isinstance(value, list) or len(value) != size or any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
        for v in value
    ):
        raise ValueError(label + " must contain {} finite numbers".format(size))
    return value


def scalar(value):
    # PyYAML treats some exponent spellings as strings. Emit decimal floats.
    if value == 0:
        return "0.0"
    text = format(Decimal(str(value)), "f")
    return text if "." in text else text + ".0"


def name(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(label + " is required")
    return json.dumps(value, ensure_ascii=False)


def matrix(label, rows, cols, values):
    return "{}:\n  rows: {}\n  cols: {}\n  data: [{}]\n".format(
        label, rows, cols, ", ".join(map(scalar, values)))


def camera_info_yaml(spec):
    if not isinstance(spec, dict) or not isinstance(spec.get("camera"), dict):
        raise ValueError("camera information requires a camera spec object")
    intrinsic = spec.get("intrinsics")
    if not isinstance(intrinsic, dict):
        raise ValueError("camera_info_yaml requires intrinsics")
    width, height = intrinsic.get("width"), intrinsic.get("height")
    if any(type(v) is not int or v <= 0 for v in (width, height)):
        raise ValueError("image dimensions must be positive integers")
    model = intrinsic.get("model")
    if model not in ("plumb_bob", "rational_polynomial"):
        raise ValueError("unsupported distortion model")
    k = numbers(intrinsic.get("k"), 9, "camera matrix")
    d = intrinsic.get("d")
    if not isinstance(d, list) or not 1 <= len(d) <= 14:
        raise ValueError("distortion requires 1 to 14 coefficients")
    numbers(d, len(d), "distortion")
    r = numbers(intrinsic.get("r", [1, 0, 0, 0, 1, 0, 0, 0, 1]), 9, "rectification")
    p = numbers(intrinsic.get("p", [k[0], k[1], k[2], 0, k[3], k[4], k[5], 0,
                                        k[6], k[7], k[8], 0]), 12, "projection")
    return ("image_width: {}\nimage_height: {}\ncamera_name: {}\n".format(
        width, height, name(spec.get("camera", {}).get("sourceId"), "camera source"))
        + matrix("camera_matrix", 3, 3, k) + "distortion_model: " + model + "\n"
        + matrix("distortion_coefficients", 1, len(d), d)
        + matrix("rectification_matrix", 3, 3, r) + matrix("projection_matrix", 3, 4, p))
