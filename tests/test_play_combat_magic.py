"""No direct spell writes. Exercise actual selection, aiming and fallback boundaries."""

from types import SimpleNamespace

import pytest

from vibqa.play import care, combat_magic, danger, hazards, protocol, skills, v3

REF = "00000025"
SPELL = "00000100"
EFFECT = dict(code="FRDG", range="touch", magnitude=15, duration=0, area=0, hostile=True, detrimental=True)


_PACK_OPEN = {"mode": 2, "top_menu": 1, "menu_class": 1002}


@pytest.mark.parametrize("event", ["down", "up", "miss", "stuck", "absent"])
def test_drink_finds_hidden_potions_and_checks_the_inventory_delta(monkeypatch, event):
    # c28 t4791. The first page ends at Restore Fatigue, above Restore Magicka.
    effect = "Restore Magicka"
    profile = [dict(effect=effect, range="self", magnitude=3, hostile=False, detrimental=False)]
    magic = SimpleNamespace(describe=lambda _: {"effects": profile},
                            lookup=lambda label, **_: profile if label == effect else [])
    stack = dict(ft=40, id="FF000DBD", count=0 if event == "absent" else 3)
    book = dict(items=[stack], items_complete=True)
    s = SimpleNamespace(opt=SimpleNamespace(width=640, height=480), seq=0, magic=magic,
                        cur={**_PACK_OPEN, "possessions": book})
    sent = []
    scroll = "Scroll up" if event == "up" else "Scroll down"
    rows = [dict(label="Alchemy tab", i=0)]

    def step(tf, kind):
        sent.append(kind)
        return {"frames_run": 2}

    def choose(_, i):
        label = rows[i]["label"]
        sent.append(label)
        if label == "Alchemy tab":
            rows[:] = [dict(label="Restore Fatigue", category="Potions", i=0),
                       dict(label=scroll, i=1, _scroll_only=True)]
        elif label == scroll and event != "stuck":
            rows[:] = [dict(label=effect, category="Potions", i=0)]
            return dict(steps=1, frames=2, outcome="scrolled")
        elif label == effect and event != "miss":
            stack["count"] -= 1
        return dict(steps=1, frames=2, outcome="no_change" if event == "stuck" else "clicked")

    s.step = step
    monkeypatch.setattr(skills, "menu_select", choose)
    monkeypatch.setattr(v3, "menu_of", lambda *a, **kw: dict(kind="inventory", options=rows))
    name, steps, frames = combat_magic.drink(s, effect)
    assert name == (effect if event in ("down", "up") else None)
    assert steps == len(sent) and frames == steps * 2
    if event == "absent":
        assert sent == []
    else:
        assert sent == ["drink_inventory", "Alchemy tab", scroll, *([] if event == "stuck" else [effect]),
                        "drink_tab"]


def test_the_notice_that_no_fifth_potion_goes_down_is_closed(monkeypatch):
    # life_01_050: the notice stayed open, which ended the fight, and took two decisions to leave.
    profile = [dict(effect="Restore Health", range="self", magnitude=3, hostile=False, detrimental=False)]
    stack = dict(ft=40, id="FF001393", count=9)
    s = SimpleNamespace(opt=SimpleNamespace(width=640, height=480), seq=0,
                        cur={**_PACK_OPEN, "possessions": dict(items=[stack], items_complete=True)},
                        magic=SimpleNamespace(describe=lambda _: {"effects": profile},
                                              lookup=lambda label, **_: profile))
    pack = dict(kind="inventory", options=[dict(label="Restore Health", category="Potions", i=4)])
    notice = dict(kind="message", options=[dict(label="Ok", i=0)])
    shown, clicked = [pack], []

    def choose(_, i):
        clicked.append(i)
        shown[:] = [notice] if i == 4 else [pack]
        return dict(steps=1, frames=2, outcome="clicked")

    s.step = lambda tf, kind: (shown.clear() if kind == "drink_tab" else None) or {"frames_run": 2}
    monkeypatch.setattr(skills, "menu_select", choose)
    monkeypatch.setattr(v3, "menu_of", lambda *a, **kw: shown[0] if shown else None)
    assert combat_magic.drink(s, "Restore Health")[0] is None
    assert clicked == [4, 0] and not shown


def _fx(effect, magnitude, duration, **flags):
    return dict(effect=effect, range="self", magnitude=magnitude, duration=duration,
                **{"hostile": False, "detrimental": False, **flags})


def _brews():
    """AI-364: what a self-sufficient character carries. FF ids are its own brews, read from the save."""
    return {
        "FF000001": dict(name="Weak Brew", kind="potion", effects=[_fx("Restore Health", 1, 5)]),
        "FF000002": dict(name="Aloe Brew", kind="potion",
                         effects=[_fx("Restore Health", 3, 13), _fx("Shield", 5, 10)]),
        "00000003": dict(name="Potion of Healing", kind="potion", effects=[_fx("Restore Health", 25, 0)]),
        "FF000004": dict(name="Bitter Brew", kind="potion",
                         effects=[_fx("Restore Health", 9, 20), _fx("Damage Fatigue", 5, 9, hostile=True)]),
        "00000005": dict(name="Magicka", kind="potion", effects=[_fx("Restore Magicka", 9, 9)]),
        "00000006": dict(name="Ham", kind="food", effects=[_fx("Restore Health", 9, 9)]),
    }


