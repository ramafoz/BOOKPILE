"""Fetch a reviewed Server candidate into Docker's cache. Never start it."""

import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tarfile
import tempfile
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

PACKAGE = "ramafoz/bookpile-server"
IMAGE = "ghcr.io/" + PACKAGE
SERVICES = ("api", "web", "backup")
DIGEST = r"sha256:[0-9a-f]{64}"
PRIVATE = Path("/etc/bookpile")
# Ordered by preference. Tags are display names, never a source of authority.
CANDIDATES = {
    "2027.01.01-8bde8d98da09": (
        "8bde8d98da09a4dda951d46da70053018e52a8c2",
        "sha256:db6d861cd01532cbd8cab0027ceba29b60a7ac389edc2dde9feb161edfa197c9",
        "0036_catalogue_order",
    ),
    "2026.12.30-d174b5cb6c2a": (
        "d174b5cb6c2a9c244b81c03b05511bbb715bac45",
        "sha256:f51bc1156b1f3840168a91884a1b8b406cff90db3caac7ac80936a03748442be",
        "0036_catalogue_order",
    ),
}


class Refused(Exception):
    """Fixed messages only. Never print registry, Docker or file errors."""


def require(ok, message):
    if not ok:
        raise Refused(message)


def private_file(path):
    meta = path.lstat()
    require(stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1
            and meta.st_uid == meta.st_gid == 0 and stat.S_IMODE(meta.st_mode) == 0o600
            and meta.st_size <= 4096, "unsafe private file")
    return path.read_bytes()


def host_auth(target="staging"):
    require(target in ("staging", "production"), "unknown target")
    for path in (PRIVATE.parent, PRIVATE):
        meta = path.lstat()
        require(stat.S_ISDIR(meta.st_mode) and meta.st_uid == 0 and not meta.st_mode & 0o022,
                "unsafe host configuration directory")
    require(private_file(PRIVATE / "host-environment") == (target + "\n").encode(),
            "wrong host binding")
    credentials = private_file(PRIVATE / ("ghcr-" + target)).strip()
    require(re.fullmatch(rb"[A-Za-z0-9-]+:[A-Za-z0-9_]+", credentials), "invalid pull credentials")
    return base64.b64encode(credentials).decode("ascii")


class RegistryRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        require(newurl.startswith("https://"), "unsafe registry redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(path, auth=None):
    req = Request("https://ghcr.io/" + path)
    if auth:
        req.add_unredirected_header("Authorization", auth)
    with build_opener(ProxyHandler({}), RegistryRedirect()).open(req, timeout=30) as response:
        data = response.read(8 * 1024 * 1024 + 1)
        require(len(data) <= 8 * 1024 * 1024, "oversized registry response")
        return data


def access(auth):
    path = "token?service=ghcr.io&scope=repository:" + PACKAGE + ":pull"
    try:
        request(path)
    except HTTPError as exc:
        require(exc.code in (401, 403), "anonymous access inconclusive")
    else:
        raise Refused("anonymous pull token issued")
    token = json.loads(request(path, "Basic " + auth))["token"]
    require(isinstance(token, str) and token, "missing registry token")
    return "Bearer " + token


def verified(data, digest):
    require("sha256:" + hashlib.sha256(data).hexdigest() == digest, "digest mismatch")
    return data


def evidence(digest, bearer):
    prefix = "v2/" + PACKAGE + "/"
    raw = request(prefix + "manifests/" + digest, bearer)
    manifest = json.loads(verified(raw, digest))
    require(manifest["schemaVersion"] == 2 and len(manifest["layers"]) == 1, "invalid bundle")
    layer = manifest["layers"][0]["digest"]
    require(re.fullmatch(DIGEST, layer), "invalid layer digest")
    blob = verified(request(prefix + "blobs/" + layer, bearer), layer)
    expected = {"release/manifest.json"} | {
        f"release/{service}.{kind}.json" for service in SERVICES for kind in ("trivy", "cdx")
    }
    files = {}
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as archive:
        for member in archive:
            if member.isdir() and member.name == "release":
                continue
            require(member.isfile() and member.name in expected and member.name not in files
                    and 0 < member.size <= 16 * 1024 * 1024, "unexpected evidence entry")
            files[member.name] = archive.extractfile(member).read()
    require(files.keys() == expected, "incomplete evidence")
    return files


def validate(version, files):
    commit, _, migration = CANDIDATES[version]
    doc = json.loads(files["release/manifest.json"])
    require(doc["schema"] == 1 and doc["platform"] == "linux/amd64"
            and doc["version"] == version and doc["commit"] == commit
            and doc["migration"] == migration and doc["status"] == "candidate"
            and set(doc["images"]) == set(SERVICES), "unexpected candidate")
    for service, image in doc["images"].items():
        require(re.fullmatch(re.escape(IMAGE + "@") + DIGEST, image["reference"])
                and re.fullmatch(DIGEST, image["config"]), "invalid image identity")
        for kind in ("trivy", "cdx"):
            name = f"{service}.{kind}.json"
            report = json.loads(verified(files["release/" + name], image["files"][name]))
            if kind == "trivy":
                require(report["Metadata"]["ImageID"] == image["config"], "scan identity mismatch")
            else:
                require(report["bomFormat"] == "CycloneDX" and report["components"], "empty inventory")
    return doc["images"]


def docker(directory, *args):
    result = subprocess.run(
        ["/usr/bin/docker", "--config", directory, *args], timeout=900,
        env={"PATH": "/usr/bin:/bin", "HOME": directory, "LC_ALL": "C"},
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    require(result.returncode == 0, "Docker command failed")
    return result.stdout


def verify_registry_image(image, bearer):
    prefix = "v2/" + PACKAGE + "/"
    digest = image["reference"].split("@")[1]
    raw = verified(request(prefix + "manifests/" + digest, bearer), digest)
    manifest = json.loads(raw)
    config = image["config"]
    require(manifest["schemaVersion"] == 2 and manifest["config"]["digest"] == config,
            "manifest configuration mismatch")
    data = verified(request(prefix + "blobs/" + config, bearer), config)
    platform = json.loads(data)
    require(platform["os"] == "linux" and platform["architecture"] == "amd64",
            "registry platform mismatch")
    return {"digest": digest, "mediaType": manifest["mediaType"], "size": len(raw)}


def fetch(version, auth, *, acceptance=None):
    bearer = access(auth)
    images = validate(version, evidence(CANDIDATES[version][1], bearer))
    if acceptance is not None:
        acceptance(version, CANDIDATES[version], images, IMAGE)
    descriptors = {name: verify_registry_image(image, bearer) for name, image in images.items()}
    with tempfile.TemporaryDirectory(dir="/run", prefix="bookpile-pull-") as directory:
        config = Path(directory) / "config.json"
        config.write_text(json.dumps({"auths": {"ghcr.io": {"auth": auth}}}), encoding="ascii")
        for service in SERVICES:
            image = images[service]
            ref = image["reference"]
            docker(directory, "pull", "--platform", "linux/amd64", ref)
            info, = json.loads(docker(directory, "image", "inspect", ref))
            # Classic stores identify the configuration. Docker 29 can identify
            # the manifest instead, with its descriptor exposed by inspect.
            expected = descriptors[service]
            descriptor = info.get("Descriptor")
            if descriptor is not None:
                require(all(descriptor.get(k) == v for k, v in expected.items()),
                        "local descriptor mismatch")
            identity = info["Id"] == image["config"] or (
                descriptor is not None and info["Id"] == expected["digest"]
            )
            require(identity and ref in info["RepoDigests"]
                    and info["Os"] == "linux" and info["Architecture"] == "amd64",
                    "local image mismatch")
            print(service, "verified")
    return images


def select_production(version):
    """First selection only. Run from a reviewed root-owned installation."""
    import runpy

    auth = host_auth("production")
    directory = Path(__file__).parent
    verifier = runpy.run_path(str(directory / "verify-acceptance.py"))
    data = (directory / "acceptance" / (version + ".json")).read_bytes()
    verifier["verify"](version, data)
    destination = PRIVATE / "production-release.json"
    if os.path.lexists(destination):
        require(private_file(destination) == data, "existing selection differs")

    def match(name, identity, images, repository):
        verifier["match_candidate"](name, data, identity, images, repository)

    fetch(version, auth, acceptance=match)
    with tempfile.TemporaryDirectory(dir=PRIVATE) as temporary:
        path = Path(temporary) / "selection"
        with path.open("xb") as pending:
            pending.write(data)
            pending.flush()
            os.fsync(pending.fileno())
        try:
            os.link(path, destination)
        except FileExistsError:
            require(private_file(destination) == data, "selection changed")
    print("Production images verified and selected. No database or application started.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", choices=CANDIDATES)
    parser.add_argument("--target", choices=("staging", "production"), default="staging")
    parser.add_argument("--fetch", action="store_true", help="cache images and select on first production install")
    parser.add_argument("--deployment", action="store_true", help="verify host and report pinned identity")
    args = parser.parse_args()
    if args.target == "production" and (not args.version or not args.fetch or args.deployment):
        parser.error("production requires explicit --version and --fetch without --deployment")
    args.version = args.version or next(iter(CANDIDATES))
    commit, digest, migration = CANDIDATES[args.version]
    if not args.deployment:
        print(args.target.capitalize() + " candidate", args.version, digest, migration)
    if not args.fetch and not args.deployment:
        print("Available:", *CANDIDATES)
        return
    import fcntl

    require(os.geteuid() == 0, "host authorization required")
    os.umask(0o077)
    with open("/run/bookpile-release.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.target == "production":
            select_production(args.version)
            return
        auth = host_auth()
        if args.deployment:
            print(commit, digest, migration)
            if not args.fetch:
                return
        images = fetch(args.version, auth)
        if args.deployment:
            print(*(images[name]["reference"] for name in SERVICES))
            return
    print("Candidate cached only. No deployment or staging acceptance.")


if __name__ == "__main__":
    try:
        main()
    except Refused as exc:
        sys.exit(str(exc))
    except Exception:
        sys.exit("Fetch failed. Check host binding, credentials, registry and Docker availability.")
