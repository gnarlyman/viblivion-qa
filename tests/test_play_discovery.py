"""Controls for selecting checkpoint interactions from audited turn records."""

import hashlib
import json
from copy import deepcopy

import pytest

from vibqa.play import checkpoints, discovery


@pytest.fixture
def make_session(tmp_path, monkeypatch):
    sessions = {}

    def audit(folder, *, require_pass):
        assert folder.parent == tmp_path
        assert require_pass is False
        if folder.name not in sessions:
            raise ValueError("invalid model provenance")
        return sessions[folder.name]

    monkeypatch.setattr(discovery, "load_attempt", audit)
    monkeypatch.setattr(checkpoints, "_parses", lambda path: path.is_file())

    def make(sid, *, waits=1, destination="0x00100002", build_id=135):
        build = {"id": build_id, "label": "build", "git_sha": "a" * 40}
        manifest = {"session_id": sid, "goal": "new_game", "build": build}
        original = {
            "mode": 1,
            "top_menu": 0,
            "fade_lock": 0,
            "cell_id": "0x00100001",
            "pos": [10.5, -2.0, 50.0],
            "rot": [0.0, 2.0],
            "target": {"ref": "0x00200000", "form_type": 24},
            "valid": dict.fromkeys(("player", "cell", "im", "target"), True),
            "watch": {},
            "seq": 0,
            "frame": 1,
        }
        turns = []

        def add(action, inputs="", *, result="completed", actor="harness", delivered=None, **state):
            seq = len(turns)
            before = deepcopy(turns[-1]["after"] if turns else original)
            duration = 30 if actor == "harness" else 2
            after = {
                **deepcopy(before),
                "seq": seq + 1,
                "frame": before["frame"] + duration,
                "frames_run": duration,
                "delivered": delivered or {},
                **state,
            }
            turns.append(
                {
                    "turn": seq,
                    "seq": seq,
                    "model_turn": 0 if actor == "model" else None,
                    "phase": "play" if actor == "model" else "checkpoint",
                    "actor": actor,
                    "action": action,
                    "compiled": f"turn {seq}\nframes 30\nstop_on_target 0\n{inputs}end\n",
                    "result": {
                        "delivered": after["delivered"],
                        "frames_run": duration,
                        "stop_reason": result,
                    },
                    "before": before,
                    "after": after,
                    "model_obs": {"target": {"ref": "00200000", "name": "Wooden Door"}},
                }
            )

        add(
            {"type": "press", "key": "quicksave"},
            "0 key_down 0x3F\n3 key_up 0x3F\n",
            delivered={"key_down": 1, "key_up": 1},
        )
        for _ in range(waits):
            add({"type": "wait", "ms": 500})
        saved = turns[-1]["after"]
        add(
            {"type": "activate"},
            "0 key_down 0x39\n3 key_up 0x39\n",
            actor="model",
            result="cell_changed",
            delivered={"key_down": 1, "key_up": 1},
            cell_id=destination,
        )
        nid = checkpoints.node_id(sid, 0)
        folder = checkpoints.nodes_root(tmp_path) / nid
        folder.mkdir(parents=True)
        data = f"{sid} save".encode()
        (folder / "save.ess").write_bytes(data)
        node = {
            "node_id": nid,
            "session_id": sid,
            "turn": 0,
            "goal": "new_game",
            "build": build,
            "parent": f"new_game:{sid}",
            "save_sha256": hashlib.sha256(data).hexdigest(),
            "save_bytes": len(data),
            **{key: saved[key] for key in ("cell_id", "pos", "rot", "watch")},
        }
        (folder / "node.json").write_text(json.dumps(node), encoding="utf-8")
        sessions[sid] = (manifest, {"nodes": [node]}, turns)
        return node, turns, folder

    return make


def test_ranks_independent_effect_then_shorter_checkpoint_window(tmp_path, make_session):
    make_session("early", waits=2)
    node, _, _ = make_session("later")
    make_session("another_effect", destination="0x00100003")
    report = discovery.discover(tmp_path, ["another_effect", "early", "later", "later"], 135)

    assert not report["rejected"]
    assert [c["session_id"] for c in report["candidates"]] == ["later", "early", "another_effect"]
    assert [c["repetitions"] for c in report["candidates"]] == [2, 2, 1]
    assert report["candidates"][0] == {
        "kind": "cell_change",
        "session_id": "later",
        "node_id": node["node_id"],
        "save_sha256": node["save_sha256"],
        "git_sha": node["build"]["git_sha"],
        "seq": 2,
        "turn": 2,
        "model_turn": 0,
        "target": "00200000",
        "source": "00100001",
        "destination": "00100002",
        "position": [10.5, -2.0, 50.0],
        "label": "Wooden Door",
        "key_frames": 3,
        "repetitions": 2,
    }


