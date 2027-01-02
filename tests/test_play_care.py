"""Recovery drives real keys via the same step interface as combat."""

from types import SimpleNamespace

import pytest

from vibqa.play import care, judge, protocol, skills, v3
from vibqa.play.ui.memory import ui_memory
from vibqa.rt_play import pilot


def _effect(name="Restore Health", target="self"):
    return dict(effect=name, range=target, magnitude=8, duration=0, hostile=False, detrimental=False)


def test_a_dead_player_does_not_try_an_escape_during_the_death_animation(monkeypatch):
    from vibqa.play import duel

    s = SimpleNamespace(cur=dict(hp=0, mode=1))
    monkeypatch.setattr(duel, "pull", lambda *a: None)
    monkeypatch.setattr(duel, "duel", lambda *a: dict(outcome="hp_low", door="0001D0E3"))
    monkeypatch.setattr(duel, "escape", lambda *a: pytest.fail("moved after death"))
    assert care.attack(s, "FF002118", style="duel")["outcome"] == "hp_low"


def test_field_repair_is_opt_in_and_delayed_until_quiet_after_five_kills(monkeypatch):
    from vibqa.play import chores

    obs = dict(mode=1, pos=[0, 0, 0], cell_id="A", nearby_ok=1, hp=176, nearby=[])
    obs["possessions"] = dict(max_hp=176, items_complete=True, items=[dict(id="0000000C", count=20)])
    s = SimpleNamespace(goal={"id": "kvatch_sigil"}, cur=obs, turns=[],
                        pursuit=SimpleNamespace(pending=lambda o: False))
    calls = []

    outcomes = ["hammer_unavailable", "complete"]

    def mend_worn(session):
        calls.append(session.cur["hp"])
        return dict(outcome=outcomes.pop(0), steps=8, frames=42, repairs=[])

    monkeypatch.setattr(chores, "mend_worn", mend_worn)
    result = dict(outcome="killed", steps=3, frames=9)
    monkeypatch.delenv("VIBQA_DUEL_REPAIR", raising=False)
    care._check_equipment(s, result, "A")
    assert not ui_memory(s).kills_since_inspection
    monkeypatch.setenv("VIBQA_DUEL_REPAIR", "1")
    for _ in range(4):
        care._check_equipment(s, result, "A")
    obs["nearby"] = [dict(hostile=1, pos=[0, 1750, 0], dead=0, los=0)]
    care._check_equipment(s, result, "A")
    obs["nearby"][0].update(los=1, pos=[0, 2500, 0])
    care._check_equipment(s, result, "A")
    obs.update(nearby=[], hp=159)
    care._check_equipment(s, result, "A")
    obs.update(hp=176)
    care._check_equipment(s, result, "B")
    assert not calls
    care._check_equipment(s, result, "A")
    # The game refused, with an enemy about: due again after the next kill, not after five more.
    assert calls == [176] and ui_memory(s).kills_since_inspection >= 5
    care._check_equipment(s, result, "A")
    assert calls == [176, 176] and ui_memory(s).kills_since_inspection == 0
    assert result["steps"] == 19 and result["frames"] == 93


def test_power_at_last_save_is_not_offered_again_and_does_not_hide_other_spells():
    from vibqa.play import belongings

    effect = dict(_effect("Charm", "target"), code="CHRM", area=0, duration=20)
    power = dict(kind="power", name="Voice", effects=[effect])
    spell = dict(power, kind="spell", name="Kind Words")
    fid = "00012345"
    saved = {"recharging_powers": [fid]}
    magic = SimpleNamespace(describe=lambda key: power if key == fid else spell)
    book = dict(spells=[dict(id=fid, selected=True)], selected_spell=fid, spells_complete=True)
    npc = dict(ref="00011111", type="NPC_", dead=False, hostile=False, repeated_topic={"count": 2})

    def hint(stats):
        view = dict(mode="game", target=npc)
        care.annotate_charm(view, book, magic, stats)
        return view["known_charm"]

    assert "action" in hint({})
    assert hint(saved)["recharging_at_last_save"] and "action" not in hint(saved)
    book["spells"].append(dict(id="00022345", selected=False))
    assert hint(saved)["name"] == "Kind Words"
    assert hint(saved)["action"] == {"type": "charm", "ref": npc["ref"]}
    session = SimpleNamespace(magic=magic, saved_stats=saved)
    rows = list(belongings._rows(session, book, True))
    assert rows[0]["recharging_at_last_save"]
    assert "recharging_at_last_save" not in rows[1]
    assert hint({})["name"] == "Voice"


def test_a_charm_scroll_does_when_no_spell_can():
    # AI-486: life_01_038 had four scrolls for Soris Arenim, and `charm` was "unavailable" three times.
    def charm(kind, name, magnitude):
        effect = dict(_effect("Charm", "target"), code="CHRM", area=0, duration=20, magnitude=magnitude)
        return dict(kind=kind, name=name, effects=[effect])

    known = {"000150B9": charm("scroll", "Beguile", 30), "00084AEF": charm("scroll", "Alluring Gaze", 12),
             "00012345": charm("power", "Voice", 50), "0001AAAA": dict(kind="book", name="A Book")}
    magic = SimpleNamespace(describe=lambda fid: known.get(fid, {}))
    book = dict(spells=[], spells_complete=True, items_complete=True,
                items=[dict(id=i, ft=21, count=n)
                       for i, n in (("0001AAAA", 1), ("00084AEF", 1), ("000150B9", 4))])
    assert care._known_charm(book, magic) == {"id": "000150B9", "name": "Beguile", "kind": "scroll",
                                              "range": "target", "magnitude": 30, "seconds": 20, "count": 4}
    book["spells"] = [dict(id="00012345", selected=False)]
    assert care._known_charm(book, magic)["name"] == "Voice"  # what costs nothing comes first
    assert care._known_charm(book, magic, {"recharging_powers": ["00012345"]})["name"] == "Beguile"
    assert care._known_charm({**book, "items_complete": False}, magic, {"recharging_powers": ["00012345"]})[
        "recharging_at_last_save"]


def test_disposition_help_requires_a_known_single_safe_charm_and_a_relevant_exchange():
    effect = dict(_effect("Charm", "target"), code="CHRM", area=0, duration=20)
    spell = dict(kind="power", name="Calming Words", effects=[effect])
    magic = SimpleNamespace(describe=lambda fid: spell if fid == "00012345" else {})
    book = dict(spells=[dict(id="00012345")], spells_complete=True)

    def hint(**offer):
        view = dict(mode="menu", menu=dict(kind="persuasion", persuasion=offer))
        care.annotate_charm(view, book, magic)
        return view.get("known_charm")

    assert not hint(free_round=True)
    assert hint(free_round=False)["name"] == "Calming Words"
    assert hint(free_round=True, same_reply_after_gain={"topic": "Work"})["seconds"] == 20
    for changed in [
        {"hostile": True}, {"detrimental": True}, {"code": "REHE"}, {"area": 5},
        {"duration": 0}, {"range": "self"}, {"magnitude": None},
    ]:
        spell["effects"] = [dict(effect, **changed)]
        assert not hint(free_round=False)
    spell["effects"] = [effect, effect]
    assert not hint(free_round=False)
    spell.update(kind="ability", effects=[effect])
    assert not hint(free_round=False)
    spell.update(kind="spell")
    view = dict(mode="menu", menu=dict(kind="dialogue", persuasion_option={"option": 2}))
    care.annotate_charm(view, book, magic)
    assert view["known_charm"]["magnitude"] == 8
    speaker = dict(type="NPC_", ref="0000ABCD", dead=False, hostile=False, repeated_topic={"topic": "Work"})
    book.update(selected_spell="00012345")
    book["spells"][0]["selected"] = True
    view = dict(mode="game", target=speaker)
    care.annotate_charm(view, book, magic)
    assert view["known_charm"]["selected"] is True
    assert view["known_charm"]["action"] == {"type": "charm", "ref": "0000ABCD"}
    for change in (dict(dead=True), dict(hostile=True), dict(repeated_topic=None)):
        view = dict(mode="game", target=dict(speaker, **change))
        care.annotate_charm(view, book, magic)
        assert "known_charm" not in view
    book["spells_complete"] = False
    assert not hint(free_round=False)
    book.update(spells_complete=True, spells=[dict(id="00054321")])
    assert not hint(free_round=False)


@pytest.mark.parametrize("case", [
    "attempt", "spent", "hostile", "wrong", "dead", "lost", "cost", "changed", "motion", "walks",
    "sideways", "leaving", "aside", "fades", "dark",
])
def test_charm_checks_selection_and_the_same_speaker_after_closing_magic(monkeypatch, case):
    from vibqa.play import session

    ref, fid = "0000ABCD", "00012345"
    action = {"type": "charm", "ref": ref}
    reply = dict(action=action, why="Try Charm.")
    assert v3.validate_reply_v3(reply, clean=True, nearby_refs={ref})["action"] == action
    with pytest.raises(protocol.ActionError):
        v3.validate_reply_v3(reply, clean=True, nearby_refs=set())
    with pytest.raises(protocol.ActionError):
        v3.validate_reply_v3(reply, clean=False, nearby_refs={ref})
    power = dict(kind="power", name="Calming Words", effects=[
        dict(_effect("Charm", "target"), code="CHRM", area=0, duration=20),
    ])
    npc = dict(ref=ref, pos=[0, 40, 0], ft=35, dead=int(case == "dead"), hostile=int(case == "hostile"))
    raw = dict(
        mode=1, hp=80, mp=40, pos=[0, 0, 0], rot=[0, 0], cell_id="01", nearby_ok=1, nearby=[npc],
        valid=dict(target=True, player=True, cell=True, im=True),
        target=dict(form_type=35, ref="00123456" if case == "wrong" else ref),
        possessions=dict(spells_complete=True, spells=[dict(id=fid, selected=False)]),
    )
    s = SimpleNamespace(cur=raw, seq=0, peak_hp=80, magic=SimpleNamespace(describe=lambda _: power))
    row = dict(i=1, label="Calming Words", stats=dict(
        magicka_cost={"cost": 60, "spent": 20}.get(case, 0)))
    keys, aims = [], []

    def face(turn, purpose):
        assert purpose == "charm_aim"
        if case == "motion" or case == "walks" and not aims:
            npc["pos"] = [0, npc["pos"][1] + 20, 0]
        aims.append(turn)
        # batch1_knight_196 t1603: the fade of the closed menu began only now, and three Charms ended here.
        s.cur = dict(s.cur, rot=[0.88, 1 if case == "sideways" else 0], frames_run=5,
                     fade_lock=int(case in ("fades", "dark")))
        return s.cur

    s.step = face

    def step(worker, key, frames=0):
        keys.append(key)
        if key == "magic":
            s.cur = dict(raw, mode=2)
        elif key == "cast" and case == "spent":
            s.cur = dict(s.cur, mp=22)
        elif key == "speaker_check" and case in ("leaving", "aside"):  # aside: only for the first look
            s.cur = dict(s.cur, target=raw["target"] if case == "aside" and len(aims) > 1 else dict(
                form_type=24, ref="00000999"))
        elif key == "speaker_check" and case == "fades":
            s.cur = dict(s.cur, fade_lock=0)
        elif key == "tab":
            selected = case != "changed"
            s.cur = dict(raw, possessions=dict(
                spells_complete=True, spells=[dict(id=fid, selected=selected)],
                selected_spell=fid if selected else "00000136",
            ))
            if case == "lost":
                s.cur["target"] = {}

    monkeypatch.setattr(care._Recovery, "step", step)
    monkeypatch.setattr(care._Recovery, "click", lambda self, option: option.update(equipped=True))
    monkeypatch.setattr(care._Recovery, "menu", lambda self: {"kind": "magic", "options": [row]})
    monkeypatch.setattr(skills, "go_to", lambda *a: {"outcome": "stuck", "steps": 1, "frames": 9})
    result = session.PlaySession._skill_for(s, action)()
    assert (result["outcome"] == "stuck") == (case == "wrong")  # it was somebody else: she walks
    assert keys.count("cast") == int(case in ("attempt", "spent", "walks", "aside", "fades"))
    assert (result["outcome"] == "cast_unconfirmed") == (case in ("attempt", "walks", "aside", "fades"))
    # The magicka is gone: that step is done, and the question that it was for comes next (AI-915).
    assert (result["outcome"] == "cast") == (case == "spent") and "cast" in pilot.DONE
    assert "activate" not in keys


def test_charm_opens_the_matching_tab_when_the_power_is_scrolled_out_of_view(monkeypatch):
    effect = dict(_effect("Charm", "target"), code="CHRM", area=0, duration=20)
    power = dict(kind="power", name="Voice of the Emperor", effects=[effect])
    ref, fid = "0000ABCD", "00012345"
    npc = dict(ref=ref, pos=[0, 40, 0], ft=35, dead=0, hostile=0)
    raw = dict(
        mode=1, hp=80, mp=40, pos=[0, 0, 0], rot=[0, 0], cell_id="01", nearby_ok=1, nearby=[npc],
        valid=dict(target=True, player=True, cell=True, im=True), target=dict(form_type=35, ref=ref),
        possessions=dict(spells_complete=True, spells=[dict(id=fid, selected=False)]),
    )
    s = SimpleNamespace(cur=raw, seq=0, peak_hp=80, magic=SimpleNamespace(describe=lambda _: power))
    full = [
        dict(i=0, label="Heal Minor Wounds", stats=dict(magicka_cost=14)),
        dict(i=1, label="Target magic tab"),
    ]
    tab = [dict(i=0, label="Voice of the Emperor", stats={})]
    shown = {"rows": full}
    clicked = []

    def pick(self, i):
        option = next(row for row in shown["rows"] if row["i"] == i)
        clicked.append(option["label"])
        if option["label"] == "Target magic tab":
            shown["rows"] = tab
        else:
            option["equipped"] = True
        return "clicked"

    monkeypatch.setattr(care._Recovery, "step", lambda self, key, frames=0: None)
    monkeypatch.setattr(care._Recovery, "pick", pick)
    monkeypatch.setattr(care._Recovery, "bring_up", lambda self, test: "unknown")
    monkeypatch.setattr(care._Recovery, "menu", lambda self: {"kind": "magic", "options": shown["rows"]})
    s.step = lambda turn, purpose: dict(s.cur, rot=[0.88, 0], frames_run=5)
    result = care.charm(s, ref)
    assert clicked[:2] == ["Target magic tab", "Voice of the Emperor"]
    assert result["outcome"] != "unconfirmed_spell"


