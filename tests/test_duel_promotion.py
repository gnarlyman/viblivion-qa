"""A tactical duel can acknowledge a visible skill promotion and keep fighting."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import duel

REF = "FF002078"


def _game(act=duel.ACT_ATTACK, *, dead=False, fading=False):
    return {
        "mode": 1, "fade_lock": int(fading), "stop_reason": "menu_closed" if fading else "completed",
        "cell_id": "0x0001D0C8", "pos": [0.0, 0.0, 0.0], "rot": [0.0, math.pi / 2],
        "hp": 100.0, "body": {"weapon_out": 1, "act": duel.ACT_NONE}, "frames_run": 3,
        "nearby": [{
            "ref": REF, "base": "00000007", "ft": 35, "pos": [100.0, 0.0, 0.0],
            "yaw": -math.pi / 2, "act": act, "hp": 0.0 if dead else 50.0, "hp_base": 80.0,
            "hostile": 1, "dead": int(dead),
        }],
    }


def _promotion():
    # Tile names, IDs, hierarchy, and geometry from sig_p17/turns.jsonl turn 2501 `after`.
    return {
        **_game(duel.ACT_RECOIL), "mode": 2, "stop_reason": "menu_opened", "top_menu": 1011,
        "menu_class": 1011, "menu_tiles_ok": 1, "cursor": [320.0, 240.0],
        "menu_tiles": [
            {"i": 0, "p": -1, "n": "skillperk_ok_button", "id": 1, "x": 731.5, "y": 651.0,
             "w": 109.0, "h": 44.0, "v": 1, "tg": 1, "a": 256},
            {"i": 1, "p": 0, "n": "button_short_text", "id": -1, "x": 782.0, "y": 651.0,
             "w": 40.0, "h": 38.0, "v": 1, "tg": 0, "a": 255, "s": "Ok"},
            {"i": 2, "p": -1, "n": "skillperk_description", "id": -1, "x": 576.0, "y": 265.0,
             "w": 392.0, "h": 262.0, "v": 1, "tg": 0, "a": 255,
             "s": "You are now a Journeyman of Restoration and can cast Journeyman level Restoration spells."
            },
        ],
    }


class _Session:
    new_game = True
    opt = SimpleNamespace(width=640, height=480)

    def __init__(self, *observations):
        self.cur = _game()
        self.seq = 0
        self.turns = []
        self.observations = iter(observations)

    def step(self, turn, kind):
        assert turn.seq == self.seq
        self.turns.append(turn)
        self.seq += 1
        self.cur = next(self.observations, None)
        assert self.cur is not None, f"Unexpected extra step {kind}"
        return self.cur


@pytest.fixture(autouse=True)
def _enable_promotion_resume(monkeypatch):
    monkeypatch.setattr(duel, "RESUME_PROMOTION", True)
    monkeypatch.setattr(duel, "EVADE", "block")


def _primary_presses(turn):
    return sum(line.endswith("mouse_button 0 down") for line in turn.lines)


@pytest.mark.parametrize("reason", ["menu_opened", "completed"])
def test_duel_closes_promotion_once_and_waits_for_fresh_combat_state(reason):
    """"completed": the notice came up with the last frame of the step (AI-749, rt_shara_60)."""
    faded = _game(duel.ACT_RECOIL, fading=True)
    killed = _game(dead=True)
    session = _Session({**_promotion(), "stop_reason": reason}, faded, _game(), killed, killed)

    result = duel.duel(session, REF)

    assert result["outcome"] == "killed"
    first_guard, click, settle, next_guard, cleanup = session.turns
    assert "0 mouse_button 1 down" in first_guard.lines
    assert click.lines[0] == "0 mouse_button 1 up"
    assert not settle.lines
    # The menu and fade showed a foe in recoil. With control back the foe is attacking again.
    assert "0 mouse_button 1 down" in next_guard.lines
    assert "0 mouse_button 1 up" in cleanup.lines
    assert [_primary_presses(turn) for turn in session.turns] == [0, 1, 0, 0, 0]


def test_duel_yields_if_the_single_click_does_not_close_the_promotion():
    session = _Session(_promotion(), _promotion())

    assert duel.duel(session, REF)["outcome"] == "menu_opened"
    assert [_primary_presses(turn) for turn in session.turns] == [0, 1]


@pytest.mark.parametrize("variant", ["quest", "transparent", "ambiguous", "disabled"])
def test_duel_yields_without_clicking_other_or_unconfirmed_menus(variant, monkeypatch):
    promotion = _promotion()
    button, label, description = promotion["menu_tiles"]
    if variant == "quest":
        button["n"] = "qadd_ok_button"
        description.update(n="qadd_quest_message", s="Quest updated")
    elif variant == "transparent":
        description["a"] = 0
    elif variant == "ambiguous":
        # The menu parser deduplicates identical labels at the same height.
        promotion["menu_tiles"] += [
            {**button, "i": 3, "id": 2, "x": 931.5},
            {**label, "i": 4, "p": 3, "x": 982.0},
        ]
    else:
        monkeypatch.setattr(duel, "RESUME_PROMOTION", False)
    session = _Session(promotion)

    assert duel.duel(session, REF)["outcome"] == "menu_opened"
    assert [_primary_presses(turn) for turn in session.turns] == [0]


@pytest.mark.parametrize("death_sample", ["notice", "after_click"])
def test_duel_keeps_confirmed_secondary_kills_during_promotion(death_sample):
    other = "FF002079"
    notice = _promotion()
    killed = _game(dead=True)
    death = notice if death_sample == "notice" else killed
    death["nearby"].append({**death["nearby"][0], "ref": other, "hp": 0.0, "dead": 1})
    session = _Session(notice, killed)
    session.cur["nearby"].append({**session.cur["nearby"][0], "ref": other, "pos": [400.0, 0.0, 0.0]})

    result = duel.duel(session, REF)

    assert result["outcome"] == "killed"
    assert result["also_killed"] == [other]


def test_duel_does_not_resume_combat_if_player_dies_during_dismissal(monkeypatch):
    monkeypatch.setattr(duel, "PROJECT", True)
    monkeypatch.setattr(duel, "finish_margin", lambda *args: 100.0)
    session = _Session(_promotion(), {**_game(), "hp": 0.0})

    result = duel.duel(session, REF)

    assert result["outcome"] == "hp_low"
    assert result["exchange"]["player_hp"] == [100.0, 0.0]
    assert [_primary_presses(turn) for turn in session.turns] == [0, 1]


def test_promotion_credits_the_heal_once_and_preserves_cooldown(monkeypatch):
    monkeypatch.setattr(duel, "MEND", True)
    monkeypatch.setattr(duel, "MEND_URGENT", 0.5)
    sid = "00000123"
    start = _game(duel.ACT_BLOCK)
    start.update(hp=50.0, mp=80.0, possessions={
        "max_hp": 176, "spells": [{"id": sid}], "selected_spell": sid,
    })
    heal = {
        "kind": "spell", "name": "Heal Minor Wounds",
        "effects": [{"effect": "Restore Health", "range": "self", "magnitude": 8,
                     "hostile": False, "detrimental": False}],
    }
    promoted = {**_promotion(), "hp": 57.0, "mp": 69.0}
    # Still hurt and safe to cast again. The first cast's cooldown must survive the interruption.
    resumed = {**_game(duel.ACT_BLOCK), "hp": 54.0, "mp": 69.0}
    killed = _game(dead=True)
    session = _Session(promoted, resumed, killed, killed)
    session.cur = start
    session.magic = SimpleNamespace(describe=lambda _: heal)
    result = duel.duel(session, REF)
    assert result["outcome"] == "killed"
    assert result["mends"] == [1, 1]
    cast = f"key_down 0x{duel.P.KEY_DIK['cast']:02X}"
    assert sum(line.endswith(cast) for turn in session.turns for line in turn.lines) == 1


@pytest.mark.parametrize(("lab", "enabled"), [(False, True), (True, False), (True, True)])
def test_only_survival_lab_suppresses_between_fight_healing(monkeypatch, lab, enabled):
    from vibqa.play import care

    session = SimpleNamespace(opt=SimpleNamespace(lab=lab), peak_hp=176, cur={"hp": 40.0})
    monkeypatch.setattr(care, "SURVIVAL_LAB", enabled)
    monkeypatch.setattr(duel, "pull", lambda *_: None)
    monkeypatch.setattr(duel, "duel", lambda *_: {"outcome": "killed", "steps": 1, "frames": 4})
    monkeypatch.setattr(care, "risk", lambda _: False)
    monkeypatch.setattr(care, "heal", lambda _, **_more: {"outcome": "healed", "steps": 1, "frames": 6})
    result = care.attack(session, REF, style="duel")
    assert ("care" in result) == (not (lab and enabled))

@pytest.mark.parametrize("followup", ["same", "quest", "unresolved", "another_skill"])
def test_first_menu_after_load_rechecks_the_notice_before_clicking(followup):
    zero = {**_promotion(), "cursor": [0.0, 0.0]}
    resolved = _promotion()
    if followup == "quest":
        resolved["menu_tiles"][2]["n"] = "qadd_quest_message"
    elif followup == "unresolved":
        resolved["cursor"] = [0.0, 0.0]
    elif followup == "another_skill":
        resolved["menu_tiles"][2]["s"] = "Your Block skill has increased."
    session = _Session(zero, resolved, _game(dead=True))
    result = duel.duel(session, REF)
    assert session.turns[1].lines == ["0 mouse_button 1 up", "0 mouse_move 1 1"]
    assert sum(map(_primary_presses, session.turns)) == (1 if followup == "same" else 0)
    assert result["outcome"] == ("killed" if followup == "same" else "menu_opened")