@pytest.mark.parametrize("case", ["no_wait", "aim_changed", "wait_moved", "extra_input", "no_change"])
def test_requires_stable_aim_and_one_physical_activation(tmp_path, make_session, case):
    _, turns, _ = make_session("trial", waits=0 if case == "no_wait" else 1)
    if case == "aim_changed":
        turns[1]["after"]["target"]["ref"] = "0x00300000"
        turns[2]["before"] = turns[1]["after"]
    if case == "wait_moved":
        turns[1]["after"]["delivered"]["mouse_dx"] = 9
    if case == "extra_input":
        turns[-1]["after"]["delivered"]["btn_down"] = 1
    if case == "no_change":
        turns[-1]["after"]["cell_id"] = turns[-1]["before"]["cell_id"]

    report = discovery.discover(tmp_path, ["trial"], 135)
    assert not report["candidates"]
    assert report["rejected"] == [{"session_id": "trial", "reason": "no qualifying checkpoint activation"}]


def test_rejects_wrong_build_invalid_lineage_damaged_save_and_unaudited_session(tmp_path, make_session):
    make_session("old", build_id=134)
    node, _, _ = make_session("injected")
    node["parent"] = "seed:another_save"
    _, _, folder = make_session("damage")
    (folder / "save.ess").write_bytes(b"changed")

    report = discovery.discover(tmp_path, ["old", "damage", "injected", "unaudited"], 135)
    assert not report["candidates"]
    reasons = {(r["session_id"], r["reason"]) for r in report["rejected"]}
    assert ("old", "session ran build 134 instead of 135") in reasons
    assert ("unaudited", "invalid model provenance") in reasons
    assert ("injected", "checkpoint chain does not match the fresh session") in reasons
    assert any(sid == "damage" and "does not match its recorded sha256" in reason for sid, reason in reasons)


def _menu_session(make_session, sid, menu):
    _, turns, _ = make_session(sid)
    row = turns[-1]
    before = row["before"]
    target = before["target"]
    target["form_type"] = 35
    for sample in (before, turns[-2]["after"]):
        sample["target"] = target
        sample["nearby"] = [{"ref": target["ref"], "dead": 0, "hostile": 0}]
        sample["possessions"] = {"items_complete": True, "items": []}
    row["model_obs"]["target"].update(name="Test NPC", dead=False)
    row["frame"] = "frames/t0003.png"
    row["result"].update(stop_reason="menu_opened", delivered={"key_down": 1, "forced_release": 1})
    row["after"].update(
        cell_id=before["cell_id"], target=None, mode=2, top_menu=menu, delivered=row["result"]["delivered"]
    )
    return turns


def test_dialogue_needs_living_speaker_physical_entry_and_matching_frame(make_session, tmp_path, monkeypatch):
    from vibqa import probe_dialogue

    turns = _menu_session(make_session, "trial", 1009)
    png = tmp_path / "trial" / turns[2]["frame"]
    png.parent.mkdir(parents=True)
    png.write_bytes(b"source")
    monkeypatch.setattr(probe_dialogue, "speaker_signature", lambda path: "signature" if path == png else "")

    def find():
        return discovery.discover(tmp_path, ["trial"], 135, kind="dialogue")["candidates"]

    assert find()[0]["source_frame"] == turns[2]["frame"]
    for obj, key, value in [
        (turns[2]["before"]["nearby"][0], "dead", 1),
        (turns[2]["before"]["nearby"][0], "hostile", 1),
        (turns[2]["after"], "top_menu", 1001),
        (turns[2], "frame", "../other.png"),
        (turns[2]["result"]["delivered"], "forced_release", 0),
    ]:
        original, obj[key] = obj[key], value
        assert not find()
        obj[key] = original


def test_inventory_requires_full_item_counts_and_audited_menu_click(make_session, tmp_path):
    turns = _menu_session(make_session, "trial", 1008)
    click = deepcopy(turns[-1])
    click.update(
        seq=3,
        turn=3,
        actor="skill",
        phase="menu_select",
        action={"type": "skill_step", "kind": "click"},
        before=turns[-1]["after"],
        compiled="turn 3\nframes 20\nstop_on_target 0\n0 mouse_move 5 6\n2 mouse_button 0 down\n"
        "5 mouse_button 0 up\nend\n",
    )
    click["result"].update(
        stop_reason="menu_closed", delivered={"btn_down": 1, "btn_up": 1, "mouse_dx": 5, "mouse_dy": 6}
    )
    click["after"].update(
        mode=1,
        top_menu=0,
        seq=4,
        frame=120,
        delivered=click["result"]["delivered"],
        possessions={"items_complete": True, "items": [{"id": "0000000F", "count": 8}]},
    )
    model = {
        "actor": "model",
        "model_turn": 1,
        "turn": 4,
        "action": {"type": "menu_select", "option": 1},
        "result": {"skill_turns": [3, 3]},
        "after": click["after"],
    }
    turns.extend([click, model])

    def find():
        return discovery.discover(tmp_path, ["trial"], 135, kind="inventory")["candidates"]

    assert find()[0]["changes"] == {"0000000F": 8}
    assert not discovery.discover(tmp_path, ["trial"], 135, kind="dialogue")["candidates"]
    for obj, key, value in [
        (turns[2]["before"]["possessions"], "items_complete", False),
        (click["after"]["possessions"], "items", []),
        (click["result"]["delivered"], "mouse_dx", 1),
        (model["result"], "skill_turns", [1, 1]),
    ]:
        original, obj[key] = obj[key], value
        assert not find()
        obj[key] = original
