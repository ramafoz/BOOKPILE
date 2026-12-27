"""Manual release candidate publisher. Never deploy or mark a candidate accepted."""

import ast
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.request import Request, urlopen

REPO = "ramafoz/BOOKPILE"
REGISTRY = "ghcr.io/ramafoz/bookpile-server"
PACKAGE = REGISTRY.split("/", 1)[1]
SERVICES = ("api", "web", "backup")
DIGEST = r"sha256:[0-9a-f]{64}"
PLATFORM = "linux/amd64"
TRIVY = "0.77.0"


class Stop(Exception):
    """Fixed diagnostics only: workflow logs are public."""


def check(ok, reason):
    if not ok:
        raise Stop(reason)


def run(*args, data=None):
    result = subprocess.run(args, input=data, capture_output=True, check=False)
    check(result.returncode == 0, "command failed: " + args[0])
    return result.stdout.decode().strip()


def api(path, token):
    request = Request("https://api.github.com" + path, headers={
        "Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
    })
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        raise Stop("GitHub metadata check failed") from None


def approved(env, token):
    sha = env["GITHUB_SHA"]
    check(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REF"] == "refs/heads/main"
          and env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
          and re.fullmatch("[0-9a-f]{40}", sha) and env["APPROVED_SHA"] == sha
          and run("git", "rev-parse", "HEAD") == sha, "expected approved main checkout")
    previous = env["PREVIOUS_MANIFEST"]
    check(previous == "initial" or re.fullmatch(DIGEST, previous), "invalid previous digest")
    base = "/repos/" + REPO
    check(api(base + "/git/ref/heads/main", token)["object"]["sha"] == sha, "main has moved")
    runs = api(base + "/actions/workflows/ci.yml/runs?event=push&branch=main&head_sha=" + sha,
               token)["workflow_runs"]
    check(runs and runs[0]["head_sha"] == sha and runs[0]["conclusion"] == "success",
          "main quality gates incomplete")
    return sha, previous


def migration_head(directory):
    revisions = {}
    for path in directory.glob("*.py"):
        values = {}
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                target = node.target if isinstance(node, ast.AnnAssign) else node.targets[0]
                if isinstance(target, ast.Name) and target.id in ("revision", "down_revision"):
                    values[target.id] = ast.literal_eval(node.value)
        if values:
            check(values["revision"] not in revisions, "duplicate migration")
            revisions[values["revision"]] = values["down_revision"]
    heads = set(revisions) - set(revisions.values())
    check(len(heads) == 1, "expected one migration head")
    head = current = heads.pop()
    while current is not None:
        check(current in revisions, "invalid migration chain")
        current = revisions.pop(current)
    check(not revisions, "unreachable migration")
    return head


def inspect_image(tag):
    info = json.loads(run("docker", "image", "inspect", tag))[0]
    check(info["Os"] + "/" + info["Architecture"] == PLATFORM
          and re.fullmatch(DIGEST, info["Id"]), "unexpected image identity")
    return info["Id"]


def scan(service, tag, image, folder):
    report = folder / (service + ".trivy.json")
    sbom = folder / (service + ".cdx.json")
    run("trivy", "image", "--image-src", "docker", "--scanners", "vuln", "--list-all-pkgs",
        "--format", "json", "--output", str(report), tag)
    result = json.loads(report.read_bytes())
    check(result["Metadata"]["ImageID"] == image and result["Results"], "invalid scan identity")
    run("trivy", "convert", "--format", "cyclonedx", "--output", str(sbom), str(report))
    inventory = json.loads(sbom.read_bytes())
    check(inventory["bomFormat"] == "CycloneDX" and inventory["components"], "empty SBOM")
    return {f.name: "sha256:" + hashlib.sha256(f.read_bytes()).hexdigest() for f in (report, sbom)}


def push(tag, image):
    check(inspect_image(tag) == image, "local image changed")
    output = run("docker", "push", tag)
    matches = re.findall(r"digest: (" + DIGEST + r")\b", output)
    check(len(matches) == 1, "missing registry digest")
    remote = REGISTRY + "@" + matches[0]
    manifest = json.loads(run("docker", "buildx", "imagetools", "inspect", "--raw", remote))
    check(manifest["config"]["digest"] == image, "registry image changed")
    return remote


