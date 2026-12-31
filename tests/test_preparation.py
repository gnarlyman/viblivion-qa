"""AI-364: what the player is shown and refused while it gets ready for Kvatch."""

from types import SimpleNamespace

import pytest

from vibqa.play import judge, preparation, readiness
from vibqa.play.situation_v1 import preparation_options as PO

GOAL = {"success": {"ready": True}}


def _need(have, target, met, **extra):
    return dict(have=have, target=target, met=met, share=1.0 if met else 0.2, **extra)


def _report(**unmet):
    needs = {k: _need(1, 1, True) for k in readiness.WEIGHTS}
    needs["skills"]["missing"] = {}
    needs["condition"]["have"] = 100
    needs.update(unmet)
    ready = all(r["met"] for r in needs.values())
    return {"ready": ready, "score": 100 if ready else 40, "needs": needs}


def _session(monkeypatch, rep, saved=None, **extra):
    monkeypatch.setattr(readiness, "report", lambda session, obs: rep)
    names = {"000000B1": "Bed", "001778C8": "Oblivion Gate", "000000C1": "Bandit"}
    return SimpleNamespace(
        goal=GOAL, saved_stats=saved or {}, name_of=lambda ref, base: names.get(base),
        _BED_WORDS=("bed",), apparel=None, commerce=None, cur=extra.pop("cur", {}),
        magic=extra.pop("magic", SimpleNamespace(
            harvests={"000000F1": ("000000A1", "Aloe")}, ingredients={}, mortars=set(),
            describe=lambda f: {}, lookup=lambda label, potion=False: [])), **extra)


def _obs(*near, **extra):
    return {"mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": list(near), "possessions": {}, **extra}


def _actor(ref, *, dead=1, hostile=0, d=300.0):
    return dict(ref=ref, base="000000C1", ft=35, pos=[d, 0.0, 0.0], dead=dead, hostile=hostile)


def _plant(ref):
    return dict(ref=ref, base="000000F1", ft=31, pos=[500.0, 0.0, 0.0])


def _ids(card):
    return [r["id"] for r in card.get("do_now", ())]


def test_the_card_names_the_biggest_gaps_and_how_to_close_them(monkeypatch):
    rep = _report(potions=_need({"count": 4, "health": 60}, {"count": 20, "health": 600}, False),
                  hammers=_need(2, 10, False), weight=_need(40, 100, False), condition=_need(60, 85, False))
    card = preparation.view(_session(monkeypatch, rep), _obs())
    assert not card["ready_for_kvatch"] and card["score"] == 40
    assert card["missing"][0] == {"need": "potions", "now": "4/20 brewed, restoring 60/600",
                                  "how": preparation.HOW["potions"]}
    assert len(card["missing"]) == 3 and "also_missing" not in card


def test_weight_is_missing_only_when_something_can_go(monkeypatch):
    """onward_try_021 read "put spares in a container" with nothing spare, and turned back twice (AI-404)."""
    from vibqa.play import market

    rep = _report(weight=_need(16, 100, False), hammers=_need(2, 10, False))
    s = _session(monkeypatch, rep)

    def missing():
        return [row["need"] for row in preparation.view(s, _obs())["missing"]]

    assert missing() == ["hammers"]
    fur = (market.WORTH_STORING, "Fur Shield", "000000A9", 1)
    monkeypatch.setattr(market, "to_store", lambda session: [fur])
    assert set(missing()) == {"hammers", "weight"}
    monkeypatch.setattr(market, "to_store", lambda session: [])
    monkeypatch.setattr(preparation.readiness, "report", lambda *a: _report(weight=_need(16, 100, False)))
    assert missing() == ["weight"]  # the last thing: now the tools go to the storage