def test_after_a_charm_scroll_the_old_spell_is_chosen_again(monkeypatch):
    # AI-486, charm_lab_2: with the scroll chosen the game had no selected spell, the list of spells was
    # incomplete, and `charm` stopped at "selection_changed". Healing would have missed its spell afterwards.
    ref, fid, heal = "0000ABCD", "000150B9", "000A97A7"
    known = {fid: dict(kind="scroll", name="Beguile", effects=[
                 dict(_effect("Charm", "target"), code="CHRM", area=0, duration=30)]),
             heal: dict(kind="spell", name="Heal Minor Wounds", effects=[_effect("Restore Health", "self")])}
    npc = dict(ref=ref, pos=[0, 40, 0], ft=35, dead=0, hostile=0)
    raw = dict(
        mode=1, hp=80, mp=40, pos=[0, 0, 0], rot=[0, 0], cell_id="01", nearby_ok=1, nearby=[npc],
        valid=dict(target=True, player=True, cell=True, im=True), target=dict(form_type=35, ref=ref),
    )
    state = dict(chosen=heal, scrolls=4)

    def book():
        spell = None if state["chosen"] == fid else state["chosen"]
        return dict(items_complete=True, items=[dict(id=fid, ft=21, count=state["scrolls"], equipped=False)],
                    spells_complete=spell is not None, spells=[dict(id=heal, selected=spell == heal)],
                    **({"selected_spell": spell} if spell else {}))

    s = SimpleNamespace(cur=dict(raw, possessions=book()), seq=0, peak_hp=80,
                        magic=SimpleNamespace(describe=known.get))

    def step(self, key, frames=0):
        if key == "cast":
            state.update(scrolls=state["scrolls"] - 1, chosen="00000136")
        mode = {"magic": 2, "tab": 1}.get(key, s.cur["mode"])
        s.cur = dict(s.cur, mode=mode, possessions=book())

    def rows(self, kind):
        return [dict(label=known[k]["name"], stats=dict(magicka_cost=9) if k == heal else {},
                     equipped=state["chosen"] == k) for k in (heal, fid)] if s.cur["mode"] == 2 else []

    monkeypatch.setattr(care._Recovery, "step", step)
    monkeypatch.setattr(care._Recovery, "menu", lambda self: {
        "kind": "magic", "options": rows(self, "magic")})
    monkeypatch.setattr(care._Recovery, "click", lambda self, row: state.update(
        chosen=next(k for k, v in known.items() if v["name"] == row["label"])))
    def turn(action, purpose):
        s.cur = dict(s.cur, rot=[0.88, 0], frames_run=5)
        return s.cur

    s.step = turn
    result = care.charm(s, ref)
    assert (result["outcome"], result.get("scrolls_left")) == ("cast", 3)
    assert state["chosen"] == heal and s.cur["mode"] == 1


def _session(monkeypatch, *, hp=56, mp=80, potion=False, gain=8, confirm=True):
    s = SimpleNamespace(
        cur=dict(
            hp=hp,
            mp=mp,
            mode=1,
            nearby=[],
            nearby_ok=1,
            pos=[0, 0, 0],
            cell_id="0000003C",
            valid={"player": True, "cell": True, "im": True},
        ),
        seq=0,
        peak_hp=80,
        opt=SimpleNamespace(width=640, height=480),
        log=[],
        frame_log=[],
        pending=0,
        selected=False,
        new_game=True,
    )
    s.magic = SimpleNamespace(
        lookup=lambda label, potion: [_effect()] if label != "Fire" else [_effect("Fire Damage", "target")]
    )

    def step(tf, kind):
        s.log.append(kind)
        s.frame_log.append((kind, tf.frames))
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
        return dict(steps=1, frames=10, outcome="clicked")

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


def test_a_curse_that_burns_on_does_not_keep_her_from_healing(monkeypatch):
    """The frost of a dead wraith took 1 health a second. Six heals ended before a cast (AI-853)."""
    def cursed(rate, blow_at=None, told=True):
        s = _session(monkeypatch, mp=200)
        inner, felt = s.step, []
        frost = [dict(code="FRDG", magnitude=-1, remaining_s=16.2)] if told else []
        s.cur["possessions"] = {"effects": frost}

        def step(tf, kind):
            inner(tf, kind)
            felt.append(kind)
            if s.cur["mode"] == 1 and s.cur["hp"] < 80:
                s.cur["hp"] -= rate * tf.frames / 60 + (10 if len(felt) == blow_at else 0)
            return s.cur

        s.step = step
        return s

    s = cursed(1.0)
    care.heal(s)
    assert s.log.count("heal_cast") >= 3 and s.cur["hp"] > 70
    # A blow in the same moment is a blow, and a loss that nothing running explains is one too.
    for s in (cursed(1.0, blow_at=1), cursed(1.0, told=False)):
        assert care.heal(s)["outcome"] == "unsafe" and "heal_cast" not in s.log


def test_critical_heal_uses_a_short_settle_before_casting(monkeypatch):
    s = _session(monkeypatch, hp=20, mp=200)
    result = care.heal(s)
    assert result["outcome"] == "partial"
    assert result["uses"][0]["hp"][0] == 20 and result["uses"][0]["hp"][1] > 20
    assert ("heal_settle", 6) in s.frame_log
    normal = _session(monkeypatch, hp=56)
    normal.turns = [{"actor": "model", "action": {"type": "attack"}}]
    assert care.heal(normal)["outcome"] == "restored"
    assert ("heal_settle", 60) in normal.frame_log
    after_evade = _session(monkeypatch, hp=56)
    after_evade.turns = [{"actor": "model", "action": {"type": "evade"}}]
    assert care.heal(after_evade)["outcome"] == "restored"
    assert ("heal_settle", 6) in after_evade.frame_log


def _slow_arm(s, busy=100, deaf=False):
    """The arm is in the cast for `busy` frames more, and the game drops a key that comes before the end."""
    step, left = s.step, [0]

    def slow(tf, kind):
        if kind == "heal_cast" and (left[0] > 0 or deaf and s.log.count("heal_cast")):
            s.log.append(kind)
            s.seq += 1
        else:
            step(tf, kind)
            if kind == "heal_cast":
                left[0] = busy + tf.frames
        left[0] -= tf.frames
        s.cur["body"] = dict(s.cur.get("body") or {}, act=3 if left[0] > 0 else -1)
        return s.cur

    s.step = slow
    return s


def test_the_next_cast_waits_until_the_last_one_is_over(monkeypatch):
    """AI-665: every second cast was pressed into the last one, and the game dropped it."""
    s = _slow_arm(_session(monkeypatch, hp=56, mp=80))
    result = care.heal(s)
    assert result["outcome"] == "restored" and s.log.count("heal_cast") == len(result["uses"]) == 3
    assert "heal_recover" not in s.log


def test_a_swimmer_waits_for_her_arm_too(monkeypatch):
    s = _slow_arm(_session(monkeypatch, hp=56), busy=0)
    _learned_heal(s)
    s.selected, s.new_game, s.turns = True, True, []
    s.cur["possessions"]["selected_spell"] = "00000136"
    s.cur["body"] = dict(swimming=1, underwater=0, breath=20.2, breath_max=20.2, act=3)
    step = s.step

    def still_busy(tf, kind):
        obs = step(tf, kind)
        obs["body"]["act"] = 3 if s.log.count("heal_arm") < 3 else -1
        return obs

    s.step = still_busy
    assert care.heal(s)["outcome"] == "restored" and s.log[:4] == ["heal_arm"] * 3 + ["heal_cast"]


def test_a_heal_that_did_some_good_says_so(monkeypatch):
    s = _slow_arm(_session(monkeypatch, hp=56, mp=80), busy=0, deaf=True)
    result = care.heal(s)
    assert result["uses"][0]["hp"] == [56, 64] and result["outcome"] == "partial"


def _heal_row(label, cost, gain):
    return dict(label=label, stats=dict(magicka_cost=cost), effects=[dict(_effect(), magnitude=gain)])


@pytest.mark.parametrize(("need", "mp", "one", "best"), [
    (70, 146, False, "strong"), (40, 60, False, "strong"),
    (8, 146, False, "small"),  # one cast does it either way
    (70, 20, False, "small"),  # the strong one would have to wait for its magicka
    (300, 60, True, "strong"), (300, 20, True, "small")])
def test_the_heal_that_brings_her_health_back_soonest(need, mp, one, best):
    """AI-666: the cheapest was always taken, 8 health a cast, by characters who know one for 25."""
    rows = [_heal_row("strong", 44, 25), _heal_row("small", 10, 8)]
    assert care.soonest(rows, need, mp, 4.0, one=one)["label"] == best
    assert care.soonest(rows[1:], need, mp, 4.0, one=one)["label"] == "small"


def test_magicka_comes_back_as_the_game_counts_it():
    """rt_life_28: 0.07 a frame, with 146 magicka and Willpower 100."""
    s = SimpleNamespace(saved_stats=dict(attributes=dict(Willpower=100)))
    assert care.magicka_back(s, dict(possessions=dict(max_mp=146))) == pytest.approx(4.0, abs=0.1)


def test_strong_heals_first_and_small_ones_for_the_rest(monkeypatch):
    s = _session(monkeypatch, hp=10, mp=60)
    s.cur["possessions"] = dict(s.cur.get("possessions") or {}, max_mp=60)
    s.magic.lookup = lambda label, potion: [dict(_effect(), magnitude=25 if label == "Strong" else 8)]
    base, on = s.step, ["Heal"]
    costs = {"Strong": 40, "Heal": 5}

    def menu(raw, **kwargs):
        if raw.get("menu") != "magic":
            return None
        return dict(kind="magic", options=[
            dict(i=i, label=n, category="Spells", equipped=on[0] == n, stats=dict(magicka_cost=c))
            for i, (n, c) in enumerate(costs.items())])

    def click(session, option):
        on[0] = list(costs)[option]
        s.selected = True
        return dict(steps=1, frames=10, outcome="clicked")

    cast = []

    def step(tf, kind):
        mp = s.cur["mp"]
        base(tf, kind)
        if kind == "heal_cast":
            cast.append(on[0])
            s.pending, s.cur["mp"] = (25 if on[0] == "Strong" else 8), mp - costs[on[0]]
        return s.cur

    s.step = step
    monkeypatch.setattr(v3, "menu_of", menu)
    monkeypatch.setattr(skills, "menu_select", click)
    worker = care._Recovery(s)
    worker.goal, worker.hp = 60, 40
    assert worker.choose(False)["label"] == "Strong"
    worker.cast_heal(dict(worker.heals[0]))
    assert cast[0] == "Strong" and set(cast[1:]) == {"Heal"}


def test_no_cast_when_a_blow_lands_while_the_arm_is_busy(monkeypatch):
    s = _slow_arm(_session(monkeypatch, hp=56, mp=80))
    step = s.step

    def hit(tf, kind):
        step(tf, kind)
        if kind == "heal_arm":
            s.cur["hp"] -= 5
        return s.cur

    s.step = hit
    assert care.heal(s)["outcome"] == "unsafe" and s.log.count("heal_cast") == 1


def test_pursuer_arriving_on_cast_hands_back_before_heal_lands(monkeypatch):
    s = _session(monkeypatch, hp=18, mp=88)
    base_step = s.step

    def step(tf, kind):
        out = base_step(tf, kind)
        if kind == "heal_cast":
            s.cur["mp"] = 88
            s.cur["nearby"] = [dict(ref="FF00208E", ft=36, dead=0, hostile=1, pos=[67, 0, 0])]
        return out

    s.step = step
    result = care.heal(s)
    assert result["outcome"] == "unsafe" and result["hp_after"] == 18
    assert "may still land" in result["hint"]
    assert s.log[-1] == "heal_cast" and s.pending == 8


def test_pursuit_heal_guidance_requires_known_self_heal():
    magic = SimpleNamespace(describe=lambda fid: dict(kind="spell", name="Heal", effects=[_effect()]))
    book = dict(max_hp=176, spells_complete=True, spells=[dict(id="00000136")])
    obs = dict(hp=18, mp=88, mode=1, possessions=book)
    view = dict(mode="game", injury={})
    care.advise_heal_spell(view, obs, magic)
    assert not view["injury"]
    view["pursuit"] = "Watch the door."
    care.advise_heal_spell(view, dict(obs, possessions=dict(book, spells_complete=False)), magic)
    assert not view["injury"]
    care.advise_heal_spell(view, obs, magic)
    assert set(view["injury"]) == {"heal_spell"}
    view["injury"] = {"in_danger": True}
    care.advise_heal_spell(view, obs, magic)
    assert set(view["injury"]) == {"in_danger", "moving_heal"}


def test_heal_reports_partial_when_hp_rises_before_a_hostile_returns(monkeypatch):
    s = _session(monkeypatch, hp=56, mp=100)
    base_step = s.step
    cast = False

    def step(tf, kind):
        nonlocal cast
        if kind == "heal_cast":
            cast = True
        out = base_step(tf, kind)
        if cast and kind == "heal_settle":
            s.cur["nearby"] = [{"ref": "10", "ft": 36, "dead": 0, "hostile": 1, "pos": [50, 0, 0]}]
        return out

    s.step = step
    result = care.heal(s)
    assert result["outcome"] == "partial"
    assert result["uses"][0]["hp"] == [56, 64]
    assert "hint" not in result


@pytest.mark.parametrize("mode", ["clears", "permanent", "danger", "menu"])
def test_after_magic_menu_only_wait_out_a_brief_safe_fade(monkeypatch, mode):
    s = _session(monkeypatch, hp=72)
    step = s.step

    def flicker(tf, kind):
        previous = s.cur.get("menu")
        step(tf, kind)
        if kind == "heal_tab" and previous == "magic":
            s.cur["fade_lock"] = 1
        if kind == "heal_menu_fade":
            assert tf.frames == 6 and not tf.lines
            if mode == "clears":
                s.cur["fade_lock"] = 0
            elif mode == "danger":
                s.cur["hp"] -= 1
            elif mode == "menu":
                s.cur["mode"] = 2
        return s.cur

    s.step = flicker
    result = care.heal(s)
    assert s.log.count("heal_menu_fade") == (10 if mode == "permanent" else 1)
    if mode == "clears":
        assert result["outcome"] == "restored" and "heal_cast" in s.log
    else:
        assert result["outcome"] in ("interrupted", "unsafe") and "heal_cast" not in s.log


def test_displacement_during_settle_returns_before_opening_menu(monkeypatch):
    s = _session(monkeypatch)
    step = s.step

    def displaced(tf, kind):
        outcome = step(tf, kind)
        s.cur["pos"] = [-332, -218, -151]
        return outcome

    s.step = displaced
    assert care.heal(s)["outcome"] == "displaced"
    assert s.log == ["heal_settle"]


def test_potion_before_magic_then_only_cover_the_remaining_injury(monkeypatch):
    monkeypatch.setattr(care, "health_potion_allowed", lambda s: True)  # when is another test
    s = _session(monkeypatch, hp=60, potion=True)
    result = care.heal(s)
    assert result["outcome"] == "restored"
    assert [use["name"] for use in result["uses"]] == ["Potion", "Heal"]
    s = _session(monkeypatch, hp=68, potion=True)
    assert care.heal(s)["outcome"] == "restored" and "heal_magic" not in s.log


def _learned_heal(s, *, complete=True, known=True, max_hp=80, kind="spell", effects=None):
    fid = "00000136"
    s.cur["possessions"] = {
        "max_hp": max_hp,
        "spells_complete": complete,
        "spells": [{"id": fid}] if known else [],
    }
    description = {"name": "Heal", "kind": kind, "effects": [_effect()] if effects is None else effects}
    s.magic.describe = lambda spell: description if spell == fid else {}


@pytest.mark.parametrize("body,swims", [
    (dict(in_water=1, swimming=0, underwater=0), False),  # 80 units of it, and she stands on the floor
    (dict(in_water=1, swimming=1, underwater=0), True), (dict(in_water=1, swimming=0, underwater=1), True),
    (dict(in_water=1), True), (dict(in_water=0, swimming=0), False)])
