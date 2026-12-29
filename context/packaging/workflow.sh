#!/usr/bin/env bash
# Host entrypoint for the two Focal packages. All installations are disposable.
set -euo pipefail
cd "$(dirname "$0")/../.."
fail() { echo "camera workflow: $*" >&2; exit 1; }

case "$PRODUCT" in
  xgc-camera-contract)
    unit=context
    package=python3-xgc-camera-contract
    image=ghcr.io/xgc-team/xgc2-images/xgc2-build-focal-dev:1.0.5@sha256:ad9fb6aa26c1f2ea025e3c38e7ebbe66ab70aec230051d77a3417c72d3100fda ;;
  xgc-camera-context-ros1)
    unit=context/adapters/ros1
    package=ros-noetic-xgc-camera-context
    image=ghcr.io/xgc-team/xgc2-images/xgc2-build-focal-ros-noetic:1.0.5@sha256:5c6ac634fb1a7792c5c51902400ed76d868ed65fc386e4d575b4337184cc6dbd ;;
  *) fail "unknown product" ;;
esac
[[ "$TARGET_ARCH" == amd64 || "$TARGET_ARCH" == arm64 ]] || fail "invalid architecture"
[[ "$TARGET_ARCH" == "$(dpkg --print-architecture)" ]] || fail "native runner required"
[[ "$GITHUB_SHA" == "$(git rev-parse HEAD)" ]] || fail "checkout differs from trigger"
metadata="$unit/.xgc2/product.yml"
version=$(awk '/^version: / {print $2}' "$metadata")
[[ -n "$version" && "$(awk '/^id: / {print $2}' "$metadata")" == "$PRODUCT" ]] ||
  fail "unexpected product metadata"
case "$XGC2_PREPARE_ACTION" in
  ci) caller=ci; field=ci_workflow ;;
  release|compatibility-verify)
    caller=release
    field=workflow
    [[ "$GITHUB_EVENT_NAME" == workflow_dispatch && "$GITHUB_REF" == refs/heads/main ]] ||
      fail "release requires dispatch on main"
    [[ "$XGC2_EXPECTED_SOURCE_SHA" == "$GITHUB_SHA" ]] || fail "source SHA mismatch"
    [[ "$XGC2_EXPECTED_VERSION" == "$version" ]] || fail "expected version mismatch"
    [[ -z "$XGC2_DEPENDENCY_SET_DIGEST" || "$XGC2_DEPENDENCY_SET_DIGEST" =~ ^[0-9a-f]{64}$ ]] ||
      fail "invalid dependency set digest"
    [[ -z "$XGC2_APT_OVERLAY_URL" || -n "$XGC2_DEPENDENCY_SET_DIGEST" ]] ||
      fail "an overlay requires a dependency set digest"
    case "$XGC2_APT_OVERLAY_URL" in
      ''|https://apt.xgroundcontrol.com|https://apt.xgroundcontrol.com/) ;;
      *) fail "public package source required" ;;
    esac ;;
  *) fail "invalid prepare action" ;;
esac
expected_workflow="${PRODUCT#xgc-}-$caller.yml"
grep -Fxq "  ${field}: $expected_workflow" "$metadata" ||
  fail "workflow differs from metadata"
[[ "$GITHUB_WORKFLOW_REF" == */.github/workflows/"$expected_workflow"@* ]] ||
  fail "wrong calling workflow"

# Use the same native Noble packaging tools for both Architecture: all
# targets. Focal defaults to another compression format. No tool bootstrap.
grep -Fxq VERSION_CODENAME=noble /etc/os-release || fail "Noble packaging runner required"
/usr/bin/python3 -IB -c 'import yaml'
dpkg-deb --version
mkdir debs
export PACKAGE_VERSION="$version" PACKAGE_DISTRIBUTION=focal SOURCE_DATE_EPOCH=0
PATH=/usr/bin:/bin "$unit/.xgc2/scripts/package_debs.sh" --output-dir "$PWD/debs"
deb="debs/${package}_${version}_all.deb"
files=(debs/*.deb)
[[ "${#files[@]}" -eq 1 && "$(dpkg-deb -f "$deb" Package)" == "$package" &&
   "$(dpkg-deb -f "$deb" Version)" == "$version" &&
   "$(dpkg-deb -f "$deb" Architecture)" == all ]] || fail "invalid package identity"

# A separately downloaded dependency never enters the uploaded tree.
dependency=$(mktemp -d "${RUNNER_TEMP:?}/contract.XXXXXXXX")
run=(docker run --rm --platform "linux/$TARGET_ARCH" --entrypoint /bin/bash
     --volume "$PWD:/repo:ro" --workdir /repo)
if [[ "$PRODUCT" == xgc-camera-context-ros1 && "$caller" == release ]]; then
  "${run[@]}" --volume "$dependency:/dependency" -e XGC2_APT_OVERLAY_URL \
    "$image" context/packaging/download_contract.sh
fi
"${run[@]}" --network none --volume "$dependency:/dependency:ro" \
  -e TARGET_ARCH -e XGC2_PREPARE_ACTION -e PACKAGE_VERSION -e PACKAGE_DISTRIBUTION \
  -e SOURCE_DATE_EPOCH "$image" context/packaging/installed_test.sh "$unit"
