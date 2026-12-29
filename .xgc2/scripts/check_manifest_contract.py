#!/usr/bin/env python3
"""Guard the camera-core build manifest contract used by central staging."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import tempfile
from datetime import datetime
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
GENERATOR = SCRIPT_DIR / "xgc2_artifact_manifest.py"
TOP_LEVEL_KEYS = {
    "schema",
    "product",
    "source_sha",
    "version",
    "distribution",
    "architecture",
    "ci",
    "created_at",
    "debs",
}
DEB_KEYS = {"file", "package", "version", "architecture", "sha256", "size"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def main() -> int:
    spec = importlib.util.spec_from_file_location("camera_manifest", GENERATOR)
    require(spec is not None and spec.loader is not None, "cannot load manifest generator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    product_file = SCRIPT_DIR.parent / "release.yml"
    if not product_file.is_file():
        product_file = SCRIPT_DIR.parent / "product.yml"
    version, = [line.split()[1] for line in product_file.read_text().splitlines()
                if line.startswith("version: ")]
    with tempfile.TemporaryDirectory(prefix="xgc2-camera-manifest-") as directory:
        root = Path(directory)
        deb_dir = root / "debs"
        output_dir = root / "manifests"
        deb_dir.mkdir()
        names = ("libxgc-camera1", "libxgc-camera-dev")
        for name in names:
            (deb_dir / f"{name}_{version}~focal_amd64.deb").write_bytes(name.encode())
        fields = {"Version": f"{version}~focal", "Architecture": "amd64"}

        def field_of(path, field):
            return path.name.split("_")[0] if field == "Package" else fields[field]

        module.deb_field = field_of
        destination = module.build_manifest(
            argparse.Namespace(
                deb_dir=str(deb_dir),
                output_dir=str(output_dir),
                product="xgc-camera-core",
                product_version=version,
                distribution="focal",
                architecture="amd64",
                source_sha="a" * 40,
                ci_run_id="12345",
                ci_workflow="ci",
                ci_workflow_ref=(
                    "XGroundControl/xgc-camera-core/.github/workflows/ci.yml@refs/heads/main"
                ),
            )
        )
        manifest = json.loads(destination.read_text(encoding="utf-8"))

        require(set(manifest) == TOP_LEVEL_KEYS, "unexpected build manifest fields")
        require(
            manifest["schema"] == "xgc2.build-artifact.v1",
            "build manifest schema regressed",
        )
        require(manifest["version"] == version, "version field is invalid")
        require(manifest["product"] == "xgc-camera-core", "unexpected product identity")
        require(len(manifest["debs"]) == len(names), "missing runtime or development package")
        require({x["package"] for x in manifest["debs"]} == set(names), "invalid package set")
        for entry in manifest["debs"]:
            require(set(entry) == DEB_KEYS, "unexpected deb manifest fields")
            deb = deb_dir / (entry["package"] + f"_{version}~focal_amd64.deb")
            require(entry["file"] == deb.name, "deb file field is invalid")
            require(entry["version"] == fields["Version"], "deb version field is invalid")
            require(entry["architecture"] == "amd64", "deb architecture field is invalid")
            require(entry["sha256"] == hashlib.sha256(deb.read_bytes()).hexdigest(), "bad digest")
            require(entry["size"] == deb.stat().st_size, "deb size field is invalid")
        require(manifest["ci"]["run_id"] == "12345", "CI identity is invalid")
        require(manifest["created_at"].endswith("Z"), "created_at must use UTC")
        datetime.fromisoformat(manifest["created_at"].replace("Z", "+00:00"))

    print("Build artifact manifest contract checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
