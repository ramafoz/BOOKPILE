"""Synthetic first-start rehearsal. No daemon, network or real configuration."""

import json
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest

DEPLOY = Path(__file__).parents[1] / "deploy"


@pytest.mark.parametrize("case", [
    "plan", "cancel", "legacy", "previous", "changed", "wrong-image", "data",
    "objects", "destination", "failed-api", "backup", "deep", "ok",
])
def test_first_start(tmp_path, monkeypatch, case):
    module = runpy.run_path(str(DEPLOY / "provision_startup.py"))
    launch = module["launch"]
    raw = (DEPLOY / "acceptance/2026.12.30-d174b5cb6c2a.json").read_bytes()
    record = json.loads(raw)
    if case != "legacy":
        monkeypatch.setitem(launch.__globals__, "PUBLIC_WEB", {record["images"]["web"]})
    module["PRIVATE"]["read_private"] = lambda *args: raw
    for name in ("configuration", "socket_ready", "application"):
        module["ACTIVE"][name] = lambda *args: tmp_path / "server"
    monkeypatch.setattr("sys.stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", lambda _: "no" if case == "cancel" else "DEPLOY")
    events = []
    services = {}
    for service in (*module["INTERNAL"], "web", "backup", "maintenance", "admin-audit-verifier"):
        kind = service if service in ("web", "backup") else "api"
        services[service] = {"image": module["DB"]["RELEASE"]["IMAGE"] + "@" + record["images"][kind]}
    services["web"]["environment"] = {"BOOKPILE_SITE_ADDRESS": module["SITE"]}
    if case == "wrong-image":
        services["backup"]["image"] = "local"

    def docker(*cmd):
        if cmd[0] == "exec":
            assert "BEGIN READ ONLY" in cmd[-1] and record["migration"] in cmd[-1]
            return "" if case == "data" else "EMPTY"
        if cmd[0] == "image":
            return json.dumps([dict(Id=cmd[-1], RepoDigests=[cmd[-1]], Os="linux", Architecture="amd64")])
        service = cmd[-1].removeprefix("bookpile-production-")[:-2]
        return json.dumps([dict(Image=services[service]["image"], RestartCount=0,
                                State=dict(Running=case != "failed-api", Restarting=False,
                                           Health=dict(Status="healthy")))])

    def run(*cmd):
        assert not {"build", "down", "rm", "restart"} & set(cmd)
        if "branch" in cmd:
            return "main"
        if "rev-parse" in cmd:
            return "main" if case != "changed" else cmd[-1]
        if "status" in cmd:
            return ""
        if "config" in cmd:
            return json.dumps(dict(services=services))
        if cmd[0] == "/usr/bin/curl":
            if cmd[-1].endswith("/"):
                return '<title>BOOKPILE</title><div id="root"></div>\n200'
            return json.dumps(dict(status="alive" if cmd[-1].endswith("live") else "ready",
                                   revision=record["commit"])) + "\n200"
        assert "--no-deps" in cmd and cmd[cmd.index("--pull") + 1] == "never"
        if "up" in cmd:
            assert "--no-build" in cmd and "--no-recreate" in cmd
            events.append(cmd[-1])
        elif "-c" in cmd:
            compile(cmd[-1], "probe", "exec")
            label = "destination" if "backup" in cmd else "objects"
            events.append(label)
            return "UNKNOWN" if case == label else "EMPTY"
        elif "backup" in cmd:
            return json.dumps(dict(verified=case != "backup", backup_id="a"*32))
        elif "maintenance" in cmd:
            return json.dumps(dict(healthy=case != "deep"))
        else:
            assert "admin-audit-verifier" in cmd

    def save(path, mode, content):
        assert mode == 0o600 and json.loads(content)["images"] == record["images"]
        events.append(path.name)

    host = SimpleNamespace(ROOT=tmp_path, run=run, create_file=save, Blocked=RuntimeError,
                           info=lambda _: True if case == "previous" else None)
    args = (host, "plan" if case == "plan" else "apply", None, None,
            module["DB"]["DOCKER"], docker, {}, "a"*64, lambda: None)
    if case in ("plan", "ok"):
        launch(*args)
    else:
        with pytest.raises(ValueError):
            launch(*args)
    expected = ["objects", "destination", "startup-started", "admin-audit",
                "web", "startup-backup", "startup-complete"]
    count = {"objects": 1, "destination": 2, "failed-api": 4,
             "backup": 5, "deep": 6, "ok": 7}.get(case, 0)
    assert events == expected[:count]
