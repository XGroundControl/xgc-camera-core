"""Apply existing Core assets without consulting local files, solvers or selection state."""
import math
import uuid

from .extrinsic_coordinates import pose_from_document
from .extrinsic_resolver import encode_frozen, pose_document, validate_pose
from .validation import (
    CalibrationError, compact_json, finite_vector, identifier, strict_json,
    validate_roles, validate_target,
)


def resolve_pinned_asset(camera_name, asset, pin, target_coordinates, frame_roles, resolution_id=None):
    """Resolve immutable Core asset bytes, without IO."""
    roles = validate_roles(frame_roles)
    target = validate_target(target_coordinates)
    value = {"schemaVersion": 1, "resolutionId": identifier(resolution_id or str(uuid.uuid4()), "resolution id"),
             "cameraName": camera_name, "targetCoordinates": target}
    if asset is None:
        value.update(choiceMode="auto", status="uncalibrated", globalAppliedRevision=0)
    else:
        if not isinstance(asset, dict) or not isinstance(asset.get("camera"), dict):
            raise CalibrationError("calibration asset must be a camera spec object")
        if asset.get("camera", {}).get("sourceId") != camera_name:
            raise CalibrationError("calibration asset camera does not match")
        extrinsic = asset.get("extrinsics")
        if not isinstance(extrinsic, dict) or extrinsic.get("parentFrame") != roles["parentFrame"] or roles["parentFrame"] != "world":
            raise CalibrationError("calibration asset requires world parent frame")
        mode = extrinsic.get("calibrationMode")
        if mode not in ("sim", "phy") or extrinsic.get("childFrame") != roles["opticalFrames"][mode]:
            raise CalibrationError("calibration asset optical role does not match")
        coordinates = extrinsic.get("poseCoordinates")
        if not isinstance(coordinates, dict) or type(coordinates.get("schema_version")) is not int or coordinates["schema_version"] != 1:
            raise CalibrationError("calibration asset lacks coordinate provenance")
        roll, pitch, yaw = finite_vector(extrinsic.get("rotationRpy"), 3, "asset rotation")
        sr, cr = math.sin(roll / 2), math.cos(roll / 2)
        sp, cp = math.sin(pitch / 2), math.cos(pitch / 2)
        sy, cy = math.sin(yaw / 2), math.cos(yaw / 2)
        pose = validate_pose({"translation": extrinsic.get("translation"), "quaternionXyzw": [
            sr*cp*cy-cr*sp*sy, cr*sp*cy+sr*cp*sy, cr*cp*sy-sr*sp*cy, cr*cp*cy+sr*sp*sy]})
        document = pose_document(pose, {"kind": coordinates.get("kind"), "frame": coordinates.get("frame"),
                                    "worldOffset": coordinates.get("world_offset")})
        source, original, resolved = pose_from_document(document, target)
        value.update(choiceMode="asset", status="calibrated", asset=pin, sourceMode=mode,
                     sourceOpticalFrame=extrinsic["childFrame"], sourceCoordinates=source,
                     originalOpticalPose=original, resolvedOpticalPose=resolved)
    encode_frozen(value)
    return value