def test_healing_potions_count_brews_over_time_and_leave_out_harmful_ones():
    items = [dict(ft=40, id=fid, count=2) for fid in _brews()]
    s = SimpleNamespace(magic=SimpleNamespace(describe=lambda fid: _brews().get(fid, {})))
    found = combat_magic.healing_potions(s, {"possessions": {"items": items}})
    assert [(p["name"], p["total"], p["seconds"]) for p in found] == [
        ("Aloe Brew", 39, 13), ("Potion of Healing", 25, 0), ("Weak Brew", 5, 5)]


def test_drink_health_takes_the_strongest_and_reports_what_the_inventory_lost(monkeypatch):
    stock = {fid: dict(ft=40, id=fid, count=2) for fid in _brews()}
    s = SimpleNamespace(
        opt=SimpleNamespace(width=640, height=480), seq=0, step=lambda tf, kind: {"frames_run": 0},
        cur={**_PACK_OPEN, "possessions": dict(items=list(stock.values()), items_complete=True)},
        magic=SimpleNamespace(describe=lambda fid: _brews().get(fid, {}), lookup=lambda *a, **k: []),
    )
    rows = [dict(label=b["name"], category="Potions", i=n) for n, b in enumerate(_brews().values())]

    def choose(_, i):
        stock[list(_brews())[i]]["count"] -= 1
        return dict(steps=1, frames=0, outcome="clicked")

    monkeypatch.setattr(skills, "menu_select", choose)
    monkeypatch.setattr(v3, "menu_of", lambda *a, **kw: dict(kind="inventory", options=rows))
    drunk, _, _ = combat_magic.drink_health(s)
    assert drunk["name"] == "Aloe Brew" and stock["FF000002"]["count"] == 1
    assert sum(r["count"] for r in stock.values()) == 11
    drunk, _, _ = combat_magic.drink_health(s, quick=True)  # what heals at once goes before what is strongest
    assert drunk["name"] == "Potion of Healing"


@pytest.mark.parametrize("plain, healing, aloe, drunk", [
    (5, 2, 31, "FF00000A"),  # onward_try: the plain one was clicked, and no more was drunk in that fight
    (5, 2, 0, "FF000008"),  # only the count tells them apart
    (2, 2, 0, "FF000008"),  # nothing does: she tries
])
def test_two_brews_of_one_name_are_told_apart_by_their_count(monkeypatch, plain, healing, aloe, drunk):
    fatigue, health = _fx("Restore Fatigue", 5, 10), _fx("Restore Health", 4, 14)
    brews = {"FF000007": dict(name="Restore Fatigue", kind="potion", effects=[fatigue]),
             "FF000008": dict(name="Restore Fatigue", kind="potion", effects=[fatigue, health]),
             "FF00000A": dict(name="Restore Health", kind="potion", effects=[health])}
    stock = {fid: dict(ft=40, id=fid, count=n)
             for fid, n in zip(brews, (plain, healing, aloe), strict=True) if n}
    s = SimpleNamespace(
        opt=SimpleNamespace(width=640, height=480), seq=0, step=lambda tf, kind: {"frames_run": 0},
        cur={**_PACK_OPEN, "possessions": dict(items=list(stock.values()), items_complete=True)},
        magic=SimpleNamespace(describe=lambda fid: brews.get(fid, {}), lookup=lambda *a, **k: []),
    )
    order = list(stock) if plain != healing else [f for f in stock if f != "FF000007"]
    clicked = []

    def choose(_, i):
        clicked.append(order[i])
        stock[order[i]]["count"] -= 1
        return dict(steps=1, frames=0, outcome="clicked")

    monkeypatch.setattr(skills, "menu_select", choose)
    monkeypatch.setattr(v3, "menu_of", lambda *a, **kw: dict(kind="inventory", options=[
        dict(label=brews[f]["name"], category="Potions", i=n, stats={"count": stock[f]["count"]})
        for n, f in enumerate(order)]))
    combat_magic.drink_health(s)
    assert clicked[0] == drunk


@pytest.mark.parametrize("says, full", [
    ("You cannot drink any more potions right now.", True), ("This weapon is already poisoned.", False)])
def test_the_game_says_when_no_more_potions_go_down(monkeypatch, says, full):
    """batch1_good_057 took that for a potion it could not get at (AI-840)."""
    potion = dict(ft=40, id="FF000002", count=2)
    s = SimpleNamespace(
        opt=SimpleNamespace(width=640, height=480), seq=0, step=lambda tf, kind: {"frames_run": 0},
        cur={**_PACK_OPEN, "possessions": dict(items=[potion], items_complete=True)},
        magic=SimpleNamespace(describe=lambda fid: _brews().get(fid, {}), lookup=lambda *a, **k: []))
    bag = dict(kind="inventory", options=[dict(label="Aloe Brew", category="Potions", i=0)])
    message = dict(kind="message", text=[says], options=[dict(label="Ok", i=0)])
    shown = [bag]
    monkeypatch.setattr(v3, "menu_of", lambda *a, **kw: shown[-1])

    def choose(_, i):
        shown.append(message if shown[-1] is bag else bag)
        return dict(steps=1, frames=0, outcome="clicked")

    monkeypatch.setattr(skills, "menu_select", choose)
    assert not combat_magic.full(s)
    assert combat_magic.drink_health(s)[0] is None and combat_magic.full(s) is full


@pytest.mark.parametrize("style", ["auto", "melee", "guarded"])
def test_combat_style_is_an_optional_clean_driver_choice(style):
    assert style in v3.reply_schema_v3(clean=True)["properties"]["action"]["properties"]["style"]["enum"]
    assert "style" not in v3.reply_schema_v3()["properties"]["action"]["properties"]
    action = dict(type="attack", ref=REF, style=style)
    req = dict(action=action, why="Preserve magicka for healing.")
    assert v3.validate_reply_v3(req, clean=True, nearby_refs={REF})["action"] == action
    with pytest.raises(protocol.ActionError):
        v3.validate_reply_v3(req, nearby_refs={REF})
    action["style"] = "unknown"
    with pytest.raises(protocol.ActionError):
        v3.validate_reply_v3(req, clean=True, nearby_refs={REF})