def test_bodies_and_plants_are_offered_once_and_never_beside_a_live_foe(monkeypatch):
    s = _session(monkeypatch, _report(gear=_need(3, 7, False, missing={"feet": "empty"})),
                 progress=SimpleNamespace(plants=["000000E2"]))
    here = [_actor("000000D1"), _plant("000000E1"), _plant("000000E2")]
    card = preparation.view(s, _obs(*here))
    assert _ids(card) == ["loot", "forage"]
    assert card["do_now"][0]["action"] == {"type": "loot"}
    assert "1 unpicked" in card["do_now"][1]["summary"]
    before = _obs(*here, target={"ref": "000000D1"})
    preparation.note_opened(s, before, {"mode": 2, "top_menu": 1012})  # the Wait menu
    assert not getattr(s, "_opened_bodies", None)
    preparation.note_opened(s, before, {"mode": 2, "top_menu": 1008})
    assert _ids(preparation.view(s, _obs(*here))) == ["forage"]
    assert _ids(preparation.view(s, _obs(*here, _actor("000000D2", dead=0, hostile=1)))) == []


def test_only_a_full_batch_is_offered_for_brewing(monkeypatch):
    fx = [dict(code="REHE", effect="Restore Health", hostile=False, detrimental=False)]
    magic = SimpleNamespace(harvests={}, mortars={"000105E3"}, describe=lambda f: {},
                            ingredients={"000000A1": ("Aloe", fx, []), "000000A2": ("Mantle", fx, [])})
    rep = _report(potions=_need(None, {}, False))
    s = _session(monkeypatch, rep, {"skills": {"Alchemy": 25}}, magic=magic)

    def card(n):
        return preparation.view(s, _obs(possessions=dict(items_complete=True, items=[
            dict(id="000105E3", ft=19, count=1), dict(id="000000A1", ft=25, count=30),
            dict(id="000000A2", ft=25, count=n)])))

    assert _ids(card(9)) == []
    magic.ingredients["000000A3"] = ("Ham", fx, [])
    pack = dict(items_complete=True, items=[
        dict(id="000105E3", ft=19, count=1), dict(id="000000A1", ft=25, count=30),
        dict(id="000000A2", ft=25, count=6), dict(id="000000A3", ft=25, count=5)])
    # Six leaves and five hams make eleven potions with one pile, in one brewing.
    assert _ids(preparation.view(s, _obs(possessions=pack))) == ["brew"]
    assert any("Brew 12 potions" in r["summary"] for r in card(12)["do_now"])


def test_nothing_is_offered_that_the_game_refuses_with_an_enemy_after_her(monkeypatch):
    # AI-409: the boar had no way to her, so the harness no longer called it hostile. The game did.
    from vibqa.play import foes

    fx = [dict(code="REHE", effect="Restore Health", hostile=False, detrimental=False)]
    magic = SimpleNamespace(harvests={}, mortars={"000105E3"}, describe=lambda f: {},
                            ingredients={"000000A1": ("Aloe", fx, []), "000000A2": ("Mantle", fx, [])})
    rep = _report(potions=_need(None, {}, False), condition=_need(60, 85, False), hammers=_need(4, 10, False))
    s = _session(monkeypatch, rep, {"skills": {"Alchemy": 25}}, magic=magic)
    pack = dict(items_complete=True, items=[
        dict(id="000105E3", ft=19, count=1), dict(id="000000A1", ft=25, count=30),
        dict(id="000000A2", ft=25, count=12)])
    assert {"brew", "repair"} <= set(_ids(preparation.view(s, _obs(possessions=pack))))
    boar = {**_actor("000000D9", dead=0, d=620.0), "hostile_game": 1, "away": "no_way"}
    assert foes.blockers(s, _obs(boar)) and not {"brew", "repair"} & set(
        _ids(preparation.view(s, _obs(boar, possessions=pack))))


def test_healing_is_practiced_indoors_while_the_level_has_room_for_it(monkeypatch):
    heal = dict(kind="spell", effects=[dict(effect="Restore Health", range="self")])
    magic = SimpleNamespace(harvests={}, ingredients={}, mortars=set(),
                            describe=lambda f: heal if f == "00000136" else {})
    rep = _report(skills=_need({}, {}, False, missing={"Restoration": "12/49"}))

    def offered(willpower=6, spell="00000136", cflags=1, **more):
        s = _session(monkeypatch, rep, _level(Willpower=willpower), magic=magic)
        s.__dict__.update(more)
        card = preparation.view(s, _obs(
            cflags=cflags, cell_id="0x00000A01", possessions=dict(spells=[{"id": spell}])))
        return "practice_healing" in _ids(card)

    assert offered()
    assert not offered(willpower=10) and not offered(spell="00000999") and not offered(cflags=0)
    assert offered(_restless="0x00000A02") and not offered(_restless="0x00000A01")  # an enemy is about


