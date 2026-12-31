"""Twitch settings with simulated HTTP, careers and process identities."""

import json
import os
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vibqa.web import twitch_settings as tw

BASE = "/api/settings/twitch"
KEY = "live_123_example"


@pytest.fixture
def client(tmp_path):
    app = FastAPI()
    tw.register_twitch_routes(app, tmp_path)
    home = tmp_path / "ai_sessions" / "_careers" / "good"
    home.mkdir(parents=True)
    (home / "career.jsonl").write_text(
        json.dumps(dict(character="Elara", sessions=[dict(session="good_01")])) + "\n"
    )
    tw._save(home / "game.json", dict(size=[640, 480], build=408))
    return TestClient(app, headers={"X-Vibqa-Action": "play"})


def test_settings(client, tmp_path, monkeypatch):
    info = client.get(BASE).json()
    assert info["careers"] == [
        dict(career="good", session_id="good_01", character_name="Elara", size=[640, 480], build_id=408)
    ]
    assert info["settings"]["game_width"] == 1440
    assert not info["state"]["running"] and not info["auth"]["connected"]
    rollover = Mock(return_value="good_01")
    monkeypatch.setattr(tw.career, "ask_handover", rollover)
    for patch in (
        dict(career="../bad"),
        dict(career="unknown"),
        dict(overlay_layout="bad"),
        dict(fps=50),
        dict(bitrate_kbps=2499),
        dict(bitrate_kbps=8001),
        dict(rollover_now="false"),
        dict(ingest_url="rtmps://other.invalid/app"),
    ):
        assert client.put(BASE, json=patch).status_code == 400
    rollover.assert_not_called()
    result = client.put(
        BASE, json=dict(career="good", fps=60, overlay_layout="hud", bitrate_kbps=8000, rollover_now=True)
    ).json()
    assert result["handover"] == "good_01"
    assert result["settings"]["game_width"] == 1920
    assert client.get(BASE).json()["settings"] == result["settings"]
    assert client.put(BASE, json=dict(overlay_layout="sidebar")).json()["settings"]["game_width"] == 1440
    rollover.assert_called_once_with(tmp_path / "ai_sessions", "good")


def test_action_guard(client):
    client.headers.clear()
    for method, path in [
        ("PUT", ""),
        ("PUT", "/key"),
        ("DELETE", "/auth"),
        ("POST", "/oauth/start"),
        ("POST", "/oauth/poll"),
        ("POST", "/stream"),
    ]:
        assert client.request(method, BASE + path, json={}).status_code == 403
    assert (
        client.put(
            BASE + "/key",
            json={"stream_key": KEY},
            headers={"X-Vibqa-Action": "play", "Sec-Fetch-Site": "cross-site"},
        ).status_code
        == 403
    )


def test_direct_key_redaction_and_disconnect(client, tmp_path):
    path = tmp_path / "secrets" / "twitch_auth.json"
    for invalid in [{"stream_key": KEY + "\nmalformed"}, [KEY], {"stream_key": [KEY]}]:
        response = client.put(BASE + "/key", json=invalid)
        assert response.status_code == 400 and KEY not in response.text
    response = client.put(BASE + "/key", json=dict(stream_key=KEY))
    assert response.json()["auth"]["has_stream_key"] and KEY not in response.text
    assert json.loads(path.read_text())["stream_key"] == KEY
    if os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600
    tw._save(
        tmp_path / "live_video" / "twitch_state.json",
        dict(last_error="error " + KEY, stream_key=KEY, access_token="hidden"),
    )
    assert KEY not in client.get(BASE).text and "hidden" not in client.get(BASE).text
    assert not client.delete(BASE + "/auth").json()["auth"]["connected"]
    assert not path.exists() and KEY not in client.get(BASE).text


@pytest.fixture
def oauth(monkeypatch):
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(tw, "time", SimpleNamespace(monotonic=lambda: clock.now, time=lambda: 1000))

    def post(url, *, data, timeout):
        assert data["client_id"] == "client" and data["scopes"] == "channel:read:stream_key"
        if url.endswith("/device"):
            return httpx.Response(
                200,
                json=dict(
                    device_code="private_code",
                    user_code="ABCD",
                    verification_uri="https://www.twitch.tv/activate",
                    expires_in=100,
                    interval=5,
                ),
            )
        assert url.endswith("/token") and data["device_code"] == "private_code"
        if clock.now < 10:
            return httpx.Response(400, json=dict(message="authorization_pending"))
        return httpx.Response(
            200, json=dict(access_token="private_access", refresh_token="private_refresh", expires_in=3600)
        )

    def get(url, *, headers, params, timeout):
        assert headers == {"Client-Id": "client", "Authorization": "Bearer private_access"}
        if url.endswith("/users"):
            return httpx.Response(200, json=dict(data=[dict(id="123", login="elara", display_name="Elara")]))
        assert url.endswith("/streams/key") and params == {"broadcaster_id": "123"}
        return httpx.Response(200, json=dict(data=[dict(stream_key=KEY)]))

    monkeypatch.setattr(tw.httpx, "post", post)
    monkeypatch.setattr(tw.httpx, "get", get)
    return clock


