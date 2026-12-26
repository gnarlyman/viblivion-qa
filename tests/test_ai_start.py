"""WebUI play launches use the real play parser, with a fake process at the OS boundary."""

import argparse
import hashlib
import json
import os
import threading
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vibqa.config import load_config
from vibqa.db import Database
from vibqa.play.cli import add_play_parser
from vibqa.web import ai, ai_start

HEADERS = {"X-Vibqa-Action": "play"}
NODE = "tuesday_t00025"


@pytest.fixture()
def launch(tmp_path, monkeypatch):
    monkeypatch.delenv("VIBQA_HOME", raising=False)
    monkeypatch.delenv("VIBQA_SHIM_DLL", raising=False)
    path = tmp_path / "custom.toml"
    path.write_text(
        'artifacts_root="store"\n[play]\nweb_shim="play.dll"\n'
        '[play.roles.driver]\nprovider="openai-compatible"\nmodel="vendor/id"\n'
        'base_url="https://example.test/v1"\napi_key_env="TEST_API_KEY"\n'
    )
    cfg = load_config(path)
    (tmp_path / "play.dll").touch()
    monkeypatch.setenv("TEST_API_KEY", "private-test-value")
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    exe = tmp_path / "Oblivion64.exe"
    exe.touch()
    exe.with_suffix(".pdb").touch()
    for engine, status in (
        ("viblivion", "ready"),
        ("retail", "ready"),
        ("viblivion", "failed"),
        ("viblivion", "ready"),
    ):
        db.create_build(engine_kind=engine, status=status, exe_path=str(exe), label=f"Build {engine}")
    root = cfg.artifacts_root / "ai_sessions"
    node = root / "_nodes" / NODE
    node.mkdir(parents=True)
    (node / "save.ess").write_bytes(b"fixture")
    (node / "node.json").write_text(
        json.dumps(
            {
                "node_id": NODE,
                "turn": 25,
                "session_id": "tuesday",
                "goal": "field_training",
                "build": {"id": 1},
                "advancement": {"level": 3},
                "trigger": {"event": "level"},
                "save_sha256": hashlib.sha256(b"fixture").hexdigest(),
            }
        )
    )
    app = FastAPI()
    ai.register_ai_routes(app, cfg.artifacts_root)
    ai_start.register_start_routes(app, cfg, db)
    captured = []

    def spawn(argv, **kwargs):
        captured.append((argv, kwargs))
        sid = argv[argv.index("--session-id") + 1]
        folder = root / sid
        folder.mkdir(exist_ok=True)
        (folder / "status.jsonl").write_text(
            json.dumps(
                {
                    "session_id": sid,
                    "state": "waiting_slot",
                    "pid": os.getpid(),
                    "checkpoint_id": NODE,
                }
            )
            + "\n"
        )
        return SimpleNamespace(poll=lambda: None, wait=lambda **kw: 0)

    monkeypatch.setattr(ai_start.subprocess, "Popen", spawn)
    body = dict(
        goal="field_training",
        build_id=1,
        from_node=NODE,
        driver="openai-compatible",
        model="vendor/custom:8b",
        max_turns=37,
        recoveries=1,
        images=False,
        sample=True,
    )
    return SimpleNamespace(
        client=TestClient(app, base_url="http://127.0.0.1"), cfg=cfg, root=root, body=body,
        captured=captured, path=path,
    )


