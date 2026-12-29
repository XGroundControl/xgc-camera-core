"""Run against either the source tree or the standalone runtime package."""
import copy
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import yaml

from xgc_camera_contract import extrinsic_resolver
from xgc_camera_contract.document import MAX_RESULT_BYTES, explicit_extrinsic_path, load_extrinsic
from xgc_camera_contract.extrinsic_application import parse_frame_roles
from xgc_camera_contract.extrinsic_resolver import decode_frozen, encode_frozen
from xgc_camera_contract.transforms import (
    link_to_optical_rotation, quaternion_to_rotation_matrix, split_parent_to_optical_pose,
    rotation_matrix_to_quaternion, rpy_matrix,
)
from xgc_camera_contract.validation import CalibrationError

ROLES = {"parentFrame": "world", "opticalFrames": {"sim": "sim_optical", "phy": "phy_optical"}}
VERSION = "extrinsics-2026-12-24_10-00-00.yaml"
BASE = {"schemaVersion": 1, "resolutionId": "run-123", "cameraName": "usb_cam",
        "targetCoordinates": {"frame": "world", "worldOffset": [10, 0, 0]}}
MANUAL = dict(BASE, status="manual", choiceMode="pose",
              sourceCoordinates={"frame": "world", "kind": "experiment-world", "worldOffset": [4, 0, 0]},
              originalOpticalPose={"translation": [1, 2, 3], "quaternionXyzw": [0, 0, 0, 1]},
              resolvedOpticalPose={"translation": [7, 2, 3], "quaternionXyzw": [0, 0, 0, 1]})


class FrozenTest(unittest.TestCase):
    def test_read_only_bytes_reach_all_supported_modes_without_opening_a_file(self):
        version = dict(MANUAL, choiceMode="version", status="calibrated", sourceOpticalFrame="phy_optical",
                       result={"fileName": VERSION, "sourceMode": "phy", "sha256": "a"*64})
        asset = dict(MANUAL, choiceMode="asset", status="calibrated", sourceMode="sim",
                     sourceOpticalFrame="sim_optical", asset={"resourceId":"cal1", "commitId":"snapshot"})
        cases = [MANUAL, version, asset, dict(version, choiceMode="auto", globalAppliedRevision=1),
                 dict(BASE, choiceMode="auto", status="uncalibrated", globalAppliedRevision=0)]
        original = copy.deepcopy(cases)
        with patch("builtins.open", side_effect=AssertionError("unexpected file read")), \
                patch("os.open", side_effect=AssertionError("unexpected storage access")):
            for value in cases:
                with self.subTest(mode=value["choiceMode"]):
                    raw = encode_frozen(value)
                    self.assertEqual(decode_frozen(raw, "usb_cam", ROLES), value)
        self.assertEqual(cases, original)
        self.assertFalse(hasattr(extrinsic_resolver, "SelectionStore"))
        self.assertFalse(hasattr(extrinsic_resolver, "resolve_selection"))
        self.assertFalse(any(name.startswith("xgc_camera_calibration") for name in sys.modules))

    def test_reject_drift_and_ambiguous_data(self):
        raw = encode_frozen(MANUAL)
        for value in (dict(MANUAL, cameraName="other"), dict(MANUAL, schemaVersion=True),
                      dict(MANUAL, resolvedOpticalPose=MANUAL["originalOpticalPose"]),
                      dict(MANUAL, unknown="ignored"), dict(MANUAL, resolutionId="bad/id"),
                      dict(MANUAL, originalOpticalPose={"translation": [1,2,3], "quaternionXyzw": [0]*4})):
            with self.assertRaises(CalibrationError):
                decode_frozen(json.dumps(value), "usb_cam", ROLES)
        for text in ('{"schemaVersion":1,' + raw[1:], raw.replace('[7,2,3]', '[NaN,2,3]'), raw + ' '*3584):
            with self.assertRaises(CalibrationError):
                decode_frozen(text, "usb_cam", ROLES)
        with self.assertRaises(CalibrationError):
            parse_frame_roles(json.dumps(ROLES) + ' '*1024)
        version = dict(MANUAL, choiceMode="version", status="calibrated", sourceOpticalFrame="sim_optical",
                       result={"fileName": VERSION, "sourceMode": "phy", "sha256": "a"*64})
        with self.assertRaisesRegex(CalibrationError, "optical role"):
            decode_frozen(encode_frozen(version), "usb_cam", ROLES)

    def test_optical_link_chain_preserves_measured_offset_and_rotation(self):
        for angles in [(0.,0.,0.), (.2,-.1,2.), (math.pi,0.,0.), (0.,math.pi,0.), (0.,0.,math.pi)]:
            rotation = rpy_matrix(*angles)
            unit = rotation_matrix_to_quaternion(rotation)
            np.testing.assert_allclose(quaternion_to_rotation_matrix(unit), rotation, atol=1e-9)
            xyz = [1., 2., 3.]
            offset = [.05, .02, -.003]
            chain = split_parent_to_optical_pose(xyz, unit, offset)
            link = quaternion_to_rotation_matrix(chain["parent_q_link_xyzw"])
            np.testing.assert_allclose(link.dot(link_to_optical_rotation()), rotation, atol=1e-9)
            np.testing.assert_allclose(link.dot(offset) + chain["parent_t_link"], xyz, atol=1e-9)


class ExplicitFileTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "phy" / "usb_cam" / VERSION
        self.file.parent.mkdir(parents=True)
        self.document = {"schema":"xgc2.camera.extrinsic.v1", "calibration_mode":"phy", "camera_name":"usb_cam",
                         "frame_convention":"parent_T_camera_optical", "parent_frame":"world", "child_frame":"phy_optical",
                         "translation":{"x":1., "y":2., "z":3.}, "quaternion_xyzw":[0.,0.,0.,1.]}
        self.file.write_text(yaml.safe_dump(self.document))

    def resolve(self, path):
        return explicit_extrinsic_path(self.root, "usb_cam", path)

    def test_only_an_exact_camera_and_version_is_read(self):
        latest = self.file.with_name("latest.yaml")
        latest.write_text("not-a-pose")
        self.assertEqual(self.resolve(self.file), self.file)
        self.assertEqual(load_extrinsic(self.file)["camera_name"], "usb_cam")
        with self.assertRaises(CalibrationError):
            self.resolve(latest)
        with self.assertRaises(CalibrationError):
            explicit_extrinsic_path(self.root, "other_camera", self.file)
        self.file.unlink()
        with self.assertRaises(CalibrationError):
            self.resolve(self.file)

    def test_schema_convention_and_values_must_be_valid(self):
        for key, val in (("calibration_mode","unknown"), ("camera_name","a/b"), ("parent_frame",""),
                         ("frame_convention","unknown"), ("translation",[1, True, 0]),
                         ("translation",[1, float("nan"), 2]), ("quaternion_xyzw",[0]*4)):
            self.file.write_text(yaml.safe_dump(dict(self.document, **{key:val})))
            with self.subTest(field=key), self.assertRaises(CalibrationError):
                load_extrinsic(self.file)

    def test_reject_links_traversal_non_regular_and_oversized_files(self):
        link = self.file.parent / "extrinsics-2026-12-24_10-00-01.yaml"
        link.symlink_to(self.file)
        alias = self.root / "sim"
        alias.symlink_to(self.root / "phy", target_is_directory=True)
        for bad in (link, alias / "usb_cam" / VERSION, self.file.parent / ".." / "usb_cam" / VERSION):
            with self.assertRaises(CalibrationError):
                self.resolve(bad)
        self.file.unlink()
        os.mkfifo(self.file)
        with self.assertRaises(CalibrationError):
            load_extrinsic(self.file)
        self.file.unlink()
        with self.file.open("wb") as f:
            f.truncate(MAX_RESULT_BYTES + 1)
        with self.assertRaises(CalibrationError):
            load_extrinsic(self.file)