def test_who_stands_in_the_shallows_can_heal_and_rest_there(body, swims):
    """AI-739: with 50 health left rt_shara_56 was refused four heals in water that she stood in."""
    obs = {"mode": 1, "hp": 50.0, "body": body, "nearby": []}
    assert skills.swims(obs) is swims and care.risk(obs) == ("unsafe" if swims else None)


@pytest.mark.parametrize("hp, potion, drinks", [(20, True, True), (20, False, False), (60, True, False)])
@pytest.mark.parametrize("foe", [True, False])
@pytest.mark.parametrize("under", [0, 1])
def test_a_swimmer_who_is_nearly_dead_drinks(monkeypatch, hp, potion, drinks, foe, under):
    """batch1_neutral_059 died in Lake Rumare with 26 health and fourteen potions. "You are swimming, and
    nobody can rest or cast like that", said the heal (AI-838)."""
    s = _session(monkeypatch, hp=hp)
    s.goal, s.new_game, s.turns = {"id": "own_life"}, True, []
    _learned_heal(s, max_hp=120)
    s.cur["body"] = dict(swimming=1, underwater=under, breath=9.0, breath_max=20.2)
    pack = [{"id": "01", "name": "Restore Health", "total": 60, "seconds": 12, "count": 3}] if potion else []
    drunk = []
    monkeypatch.setattr(skills, "surface", lambda session: dict(outcome="ceiling", steps=9, frames=90))

    def drink(session, *, quick=False):
        drunk.append(1)
        session.cur["hp"] = 100  # one is enough here
        return pack[0], 3, 9

    monkeypatch.setattr(care.combat_magic, "healing_potions", lambda session, obs: pack)
    monkeypatch.setattr(care.combat_magic, "drink_health", drink)
    if foe:
        s.cur["nearby"] = [{"ref": "00000010", "ft": 36, "dead": 0, "hostile": 1, "pos": [80, 0, 0]}]
    done = care.heal(s)
    assert len(done["uses"]) == len(drunk) == drinks and "heal_cast" not in s.log
    assert drinks or done["outcome"] == "unsafe" and done["hint"] == care.AT_THE_TOP


def test_a_swimmer_is_told_why_the_heal_did_nothing(monkeypatch):
    s = _session(monkeypatch, hp=56)
    s.cur["body"] = dict(swimming=1, underwater=0)
    s.new_game, s.turns = True, []
    done = care.heal(s)
    assert done["outcome"] == "unsafe" and done["hint"] == care.AT_THE_TOP


@pytest.mark.parametrize("up", ["surfaced", "ceiling"])
def test_a_diver_comes_up_to_heal(monkeypatch, up):
    s = _session(monkeypatch, hp=72, gain=8)
    _learned_heal(s)
    s.cur["body"] = dict(swimming=1, underwater=1, breath=13.0, breath_max=34.0)
    s.cur["possessions"]["selected_spell"], s.selected, s.new_game, s.turns = "00000136", True, True, []

    def surface(session):
        if up == "surfaced":
            session.cur["body"].update(underwater=0, breath=34.0)
        return dict(outcome=up, steps=4, frames=48)

    monkeypatch.setattr(skills, "surface", surface)
    done = care.heal(s)
    assert done["outcome"] == ("restored" if up == "surfaced" else "unsafe") and done["steps"] >= 4
    assert s.log.count("heal_cast") == (up == "surfaced")
    assert done.get("hint") == (None if up == "surfaced" else care.AT_THE_TOP)


@pytest.mark.parametrize("case", [
    "partial", "restored", "no_gain", "no_air", "unknown", "hostile",
    "incomplete", "hurt", "submerge", "menu", "timed", "legacy", "not_healing", "low_mp",
])
def test_surface_heal_only_taps_a_verified_selected_spell(monkeypatch, case):
    s = _session(monkeypatch, hp=72 if case == "restored" else 56, potion=True,
                 gain=0 if case == "no_gain" else 8)
    _learned_heal(s, complete=case != "incomplete",
                  effects=[_effect("Restore Fatigue")] if case == "not_healing" else None)
    s.cur["body"] = dict(swimming=1, underwater=0, breath=20.2, breath_max=20.2)
    s.cur["possessions"]["selected_spell"] = "00000136"
    s.selected = True
    s.new_game = case != "legacy"
    s.turns = []
    if case == "no_air":
        s.cur["body"].update(underwater=1, breath=18)
    if case == "unknown":
        del s.cur["body"]["breath_max"]
    if case == "low_mp":
        s.cur["mp"] = 0
    if case == "hostile":
        s.cur["nearby"] = [{"ref": "10", "ft": 36, "dead": 0, "hostile": 1, "pos": [50, 0, 0]}]
    if case == "timed":
        s.cur["possessions"]["effects"] = [dict(code="REHE", active=True, state="timed", remaining_s=2)]
    raw_step = s.step

    def step(tf, kind):
        obs = raw_step(tf, kind)
        if kind == "heal_cast":
            if case == "hurt":
                obs["hp"] -= 5
            elif case == "submerge":
                obs["body"] = dict(swimming=1, underwater=1, breath=19, breath_max=20.2)
            elif case == "menu":
                obs["mode"] = 2
        return obs

    s.step = step
    result = care.heal(s)
    if case == "partial":  # cast after cast, until the magicka is spent (AI-859)
        assert result["outcome"] in ("partial", "restored") and set(s.log) == {"heal_cast", "heal_settle"}
        assert s.log.count("heal_cast") == len(result["uses"]) > 1
        assert all(b["hp"][0] == a["hp"][1] for a, b in zip(result["uses"], result["uses"][1:], strict=False))
    elif case in {"restored", "no_gain"}:
        assert result["outcome"] == case
        assert result["uses"][0]["hp"] == [s.cur["hp"] - (0 if case == "no_gain" else 8), s.cur["hp"]]
        assert s.log.count("heal_cast") == 1 and set(s.log) == {"heal_cast", "heal_settle"}
        assert result["frames"] <= 90
    elif case in {"hurt", "submerge", "menu"}:
        assert result["outcome"] in {"unsafe", "interrupted"} and s.log == ["heal_cast"]
    else:  # without air she tries to come up, and here she cannot
        assert set(s.log) == ({"surface"} if case == "no_air" else set()) and not result["uses"]


@pytest.mark.parametrize("case", ["calm", "a foe", "no heal known", "a foe comes meanwhile"])
def test_in_calm_water_the_healing_spell_is_looked_up_if_another_one_is_selected(monkeypatch, case):
    """batch1_neutral_234 stood in the shallows with Protect selected, full air and nobody near. Eight heals
    were refused with "come up for air", and the session ended as stalled (AI-1292)."""
    s = _session(monkeypatch, hp=72, gain=8)
    _learned_heal(s, known=case != "no heal known")
    s.cur["possessions"]["spells"].append({"id": "00000008"})
    s.cur["possessions"]["selected_spell"], s.turns = "00000008", []
    s.cur["body"] = dict(swimming=1, underwater=0, breath=20.2, breath_max=20.2)
    foe = [{"ref": "10", "ft": 36, "dead": 0, "hostile": 1, "pos": [300, 0, 0]}]
    if case == "a foe":
        s.cur["nearby"] = foe
    raw_step = s.step

    def step(tf, kind):
        obs = raw_step(tf, kind)
        if kind == "heal_tab":
            obs["fade_lock"] = 1
            if s.selected:
                obs["possessions"] = {**obs["possessions"], "selected_spell": "00000136"}
            if case == "a foe comes meanwhile":
                obs["nearby"] = foe
        elif kind == "heal_menu_fade":
            obs["fade_lock"] = 0
        return obs

    s.step = step
    result = care.heal(s)
    assert s.log.count("heal_cast") == (case == "calm")
    if case == "calm":
        assert result["outcome"] == "restored" and s.log.count("heal_magic") == 1 and not result.get("hint")
        assert result["uses"][0]["name"] == "Heal"
    elif case == "no heal known":
        assert result["outcome"] == "no_confirmed_spell" and not s.log and not result.get("hint")
    else:
        assert result["outcome"] == "unsafe" and ("heal_magic" in s.log) is (case != "a foe")


@pytest.mark.parametrize("hp, foe, casts", [(10, 50, 1), (24, 50, 0), (24, 300, 1), (56, 300, 0)])
def test_nearly_dead_in_the_water_one_heal_is_tried_beside_a_foe(monkeypatch, hp, foe, casts):
    """The shares are those on land. The fish that killed Veyrala was 217 units below her, and the next bite
    five seconds off (AI-1198)."""
    s = _session(monkeypatch, hp=hp, gain=8)
    _learned_heal(s)
    s.cur["body"] = dict(swimming=1, underwater=0, breath=20.2, breath_max=20.2)
    s.cur["possessions"]["selected_spell"], s.selected, s.new_game, s.turns = "00000136", True, True, []
    s.cur["nearby"] = [{"ref": "10", "ft": 36, "dead": 0, "hostile": 1, "pos": [foe, 0, 0]}]
    result = care.heal(s)
    assert s.log.count("heal_cast") == len(result["uses"]) == casts
    assert s.cur["hp"] == hp + 8 * casts and (result["outcome"] == "unsafe") is not bool(casts)


def test_a_cast_that_was_lost_in_the_water_is_made_again(monkeypatch):
    """lab_ai859_old: the first key did nothing, no magicka went, and that was the whole step."""
    s = _session(monkeypatch, hp=72, gain=8)
    _learned_heal(s)
    s.cur["body"] = dict(swimming=1, underwater=0, breath=20.2, breath_max=20.2)
    s.cur["possessions"]["selected_spell"], s.selected, s.new_game, s.turns = "00000136", True, True, []
    raw_step = s.step

    def step(tf, kind):
        was = dict(s.cur)
        obs = raw_step(tf, kind)
        if s.log.count("heal_cast") == 1:
            obs.update(hp=was["hp"], mp=was["mp"])
        return obs

    s.step = step
    result = care.heal(s)
    assert result["outcome"] == "restored" and s.log.count("heal_cast") == 2 and len(result["uses"]) == 1


@pytest.mark.parametrize("comes, casts", [("a foe", 2), ("a blow", 2), ("no magicka", 1)])
def test_she_stops_healing_in_the_water_when_something_comes_up(monkeypatch, comes, casts):
    s = _session(monkeypatch, hp=56, gain=8)
    _learned_heal(s)
    s.cur["body"] = dict(swimming=1, underwater=0, breath=20.2, breath_max=20.2)
    s.cur["possessions"]["selected_spell"], s.selected, s.new_game, s.turns = "00000136", True, True, []
    raw_step = s.step

    def step(tf, kind):
        obs = raw_step(tf, kind)
        if comes == "no magicka":
            obs["mp"] = 1.0
        elif kind == "heal_cast" and s.log.count(kind) == 2:
            if comes == "a foe":
                obs["nearby"] = [{"ref": "10", "ft": 36, "dead": 0, "hostile": 1, "pos": [600, 0, 0]}]
            else:
                obs["hp"] = 50
        return obs

    s.step = step
    result = care.heal(s)
    assert s.log.count("heal_cast") == len(result["uses"]) == casts
    assert result["outcome"] == ("unsafe" if comes == "a blow" else "partial")


def test_safe_learned_heal_conserves_a_potion_by_using_magic_first(monkeypatch):
    s = _session(monkeypatch, hp=72, potion=True)
    _learned_heal(s)

    result = care.heal(s)

    assert result["outcome"] == "restored"
    assert [use["name"] for use in result["uses"]] == ["Heal"]
    assert s.log.count("heal_cast") == 1 and "heal_inventory" not in s.log


@pytest.mark.parametrize("hp, dead, heals", [(100, 0, False), (50, 0, True), (100, 1, True)])
def test_a_friend_in_a_fight_comes_before_her_own_wounds(monkeypatch, hp, dead, heals):
    # AI-460: she healed at 233 of 236 while goblins were at the brothers she had come to protect.
    s = _session(monkeypatch, hp=hp)
    _learned_heal(s, max_hp=120)
    s.cur["nearby"] = [dict(ref="0xFF0018D5", ft=36, dead=dead, hostile=0, hostile_game=1, hp=60.0,
                            pos=[600.0, 0.0, 0.0], after="0x00028BE4", away=care.reach.FRIEND)]
    monkeypatch.setattr(care, "KILL_WAIT", False)
    result = {"outcome": "killed", "steps": 1, "frames": 20}
    care._after_kill(s, result)
    assert ("care" in result) is heals


@pytest.mark.parametrize("goal", ["prepare_kvatch", "kvatch_sigil"])
def test_kvatch_recovery_saves_potions_when_the_wait_after_a_kill_is_blocked(monkeypatch, goal):
    # nat_01_k t1451. The wolf was dead and the player had 80 MP, but healing at 54.596/120
    # consumed a Potion of Healing before casting Heal Minor Wounds.
    from vibqa.play import duel

    s = _session(monkeypatch, hp=54.596, mp=80, potion=True, gain=6)
    s.goal = {"id": goal, "success": {"ready": goal == "prepare_kvatch"}}
    s.peak_hp = 130
    _learned_heal(s, max_hp=120)
    s.cur["possessions"]["max_mp"] = 80
    monkeypatch.setattr(duel, "DRINK_HEALTH", goal == "kvatch_sigil")
    monkeypatch.setattr(care, "KILL_WAIT", True)
    monkeypatch.setattr(care, "wait_hour", lambda _: {"outcome": "wait_blocked", "frames": 30, "steps": 1})
    result = {"outcome": "killed", "steps": 1, "frames": 20}

    care._after_kill(s, result)

    assert result["wait"]["outcome"] == "wait_blocked"
    assert result["care"]["uses"] and all(u["name"] == "Heal" for u in result["care"]["uses"])
    assert s.cur["hp"] > 54.596
    assert "heal_inventory" not in s.log


@pytest.mark.parametrize(("hp", "drink"), [(23.9, True), (30, True), (30.1, False), (47, False)])
def test_preparation_heal_under_fire_reserves_potions_until_near_death(monkeypatch, hp, drink):
    s = _session(monkeypatch, hp=hp, potion=True)
    s.goal = {"success": {"ready": True}}
    s.peak_hp = 130  # Blood lung reduced the actual maximum.
    _learned_heal(s, max_hp=120)
    s.cur["nearby"] = [{"ref": "00000010", "ft": 36, "dead": 0, "hostile": 1, "pos": [80, 0, 0]}]

    result = care.heal(s)

    assert ("heal_inventory" in s.log) == drink
    if drink:
        assert [u["name"] for u in result["uses"]] == ["Potion"]
    else:
        assert result["outcome"] == "unsafe" and not result["uses"]


def test_preparation_does_not_infer_near_death_from_a_previous_maximum(monkeypatch):
    s = _session(monkeypatch, hp=12, potion=True)
    s.goal = {"success": {"ready": True}}
    care.heal(s)
    assert "heal_inventory" not in s.log


@pytest.mark.parametrize("part", ["weynon_priory", "kvatch_sigil"])
@pytest.mark.parametrize(("hp", "drink"), [(29, True), (31, False), (90, False)])
def test_in_every_part_of_a_career_a_potion_is_for_the_nearly_dead(monkeypatch, part, hp, drink):
    """AI-419: onward_try_031 drank a Potion of Healing at 181 of 200 health, after the fight in Kvatch."""
    s = _session(monkeypatch, hp=hp, potion=True)
    s.goal, s.new_game = {"id": part}, True
    _learned_heal(s, max_hp=120)
    assert care.health_potion_allowed(s) is drink


