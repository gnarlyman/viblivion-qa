import json
import sqlite3

from vibqa.play import store


def test_stale_iso_heartbeat_on_reused_pid_does_not_hold_game_slots(tmp_path, monkeypatch):
    path = tmp_path / "test.sqlite"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE batches (status TEXT, params_json TEXT, pid INTEGER, updated_at TEXT)")
    monkeypatch.setattr(store, "probe_process", lambda pid: ("alive" if pid != 3 else "dead", None))
    # SQLite's datetime('now') has a space where the harness uses an ISO T.
    for pid, width, status, age in [
        (1, 8, "running", "-180 seconds"), (2, 4, "running", "-20 seconds"),
        (3, 3, "running", "-1 second"), (4, 2, "done", "-1 second"),
    ]:
        db.execute(
            "INSERT INTO batches VALUES (?, ?, ?, strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now', ?))",
            (status, json.dumps({"parallel_viblivion": width}), pid, age),
        )
    db.commit()
    db.close()
    assert store.sweep_reserved(path) == 4