@pytest.mark.parametrize("style", ["melee", "guarded"])
def test_physical_styles_preserve_magicka_and_defend_only_when_chosen(monkeypatch, style):
    s = _fighter()
    s.new_game, s.peak_hp = True, 100
    sent = []
    if style == "melee":
        monkeypatch.setattr(combat_magic, "prepare", lambda *_: pytest.fail("opened the magic menu"))
    else:  # guarded casts too (AI-266 v15bb); with no damage spell it blocks and swings
        monkeypatch.setattr(combat_magic, "prepare", lambda *_: (None, 0, 0))

    def step(tf, kind):
        sent.append(kind)
        if kind == "block":
            assert [line.split()[1:] for line in tf.lines if "mouse_button" in line] == [
                ["mouse_button", "1", "down"], ["mouse_button", "1", "up"],
            ]
        else:
            assert kind == "swing"
            s.cur["nearby"][0]["dead"] = 1
        s.cur = dict(s.cur, frames_run=tf.frames)
        return s.cur

    s.step = step
    result = care.attack(s, REF, style)
    assert result["outcome"] == "killed" and result["style"] == style
    assert sent == (["block", "swing"] if style == "guarded" else ["swing"])
    assert result.get("block_attempts", 0) == sent.count("block")


def test_guarded_style_stops_if_an_actor_is_no_longer_hostile():
    s = _fighter()
    s.cur["nearby"][0]["hostile"] = 0
    assert skills.attack(s, REF, guarded=True)["outcome"] == "unconfirmed_hostile"


@pytest.mark.parametrize("other,skip", [
    ({}, True), ({"ft": 36, "hostile": None}, True),
    ({"dead": 1}, False), ({"hostile": 1}, False), ({"ft": 21}, False),
    ({"pos": [0, 100, 210]}, False), ({"pos": [0, -120, 0]}, False),
    ({"pos": [130, 40, 0]}, False), ({"pos": [0, 380, 0]}, False),
])
def test_touch_skips_moving_bystander_behind_the_pick(other, skip):
    s = _fighter()
    # The target is picked at cast start. Another NPC could step through
    # that same space during the one-second animation.
    actor = dict(ref="00000777", ft=35, pos=[20, 152, 0], dead=0, hostile=0)
    s.cur["nearby"].append({**actor, **other})
    sent = []

    def step(tf, kind):
        sent.append(kind)
        s.cur["nearby"][0].update(dead=1, hp=0)
        return dict(s.cur, frames_run=tf.frames)

    s.step = step
    result = skills.attack(s, REF, dict(id=SPELL, cost=16, name="Cold"))
    assert sent == (["swing"] if skip else ["touch_cast"])
    assert result.get("touch_skipped") == ("bystander nearby" if skip else None)


def _fighter():
    foe = dict(ref=REF, ft=36, pos=[0, 90, 0], dead=0, hostile=1, hp=30)
    obs = dict(
        mode=1,
        pos=[0, 0, 0],
        rot=[0.7854, 0, 0],
        cell_id="00003000",
        cflags=1,
        hp=100,
        mp=32,
        body=dict(weapon_out=1),
        nearby=[foe],
        target=dict(ref=REF),
        possessions=dict(spells=[dict(id=SPELL)], selected_spell=SPELL),
    )
    catalog = SimpleNamespace(
        describe=lambda _: dict(name="Cold", kind="spell", effects=[EFFECT]), lookup=lambda _: [EFFECT]
    )
    return SimpleNamespace(cur=obs, magic=catalog, seq=0, opt=SimpleNamespace(width=640, height=480))


def _protection():
    s = _fighter()
    s.cur["nearby"][0]["pos"] = [0, 440, 0]
    s.cur["possessions"].update(effects=[], effects_valid=True, effects_complete=True, max_hp=100)
    effect = dict(code="SHLD", effect="Shield", range="self", magnitude=5, duration=30, area=0,
                  hostile=False, detrimental=False)
    spell = dict(name="Shelter", kind="spell", effects=[effect])
    s.magic.describe = lambda _: spell
    s.training = SimpleNamespace(skill=lambda item: "Alteration")
    return s, spell


def test_protection_is_a_clean_gameplay_choice_only():
    reply = dict(action={"type": "protect"}, why="I have time to shield myself.")
    assert v3.validate_reply_v3(reply, clean=True)["action"] == reply["action"]
    assert "protect" in v3.reply_schema_v3(clean=True)["properties"]["action"]["properties"]["type"]["enum"]
    for options in ({}, {"clean": True, "menu_kind": "magic"}):
        with pytest.raises(protocol.ActionError):
            v3.validate_reply_v3(reply, **options)


