"""Offline release retrieval. Synthetic credentials and Docker responses only."""

import hashlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import sys
import tarfile
import tempfile
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request

import pytest

SPEC = importlib.util.spec_from_file_location(
    "fetch_release", Path(__file__).parents[1] / "deploy/fetch-release.py"
)
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)
VERSION = "2027.01.01-8bde8d98da09"
ACCEPTED = "2026.12.30-d174b5cb6c2a"
AUTH = "fixture-only"


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def config_bytes(service):
    return json.dumps(dict(os="linux", architecture="amd64", service=service)).encode()


def manifest_bytes(config):
    return json.dumps(dict(schemaVersion=2, config=dict(digest=config),
                           mediaType="application/vnd.docker.distribution.manifest.v2+json")).encode()


@pytest.fixture
def bundle():
    commit, _, migration = release.CANDIDATES[VERSION]
    doc = dict(schema=1, platform="linux/amd64", version=VERSION, commit=commit,
               migration=migration, status="candidate", images={})
    files = {}
    for service in release.SERVICES:
        config = digest(config_bytes(service))
        entry = dict(reference=release.IMAGE + "@" + digest(manifest_bytes(config)), config=config, files={})
        for kind in ("trivy", "cdx"):
            name = f"{service}.{kind}.json"
            content = json.dumps({"Metadata": {"ImageID": config}, "bomFormat": "CycloneDX",
                                  "components": [{"name": service}]}).encode()
            files["release/" + name] = content
            entry["files"][name] = digest(content)
        doc["images"][service] = entry
    files["release/manifest.json"] = json.dumps(doc).encode()
    return files


def test_preview_is_offline(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["fetch-release"])
    monkeypatch.setattr(release, "host_auth", lambda: pytest.fail("read credentials"))
    monkeypatch.setattr(release, "request", lambda *_: pytest.fail("contacted registry"))
    release.main()
    assert VERSION in capsys.readouterr().out


@pytest.mark.parametrize("name,value", [
    ("schema", 2), ("platform", "linux/arm64"), ("version", "other"),
    ("commit", "0" * 40), ("migration", "other"), ("images", {}),
])
def test_reject_wrong_candidate(bundle, name, value):
    doc = json.loads(bundle["release/manifest.json"])
    doc[name] = value
    bundle["release/manifest.json"] = json.dumps(doc).encode()
    with pytest.raises(release.Refused):
        release.validate(VERSION, bundle)


def test_reject_mismatched_scan_even_with_valid_file_checksums(bundle):
    doc = json.loads(bundle["release/manifest.json"])
    doc["images"]["api"]["config"] = digest(b"other")
    bundle["release/manifest.json"] = json.dumps(doc).encode()
    with pytest.raises(release.Refused, match="scan identity"):
        release.validate(VERSION, bundle)


@pytest.mark.parametrize("ref", ["other.invalid/api@" + digest(b"x"), release.IMAGE + ":latest"])
def test_reject_other_registry_or_tag(bundle, ref):
    doc = json.loads(bundle["release/manifest.json"])
    doc["images"]["api"]["reference"] = ref
    bundle["release/manifest.json"] = json.dumps(doc).encode()
    with pytest.raises(release.Refused):
        release.validate(VERSION, bundle)


@pytest.mark.parametrize("change", ["none", "manifest", "layer", "path", "missing", "file"])
def test_evidence_chain(monkeypatch, bundle, change):
    if change == "path":
        bundle["../outside"] = b"unexpected"
    if change == "missing":
        del bundle["release/api.cdx.json"]
    if change == "file":
        bundle["release/backup.trivy.json"] = b"changed"
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as archive:
        for path, data in bundle.items():
            member = tarfile.TarInfo(path)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    blob = output.getvalue()
    raw = json.dumps(dict(schemaVersion=2, layers=[dict(digest=digest(blob))])).encode()
    responses = iter([raw + b" " if change == "manifest" else raw,
                      b"bad" if change == "layer" else blob])
    monkeypatch.setattr(release, "request", lambda *_: next(responses))

    def verify():
        return release.validate(VERSION, release.evidence(digest(raw), AUTH))

    if change == "none":
        assert set(verify()) == set(release.SERVICES)
    else:
        with pytest.raises(release.Refused):
            verify()