def test_preparation_never_spends_a_potion_as_a_failed_spell_fallback(monkeypatch):
    s = _session(monkeypatch, hp=72, potion=True, confirm=False)
    s.goal = {"success": {"ready": True}}
    _learned_heal(s)

    assert care.heal(s)["outcome"] == "no_confirmed_spell"
    assert "heal_inventory" not in s.log


def test_after_a_safe_kill_the_same_policy_preserves_emergency_potions(monkeypatch):
    s = _session(monkeypatch, hp=72, potion=True)
    _learned_heal(s)
    monkeypatch.setattr(skills, "attack", lambda *_: {"outcome": "killed", "steps": 1, "frames": 20})

    result = care.attack(s, "00000010")

    assert result["care"]["outcome"] == "restored"
    assert [use["name"] for use in result["care"]["uses"]] == ["Heal"]
    assert "heal_inventory" not in s.log


@pytest.mark.parametrize(
    ("hp", "clean", "book"),
    [
        (40, True, {}),
        (39, True, {}),
        (72, False, {}),
        (72, True, {"complete": False}),
        (72, True, {"known": False}),
        (72, True, {"max_hp": None}),
        (72, True, {"kind": "ability"}),
        (72, True, {"effects": [_effect(target="touch")]}),
        (72, True, {"effects": [_effect(), _effect("Damage Health")]}),
    ],
)
def test_critical_or_unconfirmed_cases_keep_the_potion_first(monkeypatch, hp, clean, book):
    monkeypatch.setattr(care, "health_potion_allowed", lambda s: True)  # when is another test
    s = _session(monkeypatch, hp=hp, potion=True)
    s.new_game = clean
    _learned_heal(s, **book)

    result = care.heal(s)

    assert result["outcome"] == "restored"
    assert result["uses"][0]["name"] == "Potion"
    assert s.log.index("heal_inventory") == 1


@pytest.mark.parametrize("options", [{"confirm": False}, {"mp": 0}, {"gain": 0}])
def test_unusable_learned_spell_can_fall_back_to_potion(monkeypatch, options):
    monkeypatch.setattr(care, "health_potion_allowed", lambda s: True)  # when is another test
    s = _session(monkeypatch, hp=72, potion=True, **options)
    _learned_heal(s)

    result = care.heal(s)

    assert result["outcome"] == "restored" and result["uses"][-1]["name"] == "Potion"
    assert s.log.index("heal_magic") < s.log.index("heal_inventory")


def test_partial_renewable_heal_does_not_spend_potion_at_magicka_limit(monkeypatch):
    s = _session(monkeypatch, hp=56, mp=19, potion=True)
    _learned_heal(s)

    result = care.heal(s)

    assert result["outcome"] == "low_magicka"
    assert result["hp_after"] == 64 and "heal_inventory" not in s.log


def test_safety_recheck_blocks_potions_and_casts_on_new_danger(monkeypatch):
    s = _session(monkeypatch, hp=72, potion=True)
    _learned_heal(s)
    step = s.step

    def danger(tf, kind):
        raw = step(tf, kind)
        if kind == "heal_tab":
            raw["nearby"] = [{"ref": "00000010", "ft": 36, "dead": 0, "hostile": 1, "pos": [50, 0, 0]}]
        return raw

    s.step = danger
    assert care.heal(s)["outcome"] == "unsafe"
    assert s.log[-1] == "heal_tab"
    assert not {"heal_cast", "heal_inventory"} & set(s.log)


@pytest.mark.parametrize("potion", [True, False])
def test_a_potion_is_drunk_with_a_foe_near_because_the_inventory_pauses(monkeypatch, potion):
    # AI-323: Haiku 269e had heal refused as unsafe five times with a potion in its pack and gave up.
    monkeypatch.setattr(care, "health_potion_allowed", lambda s: True)  # when is another test
    s = _session(monkeypatch, hp=60, potion=potion)
    s.new_game, s.turns = True, []
    s.cur["nearby"] = [{"ref": "00000010", "ft": 36, "dead": 0, "hostile": 1, "pos": [200, 0, 0]}]
    result = care.heal(s)
    if potion:
        assert result["uses"] and result["uses"][0]["name"] == "Potion"
        assert result["outcome"] in ("restored", "partial")
        assert "heal_cast" not in s.log
    else:
        assert result["outcome"] == "unsafe" and not result["uses"]


def test_a_potion_below_the_first_screen_of_the_pack_goes_before_a_cast(monkeypatch):
    s = _session(monkeypatch, hp=15)  # nobody near, and the open pack shows no potion
    s.cur["possessions"] = {"max_hp": 80}
    s.turns = []

    def drink(session):
        s.log.append("drunk")
        s.cur = {**s.cur, "mode": 1, "hp": 80}
        return {"name": "Restore Health", "seconds": 0, "total": 65}, 5, 90

    monkeypatch.setattr(care.combat_magic, "drink_health", drink)
    out = care.heal(s)
    assert out["outcome"] == "restored" and out["uses"][0]["name"] == "Restore Health"
    assert "drunk" in s.log and "heal_cast" not in s.log


def _working(seconds, total):
    return {"code": "REHE", "active": 1, "state": "timed", "remaining_s": seconds,
            "magnitude": total / seconds}


@pytest.mark.parametrize("working,drunk", [(0, 2), (1, 1), (2, 0), (4, 0)])
def test_brewed_potions_are_stacked_until_what_they_bring_is_enough(monkeypatch, working, drunk):
    # life_01_050: 27 of 277 health, fourteen potions that heal over time. It cast for 7 health.
    s = _session(monkeypatch, hp=27, potion=True)
    s.turns = []
    s.cur["nearby"] = [{"ref": "00000010", "ft": 36, "dead": 0, "hostile": 1, "pos": [500, 0, 0]}]
    s.cur["possessions"] = {"max_hp": 277, "effects": [_working(30, 24)] * working}

    def drink(session, quick):
        book = s.cur["possessions"]
        s.cur = {**s.cur, "possessions": {**book, "effects": [*book["effects"], _working(30, 24)]}}
        return {"name": "Restore Health", "seconds": 30, "total": 24}, 3, 40

    monkeypatch.setattr(care.combat_magic, "drink_health", drink)
    out = care.heal(s)
    assert out["outcome"] == ("partial" if drunk else "effect_active") and "heal_cast" not in s.log
    assert len(out["uses"]) == drunk
    assert "emergency" not in out  # not a cast that failed: she may ask again
    assert out.get("hint") == {2: care.STILL.format(48), 4: care.FULL}.get(working)


@pytest.mark.parametrize("kinds,drunk", [([0, 0, 0], 2), ([9, 9, 9], 2), ([9], 1), ([0], 1)])
def test_with_foes_near_she_drinks_until_she_is_out_of_mortal_danger(monkeypatch, kinds, drunk):
    # onward_try_037: 42 of 219 health, two guards at her back, seven decisions for three potions.
    s = _session(monkeypatch, hp=42, potion=True)
    s.new_game, s.turns = True, []
    s.cur["possessions"] = {"max_hp": 219}
    s.cur["nearby"] = [{"ref": f"0000001{i}", "ft": 36, "dead": 0, "hostile": 1, "pos": [200, 0, 0]}
                       for i in range(2)]
    left = list(kinds)

    def drink(session, quick):
        if not left:
            return None, 0, 0
        seconds = left.pop()
        working = [*s.cur["possessions"].get("effects", ()), *([_working(seconds, 20)] if seconds else [])]
        s.cur = {**s.cur, "hp": s.cur["hp"] + (0 if seconds else 20),
                 "possessions": {"max_hp": 219, "effects": working}}
        return {"name": "Weak Potion of Healing", "seconds": seconds, "total": 20}, 3, 40

    monkeypatch.setattr(care.combat_magic, "drink_health", drink)
    out = care.heal(s)
    assert out["outcome"] == "partial" and len(out["uses"]) == drunk == len(kinds) - len(left)
    assert out["frames"] >= 40 * drunk and "heal_cast" not in s.log


def test_new_damage_during_cast_does_not_open_potion_menu(monkeypatch):
    s = _session(monkeypatch, hp=72, potion=True)
    _learned_heal(s)
    step = s.step

    def damage(tf, kind):
        raw = step(tf, kind)
        if kind == "heal_cast":
            raw["hp"] -= 5
        return raw

    s.step = damage
    assert care.heal(s)["outcome"] == "unsafe"
    assert s.log[-1] == "heal_cast" and "heal_inventory" not in s.log


@pytest.mark.parametrize(
    ("options", "expected", "casts"),
    [
        (dict(mp=20), "low_magicka", 1),
        (dict(gain=0), "no_gain", 1),
        (dict(confirm=False), "no_confirmed_spell", 0),
        (dict(hp=0), "interrupted", 0),
        (dict(hp=30, gain=1, mp=999), "cast_limit", care.MAX_CASTS),
    ],
)
def test_stop_conditions(monkeypatch, options, expected, casts):
    s = _session(monkeypatch, **options)
    assert care.heal(s)["outcome"] == expected and s.log.count("heal_cast") == casts


def test_stop_on_new_danger_and_do_not_click_a_different_menu(monkeypatch):
    monkeypatch.setattr(care, "health_potion_allowed", lambda s: True)  # when is another test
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


def test_restore_health_profile_requires_complete_positive_effects():
    assert care.restores_health([_effect()])
    for effects in (None, [], _effect(), [None], [dict(_effect(), magnitude=None)]):
        assert not care.restores_health(effects)


@pytest.mark.parametrize(("lost", "outcome", "casts"), [
    (0, "restored", 3), (2, "restored", 5), (9, "no_gain", 3)])
def test_a_cast_the_sword_swing_swallowed_is_repeated(monkeypatch, lost, outcome, casts):
    """AI-421: no magicka went, so nothing was cast. After a kill 30 of 121 heals gave up there."""
    s = _session(monkeypatch, hp=56, mp=80)
    step, left = s.step, iter([True] * lost + [False] * 20)

    def swallow(tf, kind):
        magicka = s.cur["mp"]
        raw = step(tf, kind)
        if kind == "heal_cast" and next(left):
            s.cur["mp"], s.pending = magicka, 0
        return raw

    s.step = swallow
    result = care.heal(s, fought=True)
    assert (result["outcome"], s.log.count("heal_cast")) == (outcome, casts)
    assert len(result["uses"]) == (3 if outcome == "restored" else 1)
    assert s.frame_log[0] == ("heal_settle", care.P.SHIM_FPS)  # the swing ends first


def test_after_kill_retries_one_missed_cast_then_requires_progress(monkeypatch):
    monkeypatch.setenv("VIBQA_DUEL_RECOVER", "1")
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    obs = dict(mode=1, pos=[0, 0, 0], cell_id="00000001", nearby_ok=1, nearby=[], hp=63, mp=81)
    s = SimpleNamespace(cur=obs, peak_hp=176, goal={"finish_targets": ["stone"]},
                        pursuit=SimpleNamespace(pending=lambda _: False))
    gains = iter([0, 56, 0])

    def cast(_, **_more):
        hp = obs["hp"]
        obs["hp"] += next(gains)
        return dict(hp_before=hp, hp_after=obs["hp"], steps=3, frames=90,
                    outcome="cast_limit" if obs["hp"] > hp else "no_gain")

    monkeypatch.setattr(care, "heal", cast)
    result = dict(outcome="killed", steps=10, frames=100)
    care._after_kill(s, result)
    assert (obs["hp"], result["steps"], result["frames"]) == (119, 19, 370)
    assert len(result["followup_heals"]) == 2


def test_after_kill_heal_window_closes_as_foes_approach():
    foe = dict(ref="10", ft=36, dead=0, hostile=1, pos=[1312, 0, 0], strat=2, los=1)
    obs = dict(mode=1, pos=[0, 0, 0], nearby_ok=1, nearby=[foe], hp=95, mp=88)
    s = SimpleNamespace(cur=obs, pursuit=SimpleNamespace(pending=lambda _: False))
    assert care._recovery_window(s)
    foe["strat"] = 4
    assert not care._recovery_window(s)
    foe.update(los=0, pos=[1017, 0, 0])
    assert care._recovery_window(s)
    foe["pos"] = [470, 0, 0]
    assert not care._recovery_window(s)
    foe["dead"] = 1
    s.pursuit.pending = lambda _: True
    assert not care._recovery_window(s)


def test_attack_only_recovers_after_a_safe_kill(monkeypatch):
    s = _session(monkeypatch)
    foe = dict(ref="10", ft=36, dead=0, hostile=1, pos=[100, 0, 0])
    for outcome, enemies, should_heal in [
        ("lost", [], False),
        ("killed", [foe], False),
        ("killed", [], True),
    ]:
        monkeypatch.setattr(
            skills, "attack", lambda *_args, outcome=outcome, **_kw: dict(outcome=outcome, frames=20, steps=1)
        )
        s.cur["nearby"] = enemies
        result = care.attack(s, "00000010")
        assert result["outcome"] == outcome
        assert ("care" in result) == should_heal
        assert result["steps"] == 1 + len(s.log)
    assert result["care"]["hp_after"] == 80


@pytest.mark.parametrize("kind", ["heal", "recover_magicka", "wait_hour"])
def test_heal_is_only_for_new_game_and_outside_menus(kind):
    reply = dict(action={"type": kind}, why="injured")
    assert v3.validate_reply_v3(reply, clean=True)["action"] == reply["action"]
    for options in [{}, {"clean": True, "menu_kind": "magic"}]:
        with pytest.raises(protocol.ActionError):
            v3.validate_reply_v3(reply, **options)


def test_live_max_and_missing_potions_avoid_unneeded_inventory(monkeypatch):
    s = _session(monkeypatch)
    s.cur["possessions"] = dict(max_hp=64, items=[], items_complete=True)
    assert care.heal(s)["outcome"] == "restored"
    assert "heal_inventory" not in s.log and s.log.count("heal_cast") == 1


@pytest.mark.parametrize("phase", ["safe", "damage", "unknown", "no_gain", "full", "limit"])
def test_recover_magicka_is_passive_and_bounded(monkeypatch, phase):
    s = _session(monkeypatch, hp=80, mp=80 if phase == "full" else 60)
    s.cur["possessions"] = {} if phase == "unknown" else {"max_mp": 80}

    def wait(tf, kind):
        assert not tf.lines and tf.frames == protocol.SHIM_FPS
        s.log.append(kind)
        gain = {"no_gain": 0, "limit": 0.5}.get(phase, 5)
        s.cur = dict(s.cur, mp=s.cur["mp"] + gain, frames_run=tf.frames, hp=76 if phase == "damage" else 80)
        return s.cur

    s.step = wait
    result = care.recover_magicka(s)
    assert set(s.log) <= {"heal_regen"}
    assert (
        result["steps"]
        == {"safe": 4, "damage": 1, "unknown": 0, "no_gain": 2, "full": 0, "limit": care.MAX_REGEN_STEPS}[
            phase
        ]
    )
    assert (result["outcome"] == "restored") == (phase in ("safe", "full"))