def _level(used=5, **counts):
    names = ("Strength", "Intelligence", "Willpower", "Agility", "Speed", "Personality", "Luck")
    base = dict.fromkeys(names, 40)
    row = {**dict.fromkeys((*base, "Endurance"), 0), **counts}
    return dict(ready_to_level_up=used >= 10, skill_advance_count=used, attributes={**base, "Endurance": 65},
                attribute_skill_counts=[row] if used < 10 else [dict.fromkeys(row, 0), row])


def test_last_block_notice_stops_spar_advice_before_a_quiet_save(monkeypatch):
    # nat_01_n, turn 1130. The Bowman was still hostile when the shield came down.
    from vibqa.play import advancement

    s = _session(monkeypatch, _report(hammers=_need(0, 10, False)), _level(Endurance=9, Strength=3))
    bowman = dict(_actor("FF000A1F", dead=0, hostile=1), hp_base=12.0)
    obs = _obs(bowman, hp=122.41, possessions={"max_hp": 130.0})
    assert "spar" in _ids(preparation.view(s, obs))
    seen = {}
    notice = {"world_frame": 15229, "hud_since": ["Your Block skill increased."]}
    s._unsaved_gains = advancement.fresh_gains(notice, seen)
    s._unsaved_gains += advancement.fresh_gains(dict(notice, world_frame=15232), seen)
    card = preparation.view(s, obs)
    assert "spar" not in _ids(card)
    assert "Endurance" not in card["this_level"]["train"]
    assert card["this_level"]["gains_so_far"]["Endurance"] == 10
    assert s.saved_stats["attribute_skill_counts"][0]["Endurance"] == 9


@pytest.mark.parametrize("queued", [1, 2])
def test_sleep_card_separates_earned_bonuses_from_the_open_level(monkeypatch, queued):
    saved = _level(used=10 * queued + 9, Endurance=10, Strength=10, Willpower=10)
    rows = saved["attribute_skill_counts"]
    rows[0].update(Endurance=9, Strength=6, Willpower=10)
    if queued == 2:
        rows.insert(1, dict.fromkeys(rows[0], 0))
    s = _session(monkeypatch, _report(hammers=_need(0, 10, False)), saved)
    card = preparation.view(s, _obs())
    earned = card["this_level"]
    assert "rest" in _ids(card) and earned["queued"] == queued
    assert earned["choose"] == ["Endurance", "Strength", "Willpower"]
    assert earned["bonuses"] == dict.fromkeys(earned["choose"], 5)
    building = earned["open"]
    assert building["major_gains_left"] == 1
    assert building["gains_needed"] == {"Endurance": 1, "Strength": 4}
    assert building["weapon"] == "Blunt" and "no fight with the sword" in building["note"]
    assert "no hammers" in building["train"]["Endurance"]
    assert "practice" in building["capped"] and "capped" not in earned


def test_the_card_plans_the_level_and_warns_before_it_is_fixed(monkeypatch):
    def this_level(saved):
        return preparation.view(_session(monkeypatch, _report(), saved), _obs())["this_level"]

    card = this_level(_level(used=5, Endurance=4, Strength=3, Willpower=2))
    assert card["gains_needed"] == {"Endurance": 6, "Strength": 7, "Willpower": 8}
    assert card["major_gains_left"] == 5 and "from minor skills" in card["note"]
    last = this_level(_level(used=9, Endurance=9, Strength=10, Willpower=10))
    assert last["weapon"] == "Blunt" and "no fight with the sword" in last["note"]
    done = _level(used=9, Endurance=9, Strength=0, Willpower=10)
    done["attributes"]["Strength"], done["skills"] = 100, {**(done.get("skills") or {}), "Blade": 100}
    assert this_level(done)["weapon"] == preparation.BEST_ARM


