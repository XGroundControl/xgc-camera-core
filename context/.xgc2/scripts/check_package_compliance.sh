#!/usr/bin/env bash
# This entry checks the portable package in an environment without ROS.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
PYTHONPATH="$PWD/src" python3 -m unittest discover -s test
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
for output in a b; do
  .xgc2/scripts/package_debs.sh --output-dir "$work/$output"
done
cmp "$work"/a/*.deb "$work"/b/*.deb
dpkg-deb -x "$work"/a/*.deb "$work/root"
python3 - "$work/root" "$work"/a/*.deb <<'PY'
import ast, subprocess, sys
from pathlib import Path
import yaml
root,deb=map(Path,sys.argv[1:])
metadata=yaml.safe_load(Path('.xgc2/product.yml').read_text())
name,=metadata['apt']['packages']
for field,want in [('Package',name),('Architecture','all'),('Version',metadata['version']),
                   ('Maintainer','XGroundControl Maintainers <apt@xgroundcontrol.com>'),
                   ('Depends',', '.join(metadata['apt']['depends']))]:
    assert subprocess.check_output(['dpkg-deb','-f',deb,field],text=True).strip()==want
files={root/'usr/share/doc'/name/'copyright':Path('LICENSE')}
for path in Path('src').rglob('*.py'):
    files[root/'usr/lib/python3/dist-packages'/path.relative_to('src')]=path
    for node in ast.walk(ast.parse(path.read_bytes())):
        mods=[i.name for i in node.names] if isinstance(node,ast.Import) else (
              [node.module] if isinstance(node,ast.ImportFrom) and not node.level else [])
        assert all(m.split('.')[0] not in ('rospy','rclpy','catkin_pkg','xgc_camera_ros1','xgc_camera_calibration') for m in mods),path
assert not (root/'opt').exists()
assert set(files)=={f for f in root.rglob('*') if not f.is_dir()}
for f,src in files.items():
    assert not f.is_symlink() and f.read_bytes()==src.read_bytes()
PY
