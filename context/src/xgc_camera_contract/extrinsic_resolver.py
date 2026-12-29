"""Encode and validate a frozen result without file access or automatic selection."""

import math

import numpy as np

from .extrinsic_coordinates import coordinate_provenance, pose_from_document
from .validation import (
    CalibrationError, closed_object, compact_json, finite_vector, identifier,
    revision, strict_json, validate_camera_name, validate_result, validate_roles,
    validate_target,
)


MAX_FROZEN_BYTES = 3584


def validate_pose(value):
    closed_object(value, {"translation", "quaternionXyzw"}, "optical pose")
    translation = finite_vector(value["translation"], 3, "optical translation")
    quaternion = finite_vector(value["quaternionXyzw"], 4, "optical quaternion")
    if not math.isclose(sum(v * v for v in quaternion), 1.0, rel_tol=0, abs_tol=1e-6):
        raise CalibrationError("optical quaternion must be unit length")
    return {"translation": translation, "quaternionXyzw": quaternion}


def pose_document(pose, source):
    metadata = {}
    if source is not None:
        closed_object(source, {"kind", "frame", "worldOffset"}, "source coordinates")
        metadata["pose_coordinates"] = coordinate_provenance(
            source["kind"], source["frame"], finite_vector(source["worldOffset"], 3, "saved offset"))
    return {"parent_frame": "world", "translation_array": np.asarray(pose["translation"]),
            "quaternion_xyzw_array": np.asarray(pose["quaternionXyzw"]), "metadata": metadata}


def _validate_frozen(value):
    base = {"schemaVersion", "resolutionId", "cameraName", "choiceMode", "status", "targetCoordinates"}
    if not isinstance(value, dict) or type(value.get("schemaVersion")) is not int or value["schemaVersion"] != 1:
        raise CalibrationError("frozen extrinsic schema is invalid")
    identifier(value.get("resolutionId"), "resolution id")
    validate_camera_name(value.get("cameraName"))
    target = validate_target(value.get("targetCoordinates"))
    mode, status = value.get("choiceMode"), value.get("status")
    if mode == "auto":
        base.add("globalAppliedRevision")
        revision(value.get("globalAppliedRevision"))
    if status == "uncalibrated":
        closed_object(value, base, "uncalibrated result")
        if mode != "auto" or value["globalAppliedRevision"] != 0:
            raise CalibrationError("uncalibrated result cannot claim an applied revision")
        return
    if status == "calibrated" and mode == "asset":
        base |= {"asset", "sourceMode", "sourceOpticalFrame"}
        pin = closed_object(value.get("asset"), {"resourceId", "commitId"}, "calibration asset pin")
        identifier(pin["resourceId"], "asset resource")
        identifier(pin["commitId"], "asset commit")
        if value.get("sourceMode") not in ("sim", "phy") or not isinstance(value.get("sourceOpticalFrame"), str):
            raise CalibrationError("asset optical source is invalid")
    elif status == "calibrated" and mode in ("auto", "version"):
        base |= {"result", "sourceOpticalFrame"}
        validate_result(value.get("result"))
        frame = value.get("sourceOpticalFrame")
        if not isinstance(frame, str) or not frame or len(frame) > 128:
            raise CalibrationError("frozen source optical frame is invalid")
        if mode == "auto" and value["globalAppliedRevision"] == 0:
            raise CalibrationError("calibrated auto result requires an applied revision")
    elif not (status == "manual" and mode == "pose"):
        raise CalibrationError("frozen extrinsic status does not match choice")
    closed_object(value, base | {"sourceCoordinates", "originalOpticalPose", "resolvedOpticalPose"}, "frozen extrinsic")
    original = validate_pose(value["originalOpticalPose"])
    resolved = validate_pose(value["resolvedOpticalPose"])
    source = value["sourceCoordinates"]
    if status == "manual" and (not isinstance(source, dict) or source.get("kind") != "experiment-world"):
        raise CalibrationError("manual frozen pose has no coordinate provenance")
    _, _, expected = pose_from_document(pose_document(original, source), target)
    if resolved != expected:
        raise CalibrationError("frozen extrinsic must contain exactly one coordinate conversion")


def encode_frozen(value):
    _validate_frozen(value)
    payload = compact_json(value)
    if len(payload.encode("utf-8")) > MAX_FROZEN_BYTES:
        raise CalibrationError("frozen extrinsic exceeds stdout budget")
    return payload


def decode_frozen(payload, camera_name, frame_roles):
    """Validate downstream bytes without consulting files or global selection."""
    if not isinstance(payload, str) or len(payload.encode("utf-8")) > MAX_FROZEN_BYTES:
        raise CalibrationError("frozen extrinsic exceeds stdout budget")
    roles = validate_roles(frame_roles)
    value = strict_json(payload)
    _validate_frozen(value)
    if value["cameraName"] != camera_name:
        raise CalibrationError("frozen extrinsic camera does not match")
    if value["status"] == "calibrated" and value["sourceOpticalFrame"] != roles["opticalFrames"][value["sourceMode"] if value["choiceMode"] == "asset" else value["result"]["sourceMode"]]:
        raise CalibrationError("frozen extrinsic optical role does not match")
    return value