def test_a_stand_in_attribute_is_no_errand_for_one_who_is_fit(monkeypatch):
    """batch1_neutral_124, level 33, with its own three at 100, left a quest for plants four times."""
    saved = _level(used=7, Speed=10, Intelligence=6, Personality=4)
    saved["attributes"].update(Strength=100, Endurance=100, Willpower=100, Speed=60)
    plant = _actor("000000AA", dead=0, hostile=0)
    short = _need({"count": 4, "health": 60}, {"count": 20, "health": 600}, False)
    monkeypatch.setattr(preparation, "_plants", lambda obs, session: 3)
    for fit, own, nags in ((True, True, False), (False, True, True), (True, False, True)):
        monkeypatch.setattr(readiness, "own_life", lambda s, own=own: own)
        s = _session(monkeypatch, _report(**({} if fit else {"potions": short})), saved)
        assert preparation.mind_short(s) is nags
        card = preparation.view(s, _obs(plant))
        assert ("train" in card["this_level"]) is nags
        assert ("forage" in _ids(card)) is nags
    saved["caster"] = True  # her own attribute is worth it
    monkeypatch.setattr(readiness, "own_life", lambda s: True)
    assert preparation.mind_short(_session(monkeypatch, _report(), saved))


@pytest.mark.parametrize("counts", [dict(Endurance=10, Strength=8, Willpower=8), dict(Endurance=2)])
def test_a_fixed_level_is_taken_at_once_even_when_it_fell_short(monkeypatch, counts):
    s = _session(monkeypatch, _report(), _level(used=10, **counts),
                 cur={"target": {"ref": "000000B2", "base": "000000B1"}})
    assert _ids(preparation.view(s, _obs())) == ["rest"]
    assert preparation.refusal(s, {"type": "activate"}) is None  # a bed is never refused


@pytest.mark.parametrize("ready", [True, False])
def test_kvatch_and_its_gate_wait_until_ready(monkeypatch, ready):
    rep = _report() if ready else _report(potions=_need(None, {}, False))
    s = _session(monkeypatch, rep, cur={"target": {"ref": "0001E8A3", "base": "001778C8"}})
    for action in ({"type": "fast_travel", "query": "Kvatch"}, {"type": "activate"}):
        assert (preparation.refusal(s, action) is None) is ready
    s.goal = {"success": {"reach_level": 5}}
    assert preparation.refusal(s, {"type": "activate"}) is None  # other goals keep their own rules


@pytest.mark.parametrize("item,label,refused", [
    ("Potion of Healing", "Yes", True), ("Potion of Healing", "No", False),
    ("Potion of Light", "Yes", False),
])
def test_healing_potions_are_never_bought(monkeypatch, item, label, refused):
    s = _session(monkeypatch, _report())
    s.magic.lookup = lambda name, potion=False: [
        {"effect": "Restore Health" if "Healing" in name else "Light"}]
    s._shown_menu = {"kind": "message", "purchase": {"item": item}, "options": [{"i": 0, "label": label}]}
    assert (preparation.refusal(s, {"type": "menu_select", "option": 0}) is not None) is refused


@pytest.mark.parametrize("selected,bonus,why", [
    (("Strength", "Willpower", "Speed"), {}, "Endurance"),
    (("Endurance", "Strength", "Speed"), {"Speed": 2}, "Willpower"),  # a +2 while a +5 is there
    (("Endurance", "Strength", "Willpower"), {"Speed": 2}, None),
    (("Endurance", "Strength", "Willpower"), {"Endurance": 2}, None),  # Endurance stays, whatever it gives
])
def test_the_level_up_screen_is_left_with_good_choices_only(monkeypatch, selected, bonus, why):
    s = _session(monkeypatch, _report(), _level())
    rows = [dict(i=n, label="+5", attribute=a, bonus=bonus.get(a, 5), selected=a in selected)
            for n, a in enumerate(("Endurance", "Strength", "Willpower", "Speed"))]
    s._shown_menu = {"kind": "level_up", "options": [*rows, {"i": 9, "label": "Exit"}]}
    out = preparation.refusal(s, {"type": "menu_select", "option": 9})
    assert (out is None) if why is None else (why in out["hint"])