def test_the_next_cast_follows_as_soon_as_the_last_has_healed(monkeypatch):
    """rt_shara_14 stood still for 43 seconds for 113 health, with full magicka (AI-591)."""
    s = _session(monkeypatch)
    care.heal(s)
    casts = [i for i, kind in enumerate(s.log) if kind == "heal_cast"]
    assert s.log[casts[0] + 1 : casts[1]] == ["heal_settle"]
    assert [frames for kind, frames in s.frame_log if kind == "heal_settle"][1:] == [care.LOOK] * 3


HEAL = {"name": "Heal", "kind": "spell", "effects": [_effect()]}


def _walker(spell=HEAL, **now):
    book = {"max_hp": 200, "max_mp": 100, "selected_spell": "00000136"}
    return SimpleNamespace(magic=SimpleNamespace(describe=lambda _: spell), cur={
        "mode": 1, "hp": 120.0, "mp": 95.0, "pos": [0, 0, 0], "nearby": [], "nearby_ok": True, "body": {},
        "possessions": book, **now})


def _held(session):
    turn = care.on_the_go(session, protocol.TurnFile(1, 10, False, ["0 key_down 0x11", "9 key_up 0x11"]))
    return turn.lines[2:]


def test_a_walk_holds_the_cast_key_while_that_heals():
    assert _held(_walker()) == ["0 key_down 0x2E", "9 key_up 0x2E"]


@pytest.mark.parametrize("now", [
    {"hp": 199.5}, {"hp": 0.0}, {"mp": 60.0}, {"mp": None}, {"mode": 2}, {"fade_lock": True},
    {"body": {"sneaking": 1}},
    {"nearby": [{"ref": "FF000001", "ft": 36, "hostile": True, "dead": False, "pos": [900, 0, 0]}]},
])
def test_no_heal_on_the_way_when_it_is_not_the_moment(now):
    assert _held(_walker(**now)) == []


def test_on_a_run_past_enemies_she_heals_though_they_are_about():
    foe = {"ref": "FF000001", "ft": 36, "hostile": True, "dead": False, "pos": [900, 0, 0]}
    dear = {**HEAL, "stats": {"magicka_cost": 30.0}}
    run = _walker(dear, nearby=[foe], mp=40.0)
    assert _held(run) == []
    run._past_enemies = True
    assert _held(run) == ["0 key_down 0x2E", "9 key_up 0x2E"]
    run.cur["mp"] = 20.0  # not enough for one
    assert _held(run) == []


@pytest.mark.parametrize("spell", [
    {}, {**HEAL, "kind": "power"}, {**HEAL, "effects": [{**_effect(), "effect": "Shield"}]}])
def test_no_other_spell_is_cast_on_the_way(spell):
    assert _held(_walker(spell)) == []


def test_after_a_fight_the_last_fifth_heals_on_the_way(monkeypatch):
    s, asked = _walker(), []
    s.peak_hp, s.new_game = 200, False
    done = {"steps": 0, "frames": 0}
    monkeypatch.setattr(care, "heal", lambda s, **how: asked.append(how["enough"]) or done)
    for hp, spell in ((165.0, HEAL), (120.0, HEAL), (165.0, {})):
        s.cur["hp"], s.magic.describe = hp, lambda _, spell=spell: spell
        care._after_kill(s, {"outcome": "killed", "steps": 0, "frames": 0})
    assert asked == [care.WELL, 1.0]  # not at 165, unless no spell to heal is ready


def _sipping(monkeypatch, hp, *, seconds=5, foe=None, **more):
    """What she drank gives her 9 health a second."""
    s = _session(monkeypatch, hp=hp, **more)
    s.turns, step = [], s.step
    s.cur["possessions"] = {"max_hp": 80, "items": [], "items_complete": True,
                            "effects": [_working(seconds, 9 * seconds)]}

    def sip(tf, kind):
        effects = s.cur["possessions"]["effects"]
        if kind == "heal_settle" and tf.frames == care.P.SHIM_FPS and effects:
            left = effects[0]["remaining_s"] - 1
            s.cur = {**s.cur, "hp": s.cur["hp"] + 9, "possessions": {
                **s.cur["possessions"], "effects": [{**effects[0], "remaining_s": left}] if left else []}}
        return step(tf, kind)

    s.step = sip
    if foe:
        s.cur["nearby"] = [{"ref": "00000010", "ft": 36, "dead": 0, "hostile": 1, "pos": [foe, 0, 0]}]
    return s


@pytest.mark.parametrize("hp, seconds, outcome, after, casts", [
    (10, 5, "partial", 46, 0),  # until half of her health is back
    (10, 2, "restored", 80, True),  # it was not enough: her spell does the rest
    (60, 5, "effect_active", 60, 0)])  # well enough to go on meanwhile
def test_badly_hurt_she_waits_for_what_she_drank(monkeypatch, hp, seconds, outcome, after, casts):
    """rt_life_29 heard three times that it was still at work, and walked on with 46 of 307 (AI-679)."""
    s = _sipping(monkeypatch, hp, seconds=seconds, mp=300)
    assert (care.no_heal_now(s) == "effect_active") == (outcome == "effect_active")
    out = care.heal(s)
    assert (out["outcome"], s.cur["hp"]) == (outcome, pytest.approx(after, abs=8)), s.log
    assert bool(s.log.count("heal_cast")) == bool(casts)


@pytest.mark.parametrize("hp, foe, idle", [
    (40, 200, "unsafe"),  # refused as long as it stands there
    (40, None, None), (5, 200, None),  # nearly dead: one cast is better than none
    (79.9, None, "restored")])
def test_a_heal_that_would_be_refused_is_known_before(monkeypatch, hp, foe, idle):
    """rt_shara_45 chose it 24 times among eight enemies (AI-679)."""
    s = _sipping(monkeypatch, hp, foe=foe)
    s.cur["possessions"]["effects"] = []
    assert care.no_heal_now(s) == idle
    if idle:
        assert care.heal(s)["outcome"] == idle and not s.log


def test_timed_healing_effect_delays_recasting_but_other_effects_do_not(monkeypatch):
    s = _session(monkeypatch)
    effect = dict(code="REHE", active=True, state="timed", remaining_s=2)
    s.cur["possessions"] = {"effects": [effect]}
    assert care.heal(s)["outcome"] == "effect_active" and not s.log
    effect["code"] = "CHML"
    assert care.heal(s)["outcome"] == "restored"


def _regen(s, *, gain=0, change=None):
    step = s.step

    def observe(tf, kind):
        raw = step(tf, kind)
        if kind == "heal_regen":
            assert s.selected and raw["mode"] == 1
            assert tf.frames == protocol.SHIM_FPS and not tf.lines
            raw["mp"] += gain
            raw.update(change or {})
        return raw

    s.step = observe


def test_waits_after_cast_cooldown_until_the_equipped_heal_is_affordable(monkeypatch):
    s = _session(monkeypatch, hp=64, mp=19)
    _regen(s, gain=10)

    result = care.heal(s)

    assert result["outcome"] == "restored"
    assert [use["mp"][0] for use in result["uses"]] == [19, 20]
    assert s.log.count("heal_magic") == 1
    casts = [i for i, name in enumerate(s.log) if name == "heal_cast"]
    assert s.log[casts[0] + 1 : casts[1]] == ["heal_settle", "heal_recover", "heal_regen", "heal_regen"]


def test_recovery_budget_is_shared_across_casts(monkeypatch):
    s = _session(monkeypatch, mp=18)
    monkeypatch.setattr(care, "MAX_REGEN_STEPS", 3)
    _regen(s, gain=10)

    result = care.heal(s)

    assert result["outcome"] == "low_magicka"
    assert s.log.count("heal_regen") == 3
    assert s.log.count("heal_cast") == 2


def test_no_regeneration_returns_after_the_first_flat_poll(monkeypatch):
    s = _session(monkeypatch, mp=19)
    _regen(s)

    assert care.heal(s)["outcome"] == "low_magicka"
    assert s.log[-2:] == ["heal_recover", "heal_regen"]


@pytest.mark.parametrize(
    ("change", "outcome"),
    [
        ({"hp": 55}, "unsafe"),
        ({"nearby": [{"ref": "10", "ft": 36, "dead": 0, "hostile": 1, "pos": [50, 0, 0]}]}, "unsafe"),
        ({"body": {"swimming": 1}}, "unsafe"),
        ({"mode": 2, "menu": "dialogue"}, "interrupted"),
        ({"top_menu": 1011}, "interrupted"),
        ({"fade_lock": 1}, "interrupted"),
        ({"cell_id": "0000003D"}, "interrupted"),
        ({"nearby_ok": 0}, "interrupted"),
        ({"valid": {"player": False, "cell": True, "im": True}}, "interrupted"),
        ({"mp": None}, "low_magicka"),
        ({"possessions": {"selected_spell": "00000002"}}, "no_confirmed_spell"),
    ],
)
def test_regen_stops_on_damage_danger_or_lost_evidence(monkeypatch, change, outcome):
    s = _session(monkeypatch, mp=10)
    s.cur["possessions"] = {"selected_spell": "00000136"}
    _regen(s, gain=10, change=change)

    assert care.heal(s)["outcome"] == outcome
    assert s.log[-1] == "heal_regen" and "heal_cast" not in s.log


@pytest.mark.parametrize(
    ("options", "obs", "outcome"),
    [
        ({"confirm": False}, {}, "no_confirmed_spell"),
        ({"mp": None}, {}, "low_magicka"),
        ({"mp": float("nan")}, {}, "low_magicka"),
        ({}, {"nearby_ok": 0}, "interrupted"),
        ({}, {"possessions": {"max_mp": 12, "items": [], "items_complete": True}}, "low_magicka"),
    ],
)
def test_regen_requires_confirmed_spell_and_safe_sample(monkeypatch, options, obs, outcome):
    s = _session(monkeypatch, **{"mp": 10, **options})
    s.cur.update(obs)

    assert care.heal(s)["outcome"] == outcome
    assert not {"heal_regen", "heal_cast"} & set(s.log)


def _known_touch_spell(s, *, max_mp=80, known=True, **changes):
    fid = "000A9367"
    s.cur["possessions"] = {
        "items": [],
        "items_complete": True,
        "spells": [{"id": fid}] if known else [],
        "max_mp": max_mp,
    }
    description = {
        "kind": "spell",
        "effects": [
            {
                "code": "FIDG",
                "range": "touch",
                "hostile": True,
                "detrimental": True,
                "magnitude": 6,
                **changes,
            }
        ],
    }
    s.magic.describe = lambda spell: description if spell == fid else {}


@pytest.mark.parametrize(("max_mp", "target"), [(80, 38), (40, 20)])
def test_heal_reserves_only_two_heals_or_half_capacity(monkeypatch, max_mp, target):
    s = _session(monkeypatch, hp=72, mp=19)
    _known_touch_spell(s, max_mp=max_mp)
    _regen(s, gain=2)

    result = care.heal(s)

    assert result["outcome"] == "restored"
    assert result["reserve"] == {"target_mp": target, "mp": [0, target], "gained_mp": target}
    assert s.log.count("heal_regen") == target // 2
    assert s.log.count("heal_cast") == 1 and s.log.count("heal_magic") == 1


def test_post_heal_reserve_uses_only_the_remaining_wait_budget(monkeypatch):
    s = _session(monkeypatch, hp=72, mp=9)
    _known_touch_spell(s)
    monkeypatch.setattr(care, "MAX_REGEN_STEPS", 3)
    _regen(s, gain=10)

    result = care.heal(s)

    assert result["outcome"] == "restored"
    assert result["reserve"] == {"target_mp": 38, "mp": [0, 20], "gained_mp": 20}
    assert s.log.count("heal_regen") == 3


@pytest.mark.parametrize(
    "options",
    [
        {"known": False},
        {"range": "target"},
        {"range": "self"},
        {"hostile": False},
        {"detrimental": False},
        {"code": "ABFA"},
        {"magnitude": 0},
    ],
)
def test_reserve_requires_an_observed_hostile_touch_damage_spell(monkeypatch, options):
    s = _session(monkeypatch, hp=72, mp=19)
    _known_touch_spell(s, **options)
    _regen(s, gain=10)

    result = care.heal(s)

    assert result["outcome"] == "restored" and "reserve" not in result
    assert "heal_regen" not in s.log


@pytest.mark.parametrize(("hp", "mp", "clean"), [(80, 19, True), (72, 57, True), (72, 19, False)])
def test_reserve_does_not_wait_without_need_after_a_clean_cast(monkeypatch, hp, mp, clean):
    s = _session(monkeypatch, hp=hp, mp=mp)
    s.new_game = clean
    _known_touch_spell(s)
    _regen(s, gain=10)

    assert care.heal(s)["outcome"] == "restored"
    assert "heal_regen" not in s.log


def test_reserve_stops_after_no_regeneration_or_new_danger(monkeypatch):
    s = _session(monkeypatch, hp=72, mp=19)
    _known_touch_spell(s)
    _regen(s)

    result = care.heal(s)
    assert result["outcome"] == "restored" and "reserve" not in result
    assert s.log.count("heal_regen") == 2  # One flat cooldown poll, then stop.

    s = _session(monkeypatch, hp=72, mp=19)
    _known_touch_spell(s)
    _regen(
        s, gain=1, change={"nearby": [{"ref": "10", "ft": 36, "dead": 0, "hostile": 1, "pos": [50, 0, 0]}]}
    )

    result = care.heal(s)
    assert result["outcome"] == "restored" and result["reserve"]["gained_mp"] == 1
    assert s.log.count("heal_regen") == 1


def test_reserve_does_not_treat_new_injury_as_restored(monkeypatch):
    s = _session(monkeypatch, hp=72, mp=19)
    _known_touch_spell(s)
    _regen(s, gain=1, change={"hp": 75})

    result = care.heal(s)
    assert result["outcome"] == "unsafe" and result["hp_after"] == 75
    assert s.log.count("heal_regen") == 1


def _wolf(dist):
    return dict(ref="FF0012B2", base="0003DB27", ft=36, type="CREA", dead=0, hostile=1,
                hp=10, hp_base=23, pos=[dist, 0, 0])


def test_critical_health_heals_once_with_a_foe_in_view_but_not_in_reach(monkeypatch):
    # Haiku v17v t19-t30: heal refused as unsafe five times at 10-16 of 144 HP, wolf 150-230 away.
    s = _session(monkeypatch, hp=20, mp=200)
    s.cur["nearby"] = [_wolf(320.0)]
    result = care.heal(s)
    assert s.log.count("heal_cast") == 1
    assert result["outcome"] == "partial" and "emergency" in result
    assert result["uses"][0]["hp"][1] > 20


def test_no_emergency_heal_with_the_foe_in_striking_reach_or_at_moderate_health(monkeypatch):
    close = _session(monkeypatch, hp=20, mp=200)
    close.cur["nearby"] = [_wolf(180.0)]  # v17w: a wolf bit from 141-197 units
    assert care.heal(close)["outcome"] == "unsafe" and "heal_cast" not in close.log
    moderate = _session(monkeypatch, hp=56, mp=200)
    moderate.cur["nearby"] = [_wolf(200.0)]
    result = care.heal(moderate)
    assert result["outcome"] == "unsafe" and "emergency" not in result


