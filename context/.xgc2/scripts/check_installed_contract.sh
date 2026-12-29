#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
cd /tmp
env -i PATH=/usr/bin:/bin OPENBLAS_NUM_THREADS=1 python3 -IB - <<'PY'
import sys
from pathlib import Path
from xgc_camera_contract import pinned, transforms, document, extrinsic_resolver
for module in (pinned,transforms,document,extrinsic_resolver):
    assert Path(module.__file__).parent==Path('/usr/lib/python3/dist-packages/xgc_camera_contract')
assert not {'rospy','roslib','rclpy','xgc_camera_ros1','xgc_camera_calibration'} & sys.modules.keys()
PY
env -i PATH=/usr/bin:/bin OPENBLAS_NUM_THREADS=1 python3 -IB -m unittest discover -s "$root/test"
