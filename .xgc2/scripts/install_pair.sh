#!/usr/bin/env bash
# Installation check in a clean SDK container or offline guest only.
set -euo pipefail
directory="${1:?supply the package directory}"
runtime=("$directory"/libxgc-camera1_*.deb)
dev=("$directory"/libxgc-camera-dev_*.deb)
test "${#runtime[@]}" = 1 && test "${#dev[@]}" = 1 || exit 2
test -f "${runtime[0]}" && test -f "${dev[0]}" || exit 2
multiarch="$(dpkg-architecture -qDEB_HOST_MULTIARCH)"
lib="/usr/lib/$multiarch/libxgc_camera.so"
test ! -e "$lib.1" && test ! -L "$lib" && test ! -e /usr/include/xgc/camera || exit 2
dpkg -i "${runtime[0]}"
test -f "$lib.1"
test ! -L "$lib"
test ! -e /usr/include/xgc/camera
test ! -e /usr/bin/xgc-camera-inspect
test ! -d "/usr/lib/$multiarch/cmake/xgc_camera"
test ! -e "/usr/lib/$multiarch/pkgconfig/xgc-camera.pc"
python3 -IB -c 'import ctypes; ctypes.CDLL("libxgc_camera.so.1")'
if pkg-config --exists xgc-camera; then exit 1; fi
if pkg-config --exists xgc2-camera; then exit 1; fi
dpkg -i "${dev[0]}"
test -L "$lib"
test "$(dpkg-query -S "$lib.1" | cut -d: -f1)" = libxgc-camera1
test "$(dpkg-query -S "$lib" | cut -d: -f1)" = libxgc-camera-dev
test ! -e /usr/include/xgc2/camera
test ! -e /usr/bin/xgc2-camera-inspect
test ! -d "/usr/lib/$multiarch/cmake/xgc2_camera"
test ! -e "/usr/lib/$multiarch/pkgconfig/xgc2-camera.pc"
test ! -e "/usr/lib/$multiarch/libxgc2_camera.so"
echo 'PASS camera ABI is loadable without the development package'