@pytest.mark.parametrize("gap", ["unread save", "unread choice"])
def test_the_level_up_screen_never_traps_the_player(monkeypatch, gap):
    # Codex: `selected` is only known when the save showed a level waiting. Unknown must not mean refused.
    s = _session(monkeypatch, _report(), {} if gap == "unread save" else _level(used=10))
    row = dict(i=0, label="+5", attribute="Endurance", bonus=5)
    s._shown_menu = {"kind": "level_up", "options": [
        {**row, "selected": False} if gap == "unread save" else row, {"i": 9, "label": "Exit"}]}
    assert preparation.refusal(s, {"type": "menu_select", "option": 9}) is None


def test_preparation_options_rank_by_worth_and_time():
    rows = [dict(id="repair", summary="r", action={"type": "press", "key": "inventory"}, helps=["condition"],
                 seconds=10),
            dict(id="brew", summary="b", action={"type": "press", "key": "inventory"}, helps=["potions"],
                 seconds=30),
            dict(id="loot", summary="l", action={"type": "go_to", "ref": "1"}, helps=["gear"], seconds=6)]
    ranked = PO.preparation_options({"readiness": {"do_now": rows}})
    assert [o.option_id for o in ranked] == ["prepare_loot", "prepare_brew", "prepare_repair"]
    assert all(0.3 <= o.progress_score <= 0.9 for o in ranked)
    assert PO.score(["potions"], 600) < PO.score(["potions"], 30)
    assert PO.preparation_options({"readiness": {"do_now": rows}, "injury": {"in_danger": True}}) == []
    assert PO.preparation_options({}) == []


def test_the_goal_is_judged_on_a_new_save():
    goal = judge.load_goal("prepare_kvatch")
    assert judge.judge_for("prepare_kvatch", goal) is judge.judge_ready
    save = dict(turn=5, actor="harness", phase="checkpoint", action={"type": "press", "key": "quicksave"})

    def verdict(ready, turn=5):
        node = dict(node_id="n1", turn=turn, readiness={"score": 100 if ready else 70, "ready": ready})
        return judge.judge_ready([save], goal, forced_stop=False, nodes=[node])

    assert verdict(True)["verdict"] == "passed" and verdict(True)["checks"]["complete_turn"] == 5
    assert verdict(False)["checks"]["complete_turn"] is None
    assert verdict(True, turn=6)["checks"]["complete_turn"] is None  # no save was made there


def test_a_life_of_her_own_does_not_end_when_she_is_ready():
    # shara_after_021 was stopped after five decisions: ready for a hard fight, and so done.
    goal = judge.load_goal("own_life")
    assert preparation.active(goal) and judge.judge_for("own_life", goal) is judge.judge_ready
    save = dict(turn=5, actor="harness", phase="checkpoint", action={"type": "press", "key": "quicksave"})
    node = {"node_id": "n5", "turn": 5, "readiness": {"score": 100, "ready": True}}
    out = judge.judge_ready([save], goal, forced_stop=False, nodes=[node])
    assert out["checks"]["complete_turn"] is None and out["verdict"] == "unverified"


def test_the_closest_batch_is_named_with_what_it_still_needs(monkeypatch):
    def fx(name):
        return [dict(code=name[:4], effect=name, hostile=False, detrimental=False)]

    monkeypatch.setattr(preparation.belongings, "_nearest_plant_walk",
                        lambda session, plant: {"Arrowroot": 4000}.get(plant))
    magic = SimpleNamespace(
        harvests={"000000F1": ("000000A1", "Arrowroot"), "000000F2": ("000000A2", "Fly Amanita")},
        ingredients={"000000A1": ("Arrowroot", fx("Restore Agility"), []),
                     "000000A2": ("Fly Amanita Cap", fx("Restore Agility"), []),
                     "000000A3": ("Rat Meat", fx("Damage Fatigue"), []),
                     "000000A4": ("Pearl", fx("Restore Agility"), [])},  # nowhere to pick it, none held
        mortars=set(), describe=lambda f: {})
    rep = _report(potions=_need({"count": 0, "health": 0}, {"count": 20, "health": 600}, False))
    s = _session(monkeypatch, rep, {"skills": {"Alchemy": 5}}, magic=magic)
    pack = dict(items_complete=True, items=[dict(id="000000A2", ft=25, count=12),
                                            dict(id="000000A3", ft=25, count=20)])
    assert preparation.view(s, _obs(possessions=pack))["next_batch"] == [
        {"have": {"Arrowroot": 0, "Fly Amanita Cap": 12}, "makes": ["Restore Agility"],
         "still_need": {"Arrowroot": 5}, "nearest_plant_walk": {"Arrowroot": 4000}}]


