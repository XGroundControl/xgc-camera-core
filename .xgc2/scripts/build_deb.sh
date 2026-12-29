#!/usr/bin/env bash

set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${script_dir}/../.." && pwd)"

package_name="libxgc-camera-dev"
runtime_name="libxgc-camera1"
package_distribution="${PACKAGE_DISTRIBUTION:-}"
build_dir="${XGC2_CAMERA_BUILD_DIR:-${repo_root}/.ci/build}"
stage_dir="${XGC2_CAMERA_STAGE_DIR:-${repo_root}/.ci/stage}"
output_dir="${XGC2_CAMERA_DEB_OUTPUT_DIR:-${repo_root}/debs}"
pkg_root="${XGC2_CAMERA_PACKAGE_ROOT:-${repo_root}/.ci/pkg/${package_name}}"
runtime_root="${pkg_root}.runtime"
arch="$(dpkg --print-architecture)"
multiarch="$(dpkg-architecture -qDEB_HOST_MULTIARCH)"

metadata="${repo_root}/.xgc2/product.yml"
if [[ -f "${repo_root}/.xgc2/release.yml" ]]; then
  [[ ! -e "${metadata}" ]] || { echo "ambiguous descriptor" >&2; exit 1; }
  metadata="${repo_root}/.xgc2/release.yml"
fi

product_version() {
  awk -F': *' '/^version:/ {print $2; exit}' "${metadata}"
}

package_base_version="${PACKAGE_BASE_VERSION:-$(product_version)}"
if [[ -z "${package_base_version}" ]]; then
  echo "package version is missing" >&2
  exit 1
fi

if [[ -z "${package_distribution}" && -r /etc/os-release ]]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  package_distribution="${VERSION_CODENAME:-${UBUNTU_CODENAME:-}}"
fi
if [[ -z "${package_distribution}" ]]; then
  echo "PACKAGE_DISTRIBUTION or VERSION_CODENAME is required" >&2
  exit 1
fi

version="${PACKAGE_VERSION:-${package_base_version}~${package_distribution}}"
if [[ "${ALLOW_UNSCOPED_BINARY_DEB_VERSION:-0}" != "1" ]]; then
  case "${version}" in
    *"~${package_distribution}"*|*"+${package_distribution}"*) ;;
    *)
      echo "binary package version ${version} must identify ${package_distribution}" >&2
      exit 1
      ;;
  esac
fi

rm -rf "${build_dir}" "${stage_dir}" "${output_dir}" "${pkg_root}" "${runtime_root}"
mkdir -p "${build_dir}" "${output_dir}"

# Bionic ships CMake 3.10. Configure from the build directory; the
# source-dir / binary-dir flags from 3.13 would treat the binary dir as
# the source tree.
(
  cd "${build_dir}"
  cmake \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX=/usr \
    -DCMAKE_CXX_FLAGS_RELEASE="-O3 -DNDEBUG" \
    -DXGC_CAMERA_BUILD_TESTING=OFF \
    -DXGC_CAMERA_BUILD_TOOLS=ON \
    "${repo_root}"
)
cmake --build "${build_dir}" -- -j"${CMAKE_BUILD_PARALLEL_LEVEL:-$(nproc)}"
DESTDIR="${stage_dir}" cmake --build "${build_dir}" --target install

mkdir -p "${pkg_root}/DEBIAN" \
  "${pkg_root}/usr/share/doc/${package_name}"
cp -a "${stage_dir}/usr" "${pkg_root}/"

libdir="/usr/lib/${multiarch}"
abi="libxgc_camera.so.1"
test -L "${pkg_root}${libdir}/${abi}"
real="$(readlink "${pkg_root}${libdir}/${abi}")"
[[ "$real" == libxgc_camera.so.* && "$real" != "$abi" && "$real" != */* ]]
test -f "${pkg_root}${libdir}/$real"
test ! -L "${pkg_root}${libdir}/$real"
test "$(readlink "${pkg_root}${libdir}/libxgc_camera.so")" = "$abi"
test -f "${pkg_root}/usr/include/xgc/camera/camera.hpp"
test -f "${pkg_root}/usr/include/xgc/camera/version.hpp"
test -f "${pkg_root}${libdir}/cmake/xgc_camera/xgc_cameraConfig.cmake"
test -f "${pkg_root}${libdir}/pkgconfig/xgc-camera.pc"
test -x "${pkg_root}/usr/bin/xgc-camera-inspect"

# The major SONAME and its implementation belong to the runtime. The
# unversioned linker symlink, inspector and CMake exports stay with the SDK.
mkdir -p "${runtime_root}${libdir}" "${runtime_root}/DEBIAN"
mv "${pkg_root}${libdir}/$abi" "${pkg_root}${libdir}/$real" "${runtime_root}${libdir}/"
strip --strip-unneeded "${runtime_root}${libdir}/$real" "${pkg_root}/usr/bin/xgc-camera-inspect"
soname="$(LC_ALL=C readelf -d "${runtime_root}${libdir}/$real")"
grep -Fq "Library soname: [$abi]" <<<"$soname"
for pair in "${pkg_root}:${package_name}" "${runtime_root}:${runtime_name}"; do
  install -Dm0644 "${repo_root}/LICENSE" "${pair%:*}/usr/share/doc/${pair##*:}/copyright"
done

cat >"${runtime_root}/DEBIAN/control" <<CTL
Package: ${runtime_name}
Version: ${version}
Section: libs
Priority: optional
Architecture: ${arch}
Maintainer: XGroundControl Maintainers <apt@xgroundcontrol.com>
Depends: libc6, libgcc1 | libgcc-s1, libstdc++6
Description: XGC camera capture runtime for Linux
 Shared library for single-plane and multi-plane V4L2 capture.
CTL
printf '%s\n' 'activate-noawait ldconfig' >"${runtime_root}/DEBIAN/triggers"
printf '%s\n' "libxgc_camera 1 ${runtime_name} (>= ${package_base_version}~)" >"${runtime_root}/DEBIAN/shlibs"

cat >"${pkg_root}/DEBIAN/control" <<CTL
Package: ${package_name}
Version: ${version}
Section: libdevel
Priority: optional
Architecture: ${arch}
Maintainer: XGroundControl Maintainers <apt@xgroundcontrol.com>
Depends: ${runtime_name} (= ${version}), libc6, libgcc1 | libgcc-s1, libstdc++6
Conflicts: libxgc2-camera-dev
Replaces: libxgc2-camera-dev
Description: XGC camera development files and diagnostic tool
 C++14 headers, CMake, pkg-config and a standalone V4L2 inspector.
CTL

find "$pkg_root" "$runtime_root" -type d -exec chmod 0755 {} +
find "$pkg_root" "$runtime_root" -type f -exec chmod 0644 {} +
chmod 0755 "${pkg_root}/usr/bin/xgc-camera-inspect" "${runtime_root}${libdir}/$real"
for root in "$runtime_root" "$pkg_root"; do
  name="$(awk '/^Package: / { print $2 }' "$root/DEBIAN/control")"
  archive="${output_dir}/${name}_${version}_${arch}.deb"
  fakeroot dpkg-deb --build "$root" "$archive" >/dev/null
  if dpkg-deb -c "$archive" | grep -qi 'xgc2'; then
    echo "Legacy xgc2 path leaked into ${archive}" >&2
    exit 1
  fi
  dpkg-deb -I "$archive"
done
echo "Debian artifacts written to ${output_dir}"
