"""Local routing and release guard regressions. No runner, apt or Docker access."""
import fnmatch
import os
from pathlib import Path
import subprocess
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github/workflows"
UNITS = {"camera-contract": "context", "camera-context-ros1": "context/adapters/ros1"}


def load(path):
    return yaml.load(path.read_text(), Loader=yaml.BaseLoader)


def triggered(event, path):
    if "paths-ignore" in event:
        return not any(fnmatch.fnmatchcase(path, p) for p in event["paths-ignore"])
    result = False
    for pattern in event["paths"]:
        if fnmatch.fnmatchcase(path, pattern.lstrip("!")):
            result = not pattern.startswith("!")
    return result


class CameraWorkflows(unittest.TestCase):
    def test_paths(self):
        callers = {key: load(WORKFLOWS / f"{key}-ci.yml") for key in UNITS}
        callers["driver"] = load(WORKFLOWS / "ci.yml")
        for event in ("push", "pull_request"):
            for path, want in (
                ("src/camera.cpp", {"driver"}),
                ("context/src/xgc_camera_contract/document.py", {"camera-contract"}),
                ("context/adapters/ros1/package.xml", {"camera-context-ros1"}),
                ("context/packaging/build.py", set(UNITS)),
                ("context/LICENSE", set(UNITS)),
                (".xgc2/scripts/product-apt.sh", {"camera-context-ros1"}),
                (".github/workflows/camera-contract-release.yml", {"camera-contract"}),
            ):
                with self.subTest(path=path, event=event):
                    self.assertEqual({key for key, wf in callers.items()
                                      if triggered(wf["on"][event], path)}, want)

    def test_release_and_ci_are_separate(self):
        for key, directory in UNITS.items():
            meta = load(ROOT / directory / ".xgc2/product.yml")
            release = meta["release"]
            self.assertEqual(release["artifact_source"], "release")
            self.assertEqual(release["apt_versions"], {"focal": meta["version"]})
            self.assertEqual(release["repository"], "XGroundControl/xgc-camera-core")
            self.assertEqual(release["workflow"], key + "-release.yml")
            self.assertEqual(release["ci_workflow"], key + "-ci.yml")
            ci = load(WORKFLOWS / release["ci_workflow"])
            job = ci["jobs"]["test"]
            self.assertEqual(job["steps"][-1]["env"]["PRODUCT"], meta["id"])
            self.assertNotIn("upload-artifact", str(ci))
            rel = load(WORKFLOWS / release["workflow"])
            self.assertEqual(list(rel["on"]), ["workflow_dispatch"])
            self.assertEqual(set(rel["on"]["workflow_dispatch"]["inputs"]), {
                "expected_version", "expected_source_sha", "prepare_action",
                "apt_overlay_url", "dependency_set_digest"})
            job = rel["jobs"]["package"]
            self.assertEqual(job["env"]["PRODUCT"], meta["id"])
            self.assertEqual(job["strategy"]["matrix"]["include"], [
                {"architecture": "amd64", "runner": "ubuntu-24.04"},
                {"architecture": "arm64", "runner": "ubuntu-24.04-arm"},
            ])
            manifest, upload = job["steps"][-2:]
            self.assertIn(".xgc2/scripts/xgc2_artifact_manifest.py build", manifest["run"])
            self.assertTrue(upload["uses"].startswith("actions/upload-artifact@"))
            self.assertIn("compatibility-verify", upload["if"])
            self.assertEqual(upload["with"]["path"].splitlines(),
                             ["debs/*.deb", ".ci/build-manifests/*.json"])

    def test_fail_before_build(self):
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        arch = subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip()
        meta = load(ROOT / UNITS["camera-context-ros1"] / ".xgc2/product.yml")
        env = dict(os.environ, PRODUCT=meta["id"], TARGET_ARCH=arch, GITHUB_SHA=head,
                   GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF="refs/heads/main",
                   GITHUB_WORKFLOW_REF="XGroundControl/xgc-camera-core/.github/workflows/"
                                       "camera-context-ros1-release.yml@refs/heads/main",
                   XGC2_PREPARE_ACTION="compatibility-verify", XGC2_EXPECTED_SOURCE_SHA=head,
                   XGC2_EXPECTED_VERSION=meta["version"], XGC2_APT_OVERLAY_URL="",
                   XGC2_DEPENDENCY_SET_DIGEST="")
        for bad in ("https://example.invalid", "https://apt.xgroundcontrol.com/staging/other"):
            rejected = subprocess.run(
                ["context/packaging/workflow.sh"], cwd=ROOT,
                env={**env, "XGC2_APT_OVERLAY_URL": bad, "XGC2_DEPENDENCY_SET_DIGEST": "a" * 64},
                capture_output=True, text=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("public package source required", rejected.stderr)
        for key, value, message in [
            ("GITHUB_REF", "refs/heads/dev", "dispatch on main"),
            ("XGC2_EXPECTED_SOURCE_SHA", "abc", "source SHA mismatch"),
            ("XGC2_EXPECTED_VERSION", "99", "expected version mismatch"),
            ("XGC2_PREPARE_ACTION", "other", "invalid prepare action"),
            ("XGC2_APT_OVERLAY_URL", "https://example.invalid", "requires a dependency set digest"),
            ("XGC2_DEPENDENCY_SET_DIGEST", "bad", "invalid dependency set digest"),
            ("GITHUB_WORKFLOW_REF", "wrong", "wrong calling workflow"),
        ]:
            with self.subTest(key=key):
                result = subprocess.run(["context/packaging/workflow.sh"], cwd=ROOT,
                                        env={**env, key: value}, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)


if __name__ == "__main__":
    unittest.main()
