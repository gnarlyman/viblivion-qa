"""The replay gate must fail closed and must never need the play lab."""

import argparse
import json
import shutil
import socket
from copy import deepcopy

import pytest

from tests import test_rt_play_life as life
from vibqa.play import cli
from vibqa.play import replay_gate as gate

flying = life.flying


def run(*args):
    parser = argparse.ArgumentParser()
    cli.add_play_parser(parser.add_subparsers())
    parsed = parser.parse_args(["play", "replay-gate", *map(str, args)])
    return cli.play_main(None, parsed)


@pytest.fixture(scope="module")
def cases():
    return gate.load(gate.DEFAULT)[0]


def test_deterministic_offline(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("unexpected external dependency")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(gate.subprocess, "Popen", forbidden)
    monkeypatch.setattr(gate, "code_sha", lambda: "test")
    monkeypatch.chdir(tmp_path)
    reports = []
    for index in range(2):
        out = tmp_path / "reports" / f"{index}.json"
        assert run("--json-out", out) == 0
        report = json.loads(out.read_bytes())
        assert 0 < report.pop("elapsed_s") < 55
        assert report["counts"] == {"walk": 7, "combat": 9, "menu": 8, "post": 8}
        assert report["cases_passed"] == 32
        assert report["controls_passed"] == 4
        assert len(report["corpus_sha256"]) == 64
        assert all(r["expected"] == r["actual"] for r in report["controls"])
        reports.append(report)
    assert reports[0] == reports[1]


def test_filter_and_explanation(tmp_path, capsys):
    out = tmp_path / "selected.json"
    key = "walk/rt_shara_49/22"
    assert run("--case", key, "--manifest", gate.DEFAULT, "--explain", "--json-out", out) == 0
    report = json.loads(out.read_bytes())
    assert report["counts"] == {"walk": 1}
    assert report["controls_passed"] == 1
    assert key in capsys.readouterr().out
    assert run("--case", key, "--suite", "combat") == 2
    assert run("--case", "missing") == 2


@pytest.mark.parametrize("limit", ["-1", "0", "nan", "inf", "56"])
def test_deadline_config(limit):
    assert run("--deadline-s", limit) == 2


def test_timeout_and_incomplete(tmp_path, monkeypatch):
    out = tmp_path / "partial.json"
    assert run("--deadline-s", "1e-12", "--json-out", out) == 3
    assert json.loads(out.read_bytes())["exit_code"] == 3

    def broken(*args):
        raise RuntimeError("incomplete")

    monkeypatch.setattr(gate, "replay", broken)
    assert run("--json-out", out) == 3
    assert "incomplete" in json.loads(out.read_bytes())["error"]


def checked(data):
    return gate.canonical(dict(data, sha256=gate.digest(gate.canonical(data)))) + b"\n"


@pytest.mark.parametrize("fault", ["missing", "shard", "manifest", "schema", "count", "case", "skip", "dup"])
def test_integrity_precedes_selection(tmp_path, fault):
    folder = shutil.copytree(gate.DEFAULT.parent, tmp_path / "v1")
    path = folder / gate.DEFAULT.name
    shard = folder / "menu.jsonl"
    manifest = json.loads(path.read_bytes())
    manifest.pop("sha256")
    if fault == "missing":
        shard.unlink()
    elif fault == "shard":
        shard.write_bytes(shard.read_bytes() + b"x")
    elif fault == "manifest":
        manifest["sha256"] = "bad"
    elif fault == "schema":
        manifest["schema"] = "future"
    elif fault == "count":
        manifest["counts"]["menu"] = 7
    else:
        rows = shard.read_bytes().splitlines()
        if fault == "case":
            rows[0] = rows[0].replace(b"36683", b"36684")
        if fault == "skip":
            rows.pop()
        if fault == "dup":
            rows[0] = rows[1]
        data = b"\n".join(rows) + b"\n"
        shard.write_bytes(data)
        manifest["shards"]["menu"] = gate.digest(data)
    path.write_bytes(checked(manifest) if fault != "manifest" else gate.canonical(manifest))
    assert run("--manifest", path, "--suite", "walk") == 2


def test_failure_reports_first_divergent_command(tmp_path, monkeypatch):
    out = tmp_path / "failed.json"
    monkeypatch.setattr(gate.skills, "CONFIRM_FRAMES", 999)
    assert run("--suite", "walk", "--json-out", out) == 1
    report = json.loads(out.read_bytes())
    (failed,) = (row for row in report["cases"] if not row["passed"])
    assert failed["seq"] == 184
    assert failed["invariant"] == "transport.command"
    assert failed["expected"] != failed["actual"]


def test_transport_does_not_advance_on_unknown_input(cases):
    case = cases[gate.CONTROLS["combat"][0]]
    fake = gate.Playback(case)
    with pytest.raises(gate.Divergence, match="transport.command"):
        fake.step(gate.protocol.TurnFile(fake.seq, 1, False), "retreat")
    assert fake.index == 0
    assert fake.cur == case["inputs"]["before"]


def test_duplicate_and_stale_delivery(cases):
    c = deepcopy(cases[gate.CONTROLS["menu"][0]])
    steps = c["inputs"]["steps"]
    steps[7]["seq"] = steps[6]["seq"]
    with pytest.raises(gate.Divergence, match="transport.sequence"):
        gate.replay(c)
    c = deepcopy(cases["menu/batch1_good_111/88"])
    c["inputs"]["settlement"]["top_menu"] = 1009
    with pytest.raises(gate.Divergence, match="menu.settle"):
        gate.replay(c)


def test_no_unrecorded_escape(cases):
    case = deepcopy(cases["combat/batch1_knight_095/142"])
    case["context"]["cover"][0]["node"][0] += 1
    with pytest.raises(gate.Divergence, match="combat.goal"):
        gate.replay(case)


def test_report_cannot_overwrite_corpus(tmp_path):
    folder = shutil.copytree(gate.DEFAULT.parent, tmp_path / "v1")
    path = folder / gate.DEFAULT.name
    for output in (folder / "post.jsonl", path):
        before = output.read_bytes()
        assert run("--manifest", path, "--json-out", output) == 2
        assert output.read_bytes() == before


def test_no_private_log_fields(cases):
    def inspect(obj):
        if isinstance(obj, dict):
            assert not obj.keys() & {"prompt", "model_obs", "why", "note", "text", "tokens", "api_key", "cwd"}
            for value in obj.values():
                inspect(value)
        elif isinstance(obj, list):
            for value in obj:
                inspect(value)
        elif isinstance(obj, str):
            assert ":\\" not in obj and "/Users/" not in obj and "/home/" not in obj

    inspect(cases)


def _decision_menus(data):
    if isinstance(data, list):
        for item in data:
            yield from _decision_menus(item)
    elif isinstance(data, dict):
        if data.get("mode") == 2 and data.get("menu_tiles"):
            yield data, gate.view(data)
        else:
            for item in data.values():
                yield from _decision_menus(item)


def test_recorded_decision_menus_stay_with_the_driver(cases, flying):
    """Exercise real screen identification and Arbiter ownership at the pilot boundary."""
    session, pilot = flying(life._Mind())
    pages = list(_decision_menus(cases))
    # Minimal decision projections from batch1_neutral_123 t18, _106 t481 and _072 t361.
    for top, page, kind, text, label in [
        (1011, 1011, "generic", "I've discovered the first of the three Focus Crystals.", "Continue"),
        (1, 1022, "magic", "Spells", "Dragon Skin"),
        (1, 1023, "map", "Blackwood", "Local map tab"),
    ]:
        obs = dict(mode=2, top_menu=top, menu_class=page)
        menu = dict(kind=kind, text=[text], options=[dict(i=0, label=label)])
        pages.append((obs, menu))
    checked = set()
    for obs, menu in pages:
        session.cur = obs.copy()
        assert pilot._preempt({"menu": menu}, 0, "") is None, (obs.get("seq"), menu["kind"])
        checked.add(obs["menu_class"])
    assert {1001, 1011, 1002, 1009, 1008, 1022, 1023} <= checked
    assert any(m["kind"] == "container" and "Buy All" in m["text"] for _, m in pages)


@pytest.mark.parametrize("prompt", [
    "Are you sure you want to load this game? All unsaved progress will be lost.",
    "Return to the main menu? Unsaved data will be lost.",
])
@pytest.mark.parametrize("labels", [("Yes", "No"), ("No", "Yes")])
def test_menu_sweep_declines_only_exit_prompts(flying, prompt, labels):
    session, pilot = flying(life._Mind())
    session.cur.update(mode=2, top_menu=1001, menu_class=1001)
    options = [dict(i=i, label=label) for i, label in enumerate(labels)]
    menu = dict(kind="message", text=["Travel to Bruma East Gate?"], options=options)
    assert pilot._preempt({"menu": menu}, 0, "") is None
    menu["text"] = [prompt]
    reply, _ = pilot._preempt({"menu": menu}, 0, "")
    assert reply["action"] == {"type": "menu_select", "option": labels.index("No")}


def test_title_menu_delegates_before_world_entry_only(flying):
    session, pilot = flying(life._Mind())
    session.cur.update(mode=2, top_menu=1044, menu_class=1044)
    menu = dict(kind="title", text=["Version"], options=[dict(i=0, label="New"), dict(i=1, label="Load")])
    session._entered_world = False
    assert pilot._preempt({"menu": menu}, 0, "") is None
    session._entered_world = True
    reply, _ = pilot._preempt({"menu": menu}, 0, "")
    assert reply["action"] == {"type": "press", "key": "tab"}