def test_the_card_says_when_practice_is_capped(monkeypatch):
    s = _session(monkeypatch, _report(health=_need(130, 176, False)), _level(Willpower=10))
    assert "practice" in preparation.view(s, _obs())["this_level"]["capped"]


def test_the_card_remembers_guilds_and_missing_hammers(monkeypatch):
    saved = {**_level(Endurance=4), "faction_ranks": {"00022296": 0, "0002228F": -1}}
    card = preparation.view(_session(monkeypatch, _report(hammers=_need(0, 10, False)), saved), _obs())
    assert card["member_of"] == ["Mages Guild"]
    assert "no hammers" in card["this_level"]["train"]["Endurance"]


@pytest.mark.parametrize("goal,hp,allowed", [
    (GOAL, 95.0, False), (GOAL, 30.0, True), ({"success": {"reach_level": 5}}, 95.0, True)])
def test_a_potion_is_for_the_nearly_dead_in_this_campaign(goal, hp, allowed):
    s = SimpleNamespace(goal=goal, cur={"hp": hp, "possessions": {"max_hp": 130.0}})
    assert preparation.potions_allowed(s) is allowed
    s.new_game = True  # AI-415: her own career, in the quest parts too
    assert preparation.potions_allowed(s) is (hp == 30.0)


def test_a_career_is_the_same_career_in_every_part(monkeypatch):
    """AI-419: what she does where the game refuses to wait, and at a trap, is no matter of the part."""
    from vibqa.play import care, chores, hazards, session, stash

    monkeypatch.setattr(care, "wait_hour", lambda s: {"outcome": "wait_blocked", "steps": 1, "frames": 5})
    monkeypatch.setattr(chores, "mend", lambda s: {"outcome": "restored", "steps": 3, "frames": 90})
    quest, ready = dict(id="weynon_priory"), dict(success=dict(ready=True))
    for goal, new_game, own in ((quest, True, True), (quest, False, False), (ready, False, True)):
        s = SimpleNamespace(goal=goal, new_game=new_game, turns=[],
                            cur={"mode": 1, "hp": 90.0, "possessions": {"max_hp": 100.0}})
        assert preparation.career(s) is own is stash.keeps(s)
        assert bool(hazards.advice(s, {"name": "Flame"})) is own
        assert (session.PlaySession._wait_or_mend(s)["outcome"] == "restored") is own


def test_near_the_end_of_a_level_optional_work_that_could_end_it_is_refused(monkeypatch):
    def refused(action, used=8, dist=300.0, menu=None, hostile=0):
        s = _session(monkeypatch, _report(), _level(used=used, Endurance=9, Strength=10, Willpower=10))
        s.cur = _obs(_actor("000000D1", dead=0, hostile=hostile, d=dist))
        s._shown_menu = menu
        return preparation.refusal(s, action)

    lock = {"kind": "lockpick", "options": [dict(i=0, label="Auto Attempt"), dict(i=1, label="Close")]}
    spar = {"type": "spar", "ref": "000000D1"}
    assert refused(spar) and not refused(spar, 5)
    assert refused({"type": "menu_select", "option": 0}, menu=lock)
    assert not refused({"type": "menu_select", "option": 1}, menu=lock)
    assert refused({"type": "attack", "ref": "000000D1"}, dist=1200.0)
    # shara_after_024 m8: the scamp was after her and had stopped her walk
    assert not refused({"type": "attack", "ref": "000000D1"}, dist=1200.0, hostile=1)
    assert not refused({"type": "attack", "ref": "000000D1"})  # it is upon us


