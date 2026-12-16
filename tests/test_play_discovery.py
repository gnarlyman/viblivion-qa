"""Controls for selecting checkpoint interactions from audited turn records."""

import hashlib
import json
from copy import deepcopy

import pytest
from PIL import Image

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
        sessions[sid] = (manifest, {"nodes": [node], "run": {"exe_sha256": "e" * 64}}, turns)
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


def _clicked_menu(make_session, menu):
    turns = _menu_session(make_session, "trial", menu)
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
    return turns


@pytest.mark.parametrize("sheath", [False, True])
def test_discover_exactly_one_confirmed_barter(make_session, tmp_path, monkeypatch, sheath):
    from vibqa import probe_dialogue
    from vibqa.play import v3

    turns = _menu_session(make_session, "trial", 1009)
    activation = turns.pop()
    png = tmp_path / "frames"
    png.mkdir()
    monkeypatch.setattr(probe_dialogue, "speaker_signature", lambda _: "signature")
    monkeypatch.setattr(v3, "menu_of", lambda sample, **_: sample["choices"])
    old = dict(items_complete=True, items=[dict(id="0000000F", count=99), dict(id="0003801B", count=1)])
    paid = dict(items_complete=True, items=[dict(id="0000000F", count=127)])
    turns[-1]["after"].update(possessions=old, body={"weapon_out": int(sheath)})

    def sample(action, delivered, events="", *, actor="skill", phase="menu_select", **update):
        previous = turns[-1]["after"]
        seq = previous["seq"]
        after = dict(previous, seq=seq + 1, frame=previous["frame"] + 5, frames_run=5, delivered=delivered)
        after.update(update)
        turns.append(dict(
            actor=actor, action=action, phase=phase, seq=seq, turn=len(turns), before=previous, after=after,
            compiled=f"turn {seq}\nframes 5\nstop_on_target 0\n{events}end\n",
            result=dict(stop_reason="completed", delivered=delivered, frames_run=5),
        ))
        return turns[-1]

    if sheath:
        sample({"type": "press", "key": "ready"}, {**discovery._NO_INPUT, "key_down": 1, "key_up": 1},
               "0 key_down 0x21\n3 key_up 0x21\n", actor="model", phase="play", body={"weapon_out": 0})
    start = sample(activation["action"], activation["result"]["delivered"],
                   "0 key_down 0x39\n3 key_up 0x39\n", actor="model", phase="play", mode=2, top_menu=1009)
    start["result"]["stop_reason"] = "menu_opened"
    start.update(model_turn=1, model_obs=activation["model_obs"], frame=f"frames/t{start['seq'] + 1:04d}.png")
    (tmp_path / start["frame"]).write_bytes(b"source")
    settle = sample(dict(type="wait"), dict(discovery._NO_INPUT), phase="dialogue")

    def select(kind, label, top, inventory, **menu):
        previous = turns[-1]["after"]
        choice = dict(i=1, label=label, _px=[50, 60], stats={"value": 28})
        previous.update(choices=dict(kind=kind, options=[choice], **menu), cursor=[45, 54])
        click = sample(dict(type="skill_step", kind="click"),
                       dict(btn_down=1, btn_up=1, mouse_dx=5, mouse_dy=6),
                       "0 mouse_move 5 6\n1 mouse_button 0 down\n3 mouse_button 0 up\n",
                       mode=2 if top else 1, top_menu=top, possessions=inventory)
        turns.append(dict(actor="model", action=dict(type="menu_select", option=1),
                          turn=len(turns), model_turn=len(turns), before=previous, after=click["after"],
                          result=dict(skill_turns=[click["turn"]] * 2, stop_reason="clicked")))
        return click

    select("dialogue", "Barter", 1008, old)
    select("container", "Show your inventory", 1008, old, showing="container", barter=dict(your_gold=99))
    item = select("container", "Ring", 1001, old, showing="inventory", barter=dict(your_gold=99))
    confirm = select("message", "Yes", 1008, paid, text=["Sell Ring for 28 gold?"])
    leave = select("container", "Exit", 1009, paid, showing="inventory", barter=dict(your_gold=127))
    select("dialogue", "Goodbye", 0, paid)

    def find():
        return discovery._find(turns, 0, tmp_path, "barter")

    case = find()[0]
    assert case["changes"] == {"0003801B": -1, "0000000F": 28}
    assert case["_activation"] == start["turn"]
    assert case["inputs"][0] == ("0 key_down 0x21" if sheath else "0 key_down 0x39")
    for obj, field, bad in [
        (settle["result"]["delivered"], "btn_down", 1),
        (item["before"], "cursor", [200, 300]),
        (confirm["result"]["delivered"], "btn_up", 0),
        (confirm["before"]["choices"], "text", ["Sell Ring for 3 gold?"]),
        (leave["after"], "possessions", old),
        (turns[-1]["action"], "option", 2),
    ]:
        original, obj[field] = obj[field], bad
        assert not find()
        obj[field] = original
    assert find()