def test_last_stand_heals_once_with_the_foe_in_reach_when_nearly_dead(monkeypatch):
    # DeepSeek v15bb t92-t96: refused at 19.6 of 148 HP with a chasing Timber Wolf, then died.
    s = _session(monkeypatch, hp=10, mp=200)
    s.cur["nearby"] = [_wolf(120.0)]
    result = care.heal(s)
    assert s.log.count("heal_cast") == 1
    assert result["outcome"] == "partial" and "Last stand" in result["emergency"]


def test_a_vampire_is_told_and_an_outdoor_wait_into_daylight_is_refused():
    """AI-285: DeepSeek v15cg/v15ch waited 12 hours outside an Anvil smithy and the sun killed it."""
    from types import SimpleNamespace

    from vibqa.play import session as S

    effects = [
        {"code": "SUDG", "active": True, "magnitude": 4}, {"code": "VAMP", "active": True, "magnitude": 75}
    ]
    night_out = {"game_hour": 21.3, "cflags": 16, "possessions": {"effects": effects}}
    view = care.vampirism(night_out)
    assert view["stage_percent"] == 75 and "vampire" in view["rule"] and "now" not in view
    assert "now" in care.vampirism({**night_out, "game_hour": 12.0})
    assert care.vampirism({**night_out, "possessions": {"effects": effects[:1]}}) is None
    s = SimpleNamespace(new_game=True, cur=night_out)
    out = S.PlaySession._sun_wait(s, {"type": "set_hours", "hours": 12})
    assert out["outcome"] == "refused" and "daylight" in out["hint"]
    assert S.PlaySession._sun_wait(s, {"type": "set_hours", "hours": 3}) is None  # ends at 0:18
    s.cur = {**night_out, "cflags": 17}  # indoors
    assert S.PlaySession._sun_wait(s, {"type": "set_hours", "hours": 12}) is None


def test_a_standoff_heal_refused_in_striking_reach_says_refused(monkeypatch):
    """AI-283: Haiku v17be was told "Healed" seven times while each heal was refused."""
    s = _session(monkeypatch, hp=82, mp=200)
    s.cur["nearby"] = [_wolf(123.0)]
    ui_memory(s).heal_refused = (82.0, 123.0)
    result = care.heal(s)
    assert result["outcome"] == "unsafe" and "heal_cast" not in s.log
    assert "standoff" not in result and "Heal refused" in result["refused"]
    assert "123 units" in result["refused"]


def test_a_heal_refused_while_the_foe_stands_off_is_allowed_next_time():
    """Haiku v17av asked to heal five times while a Boar stood still 274 units away."""
    from types import SimpleNamespace

    boar = {"ref": "FF0012A7", "pos": [274.0, 0.0, 0.0], "hostile": 1, "dead": 0}
    s = SimpleNamespace(cur={"hp": 42.4, "pos": [0.0, 0.0, 0.0], "nearby": [boar], "mode": 1})
    assert not care._standoff(s)
    ui_memory(s).heal_refused = (42.4, 274.0)
    assert care._standoff(s)
    boar["pos"] = [200.0, 0.0, 0.0]  # it is closing in
    assert not care._standoff(s)
    boar["pos"] = [274.0, 0.0, 0.0]
    s.cur["hp"] = 30.0  # something is hurting you
    assert not care._standoff(s)


def test_a_vampire_fast_travel_into_daylight_is_refused_and_burning_opens_arena_doors():
    """AI-292: DeepSeek v15cq fast travelled at 1:30 to the Arena, arrived at 8:31 and burned to death
    at Arena District doors the pit guard refused."""
    from types import SimpleNamespace

    from vibqa.play import session as S

    effects = [
        {"code": "SUDG", "active": True, "magnitude": 4}, {"code": "VAMP", "active": True, "magnitude": 75}
    ]
    cur = {"game_hour": 1.5, "cflags": 16, "cell_id": "0x0000AC08", "pos": [0, 0, 0],
           "possessions": {"effects": effects}}
    far = SimpleNamespace(walk_estimates=lambda *a: (191490.0, {}))
    near = SimpleNamespace(walk_estimates=lambda *a: (30000.0, {}))
    s = SimpleNamespace(new_game=True, cur=cur, world=far, FAST_TRAVEL_UNITS_PER_HOUR=25000.0,
                        FAST_TRAVEL_UNKNOWN_HOURS=12.0)
    action = {"type": "fast_travel", "query": "Imperial City Arena"}
    out = S.PlaySession._sun_travel(s, action)
    assert out["outcome"] == "refused" and "daylight" in out["hint"] and "09:" in out["hint"]
    s.world = near  # 1.2 hours: arrives before dawn
    assert S.PlaySession._sun_travel(s, action) is None
    s.world = None  # no estimate: assume a long trip
    assert S.PlaySession._sun_travel(s, action)["outcome"] == "refused"
    s.cur = {**cur, "possessions": {"effects": []}}
    assert S.PlaySession._sun_travel(s, action) is None

    burning = {**cur, "game_hour": 8.6, "hp": 50.0, "mode": 1, "target": {"ref": "0x00037873"}}
    arena = SimpleNamespace(cur=burning, peak_hp=158.0, magic=None,
                            ARENA_PIT_GATES=S.PlaySession.ARENA_PIT_GATES,
                            ARENA_FIGHT_GATES=S.PlaySession.ARENA_FIGHT_GATES)
    assert S.PlaySession._arena_pit_unready(arena) is None  # district door: shelter
    arena.cur = {**burning, "target": {"ref": "0x00127671"}}
    assert S.PlaySession._arena_pit_unready(arena)["outcome"] == "refused"  # the fight door stays shut
    arena.cur = {**burning, "game_hour": 22.0}
    arena.cur["target"] = {"ref": "0x00037873"}
    assert S.PlaySession._arena_pit_unready(arena)["outcome"] == "refused"  # not burning: guarded


def test_a_sleeping_person_is_marked_asleep_and_found_by_survey():
    """AI-294: DeepSeek v15cr, a vampire at full stage, searched the Anvil guild for sleepers by guess."""
    from types import SimpleNamespace

    from vibqa.play import protocol as P
    from vibqa.play import vision

    def npc(n, x, **state):
        return {"ref": f"0x0000BC7{n}", "base": f"0x0000A28{n}", "ft": 35, "pos": [x, 0.0, 0.0], "dead": 0,
                "hostile": 0, **state}

    obs = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0],
           "nearby": [npc(6, 100.0, sit_sleep=9), npc(7, 200.0, sit_sleep=4), npc(8, 300.0)]}
    rows = {r["ref"]: r for r in P.nearby_of(obs, lambda ref, base: f"Person {ref}")}
    assert rows["0000BC76"]["asleep"] is True and "sitting" not in rows["0000BC76"]
    assert rows["0000BC77"]["sitting"] is True and "asleep" not in rows["0000BC77"]
    assert "asleep" not in rows["0000BC78"] and "sitting" not in rows["0000BC78"]
    s = SimpleNamespace(cur=obs, name_of=lambda ref, base: f"Person {ref}", world=None)
    hits = vision._live(s, "sleeping")
    assert [h["ref"] for h in hits] == ["0000BC76"] and hits[0]["asleep"] is True


def test_feeding_waits_out_the_animation_and_a_sleeping_trainer_is_not_refused(monkeypatch):
    """AI-295: DeepSeek v15ct fed on Huurwen, then pressed sneak six times inside the feeding animation."""
    from types import SimpleNamespace

    from vibqa.play import progress, skills
    from vibqa.play import session as S
    from vibqa.play import v3 as V3

    steps = []
    s = SimpleNamespace(cur={"mode": 2}, opt=SimpleNamespace(width=640, height=480), seq=0,
                        FEED_SETTLE_FRAMES=S.PlaySession.FEED_SETTLE_FRAMES)
    s.step = lambda tf, kind: steps.append((kind, tf.frames)) or {"frames_run": tf.frames}
    menu = {"kind": "message", "options": [{"i": 0, "label": "Feed"}, {"i": 1, "label": "Pickpocket"}]}
    monkeypatch.setattr(V3, "menu_of", lambda *a, **k: menu)
    monkeypatch.setattr(skills, "menu_select", lambda _s, i: {"outcome": "clicked", "steps": 1, "frames": 22})
    out = S.PlaySession._menu_select_then_settle(s, 0)
    assert steps == [("feed_settle", S.PlaySession.FEED_SETTLE_FRAMES)] and "fed" in out
    steps.clear()
    assert "fed" not in S.PlaySession._menu_select_then_settle(s, 1) and not steps

    t = SimpleNamespace(progress=progress.Progress(), _trainer_refused=None)
    t.progress.lesson_prices = {"0000BC8D": {"skill": "Block", "cost": 200}}
    gold = {"items": [{"id": "0000000F", "count": 122}], "items_complete": True}
    row = {"ref": "0x0000BC8D", "ft": 35, "pos": [50.0, 0.0, 0.0], "dead": 0, "hostile": 0}
    t.cur = {"mode": 1, "pos": [0.0, 0.0, 0.0], "possessions": gold, "nearby": [{**row, "sit_sleep": 9}]}
    monkeypatch.setattr(S.opportunities, "lesson_ok", lambda *a: False)
    monkeypatch.setattr(S.opportunities, "lesson_reserve", lambda *a: 3000)
    monkeypatch.setattr(S.opportunities, "free_practice", lambda *a: None)
    action = {"type": "go_to", "ref": "0000BC8D"}
    assert S.PlaySession._unaffordable_trainer(t, action) is None  # asleep: going to feed
    t.cur = {**t.cur, "nearby": [{**row, "sit_sleep": 0}]}
    assert S.PlaySession._unaffordable_trainer(t, action)["outcome"] == "refused"

def test_conditions_list_sources_and_call_out_a_disease_that_becomes_vampirism():
    # AI-301: DeepSeek caught Porphyric Hemophilia and turned into a vampire without knowing it.
    names = {"DRFA": "Drain Fatigue", "FOAT": "Fortify Attribute", "DRAT": "Drain Attribute"}
    docs = {"0003DB3D": {"name": "Porphyric Hemophilia", "kind": "disease"},
            "00022A6E": {"name": "Warrior Birthsign", "kind": "ability"},
            "00008B72": {"name": "BrainRot", "kind": "disease"}}
    catalog = SimpleNamespace(effect_name=lambda c: names.get(c, c), describe=lambda f: docs.get(f, {}))
    effects = [
        {"code": "FOAT", "active": True, "magnitude": 10, "spell_id": "00022A6E"},
        {"code": "FOAT", "active": True, "magnitude": 10, "spell_id": "00022A6E"},
        {"code": "DRFA", "active": True, "magnitude": 10, "spell_id": "0003DB3D"},
        {"code": "DRAT", "active": False, "magnitude": 1, "spell_id": "00008B72"},
        {"code": "FOAT", "active": True, "magnitude": 5, "remaining_s": 42.0, "spell_id": "FF000976"},
    ]
    obs = {"possessions": {"effects_valid": True, "effects": effects}}
    got = care.conditions(obs, catalog)
    first, *rest = got["on_you"]
    assert first == {"source": "Porphyric Hemophilia", "kind": "disease", "effects": ["Drain Fatigue 10"]}
    assert rest[-1] == {"source": "Warrior Birthsign", "kind": "ability", "effects": ["Fortify Attribute 10"]}
    assert rest[0]["effects"] == ["Fortify Attribute 5 (42s left)"]
    assert got["diseases"] == ["Porphyric Hemophilia"] and "altar" in got["cure"]
    assert "Vampirism" in got["warning"]
    assert care.conditions({"possessions": {"effects_valid": False, "effects": effects}}, catalog) is None
    vamp = care.vampirism({"possessions": {"effects": [{"code": "VAMP", "active": True, "magnitude": 50}]}})
    assert "guards may attack" in vamp["feeding"] and "Raminus Polus" in vamp["cure"]


def test_low_hp_with_a_far_foe_says_break_line_of_sight_before_healing():
    # AI-306: Haiku v17ce healed in the open while a Bandit Bowman ~1000 units away kept hitting it.
    from vibqa.play import danger

    bowman = dict(ref="FF00174F", name="Bandit Bowman", dist=996, hostile=True, dead=False, health_pct=100)
    far = danger.engagement(dict(hp=17, max_hp=134, nearby=[bowman]))
    assert "line of sight" in far["advice"] and "996" in far["advice"]
    near = danger.engagement(dict(hp=17, max_hp=134, nearby=[dict(bowman, dist=200)]))
    assert near["advice"].startswith("Low HP with a hostile near")


def test_a_locked_home_is_not_retried_until_hours_have_passed():
    # AI-307: Haiku v17cf activated the locked Gweden Farm door six times and the run stalled.
    from vibqa.play import session as play

    door = {"ref": "0x00092637", "name": "Wooden Door to Gweden Farm", "type": "DOOR"}
    s = SimpleNamespace(cur={"game_hour": 1.6, "target": door},
                        turns=[{"action": {"type": "activate"}, "before": {"target": door}}])
    message = {"kind": "message", "text": ["The door is locked and no one seems to be home."], "options": []}
    play.PlaySession._note_locked_home(s, message)
    assert s.locked_homes == {"00092637": 1.6}
    refused = play.PlaySession._locked_home(s, {"type": "activate"})
    assert refused["outcome"] == "refused" and "no one is home" in refused["hint"]
    s.cur = dict(s.cur, game_hour=4.0)
    assert play.PlaySession._locked_home(s, {"type": "activate"}) is None
    other = SimpleNamespace(cur={"game_hour": 1.6, "target": door}, turns=[])
    assert play.PlaySession._locked_home(other, {"type": "activate"}) is None

def test_a_destroyed_altar_is_shown_and_not_walked_to():
    # AI-308: Knights of the Nine desecrates the Anvil chapel and SetDestroyed's its altars; the shim
    # reports form flag 0x2000 as "destroyed" and the agent stops walking to them for a cure.
    from vibqa.play import protocol as P
    from vibqa.play import session as play

    obs = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "nearby": [
        {"ref": "0x0006C404", "base": "0x0006A8E7", "ft": 18, "pos": [100.0, 0.0, 0.0], "destroyed": 1},
        {"ref": "0x0006C403", "base": "0x0006A8E8", "ft": 18, "pos": [200.0, 0.0, 0.0]},
    ]}
    rows = P.nearby_of(obs, lambda ref, base: "Altar")
    assert [r.get("destroyed") for r in rows] == [True, None]
    s = SimpleNamespace(cur=obs, name_of=lambda ref, base: "Altar of Kynareth")
    refused = play.PlaySession._destroyed_ref(s, {"type": "go_to", "ref": "0006C404"})
    assert refused["outcome"] == "refused" and "another town" in refused["hint"]
    assert play.PlaySession._destroyed_ref(s, {"type": "go_to", "ref": "0006C403"}) is None

def test_destroyed_altars_are_remembered_and_marked_in_a_later_survey():
    # AI-308: Haiku v17ci (`20261219_112713_0c9f`) was refused at the Altar of Dibella at t3, left, and
    # came back at t285 to try it again.
    from vibqa.play import session as play

    inside = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "nearby": [
        {"ref": "0x0006C3FF", "base": "0x0006A8E6", "ft": 18, "pos": [100.0, 0.0, 0.0], "destroyed": 1},
    ]}
    s = SimpleNamespace(cur=inside, name_of=lambda ref, base: "Altar of Dibella")
    assert play.PlaySession._note_destroyed(s) == {"0006C3FF": "Altar of Dibella"}
    s.cur = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "nearby": []}  # outside, the altar not loaded
    refused = play.PlaySession._destroyed_ref(s, {"type": "go_to", "ref": "0006C3FF"})
    assert refused["outcome"] == "refused" and "potion merchant" in refused["hint"]


