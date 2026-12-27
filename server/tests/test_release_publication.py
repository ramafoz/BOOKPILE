"""Offline release contract. No real credentials, scanners or registries."""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SPEC = importlib.util.spec_from_file_location("publication", ROOT / "server/scripts/publish-release.py")
pub = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pub)
SHA = "a" * 40
ENV = dict(OPERATION="publish-private", GITHUB_RUN_ID="123", GITHUB_REPOSITORY=pub.REPO, GITHUB_REF="refs/heads/main", GITHUB_SHA=SHA,
           GITHUB_EVENT_NAME="workflow_dispatch", APPROVED_SHA=SHA,
           PREVIOUS_MANIFEST="initial", GITHUB_ACTOR="fixture")
TOKEN = "fixture-input"


def digest(value):
    return "sha256:" + hashlib.sha256(value.encode()).hexdigest()


def test_workflow_boundaries():
    workflow = (ROOT / ".github/workflows/release.yml").read_text()
    assert "\n  workflow_dispatch:" in workflow
    assert "pull_request" not in workflow and "push:" not in workflow
    assert "persist-credentials: false" in workflow
    assert "packages: write" not in (ROOT / ".github/workflows/ci.yml").read_text()
    assert "upload-artifact" not in workflow and "secrets." not in workflow
    assert "refs/heads/main" in workflow and "packages: write" in workflow
    assert "sha256sum --check" in workflow and "v" + pub.TRIVY in workflow


def test_migration_chain(tmp_path):
    assert pub.migration_head(ROOT / "server/migrations/versions")
    for n in ("one", "two"):
        (tmp_path / (n + ".py")).write_text(f"revision = '{n}'\ndown_revision = None\n")
    with pytest.raises(pub.Stop):
        pub.migration_head(tmp_path)


@pytest.fixture
def rehearsal(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("GITHUB_RUN_ID", "123")
    state = dict(visibility="private", head=SHA, ci="success", tags=[], push=[], builds=[], scans=[])
    configs = {}

    def api(path, token, **kwargs):
        assert token == TOKEN
        if "/git/ref/" in path:
            return {"object": {"sha": state["head"]}}
        if "/actions/" in path:
            return {"workflow_runs": [{"head_sha": SHA, "conclusion": state["ci"]}]}
        pytest.fail("unexpected API call")

    def registry(path, authorization=None):
        if not authorization and state["visibility"] != "public":
            raise pub.HTTPError("fixture", state.get("code", 403), "denied", {}, None)
        if path.startswith("token?"):
            return {"token": "synthetic"}
        assert authorization == "Bearer synthetic"
        return {"name": pub.PACKAGE, "tags": state["tags"] or ["probe-123"]}

    monkeypatch.setattr(pub, "registry_json", registry)

    def run(*cmd, data=None):
        assert TOKEN not in " ".join(cmd)
        if cmd[:2] == ("git", "rev-parse"):
            return SHA
        if cmd[:2] == ("git", "show"):
            return "1704067200"
        if cmd[:2] == ("git", "status"):
            return ""
        if cmd[:2] == ("trivy", "--version"):
            return "Version: " + pub.TRIVY
        if cmd[:3] == ("docker", "buildx", "build"):
            assert pub.PLATFORM in cmd and "--load" in cmd
            state["builds"].append(cmd[cmd.index("-t") + 1])
        elif cmd[:3] == ("docker", "image", "inspect"):
            return json.dumps([dict(Os="linux", Architecture="amd64", Id=digest(cmd[-1]))])
        elif cmd[0] == "trivy":
            if cmd[1] == "image":
                state["scans"].append(cmd[-1])
                doc = {"Metadata": {"ImageID": digest(cmd[-1])},
                       "Results": [] if state.get("empty") else [{"Packages": [{}]}]}
            else:
                doc = {"bomFormat": "CycloneDX", "components": [{}]}
            Path(cmd[cmd.index("--output") + 1]).write_text(json.dumps(doc))
        elif cmd[:2] == ("docker", "login"):
            assert data == TOKEN.encode() and "--password-stdin" in cmd
        elif cmd[:2] == ("docker", "push"):
            assert len(state["scans"]) == 3 or ":probe-" in cmd[-1]
            state["push"].append(cmd[-1])
            remote = digest("registry:" + cmd[-1])
            configs[pub.REGISTRY + "@" + remote] = digest(cmd[-1])
            return "tag: digest: " + remote + " size: 123"
        elif cmd[:4] == ("docker", "buildx", "imagetools", "inspect"):
            return json.dumps({"config": {"digest": state.get("substitute") or configs[cmd[-1]]}})
        else:
            pytest.fail("unexpected operation")
        return ""

    monkeypatch.setattr(pub, "api", api)
    monkeypatch.setattr(pub, "run", run)
    return state


def test_three_scanned_images_then_manifest(rehearsal, tmp_path):
    pub.publish(ENV, TOKEN, tmp_path)
    assert rehearsal["push"] == rehearsal["builds"]
    assert rehearsal["push"][:-1] == rehearsal["scans"]
    assert rehearsal["push"][-1].endswith("-manifest")
    folder = tmp_path / "evidence"
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert manifest["version"] == "2024.01.01-" + SHA[:12]
    assert manifest["status"] == "candidate" and manifest["security_review"] == "pending"
    assert manifest["rollback"]["compatibility"] == "unverified"
    assert set(manifest["images"]) == set(pub.SERVICES)
    for service, image in manifest["images"].items():
        assert image["reference"].startswith(pub.REGISTRY + "@sha256:")
        assert set(image["files"]) == {service + ".trivy.json", service + ".cdx.json"}
        for name, value in image["files"].items():
            assert digest((folder / name).read_text()) == value


@pytest.mark.parametrize("changes", [
    {"visibility": "public"}, {"code": 500}, {"head": "b" * 40}, {"ci": "failure"}, {"empty": True},
    {"tags": ["2024.01.01-" + SHA[:12] + "-web"]},
])
def test_refuse_before_push(rehearsal, tmp_path, changes):
    rehearsal.update(changes)
    with pytest.raises(pub.Stop):
        pub.publish(ENV, TOKEN, tmp_path)
    assert rehearsal["push"] == []


@pytest.mark.parametrize("change", [
    {"APPROVED_SHA": "HEAD"}, {"PREVIOUS_MANIFEST": "latest"},
    {"GITHUB_REF": "refs/heads/test"}, {"GITHUB_EVENT_NAME": "push"},
])
def test_wrong_dispatch(rehearsal, tmp_path, change):
    with pytest.raises(pub.Stop):
        pub.publish(ENV | change, TOKEN, tmp_path)
    assert not rehearsal["builds"]


def test_first_push_is_empty_probe(rehearsal, tmp_path):
    pub.publish(ENV | {"OPERATION": "prepare"}, TOKEN, tmp_path)
    assert not rehearsal["scans"]
    assert rehearsal["push"] == [pub.REGISTRY + ":probe-123"]
    assert (tmp_path / "probe/probe.json").read_bytes() == b"{}"


def test_reject_substituted_config(rehearsal, tmp_path):
    rehearsal.update(substitute=digest("wrong"))
    with pytest.raises(pub.Stop):
        pub.publish(ENV, TOKEN, tmp_path)
    assert not (tmp_path / "evidence/manifest.json").exists()