@pytest.mark.parametrize("case", [
    "active", "unconfirmed", "wrong_effect", "expensive", "ambiguous", "no_cost", "wrong_pick",
    "disappeared", "was_hit", "already_active", "no_threat", "partial", "fade", "interrupted",
])
def test_protect_uses_one_verified_magic_menu_choice_and_observes_activation(monkeypatch, case):
    from vibqa.play.session import PlaySession

    s, spell = _protection()
    s.peak_hp = 100
    s.cur["possessions"].update(spells_complete=case != "partial", selected_spell="00000088")
    s.magic.lookup = lambda *_, **kw: spell["effects"]
    active = dict(active=True, state="timed", code="SHLD", spell_id=SPELL, remaining_s=29)
    if case == "already_active":
        s.cur["possessions"]["effects"] = [active]
    if case == "no_threat":
        s.cur["nearby"] = []
    cost = 19 if case == "expensive" else 7
    row = dict(label="Shelter", category="Spells", i=3, stats={"magicka_cost": cost})
    if case == "no_cost":
        row["stats"] = {}
    menu = {"kind": "magic", "options": [dict(label="Self magic tab", i=2)]}
    monkeypatch.setattr(v3, "menu_of", lambda obs, **kw: menu if obs["mode"] == 2 else None)
    actions = []

    def click(session, index):
        assert session.cur["mode"] == 2
        if index == 2:
            menu["options"] = [row, dict(row, i=4)] if case == "ambiguous" else [row]
        else:
            assert index == 3
            row["equipped"] = True
            session.cur["possessions"]["selected_spell"] = "00000088" if case == "wrong_pick" else SPELL
        return dict(steps=1, frames=1, outcome="clicked")

    def step(tf, kind):
        actions.append(kind)
        after = dict(s.cur, frames_run=tf.frames)
        if kind.endswith("_magic"):
            after["mode"] = 2
            if case == "interrupted":
                menu["kind"] = "dialogue"
        elif kind.endswith("_tab"):
            after.update(mode=1, fade_lock=case == "fade")
            if case == "disappeared":
                after["nearby"] = []
            if case == "was_hit":
                after["hp"] -= 20
        elif kind.endswith("_cast"):
            assert tf.lines == protocol.compile_action(dict(type="press", key="cast"), s.seq).lines
            after["mp"] -= 7
        else:
            assert not tf.lines and tf.frames <= protocol.SHIM_FPS // 4
            after["fade_lock"] = False
            if any(x.endswith("_cast") for x in actions) and case != "unconfirmed":
                after["possessions"]["effects"] = [
                    dict(active, spell_id="00000099") if case == "wrong_effect" else active
                ]
        s.cur = after
        return after

    s.step = step
    monkeypatch.setattr(skills, "menu_select", click)
    result = PlaySession._skill_for(s, {"type": "protect"})()
    casts = sum(x.endswith("_cast") for x in actions)
    if case in ("active", "fade"):
        assert result["outcome"] == "protected" and result["remaining_s"] == 29
        assert result["cost"] == 7 and casts == 1
    elif case in ("wrong_effect", "unconfirmed"):
        assert result["outcome"] == "cast_unconfirmed" and casts == 1
    else:
        assert casts == 0 and result["outcome"] != "protected"
    if case in ("already_active", "no_threat", "partial"):
        assert not actions
    if case == "interrupted":
        assert len(actions) == 1 and s.cur["mode"] == 2


def test_protection_context_links_live_offer_to_saved_minor_need_and_observed_cost():
    s, _ = _protection()
    s.cur["possessions"]["spells_complete"] = True
    s.saved_stats = {"skills": {"Alteration": 8}}
    s.training.profile = lambda _: {"major_skills": ["Blade"]}
    s.training.rank_progress = lambda saved, skill: 58
    s.progress = SimpleNamespace(practice=SimpleNamespace(
        shield_cost=lambda fid: 13 if fid == SPELL else None,
    ))
    plan = {"minor_ranks_required_by_attribute": {"Willpower": 1},
            "minor_skills_for_focus": {"Willpower": ["Alteration"]}}
    offer = combat_magic.protection(s, s.cur)
    context = combat_magic.protection_context(s, offer, plan)
    assert context == {"previous_menu_cost": 13, "minor_for": "Willpower",
                       "minor_ranks_needed": 1, "saved_rank_progress_pct_estimate": 58}
    assert combat_magic.protection_context(s, offer, {}) == {"previous_menu_cost": 13}
    assert not combat_magic.protection_context(s, dict(offer, action=None), plan)
    assert not combat_magic.protection_context(s, dict(offer, id="other", major=True), plan)
    assert "minor_for" not in combat_magic.protection_context(
        s, offer, dict(plan, minor_ranks_required_by_attribute={})
    )


def test_living_threat_shows_learned_protection_and_then_current_effect():
    s, spell = _protection()
    view = combat_magic.protection(s, s.cur)
    assert view["spell"] == "Shelter" and view["skill"] == "Alteration"
    assert view["selected"] is True and view["duration"] == 30
    assert view["base_magnitude"] == 5 and "magnitude" not in view
    # An unrelated permanent effect does not establish this cast.
    effects = s.cur["possessions"]["effects"]
    effects.append(dict(active=True, state="ongoing", code="SHLD", spell_id="00000024"))
    assert "remaining_s" not in combat_magic.protection(s, s.cur)
    effects.append(dict(active=True, state="timed", code="SHLD", spell_id=SPELL, remaining_s=17, magnitude=4))
    active = combat_magic.protection(s, s.cur)
    assert active["remaining_s"] == 17 and "selected" not in active
    assert active["magnitude"] == 4 and active["base_magnitude"] == 5
    effects[-1].pop("magnitude")
    assert "magnitude" not in combat_magic.protection(s, s.cur)
    effects[-1].pop("remaining_s")
    assert "action" not in combat_magic.protection(s, s.cur)
    assert s.seq == 0


@pytest.mark.parametrize("control", ["friendly", "dead", "unknown", "missing", "floor", "low",
                                    "partial", "mana", "mixed", "hostile", "other", "passive", "empty"])