@pytest.mark.parametrize("name,told", [("Altar of Dibella", True), ("Cairn Bolete", False)])
def test_a_picked_mushroom_is_no_desecrated_chapel(name, told):
    # onward_try_003: the game marks picked plants as destroyed too, and every survey told of ruined altars.
    from vibqa.play import session as play

    s = SimpleNamespace(cur={"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "nearby": [
        {"ref": "0x0003FCD0", "base": "0x0006251B", "ft": 31, "pos": [100.0, 0.0, 0.0], "destroyed": 1}]},
        name_of=lambda ref, base: name)
    refused = play.PlaySession._destroyed_ref(s, {"type": "go_to", "ref": "0003FCD0"})
    assert refused["outcome"] == "refused" and ("another town" in refused["hint"]) is told
    s.cur["nearby"], hit = [], {"ref": "0003FCD0", "name": name}
    assert play.PlaySession._mark_destroyed(s, [hit]) is told and hit["destroyed"]
    assert not play.PlaySession._mark_destroyed(s, [])


def test_a_cure_disease_spell_beyond_the_players_restoration_points_to_a_chapel():
    # AI-310: Haiku v17cl (`20261219_122104_1210` t478) found Cure Disease sellers; the spell needs 75.
    from vibqa.play import session as play

    hits = [{"name": "Tumindil", "possible_spells": [
        {"name": "Cure Disease", "school": "Restoration", "base_min_skill": 75}]}]
    s = SimpleNamespace(saved_stats={"skills": {"Restoration": 41}})
    note = play.PlaySession._cure_spell_note(s, "spell merchant cure disease", hits)
    assert "Restoration 75" in note and "yours is 41" in note and "Skingrad" in note
    s.saved_stats["skills"]["Restoration"] = 80
    assert play.PlaySession._cure_spell_note(s, "spell merchant cure disease", hits) is None
    assert play.PlaySession._cure_spell_note(s, "potion merchant", hits) is None


def test_a_side_altar_message_points_to_the_altar_of_the_nine():
    # AI-310: Haiku v17cm activated Skingrad's side altars ten times for a cure.
    menu = {"kind": "message", "options": [{"i": 0, "label": "Done"}], "text": [
        "Make a pilgrimage to a Wayshrine of Julianos, and henceforth receive a blessing at Julianos' "
        "holy altars."]}
    care.annotate_altar(menu)
    assert "Altar of the Nine" in menu["note"]
    other = {"kind": "message", "text": ["Travel to Skingrad?"], "options": []}
    care.annotate_altar(other)
    assert "note" not in other

def test_a_locked_exit_is_refused_while_enemies_are_close():
    # AI-311: Haiku v17cn walked back to the Gweden farmhouse door ("Needs a key") four times while the
    # Siren's Deception gang hit it, and died.
    from vibqa.play import session as play

    door = {"ref": "0x0003D4F9", "base": "0x00000001", "ft": 24, "pos": [30.0, 0.0, 0.0]}
    signy = {"ref": "0x0003AA86", "base": "0x0003AA87", "ft": 35, "pos": [120.0, 0.0, 0.0], "life": 0,
             "dead": 0, "hostile": 1, "hp": 80.0, "hp_base": 90.0}
    s = SimpleNamespace(cur={"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "nearby": [door, signy]},
                        blocked_gates={"0003D4F9": ([30.0, 0.0, 0.0], [-30.0, 0.0])})
    refused = play.PlaySession._locked_exit_in_fight(s, {"type": "go_to", "ref": "3D4F9"})
    assert refused["outcome"] == "refused" and "trapped" in refused["hint"]
    s.cur = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "nearby": [door]}  # no enemy: the walk is allowed
    assert play.PlaySession._locked_exit_in_fight(s, {"type": "go_to", "ref": "0003D4F9"}) is None
    s.blocked_gates = {}
    s.cur["nearby"] = [door, signy]
    assert play.PlaySession._locked_exit_in_fight(s, {"type": "go_to", "ref": "0003D4F9"}) is None
    # v17co: both farmhouse doors are load doors, which blocked_gates never records.
    s.keyed_doors = {"0003D4F9"}
    refused = play.PlaySession._locked_exit_in_fight(s, {"type": "go_to", "ref": "0003D4F9"})
    assert refused["outcome"] == "refused"

def test_fast_travel_from_the_game_opens_the_map_itself_in_every_goal():
    """AI-312: DeepSeek v15dp sent it from the game three times and the session ended. amulet_try_001 opened
    and closed the map four times, as only a preparing goal had the whole trip in one action."""
    from vibqa.play import session as play

    s = SimpleNamespace(new_game=True, goal={"id": "deliver_amulet"})
    fast = {"action": {"type": "fast_travel", "query": "Skingrad"}}
    assert play.PlaySession._menu_kind_for(s, fast, {"mode": "game", "menu": None}) == "map"
    assert play.PlaySession._menu_kind_for(s, fast, {"menu": {"kind": "dialogue"}}) == "dialogue"
    walk = {"action": {"type": "go_to", "ref": "0001DBFB"}}
    assert play.PlaySession._menu_kind_for(s, walk, {"mode": "game", "menu": None}) is None

def test_live_gold_reads_the_watched_count_then_the_possessions():
    from vibqa.play import session as play

    assert play.PlaySession._live_gold({"watch": {"i0000000F": 160}}) == 160
    bag = {"items": [{"id": "0x0000000F", "count": 42}], "items_complete": True}
    assert play.PlaySession._live_gold({"possessions": bag}) == 42
    assert play.PlaySession._live_gold({"possessions": {"items": [], "items_complete": True}}) == 0
    assert play.PlaySession._live_gold({}) is None

def test_a_door_is_aimed_at_its_middle_not_its_base():
    # AI-316: from 48 units the old aim at a door's base +15 pitched Haiku's view 80 degrees to the floor.
    from vibqa.play import skills

    obs = {"pos": [-646.5, 3776.1, -8666.1], "rot": [0.0, 0.0]}
    door = {"type": "DOOR", "pos": [-648.0, 3824.0, -8648.0]}
    crate = {"type": "CONT", "pos": [-648.0, 3824.0, -8648.0]}
    assert skills.aim_pitch_deg(obs, door, 48.0) < skills.aim_pitch_deg(obs, crate, 48.0)
    assert abs(skills.aim_pitch_deg(obs, door, 48.0)) < 45.0


def test_walks_that_keep_stopping_in_the_water_are_refused():
    # AI-315: DeepSeek v15ds sent travel to the Anvil door 40 times from one spot in the harbor.
    from vibqa.play import session as play

    spot = {"pos": [-187722.0, -35499.0, -97.0]}
    turns = [{"actor": "model", "action": {"type": "travel", "option": 0}, "after": spot} for _ in range(8)]
    wet = {"pos": spot["pos"], "body": {"in_water": 1, "swimming": 1}}
    s = SimpleNamespace(new_game=True, cur=wet, turns=turns)
    refused = play.PlaySession._wedged_in_water(s, {"type": "travel", "option": 0})
    assert refused["outcome"] == "refused" and "too steep" in refused["hint"]
    s.cur = {"pos": spot["pos"], "body": {"in_water": 0, "swimming": 0}}  # ashore: no refusal
    assert play.PlaySession._wedged_in_water(s, {"type": "travel", "option": 0}) is None
    moving = [{**t, "after": {"pos": [-187722.0 + 400 * i, -35499.0, -97.0]}} for i, t in enumerate(turns)]
    s.cur, s.turns = wet, moving
    assert play.PlaySession._wedged_in_water(s, {"type": "travel", "option": 0}) is None
    # AI-322: the way out is a swim along the shore: move is never refused, and refused turns
    # do not count as walks (DeepSeek f7c3 stalled with every move refused too).
    s.turns = turns
    assert play.PlaySession._wedged_in_water(s, {"type": "move", "dir": "right", "ms": 3000}) is None
    refused_rows = [{**t, "result": {"outcome": "refused"}} for t in turns]
    s.turns = refused_rows
    assert play.PlaySession._wedged_in_water(s, {"type": "travel", "option": 0}) is None