def _open_book(make_session):
    turns = _clicked_menu(make_session, 1026)
    activation, click, model = turns[-3:]
    for obs in (activation["before"], turns[1]["after"]):
        obs["crime_warning"] = False
        obs["target"].update(form_type=21, base="0x0002AABB")
    activation["model_obs"]["target"].update(type="BOOK", crime_warning=False)
    activation["after"]["menu_tiles"] = [
        dict(i=0, id=1, n="button_0", s="Take", v=1, tg=1, x=25, y=750, w=100, h=50),
        dict(i=1, id=2, n="button_1", s="Exit", v=1, tg=1, x=995, y=750, w=100, h=50),
    ]
    click["after"]["possessions"]["items"] = []
    return turns


@pytest.mark.parametrize("owned", [False, True])
def test_book_requires_known_ownership_agreement_exit_and_no_transfer(make_session, tmp_path, owned):
    turns = _open_book(make_session)
    activation, click, model = turns[-3:]
    activation["before"]["crime_warning"] = owned
    turns[1]["after"]["crime_warning"] = owned
    activation["model_obs"]["target"]["crime_warning"] = owned

    def find():
        return discovery._find(turns, 0, tmp_path, "skill_book")

    case = find()[0]
    assert case["book_base"] == "0002AABB" and case["turn"] == click["turn"]
    for obj, key, value in (
        (activation["before"], "crime_warning", not owned),
        (activation["before"], "crime_warning", None),
        (activation["before"], "crime_warning", int(owned)),
        (activation["model_obs"]["target"], "crime_warning", not owned),
        (activation["model_obs"]["target"], "crime_warning", None),
        (activation["model_obs"]["target"], "crime_warning", int(owned)),
        (activation["before"]["target"], "form_type", 20),
        (click["after"]["possessions"], "items", [{"id": "2AABB", "count": 1}]),
        (model["action"], "option", 0),
        (click["result"]["delivered"], "mouse_dx", 0),
        (activation["after"], "top_menu", 1008),
    ):
        original, obj[key] = obj[key], value
        assert not find()
        obj[key] = original


def test_book_transition_needs_matching_audited_exit_and_isolated_gain(make_session, tmp_path, monkeypatch):
    # One session has a clean F5 pair. The other has the page and a delivered Exit click.
    witness = _open_book(make_session)
    menu = witness[2]["after"]
    x, y = discovery.v3.menu_of(menu, clean=True)["options"][1]["_px"]
    menu["cursor"] = [x - 5, y - 6]
    reading = _menu_session(make_session, "reading", 1026)
    reading[1]["after"] = deepcopy(witness[1]["after"])
    reading[2] = deepcopy(witness[2])
    activation = reading[2]
    activation["after"].update(
        mode=1, top_menu=0, fade_lock=1, possessions=deepcopy(activation["before"]["possessions"]),
    )
    for sid in ("reading", "trial"):
        path = tmp_path / sid / "frames"
        path.mkdir(parents=True)
        Image.new("RGB", (640, 480)).save(path / "t0003.png")

    save = deepcopy(reading[0])
    settle = deepcopy(reading[1])
    settle.update(turn=3, phase="settle")
    reading.append(settle)
    save["turn"] = 4
    reading.append(save)
    _, result, _ = discovery.load_attempt(tmp_path / "reading", require_pass=False)
    node = result["nodes"][0]
    nid = checkpoints.node_id("reading", 4)
    post = dict(node, parent=node["node_id"], node_id=nid, turn=4)
    output = checkpoints.nodes_root(tmp_path) / nid
    output.mkdir()
    (output / "save.ess").write_bytes(b"reading gain")
    post["save_sha256"] = hashlib.sha256(b"reading gain").hexdigest()
    (output / "node.json").write_text(json.dumps(post))
    result["nodes"].append(post)
    snapshot = dict(level=1, skills=dict.fromkeys(discovery.SKILL_NAMES, 10))
    gain = dict(level=1, skills=dict(snapshot["skills"], Armorer=11))
    monkeypatch.setattr(discovery.advancement, "snapshot", lambda p: gain if p.parent == output else snapshot)

    def find(*sessions):
        return discovery.discover(tmp_path, list(sessions), 135, kind="skill_book")["candidates"]

    assert not find("reading")
    case, = find("reading", "trial")
    assert case["skill"] == "Armorer" and case["post_node_id"] == nid
    assert case["exit_source"] == dict(session_id="trial", turn=3, model_turn=1)
    assert case["turn"] == 2 and case["repetitions"] == 1
    assert case["inputs"][-1] == "70 mouse_button 0 up"
    for obj, key, value in (
        (menu, "cursor", [0, 0]),
        (witness[2]["before"]["target"], "base", "00000001"),
        (witness[4]["action"], "option", 0),
        (result["run"], "exe_sha256", "f" * 64),
        (activation["before"], "crime_warning", True),
        (activation["after"], "fade_lock", 0),
        (settle, "compiled", "turn 1\nframes 30\nstop_on_target 0\n0 mouse_move 3 0\nend\n"),
        (settle, "phase", "play"),
        (gain["skills"], "Armorer", 10),
        (gain["skills"], "Sneak", 11),
    ):
        original, obj[key] = obj[key], value
        assert not find("reading", "trial"), key
        obj[key] = original