def bundle(folder, tag):
    (folder / "Dockerfile").write_text("FROM scratch\nCOPY *.json /release/\n", encoding="utf-8")
    run("docker", "buildx", "build", "--no-cache", "--platform", PLATFORM, "--load",
        "--provenance=false", "--sbom=false", "--label",
        "org.opencontainers.image.source=https://github.com/" + REPO, "-t", tag, str(folder))
    return push(tag, inspect_image(tag))


def registry_json(path, authorization=None):
    request = Request("https://ghcr.io/" + path)
    if authorization:
        request.add_unredirected_header("Authorization", authorization)
    with urlopen(request, timeout=30) as response:
        check(not response.headers.get("Link"), "registry listing incomplete")
        return json.load(response)


def tags(login):
    # Issue a separate pull challenge without using Docker's saved credentials.
    response = registry_json("token?service=ghcr.io&scope=repository:" + PACKAGE + ":pull", login)
    result = registry_json("v2/" + PACKAGE + "/tags/list?n=1000", "Bearer " + response["token"])
    check(result["name"] == PACKAGE and result["tags"], "registry listing unavailable")
    return result["tags"]


def private_package(login, version=None):
    visible = tags(login)
    try:
        tags(None)
    except HTTPError as exc:
        check(exc.code in (401, 403), "anonymous registry access inconclusive")
    else:
        raise Stop("anonymous registry access succeeded")
    if version:
        check(not any(t.startswith(version + "-") for t in visible), "release tags already exist")


def login_registry(actor, token):
    run("docker", "login", "ghcr.io", "-u", actor, "--password-stdin", data=token.encode())
    return "Basic " + base64.b64encode((actor + ":" + token).encode()).decode()


def publish(env, token, root):
    sha, previous = approved(env, token)
    if env["OPERATION"] == "prepare":
        login_registry(env["GITHUB_ACTOR"], token)
        probe = root / "probe"
        probe.mkdir()
        (probe / "probe.json").write_text("{}")
        bundle(probe, REGISTRY + ":probe-" + env["GITHUB_RUN_ID"])
        print("Empty probe only. Verify private visibility and package access before publication.")
        return
    check(env["OPERATION"] == "publish-private", "unknown publication mode")
    check(run("trivy", "--version").splitlines()[0] == "Version: " + TRIVY, "unexpected scanner")
    stamp = run("git", "show", "-s", "--format=%ct", sha)
    day = datetime.fromtimestamp(int(stamp), timezone.utc).strftime("%Y.%m.%d")
    version = day + "-" + sha[:12]
    prefix = REGISTRY + ":" + version + "-"
    folder = root / "evidence"
    folder.mkdir()
    manifest = {
        "schema": 1, "version": version, "commit": sha, "platform": PLATFORM,
        "migration": migration_head(Path("server/migrations/versions")),
        "rollback": {"previous": previous, "compatibility": "unverified"},
        "status": "candidate", "security_review": "pending", "trivy": TRIVY, "images": {},
    }
    check(not run("git", "status", "--porcelain", "--ignored"), "expected clean release tree")
    for service in SERVICES:
        print("Building and scanning", service, flush=True)
        tag = prefix + service
        run("docker", "buildx", "build", "--platform", PLATFORM, "--load", "--pull",
            "--provenance=false", "--sbom=false", "--label",
            "org.opencontainers.image.source=https://github.com/" + REPO,
            "-t", tag, "-f", "server/docker/" + service + ".Dockerfile", ".")
        image = inspect_image(tag)
        manifest["images"][service] = {"config": image, "files": scan(service, tag, image, folder)}

    approved(env, token)
    login = login_registry(env["GITHUB_ACTOR"], token)
    private_package(login, version)
    for service, entry in manifest["images"].items():
        entry["reference"] = push(prefix + service, entry["config"])
    private_package(login)
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True))
    reference = bundle(folder, prefix + "manifest")
    print("Candidate", version, reference, "requires review and staging acceptance.")


if __name__ == "__main__":
    try:
        credential = os.environ.pop("GH_TOKEN")
        with tempfile.TemporaryDirectory() as work:
            os.environ["DOCKER_CONFIG"] = str(Path(work) / "docker")
            publish(os.environ, credential, Path(work))
    except Stop as exc:
        sys.exit("STOP: " + str(exc))
    except Exception:
        sys.exit("STOP: incomplete release. Inspect private package state before retrying.")
