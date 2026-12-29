#!/usr/bin/env bash
# Run inside a fresh Focal container with the checkout mounted read-only.
set -euo pipefail
[[ -f /.dockerenv && -d /repo/debs && "$PWD" == /repo ]]
grep -Fxq VERSION_CODENAME=focal /etc/os-release
[[ "$(dpkg --print-architecture)" == "$TARGET_ARCH" ]]
export OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
unit=$1
case "$unit" in
  context)
    [[ ! -e /opt/ros && -z "${ROS_DISTRO:-}" ]]
    context/.xgc2/scripts/check_package_compliance.sh ;;
  context/adapters/ros1)
    test -f /opt/ros/noetic/setup.bash
    case "$XGC2_PREPARE_ACTION" in
      ci)
        # The portable package follows its own version, never the adapter's.
        env -u PACKAGE_VERSION context/.xgc2/scripts/package_debs.sh --output-dir /tmp/contract
        dependency_dir=/tmp/contract ;;
      release|compatibility-verify) dependency_dir=/dependency ;;
      *) exit 2 ;;
    esac
    shopt -s nullglob
    deps=("$dependency_dir"/python3-xgc-camera-contract_*_all.deb)
    [[ "${#deps[@]}" -eq 1 ]] || { echo 'Expected one camera contract dependency' >&2; exit 1; }
    [[ "$(dpkg-deb -f "${deps[0]}" Package)" == python3-xgc-camera-contract ]]
    dpkg -i "${deps[0]}" ;;
  *) exit 2 ;;
esac
dpkg -i /repo/debs/*.deb
"$unit/.xgc2/scripts/check_installed_contract.sh"
