#!/usr/bin/env bash

set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${repo_root}"

for script in .xgc2/scripts/*.sh; do bash -n "$script"; done
export PYTHONPYCACHEPREFIX="${PYTHONPYCACHEPREFIX:-/tmp/xgc-camera-core-pycache}"
python3 -m py_compile \
  .xgc2/scripts/check_manifest_contract.py \
  .xgc2/scripts/xgc2_artifact_manifest.py
python3 .xgc2/scripts/check_manifest_contract.py

generated="$({
  find . \
    -path ./.git -prune -o \
    -path ./.ci -prune -o \
    -path ./build -prune -o \
    -path ./debs -prune -o \
    \( -name CMakeCache.txt -o -name CMakeFiles -o -name Testing \) -print
} || true)"
if [[ -n "${generated}" ]]; then
  echo "Generated build/test artifacts found in source tree:" >&2
  echo "${generated}" >&2
  exit 1
fi

metadata=.xgc2/product.yml
workflows=.github/workflows
if [[ -f .xgc2/release.yml ]]; then
  [[ ! -e "$metadata" ]] || { echo "ambiguous descriptor" >&2; exit 1; }
  metadata=.xgc2/release.yml
  workflows=.xgc2/release/workflows
fi

required_files=(
  .clang-format
  .clang-tidy
  "${workflows}/ci.yml"
  "${workflows}/release.yml"
  "${metadata}"
  .xgc2/scripts/build_deb.sh
  .xgc2/scripts/check_cpp_quality.sh
  .xgc2/scripts/check_manifest_contract.py
  .xgc2/scripts/check_package_compliance.sh
  .xgc2/scripts/smoke_test_installed.sh
  .xgc2/scripts/xgc2_artifact_manifest.py
  CMakeLists.txt
  LICENSE
  README.md
  cmake/xgc_cameraConfig.cmake.in
  include/xgc/camera/camera.hpp
  include/xgc/camera/version.hpp
  pkgconfig/xgc-camera.pc.in
  src/camera.cpp
  src/internal.hpp
  src/synthetic_camera.cpp
  src/v4l2_camera.cpp
  test/camera_test.cpp
  tools/xgc-camera-inspect.cpp
)
for file in "${required_files[@]}"; do
  if [[ ! -f "${file}" ]]; then
    echo "Missing required file: ${file}" >&2
    exit 1
  fi
done

if [[ -e package.xml ]]; then
  echo "camera core must not contain a ROS package.xml" >&2
  exit 1
fi
if grep -R -n -E \
  'find_package\(catkin|catkin_package|ros::|#include[[:space:]]*[<\"]ros/' \
  CMakeLists.txt cmake include src tools test 2>/dev/null; then
  echo "camera core must remain independent of ROS and Catkin" >&2
  exit 1
fi
if ! grep -q 'add_library(xgc::camera ALIAS xgc_camera)' CMakeLists.txt; then
  echo "missing build-tree xgc::camera target" >&2
  exit 1
fi
if ! grep -q 'NAMESPACE xgc::' CMakeLists.txt; then
  echo "missing installed xgc:: target namespace" >&2
  exit 1
fi
if grep -R -n -E 'xgc2_camera|xgc2::camera|xgc2/camera|xgc2-camera|libxgc-camera0' \
  CMakeLists.txt cmake include pkgconfig src tools test contracts README.md "${metadata}" 2>/dev/null; then
  echo "retired xgc2 camera SDK identifier remains in public surface" >&2
  exit 1
fi
grep -q '^  distribution: bionic,focal,jammy,noble$' "${metadata}"
version="$(awk '/^version: / { print $2 }' "${metadata}")"
dpkg --validate-version "$version"
for suite in bionic focal jammy noble; do
  grep -Fxq "    $suite: $version~$suite" "${metadata}"
done
grep -q 'libgcc1 | libgcc-s1' .xgc2/scripts/build_deb.sh
grep -q 'xgc2-build-bionic-dev:1.0.0' "${workflows}/ci.yml"
grep -q 'xgc2-build-bionic-dev:1.0.0' "${workflows}/release.yml"
if grep -En -- 'cmake[[:space:]]+-[SB][[:space:]]' \
  .xgc2/scripts/build_deb.sh \
  .xgc2/scripts/smoke_test_installed.sh \
  .xgc2/scripts/check_cpp_quality.sh \
  "${workflows}/ci.yml" \
  "${workflows}/release.yml" \
  README.md; then
  echo "CMake 3.10 on Bionic does not support source-dir / binary-dir flags; configure from the build directory" >&2
  exit 1
fi
if grep -En -- 'cmake --install' \
  .xgc2/scripts/build_deb.sh \
  .xgc2/scripts/smoke_test_installed.sh \
  README.md; then
  echo "CMake 3.10 on Bionic does not support cmake --install; use --target install" >&2
  exit 1
fi
grep -q 'cd "${build_dir}"' .xgc2/scripts/build_deb.sh
grep -q 'cd "${probe_dir}/build"' .xgc2/scripts/smoke_test_installed.sh

echo "libxgc-camera-dev package compliance checks passed."
