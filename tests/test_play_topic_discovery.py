"""One topic and observed journal notice, with no extra physical decisions through closure."""

from copy import deepcopy

import pytest

from vibqa.play import topic_discovery as T


def _fixture(monkeypatch, *, settled=False):
    no = dict(T.D._NO_INPUT)
    base = dict(seq=0, frame=0, world_frame=0, mode=1, top_menu=0, fade_lock=0,
                cell_id="0x00000001", pos=[1, 2, 3], rot=[0, 0], target={},
                valid=dict(player=True, cell=True, im=True, target=True),
                possessions=dict(items_complete=True, items=[dict(id="0000000F", count=10)]),
                cursor=[320, 240], hud=[], hud_since=[])

    def physical(before, actor, phase, action, events, frames=30):
        after = deepcopy(before)
        after.update(seq=before["seq"] + 1, frame=before["frame"] + frames,
                     world_frame=before["world_frame"] + frames, frames_run=frames)
        delivered = dict(no)
        if "key_down" in events:
            delivered.update(key_down=1, key_up=1)
        if "mouse_button" in events:
            delivered.update(btn_down=1, btn_up=1, mouse_dx=-220, mouse_dy=-140)
        after["delivered"] = delivered
        return dict(actor=actor, phase=phase, action=action, before=before, after=after,
                    seq=before["seq"], compiled=f"turn {before['seq']}\nframes {frames}\nstop_on_target 0\n"
                    + events + "end\n", result=dict(delivered=delivered, frames_run=frames,
                                                   stop_reason="completed"))

    save = physical(base, "harness", "checkpoint", dict(type="press", key="quicksave"),
                    "0 key_down 0x3F\n3 key_up 0x3F\n")
    save["after"]["target"] = {"form_type": 35, "ref": "00000002"}
    rows = [save]
    if settled:
        rows.append(physical(save["after"], "harness", "checkpoint", dict(type="wait"), ""))
    activation = physical(rows[-1]["after"], "model", "play", dict(type="activate"),
                          "0 key_down 0x39\n3 key_up 0x39\n", 44)
    activation["after"].update(mode=2, top_menu=1009)
    activation["after"]["menu_tiles"] = [dict(
        i=i, p=-1, n=f"topic{i}", id=i + 1, v=1, tg=1, a=255,
        x=x * 2 - 40, y=y * 2 - 20, w=80, h=40, s=label,
    ) for i, (label, x, y) in enumerate((("A quest topic", 100, 100), ("Goodbye", 200, 200)))]
    greeting = physical(activation["after"], "skill", "dialogue", dict(type="skill_step", kind="dialogue"),
                        "", 121)
    click = physical(greeting["after"], "skill", "menu_select", dict(type="skill_step", kind="click"),
                     "0 mouse_move -220 -140\n4 mouse_button 0 down\n7 mouse_button 0 up\n", 39)
    decision = dict(actor="model", phase="play", seq=None, action=dict(type="menu_select", option=0),
                    before=click["before"], after=click["after"], model_turn=13,
                    result=dict(skill_turns=[len(rows) + 2] * 2, stop_reason="clicked"))
    closure = physical(click["after"], "skill", "dialogue", dict(type="skill_step", kind="dialogue"),
                       "", 121)
    closure["after"].update(mode=1, top_menu=0, hud_since=["Quest updated: A quest"])
    rows.extend([activation, greeting, click, decision, closure])
    for i, row in enumerate(rows):
        row["turn"] = i
    monkeypatch.setattr(T.D, "_activated_menu", lambda *args: dict(
        kind="dialogue", source="00000001", target="00000002",
        inputs=["0 key_down 0x39", "3 key_up 0x39"],
    ))
    return rows


def test_discovery_checks_the_original_checkpoint_and_tracks_topic_as_a_journal_update(monkeypatch, tmp_path):
    rows = _fixture(monkeypatch, settled=True)
    case, last, _ = T.D._find(rows, 0, tmp_path, "journal_update")
    assert last == 1 and case["topic"] == "A quest topic"


def test_post_dialogue_departure_rejects_another_action_or_inventory_change(monkeypatch):
    rows = _fixture(monkeypatch)
    before = rows[-1]["after"]
    after = dict(before, seq=before["seq"] + 1, frame=before["frame"] + 10,
                 frames_run=10, delivered=dict(T.D._NO_INPUT, key_down=1, key_up=1))
    step = dict(seq=before["seq"], before=before, after=after, phase="follow",
                result=dict(delivered=after["delivered"], frames_run=10),
                compiled=f"turn {before['seq']}\nframes 10\nstop_on_target 0\n"
                         "0 key_down 0x11\n5 key_up 0x11\nend\n")
    trace = [rows[-1], step, dict(before=after)]
    assert T.D._topic_departure(trace, 0, 2)
    step["compiled"] = step["compiled"].replace("0x11", "0x39")
    assert not T.D._topic_departure(trace, 0, 2)
    step["compiled"] = step["compiled"].replace("0x39", "0x11")
    after["possessions"] = dict(items_complete=True, items=[])
    assert not T.D._topic_departure(trace, 0, 2)


def test_extracts_raw_offsets_and_closure_without_subsequent_movement(monkeypatch, tmp_path):
    rows = _fixture(monkeypatch)
    found = T.extract(rows, 0, tmp_path)
    assert found["topic"] == "A quest topic" and found["quest_title"] == "A quest"
    assert found["inputs"][2:] == ["165 mouse_move -220 -140", "169 mouse_button 0 down",
                                    "172 mouse_button 0 up"]
    assert found["settle_frames"] == 325
    assert found["turn"] == 5 and found["seq"] == 4 and found["model_turn"] == 13
    assert found["goodbye_move"] == [-120, -40]


@pytest.mark.parametrize("fault", ["cursor", "movement", "input", "inventory", "notice", "duplicate_notice",
                                    "goodbye_missing", "goodbye_offscreen", "goodbye_near", "no_npc"])
def test_unsafe_or_unverified_sources_rejected(monkeypatch, tmp_path, fault):
    rows = _fixture(monkeypatch)
    if fault == "cursor":
        rows[3]["before"]["cursor"][0] += 10
    elif fault == "movement":
        rows[1]["before"]["pos"][0] += 2
    elif fault == "input":
        rows[5]["compiled"] = rows[5]["compiled"].replace("end\n", "0 key_down 0x11\nend\n")
    elif fault == "inventory":
        rows[5]["after"]["possessions"]["items"][0]["count"] += 1
    elif fault == "notice":
        rows[5]["after"]["hud_since"] = []
    elif fault == "duplicate_notice":
        rows[5]["after"]["hud_since"].append("Quest updated: Another quest")
    elif fault.startswith("goodbye"):
        tile = rows[3]["before"]["menu_tiles"][1]
        if fault == "goodbye_missing":
            tile["v"] = 0
        elif fault == "goodbye_offscreen":
            tile["x"] = 2000
        else:
            tile.update(x=160, y=180)
    else:
        monkeypatch.setattr(T.D, "_activated_menu", lambda *args: None)
    assert T.extract(rows, 0, tmp_path) is None