def test_protection_requires_an_immediate_use_and_unambiguous_safe_spell(control):
    s, spell = _protection()
    obs = s.cur
    foe = obs["nearby"][0]
    if control == "friendly":
        foe["hostile"] = 0
    elif control == "dead":
        foe["dead"] = 1
    elif control == "unknown":
        foe.pop("dead")
    elif control == "missing":
        obs["nearby"] = []
    elif control == "floor":
        foe["pos"] = [0, 90, 2000]
    elif control == "low":
        obs["hp"] = 21
    elif control == "partial":
        obs["possessions"]["effects_complete"] = False
    elif control == "mana":
        obs["mp"] = 0
    elif control == "mixed":
        spell["effects"].append(EFFECT)
    elif control == "hostile":
        spell["effects"][0]["hostile"] = True
    elif control == "other":
        spell["effects"][0]["range"] = "target"
    elif control == "passive":
        spell["kind"] = "ability"
    else:
        obs["possessions"]["spells"] = []
    assert not combat_magic.protection(s, obs)


@pytest.mark.parametrize(
    "control", ["new", "unknown", "base", "type", "trigger", "missing", "same", "legacy"]
)
def test_moving_trap_interrupts_a_chase_only_on_first_sighting(control):
    s = _fighter()
    s.new_game = control != "legacy"
    s.cur["nearby"][0]["pos"] = [0, 800, 0]
    trap = dict(base="00000031", type="ACTI", effect="impact", name="Rolling object")
    if control == "trigger":
        trap["linked_trap"] = "00000033"
    s.world = SimpleNamespace(hazards={"00000032": trap})
    pick = dict(ref="0x00000032", base="0x00000031", form_type=18)
    pick.update({
        "base": dict(base="00000034"),
        "unknown": dict(ref="00000034"),
        "type": dict(form_type=36),
        "missing": dict(base=None),
    }.get(control, {}))
    if control == "same":
        s.cur["target"] = pick
    start = s.cur
    sent = []

    def step(tf, kind):
        sent.append(kind)
        s.cur = dict(s.cur, target=pick, frames_run=tf.frames)
        if len(sent) == 2:
            s.cur["nearby"][0]["dead"] = 1
        return s.cur

    s.step = step
    result = skills.attack(s, REF)
    if control == "new":
        assert sent == ["close_in"] and result["outcome"] == "hazard_near"
        assert result["hazard"] == hazards.approaching(s, start, s.cur)
        assert result["hazard"] == dict(
            ref="00000032", name="Rolling object", effect="impact", on_crosshair=True
        )
        assert not hazards.picked(s, dict(s.cur, mode=2))
    else:
        assert len(sent) == 2 and result["outcome"] == "killed"
        if control != "legacy":
            assert not hazards.approaching(s, start, s.cur)


@pytest.mark.parametrize("control", ["crossing", "observed_peak", "already_low", "legacy", "unknown", "max"])
def test_reconsider_combat_on_crossing_half_health(control):
    s = _fighter()
    s.new_game = control != "legacy"
    s.peak_hp = 0 if control == "unknown" else 100
    s.cur["hp"] = 44 if control == "already_low" else 73
    if control != "observed_peak" and control != "unknown":
        s.cur["possessions"]["max_hp"] = 80 if control == "max" else 100
    sent = []

    def step(tf, kind):
        sent.append(kind)
        s.cur = dict(s.cur, hp=43, frames_run=tf.frames)
        if len(sent) == 2:
            s.cur["nearby"][0]["dead"] = 1
        return s.cur

    s.step = step
    result = skills.attack(s, REF)
    if control in ("crossing", "observed_peak"):
        assert sent == ["swing"] and result["outcome"] == "hp_low"
    else:
        assert len(sent) == 2 and result["outcome"] == "killed"


@pytest.mark.parametrize("dz", [980, -980])
def test_stacked_floors_do_not_interrupt_walking_or_start_a_chase(dz):
    s = _fighter()
    s.new_game = True
    s.cur.update(target=None, body=dict(weapon_out=0))
    ent = s.cur["nearby"][0]
    ent["pos"] = [0, 425, dz]
    assert not skills._hostiles(s.cur, skills.HOSTILE_NEAR)
    assert not danger.assess(s.cur, [])["in_danger"]
    assert care.risk(s.cur) is None
    result = care.attack(s, REF)
    assert result.pop("style") == "backpedal (auto against a creature)"  # AI-276: auto vs a hostile creature
    assert {k: v for k, v in result.items() if k != "block_attempts"} == dict(
        outcome="wrong_floor", dz=dz, steps=0, frames=0, swings=0)
    ent["pos"][2] = 90
    assert skills._hostiles(s.cur, skills.HOSTILE_NEAR) == {REF}
    assert danger.assess(s.cur, [])["in_danger"] and care.risk(s.cur) == "unsafe"


@pytest.mark.parametrize("control", ["gap", "swim", "confirmed", "outdoor", "legacy"])
def test_chase_yields_when_target_changes_level(control):
    s = _fighter()
    s.new_game = control != "legacy"
    s.cur.update(target=None, cflags=int(control != "outdoor"))
    if control == "swim":
        s.cur["body"]["swimming"] = 1
    foe = s.cur["nearby"][0]
    foe["pos"] = [0, 400, 0]
    sent = []

    def step(tf, kind):
        sent.append(kind)
        foe["pos"] = [0, 100, 180]
        if control == "confirmed":
            s.cur["target"] = dict(ref=REF)
        if len(sent) == 2:
            foe["dead"] = 1
        return dict(s.cur, frames_run=tf.frames)

    s.step = step
    result = skills.attack(s, REF)
    if control == "gap":
        assert result["outcome"] == "wrong_floor" and sent == ["close_in"]
    else:
        assert result["outcome"] == "killed" and len(sent) == 2


