#!/usr/bin/env python3
"""Resolve one explicitly provided camera asset for a station camera workflow."""
import argparse
from pathlib import Path
import sys

# Finite jobs run without a sourced ROS shell. Use only the adjacent install.
_here = Path(__file__).resolve()
for _base in (_here.parents[1] / "python3/dist-packages", _here.parents[1] / "src"):
    if (_base / "xgc_camera_ros1/context.py").is_file():
        sys.path.insert(0, str(_base))
        break

from xgc_camera_contract.extrinsic_resolver import encode_frozen
from xgc_camera_contract.pinned import resolve_pinned_asset
from xgc_camera_ros1.context import camera_context
from xgc_camera_contract.validation import (
    CalibrationError, closed_object, strict_json, validate_camera_name,
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--camera", required=True)
    parser.add_argument("--asset-json", required=True)
    parser.add_argument("--asset-pin-json", default="null")
    parser.add_argument("--intrinsic-asset-json", default="null")
    parser.add_argument("--output-format", choices=("extrinsic", "camera-context"), default="camera-context")
    parser.add_argument("--target-offset-json", required=True)
    parser.add_argument("--frame-roles-json", required=True)
    parser.add_argument("--resolution-id")
    args = parser.parse_args(argv)
    try:
        validate_camera_name(args.camera)
        for data, limit in ((args.asset_json, 262144), (args.intrinsic_asset_json, 262144),
                            (args.asset_pin_json, 4096), (args.target_offset_json, 1024),
                            (args.frame_roles_json, 1024)):
            if len(data.encode("utf-8")) > limit:
                raise CalibrationError("camera context exceeds its byte limit")
        offset = closed_object(strict_json(args.target_offset_json), {"x", "y", "z"}, "target offset")
        target = {"frame": "world", "worldOffset": [offset[k] for k in ("x", "y", "z")]}
        value = resolve_pinned_asset(args.camera, strict_json(args.asset_json), strict_json(args.asset_pin_json),
                                     target, strict_json(args.frame_roles_json), args.resolution_id)
        payload = encode_frozen(value)
        if args.output_format == "camera-context":
            payload = camera_context(args.camera, payload, args.intrinsic_asset_json)
    except (CalibrationError, ValueError, TypeError, OverflowError, RecursionError) as error:
        print("Cannot read camera context: " + str(error), file=sys.stderr)
        return 1
    sys.stdout.write(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