def test_launch_and_stop(launch):
    c = launch.client
    options = c.get("/api/ai/start-options", params={"from_node": NODE})
    assert options.status_code == 200
    assert [b["id"] for b in options.json()["builds"]] == [4, 1]
    assert options.json()["source"]["node_id"] == NODE
    for secret in ("private-test-value", "TEST_API_KEY", "example.test", str(launch.path)):
        assert secret not in options.text
    for bid, q, count in [(1, "TUES", 1), (4, "", 0), (1, "other", 0)]:
        saves = c.get("/api/ai/checkpoints", params={"build_id": bid, "q": q}).json()["nodes"]
        assert len(saves) == count
        if count:
            assert saves[0]["level"] == 3 and "save_sha256" not in saves[0]
    res = c.post("/api/ai/sessions", headers=HEADERS, json=launch.body)
    assert res.status_code == 201, res.text
    sid = res.json()["session_id"]
    ((argv, kwargs),) = launch.captured
    assert argv[3:5] == ["--config", str(launch.path)]
    assert not kwargs.get("shell")
    assert kwargs["env"]["VIBQA_SHIM_DLL"] == str(launch.path.parent / "play.dll")
    assert "private-test-value" not in str(argv)
    parser = argparse.ArgumentParser()
    add_play_parser(parser.add_subparsers())
    a = parser.parse_args(argv[5:])
    assert (a.goal, a.from_node, a.senses, a.session_id) == ("field_training", NODE, 3, sid)
    assert (a.model, a.max_turns, a.recoveries) == ("vendor/custom:8b", 37, 1)
    assert not a.skip_idle_check and not a.driver_images and not a.cross_build and a.sample_interactions
    assert c.get("/api/ai/sessions/" + sid).json()["session"]["state"] == "waiting_slot"
    mailbox = launch.root / sid / "mailbox"
    mailbox.mkdir()
    stop = "/api/ai/sessions/" + sid + "/stop"
    assert c.post(stop).status_code == 403
    assert c.post(stop, headers={**HEADERS, "Host": "qa.example"}).is_success  # through a reverse proxy
    assert (mailbox / "stop").read_text().strip() == "stop"
    assert json.loads((mailbox.parent / "control.jsonl").read_bytes())["cmd"] == "stop"


def test_start_refuses_unsafe_or_incompatible_inputs(launch, monkeypatch):
    c = launch.client
    url = "/api/ai/sessions"
    assert c.post(url, json=launch.body).status_code == 403
    for change in (
        dict(goal="../other"),
        dict(build_id=2),
        dict(build_id=3),
        dict(build_id=4),
        dict(from_node=""),
        dict(from_node="../tuesday_t00025"),
        dict(goal="go_fish"),
        dict(model="--help"),
        dict(model="bad&cmd"),
        dict(driver="mock", model="stale"),
        dict(driver="external"),
        dict(max_turns=0),
        dict(recoveries=4),
        dict(base_url="https://example.org"),
        dict(api_key_env="PATH"),
        dict(skip_idle_check=True),
        dict(session_id="override"),
        dict(effort="high"),
        dict(max_turns=True),
    ):
        r = c.post(url, json=launch.body | change, headers=HEADERS)
        assert r.status_code == 422, (change, r.text)
    monkeypatch.delenv("TEST_API_KEY")
    assert c.post(url, json=launch.body, headers=HEADERS).status_code == 422
    assert not launch.captured


def test_failed_child_never_opens_a_missing_session(launch, monkeypatch):
    def failed(argv, **kwargs):
        kwargs["stdout"].write(b"private-test-value\n")
        return SimpleNamespace(poll=lambda: 1)

    monkeypatch.setattr(ai_start.subprocess, "Popen", failed)
    response = launch.client.post("/api/ai/sessions", json=launch.body, headers=HEADERS)
    assert response.status_code == 422
    assert "private-test-value" not in response.text
    assert ".log" in response.json()["detail"]


def test_remote_credentials_and_mock_plan_must_fit_the_driver(launch):
    url = "/api/ai/sessions"
    bad = launch.body | dict(driver="mock", model="go_fish", recoveries=0)
    assert launch.client.post(url, json=bad, headers=HEADERS).status_code == 422
    launch.cfg.play.driver_api_key_env = ""
    assert launch.client.post(url, json=launch.body, headers=HEADERS).status_code == 422
    assert not launch.captured