def test_running_is_refused_once_escapes_keep_failing_with_a_foe_near():
    # AI-317: Haiku v17cs ignored the trapped alert eleven times and died running without a swing.
    from collections import deque

    from vibqa.play import progress as pr
    from vibqa.play import session as play

    flight = deque([("hostile_near", 135.0), ("hostile_near", 135.0), ("unsafe", 135.0),
                    ("hp_drop", 121.0), ("arrived_no_target", 114.0), ("unsafe", 107.0)], maxlen=10)
    prog = SimpleNamespace(_flight=flight)
    prog.trapped = lambda: pr.Progress.trapped(prog)
    imp = {"ref": "0xFF001BD3", "base": "0x00012345", "ft": 35, "pos": [200.0, 0.0, 0.0], "life": 0,
           "dead": 0, "hostile": 1, "hp": 60.0, "hp_base": 60.0}
    s = SimpleNamespace(new_game=True, progress=prog, name_of=lambda r, b: "Imp", names_index=None,
                        cur={"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "nearby": [imp]})
    refused = play.PlaySession._trapped_flight(s, {"type": "evade", "option": 0})
    assert refused["outcome"] == "refused" and "attack Imp (FF001BD3)" in refused["hint"]
    assert play.PlaySession._trapped_flight(s, {"type": "attack", "ref": "FF001BD3"}) is None
    assert play.PlaySession._trapped_flight(s, {"type": "heal"}) is None  # care decides heals
    # AI-337: an unhurt foe out past the pursuit distance is not what has been hurting you.
    s.cur = {**s.cur, "nearby": [{**imp, "pos": [427.0, 0.0, 0.0]}]}
    assert play.PlaySession._trapped_flight(s, {"type": "travel", "option": 0}) is None
    s.cur = {**s.cur, "nearby": [{**imp, "pos": [427.0, 0.0, 0.0], "hp": 40.0}]}  # hurt: it was fought
    assert play.PlaySession._trapped_flight(s, {"type": "travel", "option": 0})["outcome"] == "refused"
    s.cur = {**s.cur, "nearby": []}  # nobody near any more: walking is fine
    assert play.PlaySession._trapped_flight(s, {"type": "evade", "option": 0}) is None
    flight.clear()
    flight.extend([("arrived", 135.0)] * 6)
    s.cur["nearby"] = [imp]
    assert play.PlaySession._trapped_flight(s, {"type": "go_to", "ref": "0001DBFB"}) is None

def test_a_goal_to_buy_gear_points_to_looting_it():
    # AI-318: Haiku kept "Earn gold from lawful work for repairs and a shield" first.
    from vibqa.play import agenda

    assert agenda._buys_gear("Earn gold from lawful work for repairs and a shield")
    assert agenda._buys_gear("Buy a Steel Cuirass from the smith")
    assert agenda._buys_gear("Earn gold for a Leather Shield upgrade and leg armor")
    assert not agenda._buys_gear("Repair worn weapon and shield at a smith")
    assert not agenda._buys_gear("Earn gold from Fighters Guild contracts for repairs")
    assert not agenda._buys_gear("Find a better weapon, shield and armor by looting bandits")


def test_a_door_into_a_place_that_beat_you_carries_the_danger():
    # AI-320: DeepSeek b8e0 took Fort Strand's door to shelter from the sun and died to its Marauders.
    from types import SimpleNamespace

    from vibqa.play.session import PlaySession

    strong = {"0003DC62": {"name": "Marauder", "you_lost": 66, "it_lost_pct": 11, "cells": ["00015E3C"]}}
    world = SimpleNamespace(door_destination=lambda ref: "0x00015E3C" if ref == "0003EC70" else "0x00000001")
    fake = SimpleNamespace(too_strong=strong, world=world)
    visible = {"nearby": [{"ref": "0x0003EC70", "type": "DOOR"}, {"ref": "0x0003EC71", "type": "DOOR"}],
               "target": None}
    PlaySession._flag_dangerous_places(fake, visible)
    assert "Marauders beat you here before" in visible["nearby"][0]["danger"]
    assert "danger" not in visible["nearby"][1]
    assert "cell" not in visible["nearby"][0]


def test_a_remembered_foe_is_recognized_whichever_way_its_id_is_written():
    # AI-321: memory saved "0001E5F6" (nearby_raw) while the shim reports "0x0001E5F6", so
    # beat_you_before never fired and the memory file filled with duplicates.
    from types import SimpleNamespace

    from vibqa.play.session import PlaySession

    strong = {"0001E5F6": {"name": "Timber Wolf", "you_lost": 58, "it_lost_pct": 0, "cells": []}}
    fake = SimpleNamespace(too_strong=strong, beaten={}, cfg=None, driver=None)
    obs = {"cell_id": "0x00007BA0",
           "nearby": [{"ref": "0xFF001BF0", "base": "0x0001E5F6", "hostile": 1, "dead": 0}]}
    visible = {"nearby": [{"ref": "FF001BF0", "hostile": True, "dead": False}]}
    PlaySession._compare_to_beaten(fake, visible, obs)
    assert "Timber Wolf" in visible["nearby"][0]["beat_you_before"]
    assert strong["0001E5F6"]["cells"] == ["00007BA0"]


def test_a_placeholder_give_up_or_one_in_a_fight_is_refused_once():
    # AI-323: Haiku 269e sent give_up "placeholder" at 32 HP meaning to drink a potion.
    from vibqa.play import session as play

    s = SimpleNamespace(new_game=True, turns=[], cur={"hp": 32.0, "pos": [0.0, 0.0, 0.0], "nearby": []})
    refused = play.PlaySession._hasty_give_up(s, {"type": "give_up", "reason": "placeholder"})
    assert refused["outcome"] == "refused" and "use heal" in refused["hint"]
    real = {"type": "give_up", "reason": "The quest cannot be finished from this save: Kvatch is gone."}
    assert play.PlaySession._hasty_give_up(s, real) is None
    s.cur["nearby"] = [{"ref": "0xFF000010", "base": "0x00012345", "ft": 36, "pos": [200.0, 0.0, 0.0],
                        "dead": 0, "hostile": 1}]
    assert play.PlaySession._hasty_give_up(s, real)["outcome"] == "refused"
    s.turns = [{"actor": "model", "action": {"type": "give_up", "reason": "placeholder"}}]
    assert play.PlaySession._hasty_give_up(s, real) is None  # asked twice
    # life_01_001 was done one frame before the game was.
    s.opt, s.goal = SimpleNamespace(goal="deliver_amulet"), judge.load_goal("deliver_amulet")
    s.driver = SimpleNamespace(name="codex-cli")
    assert play.PlaySession._hasty_give_up(s, {"type": "done"})["outcome"] == "refused"
    # shara_after_006 was done twice while Martin was being welcomed. The game ends the session itself.
    s.turns = [{"actor": "model", "action": {"type": "done"}}] * (play.PlaySession.DONE_MEANT - 1)
    assert "listen" in play.PlaySession._hasty_give_up(s, {"type": "done"})["hint"]
    s.turns.append(s.turns[0])
    assert play.PlaySession._hasty_give_up(s, {"type": "done"}) is None
    s.turns, s.opt, s.goal = [], SimpleNamespace(goal="other"), {}
    assert play.PlaySession._hasty_give_up(s, {"type": "done"}) is None  # nothing to check it by


def test_route_legs_that_keep_timing_out_in_the_water_are_refused_even_while_moving():
    # AI-326: DeepSeek f3d7 swam a 53,000-unit route to Fort Strand, 400 units per timed-out leg.
    from vibqa.play import session as play

    wet = {"body": {"in_water": 1, "swimming": 1}}
    turns = [{"actor": "model", "action": {"type": "travel", "option": 0}, "result": {"outcome": "timeout"},
              "after": {**wet, "pos": [400.0 * i, 0.0, -97.0]}} for i in range(8)]
    s = SimpleNamespace(new_game=True, cur={**wet, "pos": [3200.0, 0.0, -97.0]}, turns=turns)
    refused = play.PlaySession._wedged_in_water(s, {"type": "travel", "option": 0})
    assert refused["outcome"] == "refused" and "runs through water" in refused["hint"]
    for t in turns:
        t["result"] = {"outcome": "arrived"}
    assert play.PlaySession._wedged_in_water(s, {"type": "travel", "option": 0}) is None


def test_a_surveyed_door_into_a_place_that_beat_you_is_flagged():
    # AI-326: Fort Strand's door in DeepSeek f3d7's survey (t296) had a ref but no cell, so no danger.
    from vibqa.play.session import PlaySession

    strong = {"0003DC62": {"name": "Marauder", "you_lost": 66, "it_lost_pct": 11, "cells": ["00015E3C"]}}
    world = SimpleNamespace(door_destination=lambda ref: "0x00015E3C" if "3EC70" in ref else None)
    fake = SimpleNamespace(too_strong=strong, world=world)
    visible = {"survey": [{"name": "Old Wooden Door to Fort Strand", "ref": "0003EC70", "cell": None},
                          {"name": "Old Wooden Door to Fort Wariel", "ref": None, "cell": "0000A864"}]}
    PlaySession._flag_dangerous_places(fake, visible)
    assert "Marauders beat you here before" in visible["survey"][0]["danger"]
    assert "danger" not in visible["survey"][1]


def test_a_vampire_outdoors_before_dawn_is_shown_the_nearest_interior_doors():
    # AI-327: DeepSeek f3d7 stood by a fort at 3:53 and walked 9,500 units back to Anvil for a "building".
    from vibqa.play import care
    from vibqa.play.session import PlaySession

    obs = {"cell_id": "0x0000AC2B", "pos": [0.0, 0.0, 0.0], "game_hour": 3.9, "cflags": 0,
           "possessions": {"effects": [{"code": "VAMP", "active": True, "magnitude": 25}]}}
    note = care.vampirism(obs)
    assert "cave, mine, fort or ruin" in note["rule"] and "Sunrise in about 2.1" in note["dawn"]
    assert "dawn" not in care.vampirism({**obs, "game_hour": 1.0})
    doors = [{"ref": "0003EC70", "name": "Door to Fort Strand", "pos": [1200.0, 0.0, 0.0]},
             {"ref": "00000002", "name": "Door to Anvil", "pos": [300.0, 0.0, 0.0]},
             {"ref": "00000003", "name": "Door to Hrota Cave", "pos": [5000.0, 0.0, 0.0]}]
    dest = {"0003EC70": "0x00015E3C", "00000002": "0x0000AC08", "00000003": "0x00002222"}
    world = SimpleNamespace(
        exits=lambda cell, pos, prev, limit: doors, door_destination=lambda ref: dest.get(ref),
        area_kind=lambda c: "separate exterior" if c == "0x0000AC08" else "interior", place=lambda c: c)
    fake = SimpleNamespace(world=world, too_strong={"x": {"cells": ["00015E3C"]}})
    near = PlaySession._nearest_shelter(fake, obs)
    assert [r["name"] for r in near] == ["Door to Fort Strand", "Door to Hrota Cave"]
    assert "shelter all the same" in near[0]["caution"] and "caution" not in near[1]


def test_a_plan_with_an_extra_key_is_kept_not_rejected():
    # AI-328: Haiku e542 ended driver_invalid after a plan carrying "claim" was rejected.
    from vibqa.play.session import PlaySession

    goal = {"horizon": "short", "goal": "Leave the cave", "difficulty": "low", "need": "none",
            "reason": "Imps dead", "minimum": 0}
    fake = SimpleNamespace(progress=SimpleNamespace(agenda=SimpleNamespace(goals=[])))
    parsed = {"action": {"type": "plan", "goals": [goal], "claim": "x"}, "why": "w"}
    out = PlaySession._keep_goals(fake, parsed)
    assert out["action"] == {"type": "plan", "goals": [goal]}


def test_the_map_menu_on_another_tab_says_to_pick_the_world_map_tab():
    # AI-330: Haiku d6c1 took the map's quest tab for the journal and closed it instead of fast travelling.
    from vibqa.play import v3

    quests = {"mode": 2, "top_menu": 1023, "menu_tiles": [{"i": 1, "p": 0, "n": "map_quest_text", "v": 1}]}
    assert "World map tab" in v3.menu_of(quests, clean=True)["hint"]
    # AI-336: the model sees public_menu's copy; it had dropped the hint, so Haiku cc2f looped map open/close.
    assert "World map tab" in v3.public_menu(v3.menu_of(quests, clean=True))["hint"]
    world ={"mode": 2, "top_menu": 1023, "menu_tiles": [{"i": 1, "p": 0, "n": "map_world_map", "v": 1}]}
    shown = v3.menu_of(world, clean=True)
    assert shown["world_map"] is True and "hint" not in shown


def test_the_disease_cure_points_to_town_chapels_not_ruins_named_chapel():
    # AI-335: Haiku d1f9 chose Cadlew Chapel, a ruin held by foes, to cure Blood Lung and died there.
    from vibqa.play import care as care_mod

    assert "town chapel's main altar" in care_mod.DISEASE_CURE
    assert "Cadlew Chapel, is a dungeon" in care_mod.DISEASE_CURE



def test_a_fight_uses_the_small_heal_whatever_is_listed_or_selected():
    from types import SimpleNamespace

    from vibqa.play import duel

    def heal(size):
        return [dict(effect="Restore Health", range="self", magnitude=size, duration=0, hostile=False,
                     detrimental=False)]

    book = {"000A9822": dict(name="Heal Major Wounds", kind="spell", effects=heal(25)),
            "00000136": dict(name="Heal Minor Wounds", kind="spell", effects=heal(8)),
            "000A97DF": dict(name="Flare", kind="spell", effects=[dict(heal(9)[0], effect="Fire Damage")])}
    magic = SimpleNamespace(describe=lambda fid: book.get(fid, {}))
    both = [{"id": f"0x{f}"} for f in book]
    assert duel.fight_heal(both, magic, "000A9822") == ("00000136", "Heal Minor Wounds")
    assert duel.fight_heal(both[:1], magic, None) == ("000A9822", "Heal Major Wounds")
    assert duel.fight_heal(both[2:], magic, None) == (None, None) == duel.fight_heal(None, None, None)


def test_an_altar_blesses_again_after_midnight():
    # life_01_011: cured, sick again within the hour, and refused after a ride across half the country.
    done = {"kind": "message", "text": ["Rejoice! Through faith, your afflictions are banished!"]}
    refused = {"kind": "message", "text": ["You've already received your blessing this day."]}
    s = SimpleNamespace(_stash={"hours": 10.0})
    assert care.next_blessing(s) == 0 and care.next_blessing(SimpleNamespace()) == 0
    care.note_blessing(s, {"kind": "message", "text": ["Travel to Chorrol?"]}, 9.5)
    care.note_blessing(s, done, None)
    assert care.next_blessing(s) == 0
    care.note_blessing(s, done, 9.5)
    assert care.next_blessing(s) == 15
    s._stash["hours"] = 20.0  # half past seven in the evening, and the altar says no
    care.note_blessing(s, refused, 19.5)
    assert care.next_blessing(s) == 5
    s._stash["hours"] = 24.6
    assert care.next_blessing(s) == 0


def test_a_spell_list_scrolled_past_its_heading_still_offers_the_heal(monkeypatch):
    """onward_try_009 knew two heals and read "no_heal": the heading "Spells" was above the rows shown, and a
    first click on a row out of view only scrolls."""
    s = _session(monkeypatch)
    menu, click, clicks = v3.menu_of, skills.menu_select, []

    def scrolled(raw, **kwargs):
        out = menu(raw, **kwargs)
        for row in (out or {}).get("options") or ():
            row.pop("category", None)
        if out and out["kind"] == "magic":
            out["options"].insert(0, dict(i=9, label="Heal", category="Scrolls", stats={"magicka_cost": 0}))
        return out

    def scrolls_first(session, option):
        clicks.append(option)
        return click(session, option) if len(clicks) > 1 else dict(steps=1, frames=10, outcome="scrolled")

    monkeypatch.setattr(v3, "menu_of", scrolled)
    monkeypatch.setattr(skills, "menu_select", scrolls_first)
    assert care.heal(s)["outcome"] == "restored" and clicks == [1, 1]


@pytest.mark.parametrize("after, moved, hit, says", [
    (30, 0, 20.0, "under_fire"), (30, 400, 20.0, None), (30, 0, 0.0, None), (45, 0, 20.0, None)])
def test_a_spot_where_healing_came_to_nothing_is_left(monkeypatch, after, moved, hit, says):
    """batch1_good_041 healed five times on a ledge, and had less each time (AI-809)."""
    s = _sipping(monkeypatch, 40)
    s.cur["possessions"]["effects"] = []

    def run(self):
        self.uses.append({"name": "Heal"})
        s.cur["hp"] = after
        return "unsafe"

    monkeypatch.setattr(care._Recovery, "run", run)
    care.heal(s)
    s.cur["pos"] = [s.cur["pos"][0] + moved, *s.cur["pos"][1:]]
    monkeypatch.setattr(care.danger, "assess", lambda obs, turns: {
        "recent_damage_hp": hit, "in_danger": False})
    assert care.no_heal_now(s) == says


@pytest.mark.parametrize("hp, mp, code, says", [
    (542.0, -18.0, "STMA", "low_magicka"), (400.0, -18.0, "STMA", None), (542.0, 60.0, "STMA", None),
    (542.0, -18.0, "FOMA", None)])
def test_no_heal_while_the_magicka_for_it_cannot_come_back(monkeypatch, hp, mp, code, says):
    """vanilla_new_good_062 chose it 14 times, with -18 magicka and Astral Vapors. Worse hurt she may."""
    s = _sipping(monkeypatch, 542)
    s.cur["mp"] = -18.0
    monkeypatch.setattr(care._Recovery, "at_once", lambda self: None)
    monkeypatch.setattr(care._Recovery, "run", lambda self: "low_magicka")
    assert care.no_heal_now(s) is None
    care.heal(s)
    s.cur["hp"], s.cur["mp"] = hp, mp
    s.cur["possessions"]["effects"] = [{"code": code, "active": True, "state": "ongoing"}]
    assert care.no_heal_now(s) == says


@pytest.mark.parametrize("due, says", [(False, "silenced"), (True, None)])
def test_silenced_with_no_potion_due_heal_and_drink_say_the_same(monkeypatch, due, says):
    """Each sent batch1_good_069 to the other, eight times in turn (AI-853)."""
    from vibqa.play import potions

    s = _sipping(monkeypatch, 60)
    s.new_game = True
    s.cur["possessions"]["effects"] = [
        {"code": "SLNC", "active": True, "state": "ongoing", "remaining_s": None}]
    monkeypatch.setattr(care, "health_potion_allowed", lambda session: due)
    s.cur["possessions"]["items_complete"] = False  # what is not known may be a potion
    assert care.no_heal_now(s) == says
    if not due:
        monkeypatch.setattr(potions, "find", lambda *a: {
            "name": "Potion of Healing", "effects": ["Restore Health"]})
        assert care.heal(s)["hint"] == potions.drink(s, "healing")["hint"] == care.MUTE
        assert "heal_cast" not in s.log
        s.cur["possessions"]["effects"] = []
        assert care.no_heal_now(s) is None


@pytest.mark.parametrize("x, warned", [
    (4096.0 * 3 + 500.0, True),  # in the cell itself
    (4096.0 * 3 - 1200.0, True),  # a few steps over its border: batch1_good_094 went there
    (4096.0 * 3 - 2500.0, False), (4096.0 * 4 + 1900.0, True), (4096.0 * 9, False)])
def test_outdoors_a_place_close_to_where_she_was_beaten_carries_the_danger(x, warned):
    """AI-879: the same herbs, the same two Goblin Warlords, and the nearest patch had no warning."""
    import math
    from types import SimpleNamespace

    from vibqa.play import world as W
    from vibqa.play.session import PlaySession

    land = SimpleNamespace(_cells={0x100 + n: W._Cell("", 0x3C, (n, 0)) for n in range(12)})
    land.beside = lambda *a: W.World.beside(land, *a)
    strong = {"0003DC62": {"name": "Goblin Warlord", "you_lost": 115, "it_lost_pct": 36,
                           "cells": ["00000103"]}}
    cell = f"{0x100 + math.floor(x / 4096.0):08X}"
    row = {"name": "Lady's Mantle", "cell": cell, "pos": [x, 900.0, 0.0]}
    PlaySession._flag_dangerous_places(SimpleNamespace(too_strong=strong, world=land), {"survey": [row]})
    assert ("danger" in row) is warned


def test_an_altar_that_turns_her_away_is_not_a_cure():
    # batch1_knight_134: "wait until after midnight and pray again", at two chapels, for 2,300 turns (AI-950).
    herbs = SimpleNamespace(ingredients={
        "0003366A": ("Clannfear Claws", [{"effect": "Cure Disease"}], []),
        "00033683": ("Mandrake Root", [{"effect": "Cure Disease"}], ["Mandrake"])})
    s = SimpleNamespace(_stash={"hours": 10.0}, completed_quests=["Dagon Shrine"], magic=herbs)
    assert not care.turned_away(s) and not care.turned_away(SimpleNamespace())
    care.note_blessing(s, {"kind": "message", "text": ["Repent your crimes, wicked one!"]}, None)
    assert care.turned_away(s) and care.next_blessing(s) == 0
    assert 'gather with query "Mandrake Root"' in care.other_cure(s)
    s.completed_quests.append("Blood of the Daedra")  # more fame, perhaps
    assert not care.turned_away(s)
    care.note_blessing(s, {"kind": "message", "text": ["Repent your crimes, wicked one!"]}, 9.5)
    care.note_blessing(s, {"kind": "message", "text": ["Your afflictions are banished!"]}, 9.5)
    assert not care.turned_away(s) and care.next_blessing(s) == 15


def test_stunted_magicka_is_not_waited_for():
    effect = {"code": "STMA", "active": True, "magnitude": 1, "spell_id": "00098533"}
    obs = {"possessions": {"effects_valid": True, "effects": [effect]}}
    assert care.stunted(obs) and care.conditions(obs, None)["magicka"] == care.STUNTED
    effect["active"] = False
    assert not care.stunted(obs) and not care.stunted({})
