"""Portable staging acceptance. No host configuration or registry access."""

import json
from pathlib import Path
import runpy

import pytest

DEPLOY = Path(__file__).parents[1] / "deploy"
check = runpy.run_path(str(DEPLOY / "verify-acceptance.py"))
fetch = runpy.run_path(str(DEPLOY / "fetch-release.py"))
VERSION = "2026.12.30-d174b5cb6c2a"
DATA = (DEPLOY / "acceptance" / (VERSION + ".json")).read_bytes()
IDENTITY = fetch["CANDIDATES"][VERSION]
REPO = fetch["IMAGE"]


def images():
    return {k: {"reference": REPO + "@" + v} for k, v in json.loads(DATA)["images"].items()}


def test_accepted_candidate():
    raw = DATA.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    record = check["match_candidate"](VERSION, raw, IDENTITY, images(), REPO)
    assert record["rollback_compatibility"] == "unverified"
    assert record["production_approval"] == "separate_operator_decision_required"
    assert record["accepted_on"] == "2026-12-31"


@pytest.mark.parametrize("key", list(json.loads(DATA)))
def test_changed_record(key):
    record = json.loads(DATA)
    record[key] = "changed"
    with pytest.raises(ValueError):
        check["verify"](VERSION, json.dumps(record).encode())


def test_unlisted_version():
    with pytest.raises(ValueError):
        check["verify"]("latest", DATA)


@pytest.mark.parametrize("index", range(3))
def test_wrong_candidate(index):
    changed = list(IDENTITY)
    changed[index] = "other"
    with pytest.raises(ValueError):
        check["match_candidate"](VERSION, DATA, tuple(changed), images(), REPO)


@pytest.mark.parametrize("service", ["api", "web", "backup", "extra", "missing"])
def test_wrong_image_set(service):
    changed = images()
    if service == "missing":
        del changed["api"]
    else:
        changed[service] = {"reference": REPO + "@sha256:" + "0" * 64}
    with pytest.raises(ValueError):
        check["match_candidate"](VERSION, DATA, IDENTITY, changed, REPO)