def test_fresh_starts_need_no_parent_and_stop_cannot_modify_finished_session(launch):
    for goal, plan in (("new_game", "noop"), ("go_fish", "go_fish")):
        body = dict(driver="mock", model=plan, max_turns=5, build_id=1, goal=goal)
        res = launch.client.post("/api/ai/sessions", headers=HEADERS, json=body)
        assert res.status_code == 201
        sid = res.json()["session_id"]
        argv = launch.captured[-1][0]
        assert "--from-node" not in argv and "--mock-plan" in argv
        (launch.root / sid / "result.json").write_text("{}")
        r = launch.client.post(f"/api/ai/sessions/{sid}/stop", headers=HEADERS)
        assert r.status_code == 409
        assert not (launch.root / sid / "control.jsonl").exists()


def test_long_checkpoint_verification_is_tracked(launch, monkeypatch):
    done = threading.Event()
    process = SimpleNamespace(poll=lambda: None, wait=lambda: done.wait(7))
    monkeypatch.setattr(ai_start.subprocess, "Popen", lambda *a, **kw: process)
    try:
        r = launch.client.post("/api/ai/sessions", json=launch.body, headers=HEADERS)
        assert r.status_code == 202
        sid = r.json()["session_id"]
        url = "/api/ai/start-status/" + sid
        assert launch.client.get(url).status_code == 202
        (launch.root / sid / "status.jsonl").write_text('{"state":"starting"}\n')
        assert launch.client.get(url).status_code == 200
        assert launch.client.get("/api/ai/start-status/other").status_code == 404
    finally:
        done.set()


@pytest.mark.parametrize("mode, flags", [
    ("wall", ["--wall-limit-s"]), ("active", ["--max-active-ms"]),
    ("turns", ["--max-turns"]), ("unlimited", []),
])
def test_limit_mode_omits_irrelevant_budgets(launch, mode, flags):
    body = launch.body | dict(limit_mode=mode, wall_minutes=90, active_minutes=5)
    if mode != "turns":
        del body["max_turns"]
    r = launch.client.post("/api/ai/sessions", headers=HEADERS, json=body)
    assert r.status_code == 201, r.text
    argv = launch.captured[-1][0]
    assert argv[argv.index("--limit-mode") + 1] == mode
    assert [k for k in ("--wall-limit-s", "--max-active-ms", "--max-turns") if k in argv] == flags
    if mode == "wall":
        assert argv[argv.index("--wall-limit-s") + 1] == "5400"


def test_bad_limit_mode_or_missing_turn_limit_does_not_launch(launch):
    for mode in ("forever", "turns", "combined"):
        body = launch.body | dict(limit_mode=mode)
        del body["max_turns"]
        assert launch.client.post("/api/ai/sessions", headers=HEADERS, json=body).status_code == 422
    assert not launch.captured


def test_deepseek_launch_uses_reasoning_effort_and_reports_a_missing_key(launch, monkeypatch):
    url = "/api/ai/sessions"
    body = launch.body | {"driver": "deepseek", "model": "deepseek-flash", "effort": "high"}
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    options = launch.client.get("/api/ai/start-options")
    assert "deepseek" in options.json()["drivers"] and options.json()["drivers"]["deepseek"]
    refused = launch.client.post(url, json=body, headers=HEADERS)
    assert refused.status_code == 422 and "DeepSeek" in refused.json()["detail"]
    monkeypatch.setenv("DEEPSEEK_API_KEY", "private-test-deepseek-value")
    options = launch.client.get("/api/ai/start-options")
    assert options.json()["drivers"]["deepseek"] == ""
    assert "private-test-deepseek-value" not in options.text
    assert "DEEPSEEK_API_KEY" not in options.text
    res = launch.client.post(url, json=body, headers=HEADERS)
    assert res.status_code == 201, res.text
    argv, kwargs = launch.captured[-1]
    assert res.json()["session_id"] in argv
    assert "private-test-deepseek-value" not in str(argv) and not kwargs.get("shell")
    parser = argparse.ArgumentParser()
    add_play_parser(parser.add_subparsers())
    a = parser.parse_args(argv[5:])
    assert (a.driver, a.model, a.reasoning_effort) == ("deepseek", "deepseek-flash", "high")