@pytest.mark.parametrize("control", ["zero", "known", "changed", "unresolved"])
def test_resolve_first_menu_cursor_without_guessing_or_clicking_the_wrong_row(monkeypatch, control):
    s = _fighter()
    s.new_game = True
    s.cur.update(mode=2, menu_class=1022, cursor=[320, 240] if control == "known" else [0, 0])
    row = dict(i=0, label="Cold", _px=[196, 127], equipped=False)
    monkeypatch.setattr(v3, "menu_of", lambda *a, **kw: dict(kind="magic", options=[row.copy()], text=[]))
    clicks = []

    def step(tf, kind):
        if kind == "resolve_cursor":
            assert "mouse_button" not in tf.text()
            if control != "unresolved":
                s.cur["cursor"] = [321, 241]
            if control == "changed":
                row["label"] = "Other"
        else:
            dx = sum(int(line.split()[2]) for line in tf.lines if "mouse_move" in line)
            dy = sum(int(line.split()[3]) for line in tf.lines if "mouse_move" in line)
            clicks.append((s.cur["cursor"][0] + dx, s.cur["cursor"][1] + dy))
            row["equipped"] = True
        s.cur["frames_run"] = tf.frames
        return s.cur

    s.step = step
    out = skills.menu_select(s, 0)
    if control in ("unresolved", "changed"):
        assert not clicks and out["outcome"] in ("no_cursor", "recheck_list")
    else:
        assert clicks == [(196, 127)] and out["steps"] == (2 if control == "zero" else 1)


@pytest.mark.parametrize("key", ["area", "duration", "range", "hostile", "code"])
def test_only_a_verified_direct_touch_can_be_automatically_selected(key):
    changes = dict(area=1, duration=1, range="target", hostile=False, code="REHE")
    assert combat_magic._damage([EFFECT]) == 15
    assert not combat_magic._damage([{**EFFECT, key: changes[key]}])
    assert not combat_magic._damage([EFFECT, EFFECT])


@pytest.mark.parametrize(
    "control",
    ["ok", "poor", "changed", "friendly", "dead", "menu", "ambiguous", "only_learned", "two_learned"],
)
def test_select_with_live_cost_and_confirm_both_menu_and_equipped_id(monkeypatch, control):
    s = _fighter()
    s.cur["possessions"]["selected_spell"] = "00000077"
    if control == "poor":
        s.cur["mp"] = 5
    if control == "friendly":
        s.cur["nearby"][0]["hostile"] = 0
    if control == "dead":
        s.cur["nearby"][0]["dead"] = 1
    if control in ("ambiguous", "only_learned", "two_learned"):
        s.magic.lookup = lambda _: []
    if control in ("only_learned", "two_learned"):
        s.cur["possessions"]["spells_complete"] = True
    if control == "two_learned":
        s.cur["possessions"]["spells"].append(dict(id="00000078"))
    sent = []
    row = dict(i=2, label="Cold", stats={"magicka_cost": 26}, category="Spells")

    def step(tf, kind):
        sent.append(kind)
        s.cur.update(mode=2 if kind == "battle_magic" else 1, frames_run=tf.frames)
        return s.cur

    def click(_, i):
        assert i == 2
        row["equipped"] = True
        if control != "changed":
            s.cur["possessions"]["selected_spell"] = SPELL
        return dict(steps=1, frames=10)

    s.step = step
    kind = "dialogue" if control == "menu" else "magic"
    monkeypatch.setattr(v3, "menu_of", lambda *a, **k: dict(kind=kind, options=[row]))
    monkeypatch.setattr(skills, "menu_select", click)
    choice, steps, _ = combat_magic.prepare(s, REF)
    assert bool(choice) == (control in ("ok", "only_learned"))
    if choice:
        assert steps == 3 and choice["id"] == SPELL and choice["cost"] == 26
    if control in ("friendly", "dead"):
        assert not sent
    if control == "menu":
        assert sent == ["battle_magic"] and s.cur["mode"] == 2


@pytest.mark.parametrize("control", ["ok", "miss", "wrong_pick", "changed", "friendly", "low"])
def test_cast_requires_exact_live_target_and_falls_back_to_melee(control):
    s = _fighter()
    if control == "wrong_pick":
        s.cur["target"] = {"ref": "00000064"}
    if control == "changed":
        s.cur["possessions"]["selected_spell"] = "00000077"
    if control == "friendly":
        s.cur["nearby"][0]["hostile"] = 0
    if control == "low":
        s.cur["mp"] = 10
    sent = []

    def step(tf, kind):
        sent.append(kind)
        foe = s.cur["nearby"][0].copy()
        mp = s.cur["mp"]
        if kind == "touch_cast":
            assert f"0x{protocol.KEY_DIK['cast']:02X}" in tf.text()
            mp -= 16
            if control == "ok":
                foe["hp"] -= 15
        else:
            assert kind == "swing"
            foe["hp"] = 0
        foe["dead"] = int(foe["hp"] == 0)
        s.cur = dict(s.cur, mp=mp, nearby=[foe], frames_run=tf.frames)
        return s.cur

    s.step = step
    result = skills.attack(s, REF, dict(id=SPELL, cost=16, name="Cold"))
    assert result["outcome"] == "killed"
    if control == "ok":
        assert sent == ["touch_cast", "touch_cast"]
        assert result["casts"][0]["target_hp"] == [30, 15]
    elif control == "miss":
        assert sent == ["touch_cast", "swing"]
    else:
        assert sent == ["swing"]