@pytest.mark.parametrize("response", [200, 404, 500])
def test_refuse_public_or_inconclusive(monkeypatch, response):
    def anonymous(path, auth=None):
        assert auth is None
        if response == 200:
            return b"{}"
        raise HTTPError(path, response, "", {}, None)

    monkeypatch.setattr(release, "request", anonymous)
    with pytest.raises(release.Refused):
        release.access(AUTH)


def test_redirect_does_not_forward_authorization():
    request = Request("https://ghcr.io/")
    request.add_unredirected_header("Authorization", AUTH)
    handler = release.RegistryRedirect()
    redirect = handler.redirect_request(request, None, 307, "", {}, "https://cdn.invalid/")
    assert not redirect.has_header("Authorization")
    with pytest.raises(release.Refused):
        handler.redirect_request(request, None, 302, "", {}, "http://cdn.invalid/")


@pytest.mark.parametrize("marker,mode", [(b"production\n", 0o600), (b"staging\n", 0o644),
                                         (b"staging\n", 0o600)])
def test_private_host_binding(monkeypatch, marker, mode):
    def metadata(path):
        perms = stat.S_IFDIR | 0o755
        if path.name in ("host-environment", "ghcr-staging"):
            perms = stat.S_IFREG | (mode if path.name == "ghcr-staging" else 0o600)
        return SimpleNamespace(st_mode=perms, st_uid=0, st_gid=0, st_size=16, st_nlink=1)

    def contents(path):
        if path.name == "host-environment":
            return marker
        assert marker == b"staging\n"
        return b"fixture:synthetic"

    with monkeypatch.context() as patch:
        patch.setattr(Path, "lstat", metadata)
        patch.setattr(Path, "read_bytes", contents)
        if marker == b"staging\n" and mode == 0o600:
            assert release.host_auth()
        else:
            with pytest.raises(release.Refused):
                release.host_auth()


