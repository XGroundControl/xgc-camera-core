"""Replay actual workflow command templates with pinned camera facts in an isolated install."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

from copy import deepcopy


def read(path):
    return json.loads(path.read_text())


def invoke(node, facts, bad=False):
    args = list(node["parameters"]["args"])
    c = facts["calibration"]
    args[1], args[3], args[5], args[7], args[11] = (
        facts["id"], c["extrinsicAssetJson"], c["extrinsicPinJson"],
        '{"x":7,"y":8,"z":9}', c["intrinsicAssetJson"])
    proc = subprocess.run([node["parameters"]["executable"], *args],
                          env={"PATH": "/usr/bin:/bin", "OPENBLAS_NUM_THREADS": "1"},
                          capture_output=True, timeout=8, text=True, check=False)
    if bad:
        assert proc.returncode and not proc.stdout and "Traceback" not in proc.stderr, proc
        return
    assert not proc.returncode and not proc.stderr, proc
    context = json.loads(proc.stdout)
    assert set(context) == {"resolvedExtrinsicJson", "intrinsicJson"}
    frozen = json.loads(context["resolvedExtrinsicJson"])
    assert frozen["cameraName"] == facts["id"]
    if c["extrinsicAssetJson"] == "null":
        assert frozen["status"] == "uncalibrated" and context["intrinsicJson"] == ""
        return
    assert frozen["asset"] == c["extrinsic"]
    assert frozen["originalOpticalPose"]["translation"] == [1, 2, 3]
    assert frozen["resolvedOpticalPose"]["translation"] == [4, 5, 6]
    assert frozen["resolvedOpticalPose"]["quaternionXyzw"] == [0, 0, 0, 1]
    assert frozen["sourceMode"] == c["extrinsicAsset"]["extrinsics"]["calibrationMode"]
    intrinsic = json.loads(context["intrinsicJson"])
    assert intrinsic["camera_name"] == facts["id"]
    assert intrinsic["camera_matrix"]["data"] == c["intrinsicAsset"]["intrinsics"]["k"]


def main(workflow, root):
    sys.path.append("/opt/ros/noetic/lib/python3/dist-packages")
    assert importlib.util.find_spec("xgc_camera_calibration") is None
    nodes = {n["id"]: n for n in read(workflow)["nodes"]}
    for name in ("world-camera-resolve", "native-camera-resolve"):
        node = nodes[name]
        for mode in ("null", "phy", "sim"):
            invoke(node, read(root / (mode + ".json")))
        source = read(root / "phy.json")
        for key, value in (
            ("extrinsicPinJson", "null"),
            ("extrinsicAssetJson", '{"camera":{},"camera":{}}'),
            ("intrinsicAssetJson", '{"camera":{"sourceId":"other"}}'),
        ):
            bad = deepcopy(source)
            bad["calibration"][key] = value
            invoke(node, bad, bad=True)
        for field, value in (("childFrame", "another_optical_frame"),
                             ("translation", [True, 2, 3])):
            bad = deepcopy(source)
            asset = bad["calibration"]["extrinsicAsset"]
            asset["extrinsics"][field] = value
            bad["calibration"]["extrinsicAssetJson"] = json.dumps(asset)
            invoke(node, bad, bad=True)
        print(name, "passed 3 positive and 5 rejection cases")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
