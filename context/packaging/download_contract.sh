#!/usr/bin/env bash
# Release and compatibility checks use only fresh, signed product indexes.
set -euo pipefail
[[ -f /.dockerenv && -d /dependency && "$PWD" == /repo ]]
# Both products are pinned to this checkout. During preparation, test the
# exact portable package at this commit even when an older package satisfies Depends.
version=$(/usr/bin/python3 -IB - <<'PYTHON'
from pathlib import Path
import yaml
unit = yaml.safe_load(Path('context/.xgc2/product.yml').read_text())
version = unit['release']['apt_versions']['focal']
if (unit['id'] != 'xgc-camera-contract' or unit['version'] != version or
        unit['apt']['packages'] != ['python3-xgc-camera-contract']):
    raise SystemExit('Invalid portable camera contract identity')
print(version)
PYTHON
)
dpkg --validate-version "$version"
export XGC2_APT_LIST_FILE=/tmp/products.list
export XGC2_APT_KEYRING=/tmp/products.gpg
.xgc2/scripts/product-apt.sh focal
mkdir /tmp/product-lists
apt=(apt-get -o Dir::Etc::sourcelist="$XGC2_APT_LIST_FILE" -o Dir::Etc::sourceparts=-
     -o Dir::State::lists=/tmp/product-lists -o Dir::Cache::pkgcache=
     -o Dir::Cache::srcpkgcache= -o APT::Get::AllowUnauthenticated=false
     -o Acquire::AllowInsecureRepositories=false -o APT::Update::Error-Mode=any)
"${apt[@]}" update
# apt 2.0 can report success for a partial update. Require every configured
# source (including a requested overlay) to have supplied a signed Release.
shopt -s nullglob
signed=(/tmp/product-lists/*_InRelease /tmp/product-lists/*_Release.gpg)
[[ "${#signed[@]}" -gt 0 && "${#signed[@]}" -eq "$(wc -l < "$XGC2_APT_LIST_FILE")" ]] ||
  { echo 'A required signed camera package index is unavailable' >&2; exit 1; }
install -d -o _apt -g root -m 0755 /tmp/download
cd /tmp/download
"${apt[@]}" download "python3-xgc-camera-contract=$version"
files=(python3-xgc-camera-contract_*_all.deb)
[[ "${#files[@]}" -eq 1 && "$(dpkg-deb -f "${files[0]}" Version)" == "$version" ]] ||
  { echo 'Required portable camera contract version missing' >&2; exit 1; }
cp "${files[0]}" /dependency/
