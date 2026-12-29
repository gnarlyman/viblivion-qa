import argparse
import json
import lzma

import pytest

from vibqa.play import cli, journal, retention
from vibqa.play.soak import ChapterWriter
from vibqa.play.soak.explain import explain


def turn(n):
    return dict(
        turn=n,
        actor="model",
        before={"hp": 20, "cell_id": "00000001"},
        after={"hp": 17, "cell_id": "00000001"},
        action={"type": "go_to", "ref": "00000002"},
        result={"stop_reason": "stuck", "go_to": {"outcome": "stuck"}},
    )


@pytest.mark.parametrize("packed", [True, False])
def test_legacy_and_sealed_turns(tmp_path, packed):
    data = journal.dumps_line(turn(10)) + b'{"turn":11'
    if packed:
        (tmp_path / "turns.jsonl.xz").write_bytes(lzma.compress(data))
    else:
        (tmp_path / "turns.jsonl").write_bytes(data)
    text = explain(tmp_path, 10)
    assert "WorldSnapshot" in text and "Owner nav (inferred)" in text
    assert "ActionResult" in text and '"outcome": "stuck"' in text and '"hp": -3' in text
    with ChapterWriter(tmp_path) as writer:
        writer.append("turns", dict(turn(11), owner="walker", owner_query={"route": "gate"}))
        folder = writer.current
    assert list(r["turn"] for r in retention.iter_records(tmp_path)) == [10, 11]
    for path in (tmp_path, folder, folder / "seal.json"):
        text = explain(path, 11)
        assert "Owner walker" in text and 'Query {"route": "gate"}' in text
    with pytest.raises(ValueError, match="No recorded turn"):
        explain(tmp_path, 12)


def test_cli_and_typed_result(tmp_path, monkeypatch, capsys):
    from vibqa.play import session

    monkeypatch.setattr(session, "sessions_root", lambda cfg: tmp_path)
    with ChapterWriter(tmp_path / "career") as writer:
        row = turn(5)
        row["action_result"] = {"status": "done", "effect": {"gold": -3}}
        writer.append("turns", row)
    parser = argparse.ArgumentParser()
    cli.add_play_parser(parser.add_subparsers())
    args = parser.parse_args(["play", "explain", "career", "--at", "5"])
    assert cli.play_main(None, args) == 0
    assert 'StateDelta {"gold": -3}' in capsys.readouterr().out
    args.at = 4
    assert cli.play_main(None, args) == 2
    assert "No recorded turn 4" in capsys.readouterr().err


def test_flight_samples_do_not_claim_success(tmp_path):
    folder = tmp_path / "flight_log"
    folder.mkdir()

    def write(name, rows):
        (folder / name).write_text("".join(json.dumps(r) + "\n" for r in rows))

    write(
        "decisions.jsonl",
        [
            dict(role=role, turn=1, world_frame=21, intent={"type": "attack"})
            for role in ("planner", "decision")
        ],
    )
    write("telemetry_10hz.jsonl", [dict(world_frame=20, hp=32), dict(world_frame=22, hp=25)])
    text = explain(tmp_path, 1)
    assert "Owner combat" in text and "unverified" in text and '"hp": -7' in text