@pytest.mark.parametrize("hp,foes,allowed", [
    (39.5, 1, False), (39.5, 2, True), (52.0, 2, False), (52.0, 3, True)])
def test_a_potion_is_also_for_a_death_in_sight(hp, foes, allowed):
    # nat_01_x m25 to m37: 39 of 130 health with two bandits in reach, and no potion was allowed.
    near = [dict(ref=f"0xFF00000{n}", base="0x1", ft=36, dead=0, hostile=1, pos=[80.0, 0.0, 0.0])
            for n in range(foes)]
    s = SimpleNamespace(goal=GOAL, cur={
        "hp": hp, "pos": [0.0, 0.0, 0.0], "possessions": {"max_hp": 130.0}, "nearby": near})
    assert preparation.potions_allowed(s) is allowed


def test_enemies_that_follow_through_every_door_are_fought():
    def obs(cell, frame, *refs):
        near = [dict(ref=r, base="0x1", ft=35, dead=0, hostile=1, pos=[200.0, 0.0, 0.0], hp=14.0)
                for r in refs]
        return {"mode": 1, "cell_id": cell, "cflags": 1, "world_frame": frame, "hp": 52.0,
                "pos": [0.0, 0.0, 0.0], "nearby": near}

    s, two = SimpleNamespace(), ("0xFF000D78", "0xFF000D6E")
    preparation.note_doors(s, obs("0x1", 0, *two), obs("0x2", 10))
    assert preparation.stand(s, obs("0x2", 11, *two)) is None
    preparation.note_doors(s, obs("0x2", 60), obs("0x2", 70, *two))  # they come through a second later
    preparation.note_doors(s, obs("0x2", 80, *two), obs("0x1", 90, *two))
    told = preparation.stand(s, obs("0x1", 91, *two))
    assert "through 2 doors" in told and "14 and 14 health" in told and "attack the nearest" in told
    partial = obs("0x1", 91, *two)
    partial["nearby"][1].pop("hp")
    assert "attack the nearest" not in preparation.stand(s, partial)
    assert preparation.stand(s, obs("0x1", 92, "0xFF000D6C")) is None  # a fresh foe
    assert preparation.stand(s, obs("0x1", 9999, *two)) is None
    for outside in (False, True):
        other = SimpleNamespace()

        def cross(a, b, t, foe, exterior=outside, session=other):
            first, last = obs(a, t, foe), obs(b, t + 10, foe)
            if exterior:
                first["cflags"] = last["cflags"] = 0
            preparation.note_doors(session, first, last)
            return last

        cross("0x1", "0x2", 0, two[0])
        # A different enemy following once, or one enemy seen across two outdoor cell boundaries.
        last = cross("0x2", "0x1", 40, two[0] if outside else two[1])
        assert preparation.stand(other, last) is None
    preparation.note_doors(s, obs("0x1", 91), obs("0x1", 91 + preparation.FOLLOW_FRAMES + 1))
    assert preparation.stand(s, obs("0x1", 9999, *two)) is None  # they gave up: a new chase starts at zero


@pytest.mark.parametrize("goal,rank,size", [
    (GOAL, 12, 5), (GOAL, 24, 5), (GOAL, 25, 10), (GOAL, None, 10),
    ({"success": {"reach_level": 5}}, 12, 10)])
def test_practice_batches_are_five_of_each_until_alchemy_25(goal, rank, size):
    s = SimpleNamespace(goal=goal, saved_stats={"skills": {"Alchemy": rank}})
    assert preparation.batch_size(s) == size


def test_a_deposit_refused_at_validation_is_an_outcome_once():
    # nat_01_y offered its practice club to the sack three times, and that ended the session.
    s = SimpleNamespace(goal=GOAL, _deposit_refused="Keep Club.", cur={"mode": 1})
    out = preparation.unsafe_deposit(s, {"type": "menu_select", "option": 1})
    assert out["outcome"] == "refused" and out["hint"] == "Keep Club."
    assert s._deposit_refused is None