def test_rank_evidence_for_reading_requires_one_skill_and_a_stable_level():
    before = dict(level=2, skills=dict.fromkeys(discovery.SKILL_NAMES, 10))
    after = deepcopy(before)
    assert discovery._book_gain(before, after) is None
    after["skills"]["Armorer"] += 1
    assert discovery._book_gain(before, after) == "Armorer"
    assert discovery._book_gain(before, dict(after, level=3)) is None
    assert discovery._book_gain(before, dict(after, skills={"Armorer": 11})) is None
    after["skills"]["Blade"] += 1
    assert discovery._book_gain(before, after) is None


def test_journal_requires_lawful_target_and_continue_without_other_transfer(make_session, tmp_path):
    turns = _clicked_menu(make_session, 1011)
    activation, click, model = turns[-3:]
    for obs in (activation["before"], turns[1]["after"]):
        obs["crime_warning"] = False
        obs["target"].update(form_type=18, base="0x0002AABB")
    activation["model_obs"]["target"].update(type="ACTI", crime_warning=False)
    activation["after"]["menu_tiles"] = [
        dict(i=i, id=i + 1, n=n, s=s, v=1, tg=i < 2, x=25 + 200 * i, y=750, w=100, h=50)
        for i, (n, s) in enumerate([("button_0", "Leave"), ("button_1", "Continue"),
                                    ("qadd_quest_name", "Delivery"), ("qadd_quest_message", "Quest updated"),
                                    ("map_item_body", "I found the clue.")])
    ]
    click["before"] = activation["after"]
    click["after"]["possessions"]["items"] = []

    def find():
        return discovery._find(turns, 0, tmp_path, "journal_update")

    case = find()[0]
    assert case["turn"] == click["turn"] and case["quest_title"] == "Delivery"
    for obj, key, value in (
        (activation["before"], "crime_warning", True),
        (activation["before"]["target"], "form_type", 35),
        (click["after"]["possessions"], "items", [{"id": "0F", "count": 1}]),
        (activation["after"]["menu_tiles"][2], "s", ""),
        (model["action"], "option", 0),
        (click["result"]["delivered"], "mouse_dx", 0),
    ):
        original, obj[key] = obj[key], value
        assert not find()
        obj[key] = original


    settle = deepcopy(click)
    settle["action"]["kind"] = "resolve_cursor"
    settle["compiled"] = "turn 3\nframes 6\nstop_on_target 0\n0 mouse_move 1 1\nend\n"
    settle["result"].update(delivered={"mouse_dx": 1, "mouse_dy": 1}, stop_reason="completed")
    settle["after"] = deepcopy(settle["before"])
    settle["after"].update(seq=4, frame=112, delivered=settle["result"]["delivered"])
    click["before"] = settle["after"]
    click.update(turn=4, seq=4, compiled=click["compiled"].replace("turn 3", "turn 4"))
    click["after"]["seq"] = 5
    model["turn"] = 5
    model["result"]["skill_turns"] = [3, 4]
    turns.insert(3, settle)
    assert find()[0]["inputs"][2] == "293 mouse_move 1 1"
    settle["result"]["delivered"]["mouse_dx"] = 2
    assert not find()


def test_journal_requires_one_new_saved_entry_and_distinct_scenario_identity():
    from vibqa.play import investigation, quest_log

    prior = ((5, 20, 7), (4, 5, 0))
    old = quest_log.SavedJournal(prior, 5)
    step = (5, 30, 9)
    delta = discovery._journal_gain(old, quest_log.SavedJournal((step, *prior), 5))
    assert delta == dict(quest="00000005", stage=30, entry=9)
    for entries in (prior, (prior[0], *prior), (step,), (step, (3, 1, 2), *prior), ((0, 2, 1), *prior)):
        assert not discovery._journal_gain(old, quest_log.SavedJournal(entries, 5))
    assert not discovery._journal_gain(None, old)
    case = dict(kind="journal_update", source="00000001", target="00000002", **delta)
    for change in (dict(quest="00000006"), dict(stage=31), dict(entry=10)):
        other = {**case, **change}
        assert discovery.effect_key(case) != discovery.effect_key(other)
        assert investigation._name(case) != investigation._name(other)


def test_inventory_requires_full_item_counts_and_audited_menu_click(make_session, tmp_path):
    turns = _clicked_menu(make_session, 1008)
    click, model = turns[-2:]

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