@pytest.mark.parametrize("control", ["picked", "other_pick", "far", "friendly", "no_mp", "other_spell"])
def test_touch_uses_a_confirmed_close_pick_on_a_slope(control):
    # MQ03_gear_03 turn 754. Eyes to an assumed point near the feet
    # measured 175, despite a live actor pick just 136 units away.
    s = _fighter()
    foe = s.cur["nearby"][0]
    foe["pos"] = [0, 134, -24]
    if control == "other_pick":
        s.cur["target"] = {"ref": "00000064"}
    if control == "far":
        foe["pos"] = [0, 155, -24]
    if control == "friendly":
        foe["hostile"] = 0
    if control == "no_mp":
        s.cur["mp"] = 0
    if control == "other_spell":
        s.cur["possessions"]["selected_spell"] = "00000077"
    sent = []

    def step(tf, kind):
        sent.append(kind)
        if kind == "touch_cast":
            assert not any("mouse_move" in line for line in tf.lines)
        s.cur = dict(s.cur, nearby=[], frames_run=tf.frames)
        return s.cur

    s.step = step
    skills.attack(s, REF, dict(id=SPELL, cost=16, name="Cold"))
    # AI-319: body-to-body reach puts 134 units within a blow, so with no cast the turn swings.
    want = {"picked": "touch_cast", "far": "close_in"}.get(control, "swing")
    assert sent == [want]


@pytest.mark.parametrize("change", ["none", "different_pick", "killed", "menu", "injury"])
def test_touch_waits_out_cast_recovery_then_rechecks_live_state(change):
    s = _fighter()
    s.cur["world_frame"] = 200
    sent = []

    def step(tf, kind):
        sent.append(kind)
        foe = s.cur["nearby"][0].copy()
        new = dict(s.cur, nearby=[foe], frames_run=tf.frames, world_frame=s.cur["world_frame"] + tf.frames)
        if kind == "touch_cast":
            if sent.count("touch_cast") == 2:
                assert s.cur["world_frame"] >= 300
            foe["hp"] -= 15
            new["mp"] -= 16
        elif kind == "touch_recover":
            assert not tf.lines and 0 < tf.frames <= protocol.SHIM_FPS
            if change == "different_pick":
                new["target"] = None
            if change == "killed":
                foe["hp"] = 0
            if change == "menu":
                new.update(mode=2, stop_reason="menu_opened")
            if change == "injury":
                new["hp"] = 40
        else:
            assert kind == "swing" and change == "different_pick"
            foe["hp"] = 0
        foe["dead"] = int(not foe["hp"])
        s.cur = new
        return new

    s.step = step
    result = skills.attack(s, REF, dict(id=SPELL, cost=16, name="Cold"))
    assert sent[:2] == ["touch_cast", "touch_recover"]
    assert sent[2:] == {"none": ["touch_cast"], "different_pick": ["swing"]}.get(change, [])
    assert result["outcome"] == {"menu": "menu_opened", "injury": "hp_low"}.get(change, "killed")


def test_guarded_touch_casts_and_holds_block_while_the_next_cast_recovers():
    """AI-266 v15bb: guarded fights use the damage spell, shield up between casts."""
    s = _fighter()
    s.cur["world_frame"] = 200
    sent, held = [], []

    def step(tf, kind):
        sent.append(kind)
        foe = s.cur["nearby"][0].copy()
        new = dict(s.cur, nearby=[foe], frames_run=tf.frames, world_frame=s.cur["world_frame"] + tf.frames)
        if kind == "touch_cast":
            foe["hp"] -= 15 if sent.count("touch_cast") == 1 else foe["hp"]
            new["mp"] -= 16
        elif kind == "touch_recover":
            held.append([line.split()[1:] for line in tf.lines])
        foe["dead"] = int(not foe["hp"])
        s.cur = new
        return new

    s.step = step
    result = skills.attack(s, REF, dict(id=SPELL, cost=16, name="Cold"), guarded=True)
    assert sent == ["touch_cast", "touch_recover", "touch_cast"]
    assert held == [[["mouse_button", "1", "down"], ["mouse_button", "1", "up"]]]
    assert result["outcome"] == "killed" and result.get("block_attempts") == 1


def test_lab_console_commands_need_a_lab_session():
    """AI-276: fight-lab setup goes through console; ordinary sessions keep tcl only."""
    from vibqa.play import v3

    assert v3.LAB_COMMAND.fullmatch("player.placeatme 0005b2a8 1")
    assert v3.LAB_COMMAND.fullmatch("player.restoreav health 200")
    assert not v3.LAB_COMMAND.fullmatch("player.additem 0000000f 1000")


HEAL = dict(effect="Restore Health", range="self", magnitude=10, duration=0, area=0, hostile=False,
            detrimental=False)


@pytest.mark.parametrize("mp, chosen", [(30, False), (40, True)])
def test_an_attack_spell_leaves_magicka_for_one_heal(monkeypatch, mp, chosen):
    # AI-292: Haiku v17bq spent its magicka on Cold Touch against a Timber Wolf, then could not heal.
    s = _fighter()
    s.cur["mp"] = mp
    s.cur["possessions"]["selected_spell"] = SPELL
    s.magic.lookup = lambda label, **_: [HEAL] if label == "Heal" else [EFFECT]
    rows = [
        dict(i=1, label="Heal", stats={"magicka_cost": 12}, category="Spells"),
        dict(i=2, label="Cold", stats={"magicka_cost": 26}, category="Spells", equipped=True),
    ]

    def step(tf, kind):
        s.cur.update(mode=2 if kind == "battle_magic" else 1, frames_run=tf.frames)
        return s.cur

    s.step = step
    monkeypatch.setattr(v3, "menu_of", lambda *a, **k: dict(kind="magic", options=rows))
    choice, _, _ = combat_magic.prepare(s, REF)
    assert s.heal_cost == 12.0
    assert bool(choice) == chosen
    if choice:
        assert choice["reserve"] == 12.0