def test_forage_skips_the_last_batch_and_plants_outside_the_sweep(monkeypatch):
    s = _session(monkeypatch, _report(), progress=SimpleNamespace(plants=["000000E2"]),
                 gathered_plants={"000000E1"})
    here = [_plant("000000E1"), _plant("000000E2"), dict(_plant("000000E3"), pos=[0, 0, 2501])]
    assert preparation._plants(_obs(*here), s) == 0
    here.append(dict(_plant("000000E4"), pos=[0, 0, 2500]))
    assert preparation._plants(_obs(*here), s) == 1
    here.append(dict(_plant("000000E5"), destroyed=1))  # picked in an earlier session
    assert preparation._plants(_obs(*here), s) == 1


def test_a_batch_is_found_however_many_pairs_are_carried():
    # nat_01_zi m18: 201 pairs in the pack, the three that could be brewed came after the first 99 by name,
    # and it went looking for one more piece of beef.
    fx = [dict(code="REFA", effect="Restore Fatigue", hostile=False, detrimental=False)]
    names = [f"A{n:02}" for n in range(20)] + ["Leek", "Rice"]
    ids = {n: f"{0xA00 + i:08X}" for i, n in enumerate(names)}
    magic = SimpleNamespace(ingredients={f: (n, fx, []) for n, f in ids.items()}, mortars={"000105E3"},
                            harvests={})
    s = SimpleNamespace(goal=GOAL, magic=magic, saved_stats={"skills": {"Alchemy": 22}})
    pack = {"items_complete": True, "items": [dict(id="000105E3", ft=19, count=1), *(
        dict(id=f, ft=25, count=6 if n in ("Leek", "Rice") else 1) for n, f in ids.items())]}
    assert [(n, p["ingredients"]) for n, p in preparation._batches(s, pack)] == [(6, ["Leek", "Rice"])]


@pytest.mark.parametrize("wants,has,made", [(True, False, [(1, "Invisibility")]), (True, True, []),
                                            (False, False, [])])
def test_one_potion_that_a_quest_needs_is_brewed_without_a_batch(monkeypatch, wants, has, made):
    # batch1_good_188 had nine sprigs, was shut in at Vitharn, and was refused the one potion it needed.
    fx = [dict(code="INVI", effect="Invisibility", hostile=False, detrimental=False)]
    heal = [dict(code="REFA", effect="Restore Fatigue", hostile=False, detrimental=False)]
    magic = SimpleNamespace(ingredients={
        "000000A1": ("Sprig", fx, []), "000000A2": ("Cap", fx, []), "000000A3": ("Leek", heal, []),
        "000000A4": ("Rice", heal, [])}, mortars={"000105E3"}, harvests={})
    s = SimpleNamespace(goal=GOAL, magic=magic, saved_stats={"skills": {"Alchemy": 100}}, cur={})
    pack = {"items_complete": True, "items": [dict(id="000105E3", ft=19, count=1), *(
        dict(id=f, ft=25, count=n) for f, n in zip(magic.ingredients, (9, 1, 9, 9), strict=True))]}
    from vibqa.play import potions, quest_guide

    monkeypatch.setattr(quest_guide, "wants_unseen", lambda session: wants)
    monkeypatch.setattr(potions, "carried", lambda obs, catalog: [{"effects": ["Invisibility"]}] * has)
    assert [(n, p["effects"][0]) for n, p in preparation._batches(s, pack)] == made


@pytest.mark.parametrize("mind,rank,kept", [(False, 30, False), (True, 30, True), (False, 20, True)])
def test_food_is_kept_while_any_brew_counts_toward_intelligence(monkeypatch, mind, rank, kept):
    fx = [dict(code="REFA", effect="Restore Fatigue", hostile=False, detrimental=False)]
    s = SimpleNamespace(saved_stats={"skills": {"Alchemy": rank}}, magic=SimpleNamespace(
        ingredients={"000000A1": ("Leek", fx, []), "000000A2": ("Rice", fx, [])}))
    monkeypatch.setattr(preparation, "brews_for_mind", lambda session: mind)
    assert ("Leek" in preparation.useful_ingredients(s)) is kept
