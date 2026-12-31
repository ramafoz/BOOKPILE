"""Exercise image startup with a disposable Caddy stand-in."""

import os
from pathlib import Path
import shutil
import subprocess

import pytest

SERVER = Path(__file__).parents[1]
SCRIPT = SERVER / "docker/start-web.sh"
VERIFIER = "$2a$12$" + "x" * 53


@pytest.mark.skipif(os.name == "nt" or not shutil.which("sh"), reason="POSIX image startup")
@pytest.mark.parametrize("target,verifier,secure,expected", [
    ("production", VERIFIER, True, None),
    ("production", "", True, "production"),
    ("production", "", False, None),
    ("production", "x" * 60, True, None),
    ("production", VERIFIER, False, None),
    ("production", VERIFIER[:-1] + "\n", True, None),
    ("", "", True, None),
    ("unknown", "", True, None),
    ("staging", VERIFIER, True, None),
    ("staging", "", True, "staging"),
    ("staging", "", False, None),
])
def test_web_startup(tmp_path, target, verifier, secure, expected):
    stub = tmp_path / "caddy"
    stub.write_text('#!/bin/sh\necho "$BOOKPILE_EDGE_POLICY"\n')
    stub.chmod(0o700)
    site = ("https" if secure else "http") + "://fixture.invalid"
    if target == "staging":
        site = "https://staging.bookpile.gal" if secure else "https://fixture.invalid"
    result = subprocess.run(["sh", str(SCRIPT)], capture_output=True, text=True, env={
        "PATH": f"{tmp_path}:{os.defpath}",
        "BOOKPILE_SITE_ADDRESS": site,
        "BOOKPILE_SERVER_ENVIRONMENT": target, "BOOKPILE_REHEARSAL_HASH": verifier,
        "BOOKPILE_EDGE_POLICY": "staging",
    })
    assert result.returncode == (0 if expected else 1)
    assert result.stdout.strip() == (expected or "")
    if verifier:
        assert verifier not in result.stderr


def test_image_uses_guard_and_protects_both_upstreams():
    docker = SERVER / "docker"
    assert 'CMD ["/usr/local/bin/start-web"]' in (docker / "web.Dockerfile").read_text()
    config = (docker / "Caddyfile").read_text()
    assert "import gate-{$BOOKPILE_EDGE_POLICY:production}" in config
    assert "basic_auth" not in config
    assert config.count("header_up -Authorization") == 3
    assert config.count("user_id delete") == 2
    web = (SERVER / "compose.production.yaml").read_text().split("\n  web:")[1]
    assert "BOOKPILE_SERVER_ENVIRONMENT: ${BOOKPILE_SERVER_ENVIRONMENT:?" in web
    assert "BOOKPILE_REHEARSAL_HASH: ${BOOKPILE_REHEARSAL_HASH:-}" in web
