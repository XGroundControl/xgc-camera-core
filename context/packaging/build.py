"""Build one declared delivery unit without importing the other one."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import yaml

ROOT = Path(__file__).resolve().parents[1]


def build(source, output):
    metadata = yaml.safe_load((source / ".xgc2/product.yml").read_text())
    name, = metadata["apt"]["packages"]
    version = metadata["version"]
    distro = os.getenv("PACKAGE_DISTRIBUTION", os.getenv("DISTRIBUTION", "focal"))
    if (os.getenv("PACKAGE_VERSION", version) != version or
            metadata["release"]["apt_versions"].get(distro) != version):
        raise ValueError("package identity differs from product metadata")
    epoch = int(os.getenv("SOURCE_DATE_EPOCH", "0"))
    if epoch < 0:
        raise ValueError("invalid source date")
    if source == ROOT:
        module = "xgc_camera_contract"
        prefix = Path("usr")
        names = ["__init__", "document", "extrinsic_application", "extrinsic_coordinates",
                 "extrinsic_resolver", "pinned", "transforms", "validation"]
        extra = {}
    elif source == ROOT / "adapters/ros1":
        module = "xgc_camera_ros1"
        prefix = Path("opt/ros/noetic")
        names = ["__init__", "camera_info", "context", "record_facts"]
        extra = {source / "package.xml": prefix / "share" / module / "package.xml",
                 source / "scripts/resolve_camera_context.py": prefix / "lib" / module / "resolve_camera_context.py"}
    else:
        raise ValueError(source)
    files = {source / "src" / module / (n + ".py"):
             prefix / "lib/python3/dist-packages" / module / (n + ".py") for n in names}
    files.update(extra)
    files[ROOT / "LICENSE"] = Path("usr/share/doc") / name / "copyright"
    with TemporaryDirectory() as stage:
        root = Path(stage)
        for src, rel in files.items():
            if src.resolve() != src or not src.is_file():
                raise ValueError(src)
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            dest.chmod(0o755 if src.name == "resolve_camera_context.py" else 0o644)
        control = root / "DEBIAN/control"
        control.parent.mkdir()
        control.write_text(f"""Package: {name}
Version: {version}
Architecture: all
Section: python
Priority: optional
Maintainer: XGroundControl Maintainers <apt@xgroundcontrol.com>
Depends: {', '.join(metadata['apt']['depends'])}
Description: {metadata['summary']}
""")
        control.chmod(0o644)
        for item in [root, *root.rglob("*")]:
            if item.is_dir():
                item.chmod(0o755)
            os.utime(item, (epoch, epoch))
        output.mkdir(parents=True, exist_ok=True)
        subprocess.run(["dpkg-deb", "--root-owner-group", "--build", root,
                        output / f"{name}_{version}_all.deb"], check=True,
                       env=dict(os.environ, SOURCE_DATE_EPOCH=str(epoch)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("debs"))
    args = parser.parse_args()
    build(args.source.resolve(), args.output_dir)