def test_a_wolf_pressed_against_you_is_within_reach():
    # AI-319: Haiku 0b3f measured reach from its eyes to a point near a Timber Wolf's feet; at 110
    # units (bodies touching) that came to 142, beyond the 140 reach, so it kept closing in and died.
    s = _fighter()
    s.cur["nearby"][0]["pos"] = [0, 110, 0]
    sent = []

    def step(tf, kind):
        sent.append(kind)
        s.cur = dict(s.cur, nearby=[], frames_run=tf.frames)
        return s.cur

    s.step = step
    skills.attack(s, REF, None)
    assert sent == ["swing"]


def test_a_foe_overhead_under_the_crosshair_is_struck_without_turning():
    # AI-334: Haiku 6c7a turned for six steps at a Timber Wolf on a rock above it, under the crosshair.
    s = _fighter()
    s.new_game, s.peak_hp = True, 100
    s.cur["nearby"][0]["pos"] = [12, -5, 100]  # behind and above: the bearing is far off
    sent = []

    def step(tf, kind):
        sent.append(kind)
        s.cur = dict(s.cur, nearby=[], frames_run=tf.frames)
        return s.cur

    s.step = step
    skills.attack(s, REF, None)
    assert sent == ["swing"]


class _Spellbook:
    """A Magic menu that shows five of her spells at a time, as the game does with nine."""

    def __init__(self, monkeypatch, names, on):
        self.names, self.on, self.top, self.clicks = names, on, 0, []
        self.seq, self.opt, self.magic = 0, SimpleNamespace(width=1280, height=720), None
        self.cur = {"mode": 1, "possessions": {}}
        monkeypatch.setattr(combat_magic.v3, "menu_of", lambda *a, **k: self.menu())
        monkeypatch.setattr(combat_magic.skills, "menu_select", self.click)

    def menu(self):
        if self.cur["mode"] != 2:
            return None
        rows = [dict(label=n, category="Spells", equipped=n == self.on)
                for n in self.names[self.top:self.top + 5]]
        rows += [dict(label="All magic tab")]
        rows += [dict(label="Scroll up")] * (self.top > 0)
        rows += [dict(label="Scroll down")] * (self.top + 5 < len(self.names))
        return dict(kind="magic", options=[dict(r, i=i) for i, r in enumerate(rows)])

    def click(self, _session, i):
        label = self.menu()["options"][i]["label"]
        self.clicks.append(label)
        if label == "Scroll down":
            self.top = min(self.top + 3, len(self.names) - 5)
        elif label == "Scroll up":
            self.top = max(0, self.top - 3)
        elif label != "All magic tab":
            self.on = label
        return dict(steps=1, frames=10, outcome="scrolled" if label.startswith("Scroll") else "clicked")

    def step(self, tf, kind):
        self.cur = {**self.cur, "mode": 2 if kind == "select_magic" else 1, "frames_run": tf.frames}
        return self.cur


@pytest.mark.parametrize("name, ok", [("Spell 01", True), ("Spell 18", True), ("Spell 99", False)])
def test_a_spell_far_down_the_list_is_found(monkeypatch, name, ok):
    """AI-669: rt_life_29 knew 19 spells and never found Summon Skeleton."""
    book = _Spellbook(monkeypatch, [f"Spell {n:02}" for n in range(19)], "Spell 03")
    done, steps, _ = combat_magic.select(book, name)
    assert done is ok and book.cur["mode"] == 1 and steps == len(book.clicks) + 2
    assert book.on == (name if ok else "Spell 03")


@pytest.mark.parametrize("told, ok", [("00000102", True), ("00000101", False)])
def test_only_the_games_word_makes_a_spell_the_chosen_one(monkeypatch, told, ok):
    """2,323 recorded magic menus tell it. A row that looks chosen is not enough. The list is told whole, and
    was left at another tab."""
    known = {"00000101": "Flare", "00000102": "Summon Skeleton"}
    book = _Spellbook(monkeypatch, ["Flare"], "Flare")
    book.magic = SimpleNamespace(describe=lambda fid: {"name": known.get(fid)}, lookup=lambda *a, **k: [])
    seen, click = book.menu, book.click

    def pick(session, i):
        out = click(session, i)
        if book.clicks[-1] == "All magic tab":
            book.names = list(known.values())
        book.cur = {**book.cur, "possessions": {"selected_spell": told}}
        return out

    monkeypatch.setattr(skills, "menu_select", pick)
    monkeypatch.setattr(skills, "bring_up", lambda session, wanted, below=False: dict(
        steps=0, frames=0, outcome="shown" if any(wanted(n) for n in book.names) else "absent"))
    monkeypatch.setattr(v3, "menu_of", lambda *a, **k: (lambda m: m and {**m, "options": [
        o for o in m["options"] if o["label"] != "All magic tab" or len(book.names) == 1]})(seen()))
    assert combat_magic.select(book, "Summon Skeleton")[0] is ok
    assert book.clicks == ["All magic tab", "Summon Skeleton"] and book.cur["mode"] == 1
