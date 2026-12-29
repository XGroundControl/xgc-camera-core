#!/usr/bin/env bash
set -eo pipefail
here="$(cd "$(dirname "$0")/../.." && pwd)"
source /opt/ros/noetic/setup.bash
set -u
test "$(rospack find xgc_camera_ros1)" = /opt/ros/noetic/share/xgc_camera_ros1
env -i PATH=/usr/bin:/bin /opt/ros/noetic/lib/xgc_camera_ros1/resolve_camera_context.py --help >/dev/null
OPENBLAS_NUM_THREADS=1 python3 -B -m unittest discover -s "$here/test"