def test_deepseek_text_only_images_are_refused_but_none_effort_is_available(launch, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "private-test-deepseek-value")
    url = "/api/ai/sessions"
    body = launch.body | {"driver": "deepseek", "model": "deepseek-v4-pro", "images": True}
    refused = launch.client.post(url, json=body, headers=HEADERS)
    assert refused.status_code == 422 and "text-only" in refused.json()["detail"]
    assert not launch.captured
    body = body | {"images": False, "effort": "none"}
    res = launch.client.post(url, json=body, headers=HEADERS)
    assert res.status_code == 201, res.text
    argv = launch.captured[-1][0]
    parser = argparse.ArgumentParser()
    add_play_parser(parser.add_subparsers())
    a = parser.parse_args(argv[5:])
    assert (a.driver, a.model, a.reasoning_effort) == ("deepseek", "deepseek-v4-pro", "none")
    assert not a.driver_images


def test_deepseek_key_can_be_saved_rotated_cleared_and_used_for_launches(launch, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    c = launch.client
    options = c.get("/api/ai/start-options")
    assert options.json()["key_status"]["deepseek"] == {
        "required": True,
        "saved": False,
        "environment": False,
        "available": False,
    }
    assert options.json()["drivers"]["deepseek"]
    url = "/api/ai/keys/deepseek"
    key = "sk-test-deepseek-secret-1"
    assert c.post(url, json={"api_key": key}).status_code == 403
    saved = c.post(url, headers=HEADERS, json={"api_key": key})
    assert saved.status_code == 200, saved.text
    assert key not in saved.text
    assert saved.json()["driver_error"] == ""
    assert saved.json()["key_status"] == {
        "required": True,
        "saved": True,
        "environment": False,
        "available": True,
    }
    secret_file = launch.cfg.artifacts_root / "secrets" / "play_keys" / "DEEPSEEK_API_KEY.key"
    assert secret_file.read_text(encoding="utf-8") == key
    if os.name != "nt":
        assert secret_file.stat().st_mode & 0o077 == 0
    options = c.get("/api/ai/start-options")
    assert key not in options.text and options.json()["drivers"]["deepseek"] == ""
    assert options.json()["key_status"]["deepseek"]["saved"] is True

    body = launch.body | {"driver": "deepseek", "model": "deepseek-flash", "effort": "high"}
    res = c.post("/api/ai/sessions", headers=HEADERS, json=body)
    assert res.status_code == 201, res.text
    argv, kwargs = launch.captured[-1]
    assert kwargs["env"]["DEEPSEEK_API_KEY"] == key
    assert key not in " ".join(argv)

    new_key = "sk-test-deepseek-secret-2"
    rotated = c.post(url, headers=HEADERS, json={"api_key": new_key})
    assert rotated.status_code == 200 and new_key not in rotated.text
    assert secret_file.read_text(encoding="utf-8") == new_key
    assert c.post("/api/ai/sessions", headers=HEADERS, json=body).status_code == 201
    assert launch.captured[-1][1]["env"]["DEEPSEEK_API_KEY"] == new_key

    bad = c.post(url, headers=HEADERS, json={"api_key": "sk-bad key\nline"})
    assert bad.status_code == 422 and "sk-bad" not in bad.text
    assert secret_file.read_text(encoding="utf-8") == new_key

    cleared = c.delete(url, headers=HEADERS)
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["key_status"] == {
        "required": True,
        "saved": False,
        "environment": False,
        "available": False,
    }
    assert cleared.json()["driver_error"].startswith("The DeepSeek API key is missing")
    assert not secret_file.exists()
    assert c.post("/api/ai/sessions", headers=HEADERS, json=body).status_code == 422


def test_saved_key_overrides_server_environment_for_webui_launches(launch, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "env-deepseek-key")
    c = launch.client
    url = "/api/ai/keys/deepseek"
    options = c.get("/api/ai/start-options")
    assert options.json()["key_status"]["deepseek"] == {
        "required": True,
        "saved": False,
        "environment": True,
        "available": True,
    }
    assert c.post(url, headers=HEADERS, json={"api_key": "saved-deepseek-key"}).status_code == 200
    options = c.get("/api/ai/start-options")
    assert options.json()["key_status"]["deepseek"] == {
        "required": True,
        "saved": True,
        "environment": True,
        "available": True,
    }
    body = launch.body | {"driver": "deepseek", "model": "deepseek-flash"}
    assert c.post("/api/ai/sessions", headers=HEADERS, json=body).status_code == 201
    assert launch.captured[-1][1]["env"]["DEEPSEEK_API_KEY"] == "saved-deepseek-key"
    cleared = c.delete(url, headers=HEADERS)
    assert cleared.status_code == 200 and cleared.json()["driver_error"] == ""
    assert cleared.json()["key_status"]["environment"] is True
    assert c.post("/api/ai/sessions", headers=HEADERS, json=body).status_code == 201
    assert launch.captured[-1][1]["env"]["DEEPSEEK_API_KEY"] == "env-deepseek-key"


def test_openai_compatible_key_can_be_saved_and_other_drivers_reject_it(launch):
    c = launch.client
    key = "sk-test-openai-compatible-secret"
    saved = c.post("/api/ai/keys/openai-compatible", headers=HEADERS, json={"api_key": key})
    assert saved.status_code == 200 and key not in saved.text
    assert saved.json()["driver_error"] == ""
    secret_file = launch.cfg.artifacts_root / "secrets" / "play_keys" / "TEST_API_KEY.key"
    assert secret_file.read_text(encoding="utf-8") == key
    res = c.post("/api/ai/sessions", headers=HEADERS, json=launch.body)
    assert res.status_code == 201, res.text
    assert launch.captured[-1][1]["env"]["TEST_API_KEY"] == key
    assert c.post("/api/ai/keys/codex-cli", headers=HEADERS, json={"api_key": key}).status_code == 404
    assert c.delete("/api/ai/keys/mock", headers=HEADERS).status_code == 404
    assert c.delete("/api/ai/keys/openai-compatible").status_code == 403


def test_a_cross_build_start_continues_a_checkpoint_from_another_build(launch):
    # Continue AI play on a newer game build (build 4 here) from a checkpoint saved on build 1.
    c = launch.client
    body = dict(launch.body, build_id=4)
    assert c.post("/api/ai/sessions", headers=HEADERS, json=body).status_code == 422
    res = c.post("/api/ai/sessions", headers=HEADERS, json=dict(body, cross_build=True))
    assert res.status_code == 201, res.text
    ((argv, _),) = launch.captured
    parser = argparse.ArgumentParser()
    add_play_parser(parser.add_subparsers())
    a = parser.parse_args(argv[5:])
    assert (a.build_id, a.from_node, a.cross_build) == (4, NODE, True)
    no_node = {k: v for k, v in body.items() if k != "from_node"}
    refused = c.post("/api/ai/sessions", headers=HEADERS, json=dict(no_node, cross_build=True))
    assert refused.status_code == 422


def test_a_moral_compass_is_chosen_once(launch):
    c = launch.client
    options = c.get("/api/ai/start-options", params={"from_node": NODE}).json()
    assert len(options["alignments"]) == 9 and options["usual_alignment"] == "lawful_good"
    assert all(a["label"] and "for life" in a["creed"] for a in options["alignments"])
    assert options["source"]["alignment"] is None  # a save from before there were any
    assert "steal" not in json.dumps(options["goals"]).lower()
    assert c.post(
        "/api/ai/sessions", headers=HEADERS, json=dict(launch.body, alignment="nice")).status_code == 422
    res = c.post("/api/ai/sessions", headers=HEADERS, json=dict(launch.body, alignment="chaotic_good"))
    assert res.status_code == 201, res.text
    argv, _ = launch.captured[-1]
    parser = argparse.ArgumentParser()
    add_play_parser(parser.add_subparsers())
    assert parser.parse_args(argv[5:]).alignment == "chaotic_good"
