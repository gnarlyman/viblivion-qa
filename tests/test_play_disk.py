"""A session must never fill the drive it and every other run write to (AI-364, one Kvatch run is 4-5 GB)."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from vibqa.config import PlayConfig, _parse_play
from vibqa.play import session, store


def _waiting(monkeypatch, tmp_path, free, in_use):
    monkeypatch.setattr(session, "free_gb", lambda path: free)
    monkeypatch.setattr(session, "sessions_root", lambda cfg: tmp_path)
    monkeypatch.setattr(store, "AdmissionLock", lambda root: nullcontext())
    monkeypatch.setattr(store, "slots_in_use", lambda *a, **k: dict(
        in_use=in_use, processes=in_use, sweep_reserved=0, play_sessions=[]))
    return SimpleNamespace(cfg=SimpleNamespace(play=PlayConfig(), db_path=None), id="s", manifest={},
                           state="", _check_wall=lambda: None, _status=lambda **k: None)


@pytest.mark.parametrize("free,in_use,starts", [
    (101.0, 0, True), (99.0, 0, False),
    (119.0, 2, False), (121.0, 2, True),  # 10 GB more is kept for each game already running
    (None, 0, True),  # the drive could not be read: not a reason to refuse
])
def test_a_session_starts_only_with_room_for_everyone(monkeypatch, tmp_path, free, in_use, starts):
    s = _waiting(monkeypatch, tmp_path, free, in_use)
    if starts:
        session.PlaySession._wait_for_slot(s)
        assert s.state == "admitted"
    else:
        with pytest.raises(session.SessionEnd) as end:
            session.PlaySession._wait_for_slot(s)
        assert end.value.reason == "disk_full" and s.state != "admitted"


@pytest.mark.parametrize("free,limit", [(51.0, None), (49.0, "disk_low"), (None, None)])
def test_a_running_session_stops_before_the_drive_is_full(monkeypatch, free, limit):
    monkeypatch.setattr(session, "free_gb", lambda path: free)
    s = SimpleNamespace(opt=SimpleNamespace(max_turns=None, max_active_ms=None), dir=".",
                        cfg=SimpleNamespace(play=PlayConfig()))
    assert session.PlaySession._play_limit(s, 5) == limit


def test_the_floor_is_configurable_and_a_missing_drive_reads_as_unknown(tmp_path):
    assert _parse_play({"min_free_gb": 250}).min_free_gb == 250.0
    assert session.free_gb(tmp_path) > 0
    assert session.free_gb(tmp_path / "missing" / "path") is None