def test_oauth(client, tmp_path, oauth):
    start = client.post(BASE + "/oauth/start", json={"client_id": "client"})
    assert start.json()["user_code"] == "ABCD" and "private" not in start.text
    poll = BASE + "/oauth/poll"
    oauth.now = 5
    assert client.post(poll).status_code == 202
    oauth.now = 10
    done = client.post(poll)
    assert done.json()["auth"]["display_name"] == "Elara"
    assert KEY not in done.text and "private" not in done.text
    saved = json.loads((tmp_path / "secrets" / "twitch_auth.json").read_text())
    assert saved["expires_at"] == 4600 and saved["refresh_token"] == "private_refresh"
    assert saved["stream_key"] == KEY
    tw._save(tmp_path / "live_video" / "twitch_state.json", dict(last_error="private_access private_refresh"))
    assert "private" not in client.get(BASE).text
    assert client.post(poll).status_code == 410


def test_oauth_cancel_expiry_and_fault(client, oauth, monkeypatch):
    start = BASE + "/oauth/start"
    poll = BASE + "/oauth/poll"
    client.post(start, json={"client_id": "client"})
    client.delete(BASE + "/auth")
    assert client.post(poll).status_code == 410
    client.post(start, json={"client_id": "client"})
    oauth.now = 101
    assert client.post(poll).status_code == 410
    client.post(start, json={"client_id": "client"})
    oauth.now = 111
    monkeypatch.setattr(tw.httpx, "get", lambda *a, **k: httpx.Response(403, json={"message": KEY}))
    response = client.post(poll)
    assert response.status_code == 502 and KEY not in response.text
    assert not client.get(BASE).json()["auth"]["connected"]


def test_start_once_and_stop(client, tmp_path, monkeypatch):
    route = BASE + "/stream"
    assert client.post(route, json={"on": True}).status_code == 400
    client.put(BASE, json={"career": "good"})
    assert client.post(route, json={"on": True}).status_code == 409
    client.put(BASE + "/key", json={"stream_key": KEY})
    child = Mock(pid=555)
    child.poll.return_value = None
    spawn = Mock(return_value=child)
    monkeypatch.setattr(tw.subprocess, "Popen", spawn)
    monkeypatch.setattr(
        tw.procinfo, "probe_process", lambda pid: ("alive", 77) if child.poll() is None else ("dead", None)
    )
    for _ in range(2):
        assert client.post(route, json={"on": True}).json()["state"]["running"]
    spawn.assert_called_once()
    assert spawn.call_args.args[0] == [tw.sys.executable, "-m", "vibqa.live.twitch", "--root", str(tmp_path)]
    if os.name == "nt":
        assert spawn.call_args.kwargs["creationflags"] & tw.subprocess.CREATE_NO_WINDOW
        assert spawn.call_args.kwargs["creationflags"] & tw.subprocess.NORMAL_PRIORITY_CLASS
    assert client.delete(BASE + "/auth").status_code == 409
    tw._save(
        tmp_path / "live_video" / "twitch_state.json",
        dict(
            pid=555,
            pid_started=77,
            state="streaming",
            encode_dropped_frames=1,
            network_dropped_frames=2,
            actual_fps=29.9,
            actual_kbps=6010.0,
            frame_ms_p50=4.2,
            frame_ms_p95=6.8,
            mux_queue_depth=3,
            source_width=1440,
            source_height=1080,
        ),
    )
    live_state = client.get(BASE).json()["state"]
    assert live_state["encode_dropped_frames"] == 1
    assert live_state["network_dropped_frames"] == 2
    assert live_state["actual_fps"] == 29.9
    assert live_state["mux_queue_depth"] == 3
    # Live hot-reload of overlay settings is allowed; stream-header changes still require idle.
    assert client.put(BASE, json={"overlay_enabled": False, "overlay_layout": "hud"}).status_code == 200
    assert client.put(BASE, json={"fps": 60}).status_code == 409
    assert client.put(BASE, json={"bitrate_kbps": 5000}).status_code == 409

    def quit_on_signal(_):
        assert (tmp_path / "live_video" / "twitch_stop").exists()
        child.poll.return_value = 0

    monkeypatch.setattr(tw, "time", SimpleNamespace(monotonic=lambda: 0, sleep=quit_on_signal))
    assert not client.post(route, json={"on": False}).json()["state"]["running"]
    assert not client.get(BASE).json()["settings"]["enabled"]


@pytest.mark.parametrize("started,expected", [(77, 1), (78, 0), (None, 0)])
def test_force_only_same_identity(client, tmp_path, monkeypatch, started, expected):
    tw._save(tmp_path / "live_video" / "twitch_state.json", dict(pid=555, pid_started=77, state="live"))
    monkeypatch.setattr(tw.procinfo, "probe_process", lambda pid: ("alive", started))
    clock = iter([0, 3])
    monkeypatch.setattr(tw, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    terminate = Mock()
    monkeypatch.setattr(tw, "_terminate", terminate)
    assert client.post(BASE + "/stream", json={"on": False}).status_code == 200
    assert terminate.call_count == expected
    assert (tmp_path / "live_video" / "twitch_stop").exists() == bool(expected)


def test_failed_launch_rolls_back(client, monkeypatch):
    client.put(BASE, json={"career": "good"})
    client.put(BASE + "/key", json={"stream_key": KEY})
    monkeypatch.setattr(tw, "_launch", Mock(side_effect=OSError(KEY)))
    response = client.post(BASE + "/stream", json={"on": True})
    assert response.status_code == 503 and KEY not in response.text
    assert not client.get(BASE).json()["settings"]["enabled"]
