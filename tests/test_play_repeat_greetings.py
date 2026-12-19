from copy import deepcopy

import pytest

from vibqa.play import belongings
from vibqa.play.progress import Progress, greeting_gold

_REPLY = "I can't stop to talk now. I've got to go meet my brother!"
_PERSON = dict(ref="0002B735", type="NPC_", name="Guilbert Jemane", dead=False, hostile=False)
_CELL = "00000804"


def _record(turn, *, person=_PERSON, line=_REPLY, menu=False, cell=_CELL):
    delivered = dict(key_down=1, key_up=0, mouse_dx=0, mouse_dy=0, btn_down=0, btn_up=0, forced_release=1)
    start = dict(
        seq=turn, frame=300 + 30 * turn, mode=1, top_menu=0, cell_id=f"0x{cell}",
        target=dict(ref=f"0x{person['ref']}", form_type=35),
        valid=dict.fromkeys(("player", "cell", "im", "target"), True),
        active_quest="000000AA", active_quest_stage=10,
    )
    end = dict(start, seq=turn + 1, frame=start["frame"] + 25, mode=2, top_menu=1009,
               delivered=delivered, frames_run=1, target=None)
    options = None
    if menu:
        options = dict(kind="dialogue", text=[person["name"]], options=[dict(i=0, label="Goodbye")])
    return dict(
        actor="model", phase="play", seq=turn, model_turn=turn, frame=f"frames/t{turn + 1:04d}.png",
        action=dict(type="activate"), before=start, after=end,
        compiled=f"turn {turn}\nframes 180\nstop_on_target 0\n0 key_down 0x39\n3 key_up 0x39\nend\n",
        result=dict(stop_reason="menu_opened", frames_run=1, delivered=delivered,
                    dialogue=dict(lines=[line], outcome="options" if menu else "closed")),
        model_obs=dict(mode="game", cell=cell, target=dict(person)),
        model_obs_after=dict(mode="menu" if menu else "game", cell=cell, target=dict(person),
                             heard=[line], menu=options, stop_reason="menu_opened"),
    )


def _read(progress, **changes):
    view = dict(mode="game", cell=_CELL, target=dict(_PERSON), **changes)
    progress.annotate_searches(view)
    return view.get("repeated_greeting")


def test_payment_during_an_opening_line_survives_a_listen_and_requests_a_quiet_save():
    p = Progress()
    rec = _record(3, line="Please help.")
    for key, count in (("before", 54), ("after", 104)):
        rec[key]["possessions"] = dict(items_complete=True, items=[dict(id="0000000F", count=count)])
    receipt = greeting_gold(rec)
    assert receipt["delta"] == 50 and receipt["count"] == 104
    assert belongings.progress_event(dict(inventory_change=dict(items=[receipt]))) == "gold_received"
    p.remember_visit(rec)
    later = dict(_record(4), action=dict(type="listen"))
    p.remember_visit(later)
    view = dict(mode="game")
    p.annotate_searches(view)
    assert view["recent_greeting_gold"] == dict(speaker=_PERSON["name"], change=50, balance_then=104)
    for _ in range(12):
        p.remember_visit(later)
    view = dict(mode="game")
    p.annotate_searches(view)
    assert "recent_greeting_gold" not in view
    assert not greeting_gold(later)
    for override in (dict(top_menu=1008), dict(delivered={}), dict(possessions=rec["before"]["possessions"]),
                     dict(possessions=dict(rec["after"]["possessions"], items_complete=False))):
        assert not greeting_gold(dict(rec, after={**rec["after"], **override}))


def test_repeat_is_advisory_in_live_and_replayed_visits():
    live, replayed = Progress(), Progress()
    other = dict(_PERSON, ref="000234C7", name="Reynald Jemane")
    rows = [_record(0), _record(1, person=other, menu=True), _record(2), _record(3)]
    for rec in rows[:-1]:
        live.observe(deepcopy(rec))
        replayed.remember_visit(deepcopy(rec))
    assert _read(live) is None and _read(replayed) is None
    live.observe(deepcopy(rows[-1]))
    replayed.remember_visit(deepcopy(rows[-1]))
    advisory = _read(live)
    assert advisory == _read(replayed)
    assert advisory["ref"] == _PERSON["ref"] and advisory["reply"] == _REPLY and advisory["attempts"] == 3
    assert live.alert is None and live.stalled is False
    assert not replayed.contacts or all(c["key"][1] != _PERSON["ref"] for c in replayed.contacts)


@pytest.mark.parametrize("control", [
    "ambient", "wrong_ref", "dead", "human", "missing_input", "not_closed", "multi",
])
def test_only_attributed_short_closed_greetings_count(control):
    progress = Progress()
    for turn in range(3):
        row = _record(turn)
        if control == "ambient":
            row["model_obs_after"]["heard"] = ["A nearby person says hello."]
        elif control == "wrong_ref":
            row["before"]["target"]["ref"] = "0x000234C7"
        elif control == "dead":
            row["model_obs"]["target"]["dead"] = True
        elif control == "human":
            row["actor"] = "human"
        elif control == "missing_input":
            row["result"]["delivered"]["key_down"] = 0
        elif control == "not_closed":
            row["result"]["dialogue"]["outcome"] = "quiet"
        else:
            row["result"]["dialogue"]["lines"].append("Another line.")
        progress.remember_visit(row)
    assert _read(progress) is None


@pytest.mark.parametrize("control", [
    "different_line", "opened_menu", "new_quest", "stage", "left_cell", "hostile",
])
def test_real_changes_clear_matched_replies(control):
    progress = Progress()
    for index in range(3):
        progress.remember_visit(_record(index))
    assert _read(progress)
    change = _record(3)
    if control == "different_line":
        change = _record(3, line="What can I do for you?")
    elif control == "opened_menu":
        change = _record(3, menu=True)
    elif control == "new_quest":
        change["after"]["hud_since"] = ["Quest updated: Another job"]
    elif control == "stage":
        change["after"]["active_quest_stage"] += 1
    elif control == "left_cell":
        change = _record(3, cell="00000805")
    else:
        change["model_obs_after"]["target"]["hostile"] = True
        change["action"] = dict(type="listen")
    progress.remember_visit(change)
    assert _read(progress) is None


def test_only_nearby_in_game_and_expires_after_other_decisions():
    progress = Progress()
    for turn in range(3):
        progress.remember_visit(_record(turn))
    outside = dict(mode="game", cell=_CELL, nearby=[dict(_PERSON, dist=2000)])
    inside = dict(mode="game", cell=_CELL, nearby=[dict(_PERSON, dist=150)])
    menu = dict(inside, mode="menu")
    for view in (outside, menu, inside):
        progress.annotate_searches(view)
    assert "repeated_greeting" not in outside and "repeated_greeting" not in menu
    assert inside["repeated_greeting"]["attempts"] == 3
    for turn in range(3, 28):
        row = _record(turn)
        row["action"] = dict(type="survey")
        progress.remember_visit(row)
    assert _read(progress) is None
