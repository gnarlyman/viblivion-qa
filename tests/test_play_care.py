"""Recovery drives real keys via the same step interface as combat."""

from types import SimpleNamespace

import pytest

from vibqa.play import care, protocol, skills, v3


def _effect(name="Restore Health", target="self"):
    return dict(effect=name, range=target, magnitude=8, duration=0, hostile=False, detrimental=False)


def _session(monkeypatch, *, hp=56, mp=80, potion=False, gain=8, confirm=True):
    s = SimpleNamespace(
        cur=dict(hp=hp, mp=mp, mode=1, nearby=[], pos=[0, 0, 0]),
        seq=0,
        peak_hp=80,
        opt=SimpleNamespace(width=640, height=480),
        log=[],
        pending=0,
        selected=False,
    )
    s.magic = SimpleNamespace(
        lookup=lambda label, potion: [_effect()] if label != "Fire" else [_effect("Fire Damage", "target")]
    )

    def step(tf, kind):
        s.log.append(kind)
        s.cur = {**s.cur, "frames_run": tf.frames}
        if kind in ("heal_inventory", "heal_magic"):
            s.cur.update(mode=2, menu=kind[5:])
        elif kind == "heal_tab":
            s.cur.update(mode=1, menu=None)
        elif kind == "heal_cast":
            assert s.selected and s.cur["mode"] == 1 and "0x2E" in tf.text()
            s.pending = gain
            s.cur["mp"] -= 19
        elif kind == "heal_settle" and s.pending:
            s.cur["hp"] += s.pending
            s.pending = 0
        s.seq += 1
        return s.cur

    def menu(raw, **kwargs):
        kind = raw.get("menu")
        options = []
        if kind == "inventory" and potion:
            options = [dict(i=0, label="Potion", category="Potions")]
        if kind == "magic":
            options = [
                dict(
                    i=i,
                    label=name,
                    category="Spells",
                    equipped=i == 1 and s.selected,
                    stats={"magicka_cost": 19},
                )
                for i, name in enumerate(["Fire", "Heal"])
            ]
        return dict(kind=kind, options=options + [dict(i=2, label="Other tab")]) if kind else None

    def click(session, option):
        if s.cur.get("menu") == "inventory":
            assert option == 0
            s.pending = 12
        else:
            assert option == 1
            s.selected = confirm
        step(protocol.TurnFile(s.seq, 10, False), "click")
        return dict(steps=1, frames=10)

    s.step = step
    monkeypatch.setattr(v3, "menu_of", menu)
    monkeypatch.setattr(skills, "menu_select", click)
    return s


def test_repeat_casts_are_measured_until_recovered(monkeypatch):
    s = _session(monkeypatch)
    result = care.heal(s)
    assert result["outcome"] == "restored"
    assert [use["hp"] for use in result["uses"]] == [[56, 64], [64, 72], [72, 80]]
    assert s.log.count("heal_cast") == 3 and result["steps"] == len(s.log)
    assert result["spell"]["effects"] == [_effect()]
    assert care.heal(s)["steps"] == 0


def test_potion_before_magic_then_only_cover_the_remaining_injury(monkeypatch):
    s = _session(monkeypatch, hp=60, potion=True)
    result = care.heal(s)
    assert result["outcome"] == "restored"
    assert [use["name"] for use in result["uses"]] == ["Potion", "Heal"]
    s = _session(monkeypatch, hp=68, potion=True)
    assert care.heal(s)["outcome"] == "restored" and "heal_magic" not in s.log


@pytest.mark.parametrize(
    ("options", "expected", "casts"),
    [
        (dict(mp=20), "low_magicka", 1),
        (dict(gain=0), "no_gain", 1),
        (dict(confirm=False), "no_confirmed_spell", 0),
        (dict(hp=0), "interrupted", 0),
        (dict(hp=1, gain=1, mp=999), "cast_limit", care.MAX_CASTS),
    ],
)
def test_stop_conditions(monkeypatch, options, expected, casts):
    s = _session(monkeypatch, **options)
    assert care.heal(s)["outcome"] == expected and s.log.count("heal_cast") == casts


def test_stop_on_new_danger_and_do_not_click_a_different_menu(monkeypatch):
    for kind, change in [
        ("heal_cast", dict(body={"swimming": 1})),
        ("heal_inventory", dict(menu="dialogue")),
    ]:
        s = _session(monkeypatch)
        step = s.step

        def interrupt(tf, name, step=step, kind=kind, change=change):
            raw = step(tf, name)
            if name == kind:
                raw.update(change)
            return raw

        s.step = interrupt
        assert care.heal(s)["outcome"] in {"interrupted", "unsafe"}
        assert s.log[-1] == kind


def test_unknown_mixed_and_touch_effects_never_automatically_used(monkeypatch):
    for effects in [
        [],
        [dict(_effect(), detrimental=True)],
        [dict(_effect(), hostile=True)],
        [_effect(target="touch")],
        [_effect(), _effect("Damage Health")],
    ]:
        s = _session(monkeypatch, potion=True)
        s.magic.lookup = lambda *a, effects=effects, **kw: effects
        assert care.heal(s)["outcome"] == "no_confirmed_spell"
        assert "click" not in s.log


def test_attack_only_recovers_after_a_safe_kill(monkeypatch):
    s = _session(monkeypatch)
    foe = dict(ref="10", ft=36, dead=0, hostile=1, pos=[100, 0, 0])
    for outcome, enemies, should_heal in [
        ("lost", [], False),
        ("killed", [foe], False),
        ("killed", [], True),
    ]:
        monkeypatch.setattr(
            skills, "attack", lambda *_args, outcome=outcome: dict(outcome=outcome, frames=20, steps=1)
        )
        s.cur["nearby"] = enemies
        result = care.attack(s, "00000010")
        assert result["outcome"] == outcome
        assert ("care" in result) == should_heal
        assert result["steps"] == 1 + len(s.log)
    assert result["care"]["hp_after"] == 80


def test_heal_is_only_for_new_game_and_outside_menus():
    reply = dict(action={"type": "heal"}, why="injured")
    assert v3.validate_reply_v3(reply, clean=True)["action"] == reply["action"]
    for options in [{}, {"clean": True, "menu_kind": "magic"}]:
        with pytest.raises(protocol.ActionError):
            v3.validate_reply_v3(reply, **options)


def test_live_max_and_missing_potions_avoid_unneeded_inventory(monkeypatch):
    s = _session(monkeypatch)
    s.cur["possessions"] = dict(max_hp=64, items=[], items_complete=True)
    assert care.heal(s)["outcome"] == "restored"
    assert "heal_inventory" not in s.log and s.log.count("heal_cast") == 1


def test_repeat_cast_waits_after_health_change(monkeypatch):
    s = _session(monkeypatch)
    care.heal(s)
    casts = [i for i, kind in enumerate(s.log) if kind == "heal_cast"]
    assert s.log[casts[0] + 1 : casts[1]] == ["heal_settle", "heal_recover"]


def test_timed_healing_effect_delays_recasting_but_other_effects_do_not(monkeypatch):
    s = _session(monkeypatch)
    effect = dict(code="REHE", active=True, state="timed", remaining_s=2)
    s.cur["possessions"] = {"effects": [effect]}
    assert care.heal(s)["outcome"] == "effect_active" and not s.log
    effect["code"] = "CHML"
    assert care.heal(s)["outcome"] == "restored"
