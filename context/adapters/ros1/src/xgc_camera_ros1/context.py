"""Build the ROS1 camera-info payload from already selected calibration values."""
import yaml
from xgc_camera_contract.validation import CalibrationError, strict_json, compact_json
from .camera_info import camera_info_yaml


def camera_context(camera_name, payload, intrinsic_json):
    """Pair the exact encoded extrinsic bytes with validated ROS intrinsics."""
    if len(intrinsic_json.encode("utf-8")) > 256 * 1024:
        raise CalibrationError("pinned intrinsic asset exceeds its byte limit")
    intrinsic = strict_json(intrinsic_json)
    document = ""
    if intrinsic is not None:
        if not isinstance(intrinsic, dict) or not isinstance(intrinsic.get("camera"), dict):
            raise CalibrationError("intrinsic asset must be a camera spec object")
        if intrinsic.get("camera", {}).get("sourceId") != camera_name:
            raise CalibrationError("intrinsic asset camera does not match")
        document = compact_json(yaml.safe_load(camera_info_yaml(intrinsic)))
    return compact_json({"resolvedExtrinsicJson": payload, "intrinsicJson": document})
