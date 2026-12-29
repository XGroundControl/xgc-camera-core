"""Validate the exact TF roles used by camera producers."""

from .validation import CalibrationError, strict_json, validate_roles


def parse_frame_roles(payload):
    if not isinstance(payload, str) or len(payload.encode("utf-8")) > 1024:
        raise CalibrationError("frame roles JSON exceeds its byte limit")
    return validate_roles(strict_json(payload))
