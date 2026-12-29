#!/usr/bin/env bash

set -euo pipefail

for n in libxgc-camera1 libxgc-camera-dev; do
  test "$(dpkg-query -W -f='${db:Status-Status}' "$n")" = installed
done
test "$(dpkg-query -W -f='${Version}' libxgc-camera-dev)" = "$(dpkg-query -W -f='${Version}' libxgc-camera1)"

multiarch="$(dpkg-architecture -qDEB_HOST_MULTIARCH)"
test -f /usr/include/xgc/camera/camera.hpp
test -f /usr/include/xgc/camera/version.hpp
test -e "/usr/lib/${multiarch}/libxgc_camera.so"
test -f "/usr/lib/${multiarch}/cmake/xgc_camera/xgc_cameraConfig.cmake"
test -f "/usr/lib/${multiarch}/pkgconfig/xgc-camera.pc"
test -x /usr/bin/xgc-camera-inspect

# Retired legacy SDK paths/exports must not exist.
test ! -e /usr/include/xgc2/camera
test ! -e "/usr/lib/${multiarch}/libxgc2_camera.so"
test ! -d "/usr/lib/${multiarch}/cmake/xgc2_camera"
test ! -e "/usr/lib/${multiarch}/pkgconfig/xgc2-camera.pc"
test ! -e /usr/bin/xgc2-camera-inspect

ldd "/usr/lib/${multiarch}/libxgc_camera.so" | \
  tee /tmp/xgc-camera-ldd.txt
if grep -q "not found" /tmp/xgc-camera-ldd.txt; then
  exit 1
fi

test "$(pkg-config --modversion xgc-camera)" = "0.1.0"
if pkg-config --exists xgc2-camera; then
  echo "retired pkg-config module xgc2-camera must not exist" >&2
  exit 1
fi
xgc-camera-inspect --synthetic --format nv12 --mode multi \
  --width 16 --height 8 --fps 100 --capture 2 --timeout-ms 100 \
  | tee /tmp/xgc-camera-inspect.txt
grep -q 'planes=2' /tmp/xgc-camera-inspect.txt
grep -q 'sequence=1' /tmp/xgc-camera-inspect.txt

probe_dir="${XGC2_CAMERA_SMOKE_DIR:-$(mktemp -d -t xgc-camera-smoke-XXXXXX)}"
mkdir -p "${probe_dir}/build"
cat >"${probe_dir}/CMakeLists.txt" <<'CMAKE'
cmake_minimum_required(VERSION 3.10)
project(xgc_camera_link_probe LANGUAGES CXX)

find_package(xgc_camera REQUIRED CONFIG)
if(NOT TARGET xgc::camera)
  message(FATAL_ERROR "xgc::camera target is missing")
endif()

find_package(xgc2_camera QUIET CONFIG)
if(xgc2_camera_FOUND OR TARGET xgc2::camera)
  message(FATAL_ERROR "retired xgc2_camera package or xgc2::camera target must not exist")
endif()

add_executable(link_probe link_probe.cpp)
target_compile_features(link_probe PRIVATE cxx_std_14)
target_link_libraries(link_probe PRIVATE xgc::camera)
CMAKE
cat >"${probe_dir}/link_probe.cpp" <<'CPP'
#include <xgc/camera/camera.hpp>
#include <xgc/camera/version.hpp>

int main()
{
  xgc::camera::CaptureConfig config;
  config.backend = xgc::camera::BackendKind::Synthetic;
  config.pixel_format = xgc::camera::PixelFormat::GREY;
  config.capture_mode = xgc::camera::CaptureMode::SinglePlane;
  config.width = 8;
  config.height = 4;
  config.frame_rate = 1000.0;
  config.buffer_count = 2;
  auto camera = xgc::camera::make_camera(config);
  camera->start();
  const auto frame = camera->read(100);
  return frame.size() == 32 && frame.sequence() == 0 &&
      XGC_CAMERA_VERSION_MINOR == 1 ? 0 : 1;
}
CPP

# Bionic CMake 3.10: configure from the probe build directory.
(
  cd "${probe_dir}/build"
  cmake "${probe_dir}"
)
cmake --build "${probe_dir}/build" -- -j2
"${probe_dir}/build/link_probe"

echo "libxgc-camera-dev installed smoke test passed."
