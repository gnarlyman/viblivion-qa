"""Saved videos can be browsed without the recording drive or a running game."""

import asyncio
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from vibqa.live.settings import recording_path
from vibqa.web.ai_video import _RecordingResponse, register_video_routes


def client_for(root):
    app = FastAPI()
    register_video_routes(app, root)
    return TestClient(app)


def record(root, sid, stamp, *, state="saved"):
    path = recording_path(root / "videos", sid, stamp)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"0123456789")
    row = dict(session_id=sid, state=state, path=str(path), seconds=4.5, bytes=10)
    journal = root / "live_video" / "recordings.jsonl"
    journal.parent.mkdir(exist_ok=True)
    with journal.open("a", encoding="utf-8") as file:
        file.write(json.dumps(row) + "\n")
    return path


URL = "/api/ai/recordings"


def test_library_updates_after_save_and_keeps_unavailable_clips(tmp_path):
    client = client_for(tmp_path)
    assert client.get(URL).json() == {"recordings": []}
    first = record(tmp_path, "hero", "2026-12-28_19-47-12")
    assert client.get(URL).json()["recordings"][0]["id"] == first.name
    other = record(tmp_path, "hero", "2026-12-28_19-47-12")
    failed = record(tmp_path, "hero", "2026-12-28_20-00-00", state="error")
    with (tmp_path / "live_video/recordings.jsonl").open("a", encoding="utf-8") as file:
        file.write("null\n{")
    first.unlink()
    clips = client.get(URL).json()["recordings"]
    assert [c["id"] for c in clips] == [other.name, first.name]
    assert all(c["seconds"] == 4.5 and "path" not in c for c in clips)
    assert client.get(f"{URL}/{first.name}").status_code == 404
    assert client.get(f"{URL}/{failed.name}").status_code == 404


def test_stream_supports_browser_seeking(tmp_path):
    client = client_for(tmp_path)
    path = record(tmp_path, "session_1", "2026-12-28_19-47-12")
    url = f"{URL}/{path.name}"
    assert client.head(url).headers["content-length"] == "10"
    assert client.get(url).content == b"0123456789"
    response = client.get(url, headers={"Range": "bytes=4-7"})
    assert response.status_code == 206
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["content-range"] == "bytes 4-7/10"
    assert response.content == b"4567"
    assert client.get(url, headers={"Range": "bytes=-3"}).content == b"789"
    assert client.get(url, headers={"Range": "bytes=90-"}).status_code == 416


def test_only_completed_recorder_files_are_served(tmp_path):
    client = client_for(tmp_path)
    pending = record(tmp_path, "session", "2026-12-28_19-47-12", state="recording")
    unlisted = pending.with_name("session_2026-12-28_20-00-00.mp4")
    unlisted.write_bytes(b"private")
    wrong = record(tmp_path, "session", "other")
    assert client.get(URL).json() == {"recordings": []}
    for path in (pending, unlisted, wrong):
        assert client.get(f"{URL}/{path.name}").status_code == 404


def test_seek_cancels_old_range_on_disconnect(tmp_path):
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"0123456789")

    async def exercise():
        response = _RecordingResponse(path)
        response.chunk_size = 2
        chunks = []
        first_chunk = asyncio.Event()

        async def send(message):
            if message["type"] == "http.response.body":
                chunks.append(message["body"])
                first_chunk.set()
                await asyncio.sleep(0.01)

        async def receive():
            await first_chunk.wait()
            return {"type": "http.disconnect"}

        scope = {"type": "http", "method": "GET", "headers": [(b"range", b"bytes=2-")]}
        await asyncio.wait_for(response(scope, receive, send), timeout=2)
        assert chunks == [b"23"]

    asyncio.run(exercise())
