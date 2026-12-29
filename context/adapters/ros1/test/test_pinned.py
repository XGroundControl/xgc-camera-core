"""Camera context must carry the exact pinned source and a single world-offset change."""
import copy
import json
from pathlib import Path
import subprocess
import unittest

from xgc_camera_contract import pinned
from xgc_camera_ros1 import context
from xgc_camera_ros1.camera_info import camera_info_yaml
from xgc_camera_contract.extrinsic_resolver import decode_frozen
from xgc_camera_contract.validation import CalibrationError

ROLES = {"parentFrame": "world", "opticalFrames": {"sim": "sim_optical", "phy": "phy_optical"}}
TARGET = {"frame": "world", "worldOffset": [9, 0, 0]}
PIN = {"resourceId": "cam1", "commitId": "c1"}
ASSET = {"camera": {"sourceId": "usb_cam"},
         "extrinsics": {"parentFrame": "world", "childFrame": "sim_optical", "calibrationMode": "sim",
                        "translation": [1, 2, 3], "rotationRpy": [0, 0, 0],
                        "poseCoordinates": {"schema_version": 1, "kind": "experiment-world", "frame": "world",
                                            "world_offset": [4, 0, 0]}}}
INTRINSICS = {"camera": {"sourceId": "usb_cam"},
              "intrinsics": {"width": 640, "height": 360, "model": "plumb_bob",
                             "k": [320, 0, 319.5, 0, 320, 179.5, 0, 0, 1], "d": [1e-9, 0, 0, 0, 0]}}


class PinnedContextTest(unittest.TestCase):
    def invoke(self, asset, pin=None, intrinsic=None):
        root = Path(context.__file__).resolve()
        if root.parents[1].name == "src":
            script = root.parents[2] / "scripts/resolve_camera_context.py"
        else:
            script = root.parents[3] / "xgc_camera_ros1/resolve_camera_context.py"
        return subprocess.run([str(script), "--camera", "usb_cam", "--asset-json", json.dumps(asset),
                               "--asset-pin-json", json.dumps(pin), "--resolution-id", "case-1",
                               "--frame-roles-json", json.dumps(ROLES),
                               "--target-offset-json", '{"x":9,"y":0,"z":0}',
                               "--intrinsic-asset-json", json.dumps(intrinsic)],
                              env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
                              cwd="/tmp", capture_output=True, text=True, timeout=10)

    def test_standalone_cli_without_ros_setup_or_private_imports(self):
        result = self.invoke(ASSET, PIN, INTRINSICS)
        self.assertEqual(result.returncode, 0, result.stderr)
        values = json.loads(result.stdout)
        frozen = decode_frozen(values["resolvedExtrinsicJson"], "usb_cam", ROLES)
        self.assertEqual(frozen["asset"], PIN)
        self.assertEqual(frozen["resolutionId"], "case-1")
        self.assertEqual(frozen["resolvedOpticalPose"]["translation"], [6, 2, 3])
        info = json.loads(values["intrinsicJson"])
        self.assertEqual(info["camera_matrix"]["data"], INTRINSICS["intrinsics"]["k"])
        self.assertEqual(info["distortion_coefficients"]["data"][0], 1e-9)
        self.assertEqual(len(info["projection_matrix"]["data"]), 12)

    def test_absent_extrinsic_is_uncalibrated(self):
        result = self.invoke(None)
        self.assertEqual(result.returncode, 0, result.stderr)
        values = json.loads(result.stdout)
        self.assertEqual(values["intrinsicJson"], "")
        self.assertEqual(decode_frozen(values["resolvedExtrinsicJson"], "usb_cam", ROLES)["status"], "uncalibrated")

    def test_bad_pin_or_mismatched_intrinsic_is_not_applied(self):
        wrong = dict(INTRINSICS, camera={"sourceId": "another"})
        for pin, intrinsic in [(None, None), (PIN, wrong)]:
            result = self.invoke(ASSET, pin, intrinsic)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertIn("Cannot read camera context", result.stderr)

    def test_wrong_camera_role_or_provenance_is_rejected(self):
        for key, value in (("childFrame", "phy_optical"), ("parentFrame", "map"),
                           ("poseCoordinates", {}), ("rotationRpy", [0, float("nan"), 0])):
            asset = copy.deepcopy(ASSET)
            asset["extrinsics"][key] = value
            with self.assertRaises(CalibrationError):
                pinned.resolve_pinned_asset("usb_cam", asset, PIN, TARGET, ROLES)

    def test_distortion_bound_agrees_with_the_station(self):
        spec = copy.deepcopy(INTRINSICS)
        spec["intrinsics"]["d"] = [0.] * 14
        self.assertIn("cols: 14", camera_info_yaml(spec))
        for size in (0, 15, 16):
            spec["intrinsics"]["d"] = [0.] * size
            with self.subTest(size=size), self.assertRaises(ValueError):
                camera_info_yaml(spec)