@pytest.mark.parametrize("failure", [
    "none", "docker29", "pull", "Id", "RepoDigests", "Architecture",
    "missing", "digest", "mediaType", "size", "manifest", "config", "link",
])
def test_pull_only_and_cleanup(monkeypatch, tmp_path, bundle, capsys, failure):
    temporary = tempfile.TemporaryDirectory
    monkeypatch.setattr(release.tempfile, "TemporaryDirectory", lambda **kw: temporary(dir=tmp_path))
    monkeypatch.setattr(release, "access", lambda auth: "fixture")
    monkeypatch.setattr(release, "evidence", lambda *_: bundle)
    images = release.validate(VERSION, bundle)
    calls = []
    responses = {}
    for service, image in images.items():
        raw = manifest_bytes(image["config"] if failure != "link" else digest(b"other"))
        if failure == "link":
            image["reference"] = release.IMAGE + "@" + digest(raw)
        responses["manifests/" + digest(raw)] = raw + (b" " if failure == "manifest" else b"")
        responses["blobs/" + image["config"]] = config_bytes(service) + (b" " if failure == "config" else b"")
    if failure == "link":
        doc = json.loads(bundle["release/manifest.json"])
        doc["images"] = images
        bundle["release/manifest.json"] = json.dumps(doc).encode()

    def request(path, auth):
        assert auth == "fixture"
        return responses[path.removeprefix("v2/" + release.PACKAGE + "/")]

    monkeypatch.setattr(release, "request", request)

    def run(argv, **kwargs):
        assert argv[:2] == ["/usr/bin/docker", "--config"]
        config = Path(argv[2]) / "config.json"
        assert json.loads(config.read_bytes())["auths"]["ghcr.io"]["auth"] == AUTH
        assert AUTH not in repr((argv, kwargs))
        image = images[release.SERVICES[len(calls) // 2]]
        ref = image["reference"]
        calls.append(argv[3])
        if argv[3] == "pull":
            assert argv[4:] == ["--platform", "linux/amd64", ref]
            return SimpleNamespace(returncode=int(failure == "pull"), stdout=b"")
        assert argv[3:] == ["image", "inspect", ref]
        info = dict(Id=image["config"], RepoDigests=[ref], Os="linux", Architecture="amd64")
        if failure in ("docker29", "missing", "digest", "mediaType", "size"):
            raw = manifest_bytes(image["config"])
            info["Id"] = digest(raw)
            if failure != "missing":
                info["Descriptor"] = dict(digest=digest(raw), size=len(raw),
                                          mediaType=json.loads(raw)["mediaType"])
                if failure != "docker29":
                    info["Descriptor"][failure] = "wrong"
        elif failure != "none":
            info[failure] = "wrong"
        return SimpleNamespace(returncode=0, stdout=json.dumps([info]).encode())

    monkeypatch.setattr(release.subprocess, "run", run)
    if failure in ("none", "docker29"):
        assert release.fetch(VERSION, AUTH) == images
        assert calls == ["pull", "image"] * 3
    else:
        with pytest.raises(release.Refused):
            release.fetch(VERSION, AUTH)
        assert len(calls) <= 2
    assert not list(tmp_path.iterdir())
    assert AUTH not in str(capsys.readouterr())


@pytest.mark.parametrize("args", [[], ["--fetch"], ["--version", VERSION],
                                  ["--fetch", "--version", VERSION, "--deployment"]])
def test_production_requires_explicit_selection(monkeypatch, args):
    monkeypatch.setattr(sys, "argv", ["fetch", "--target", "production", *args])
    with pytest.raises(SystemExit) as exc:
        release.main()
    assert exc.value.code == 2


def test_production_credentials_are_separate(monkeypatch):
    def read(path):
        return {"host-environment": b"production\n", "ghcr-production": b"fixture:synthetic"}[path.name]

    monkeypatch.setattr(release, "private_file", read)
    monkeypatch.setattr(Path, "lstat", lambda _: SimpleNamespace(st_mode=stat.S_IFDIR | 0o700, st_uid=0))
    assert release.host_auth("production")
    with pytest.raises(release.Refused):
        release.host_auth()


def test_staging_catalogue_separates_acceptance(tmp_path, monkeypatch):
    assert release.CANDIDATES[VERSION] == (
        "8bde8d98da09a4dda951d46da70053018e52a8c2",
        "sha256:db6d861cd01532cbd8cab0027ceba29b60a7ac389edc2dde9feb161edfa197c9",
        release.CANDIDATES[ACCEPTED][2],
    )
    monkeypatch.setattr(release, "PRIVATE", tmp_path)
    monkeypatch.setattr(release, "host_auth", lambda target: AUTH)
    monkeypatch.setattr(release, "fetch", lambda *a, **k: pytest.fail("unexpected pull"))
    # Simulate an incomplete protected installation without the accepted record.
    original = Path.read_bytes

    def missing(path):
        if path.name == VERSION + ".json":
            raise FileNotFoundError(2, "missing record", str(path))
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", missing)
    with pytest.raises(FileNotFoundError) as error:
        release.select_production(VERSION)
    assert Path(error.value.filename).name == VERSION + ".json"
    assert not (tmp_path / "production-release.json").exists()


@pytest.mark.parametrize("accepted", [ACCEPTED, VERSION])
@pytest.mark.parametrize("mode", ["success", "conflict", "wrong", "partial"])
def test_production_selection(tmp_path, monkeypatch, mode, accepted):
    monkeypatch.setattr(release, "PRIVATE", tmp_path)
    monkeypatch.setattr(release, "host_auth", lambda target: {"production": AUTH}[target])
    monkeypatch.setattr(release, "private_file", Path.read_bytes)
    output = tmp_path / "production-release.json"
    data = (Path(release.__file__).parent / "acceptance" / (accepted + ".json")).read_bytes()

    def fetch(version, auth, *, acceptance):
        assert mode != "conflict" and auth == AUTH
        refs = {name: {"reference": release.IMAGE + "@" + digest}
                for name, digest in json.loads(data)["images"].items()}
        if mode == "wrong":
            refs["web"] = refs["api"]
        acceptance(version, release.CANDIDATES[version], refs, release.IMAGE)
        if mode == "partial":
            raise release.Refused("interrupted")

    monkeypatch.setattr(release, "fetch", fetch)
    if mode == "success":
        release.select_production(accepted)
        release.select_production(accepted)
        assert output.read_bytes() == data
    elif mode == "conflict":
        output.write_bytes(b"other")
        with pytest.raises(release.Refused):
            release.select_production(accepted)
        assert output.read_bytes() == b"other"
    else:
        with pytest.raises((ValueError, release.Refused)):
            release.select_production(accepted)
        assert not output.exists()
