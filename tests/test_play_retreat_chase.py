"""A retreat that keeps losing health to a pursuer that keeps pace says to fight back."""

from types import SimpleNamespace

import pytest

from vibqa.play import care, immunity, inert, prospects, session, skills, smalltalk
from vibqa.play.ui.memory import ui_memory

BOAR = "FF00118E"


def _replay(hps, dist=150.0, ref=BOAR):
    s = SimpleNamespace(cur={})
    results = []
    for hp in hps:
        def run(sess, target, hp=hp):
            sess.cur = {"hp": hp, "pos": [0, 0, 0], "nearby": [
                {"ref": BOAR, "dead": 0, "hostile": 1, "pos": [dist, 0, 0]}]}
            return {"outcome": "retreated"}
        results.append(session.PlaySession._watch_retreat(s, ref, run))
    return results


def test_haiku_v17o_boar_chase_is_flagged_once_health_falls_well_below_its_best():
    # v17o t22-t31: heals won a few points back between hits, then the boar took them all.
    hps = [41, 47, 53, 59, 65, 42.8, 48.8, 26.5, 26.5, 4]
    flags = [("retreat_failing" in r) for r in _replay(hps)]
    assert flags == [False, False, False, False, False, True, True, True, True, True]
    hint = _replay(hps)[5]["retreat_failing"]
    assert hint["best_hp_in_chase"] == 65 and "guarded" in hint["hint"]


def test_a_retreat_that_gains_ground_or_loses_the_pursuer_is_not_flagged():
    assert not any("retreat_failing" in r for r in _replay([40, 45, 50, 55, 60]))
    assert not any("retreat_failing" in r for r in _replay([65, 40, 20], dist=900.0))


def _fight(s, you, it_hp, hostile=1):
    s.cur = {"hp": you, "pos": [0, 0, 0], "nearby": [
        {"ref": BOAR, "base": "00023A8E", "type": "CREA", "dead": 0, "hostile": hostile,
         "hp": it_hp, "hp_base": 100, "pos": [100, 0, 0]}]}


def test_v17p_boar_fight_is_called_lost_after_one_exchange_and_the_next_boar_is_left_alone():
    # v17p t75: 140 -> 64 HP for the player, 100% -> 90% for the boar.
    s = SimpleNamespace(name_of=lambda ref, base: "Boar")
    _fight(s, 140.3, 100, hostile=0)

    def exchange():
        _fight(s, 63.9, 90)
        return {"outcome": "hp_low"}
    result = session.PlaySession._watch_fight(s, BOAR, exchange)
    odds = result["fight_odds"]
    assert odds["verdict"] == "losing" and odds["you_lost_hp"] == 76 and odds["it_lost_pct"] == 10
    assert "Break off" in odds["hint"] and s.too_strong["00023A8E"]["name"] == "Boar"
    _fight(s, 140, 100, hostile=0)  # a peaceful boar of the same kind, later
    refused = session.PlaySession._known_too_strong(s, BOAR)
    assert refused["outcome"] == "refused" and "too strong" in refused["hint"]
    _fight(s, 140, 100, hostile=1)  # but defending yourself is never refused
    assert session.PlaySession._known_too_strong(s, BOAR) is None


def test_a_winning_exchange_gets_no_verdict():
    s = SimpleNamespace(name_of=lambda ref, base: "Rat")
    _fight(s, 140, 100)

    def exchange():
        _fight(s, 125, 40)
        return {"outcome": "hit"}
    assert "fight_odds" not in session.PlaySession._watch_fight(s, BOAR, exchange)


def test_e819_troll_that_regenerates_between_swings_is_hopeless_and_running_is_allowed():
    # AI-349: Haiku e819 t71, 4 swings, Troll 80 -> 76.9 after recovering 2.8, player 54 -> 9.
    troll = "FF001E68"
    s = SimpleNamespace(name_of=lambda ref, base: "Troll", new_game=True)

    def at(you, it_hp):
        s.cur = {"hp": you, "pos": [0, 0, 0], "nearby": [
            {"ref": troll, "base": "00002DBC", "ft": 36, "dead": 0, "hostile": 1,
             "hp": it_hp, "hp_base": 80, "pos": [100, 0, 0]}]}
    at(54, 80)

    def exchange():
        at(9, 76.9)
        return {"outcome": "hp_low", "swings": 4, "exchange": {"opponent_recovered_hp": 2.8}}
    odds = session.PlaySession._watch_fight(s, troll, exchange)["fight_odds"]
    assert odds["verdict"] == "hopeless" and "Running from it is allowed" in odds["hint"]
    assert s.regenerating_foes == {troll: "Troll"}
    s.progress = SimpleNamespace(trapped=lambda: (5, 6, 54.0, 9.0))
    assert session.PlaySession._trapped_flight(s, {"type": "retreat"}) is None
    assert s.too_strong["00002DBC"] == {  # AI-350: by kind, and with what was in his hand: nothing
        "name": "Troll", "regenerates": True, "weapon": None}
    s.regenerating_foes = {}
    assert session.PlaySession._trapped_flight(s, {"type": "retreat"}) is None
    s.too_strong = {}
    assert session.PlaySession._trapped_flight(s, {"type": "retreat"}) is None  # with 9 health (AI-784)
    at(60, 76.9)
    assert session.PlaySession._trapped_flight(s, {"type": "retreat"})["outcome"] == "refused"


def test_one_that_healed_too_fast_is_spoken_of_without_numbers():
    """batch1_neutral saw the door to such a place, and four sessions ended with an error (AI-772)."""
    foe = {"ref": "FF000921", "base": "0003DC45", "ft": 35, "dead": 0, "hostile": 1, "hp": 16, "hp_base": 16,
           "pos": [100, 0, 0]}
    strong = {"0003DC45": {"name": "Bandit Bowman", "regenerates": True, "level": 1, "cells": ["0005F488"]}}
    s = SimpleNamespace(too_strong=strong, beaten={}, cfg=None, driver=None,
                        cur={"hp": 100, "pos": [0, 0, 0], "nearby": [foe]},
                        world=SimpleNamespace(door_destination=lambda ref: "0x0005F488"),
                        name_of=lambda ref, base: "Bandit Bowman")
    seen = {"nearby": [{"ref": "FF000921", "hostile": True}, {"ref": "0x0003EC70", "type": "DOOR"}]}
    session.PlaySession._flag_dangerous_places(s, seen)
    session.PlaySession._compare_to_beaten(s, seen, {**s.cur, "cell_id": "0x0005F488"})
    assert "healed back" in seen["nearby"][1]["danger"]
    assert "healed back" in seen["nearby"][0]["beat_you_before"]
    foe["hostile"] = 0
    s.cur["possessions"] = {}
    assert "healed back" in session.PlaySession._known_too_strong(s, "FF000921")["hint"]


@pytest.mark.parametrize(("form_type", "hopeless"), [(36, True), (35, False)])
def test_people_drink_potions_and_that_runs_out(form_type, hopeless):
    foe = {"ref": "FF000921", "base": "000908B5", "ft": form_type, "dead": 0, "hostile": 1, "hp": 16,
           "hp_base": 16, "pos": [100, 0, 0]}
    s = SimpleNamespace(cfg=None, driver=None, name_of=lambda ref, base: "Black Bow Bandit",
                        cur={"hp": 64.2, "pos": [0, 0, 0], "nearby": [foe]})
    run = session.PlaySession._watch_fight(s, foe["ref"], lambda: {
        "outcome": "timeout", "swings": 5, "exchange": {"opponent_recovered_hp": 12.7}})
    assert ("fight_odds" in run) is hopeless
    assert bool(s.__dict__.get("too_strong")) is hopeless


def test_c88a_standoff_lets_the_agent_run_after_three_trapped_refusals_without_an_attack():
    # AI-350: Haiku c88a t99-t131 was refused running again and again, never attacked, and died.
    imp = {"ref": "FF001E67", "base": "0001E649", "ft": 36, "dead": 0, "hostile": 1,
           "hp": 45, "hp_base": 45, "pos": [100, 0, 0]}
    s = SimpleNamespace(new_game=True, name_of=lambda r, b: "Imp", names_index=None,
                        progress=SimpleNamespace(trapped=lambda: (4, 10, 69.0, 25.0)),
                        cur={"hp": 25, "pos": [0, 0, 0], "nearby": [imp]}, turns=[])
    trapped = {"outcome": "refused", "hint": "Running is not working: 4 of your last 10 escapes"}
    move = {"actor": "model", "action": {"type": "move"}, "result": {"go_to": trapped}}
    heal = {"actor": "model", "action": {"type": "heal"}, "result": {"outcome": "unsafe"}}
    s.turns = [move, heal, move]
    assert session.PlaySession._trapped_flight(s, {"type": "move"})["outcome"] == "refused"
    s.turns = [move, heal, move, heal, move]
    assert session.PlaySession._trapped_flight(s, {"type": "move"}) is None
    s.turns = [move, {"actor": "model", "action": {"type": "attack"}, "result": {}}, move, heal, move]
    assert session.PlaySession._trapped_flight(s, {"type": "move"})["outcome"] == "refused"


def test_a_foe_that_recovers_a_little_but_still_drops_is_not_hopeless():
    s = SimpleNamespace(name_of=lambda ref, base: "Wolf")
    _fight(s, 100, 100)

    def exchange():
        _fight(s, 80, 60)
        return {"outcome": "hit", "swings": 4, "exchange": {"opponent_recovered_hp": 3.0}}
    assert "fight_odds" not in session.PlaySession._watch_fight(s, BOAR, exchange)


SHIELD, SWORD = "00025056", "00047ABF"


def _gear(shield_on):
    return {"items": [{"id": SHIELD, "ft": 20, "count": 1, "equipped": shield_on},
                      {"id": SWORD, "ft": 33, "count": 1, "equipped": True}]}


def test_v17r_shield_that_breaks_mid_fight_is_reported_until_worn_again():
    # v17r t288: the Fur Shield fell off during a block; nothing told the model.
    durability = {SHIELD: ("ARMO", "Fur Shield", 75, False), SWORD: ("WEAP", "Steel Shortsword", 144, False)}
    s = SimpleNamespace(name_of=lambda ref, base: "Boar", training=SimpleNamespace(durability=durability))
    _fight(s, 72, 29)
    s.cur["possessions"] = _gear(True)

    def exchange():
        _fight(s, 54, 29)
        s.cur["possessions"] = _gear(False)
        return {"outcome": "hp_low"}
    result = session.PlaySession._watch_fight(s, BOAR, exchange)
    assert result["gear_broke"]["items"] == ["Fur Shield"]
    assert "no longer blocks" in result["gear_broke"]["hint"]
    still = session.PlaySession._broken_gear_reminder(s, {"possessions": _gear(False)})
    assert still["items"] == ["Fur Shield"]
    assert session.PlaySession._broken_gear_reminder(s, {"possessions": _gear(True)}) is None
    assert not s.broken_gear


def test_a_failing_retreat_from_a_fight_already_lost_does_not_say_turn_and_fight():
    s = SimpleNamespace(cur={}, too_strong={"00023A8E": {"name": "Boar"}})
    hps = [65, 42.8, 30, 20]
    hint = None
    for hp in hps:
        def run(sess, target, hp=hp):
            sess.cur = {"hp": hp, "pos": [0, 0, 0], "nearby": [
                {"ref": BOAR, "base": "00023A8E", "dead": 0, "hostile": 1, "pos": [150, 0, 0]}]}
            return {}
        hint = session.PlaySession._watch_retreat(s, BOAR, run).get("retreat_failing") or hint
    assert hint and "Do not turn and fight" in hint["hint"] and "guarded" not in hint["hint"]


def test_a_failing_retreat_from_a_badly_hurt_pursuer_says_finish_it():
    """Haiku v17as ran six times from a Clannfear Runt at 41-29% health and died."""
    s = SimpleNamespace(cur={}, too_strong={"00023A8E": {"name": "Clannfear Runt"}})
    hint = None
    for hp in [62, 54, 46, 33]:
        def run(sess, target, hp=hp):
            sess.cur = {"hp": hp, "pos": [0, 0, 0], "nearby": [
                {"ref": BOAR, "base": "00023A8E", "dead": 0, "hostile": 1, "pos": [150, 0, 0],
                 "hp": 31.0, "hp_base": 75.0}]}
            return {}
        hint = session.PlaySession._watch_retreat(s, BOAR, run).get("retreat_failing") or hint
    assert hint and "badly hurt (41% health)" in hint["hint"] and "guarded" in hint["hint"]


def test_v17t_a_badly_wounded_creature_of_a_too_strong_kind_is_not_refused():
    # Ledger 76 HP per 10%: finishing one at 10% costs about 76 of 144 HP, which is affordable.
    # At 19% (v17t t200) it would cost about 144, so that refusal stands.
    s = SimpleNamespace(too_strong={"00023A8E": {"name": "Boar", "you_lost": 76, "it_lost_pct": 10}})
    _fight(s, 144, 10, hostile=0)
    assert session.PlaySession._known_too_strong(s, BOAR) is None
    _fight(s, 144, 19, hostile=0)
    assert session.PlaySession._known_too_strong(s, BOAR)["outcome"] == "refused"
    _fight(s, 144, 5, hostile=0)
    assert session.PlaySession._known_too_strong(s, BOAR) is None
    _fight(s, 144, 60, hostile=0)
    assert session.PlaySession._known_too_strong(s, BOAR)["outcome"] == "refused"


def test_v15aq_ogre_is_marked_tougher_than_the_wolves_already_beaten():
    names = {"0006E912": "Wolf", "00094076": "Ogre Groundling"}
    s = SimpleNamespace(name_of=lambda ref, base: names.get(base))
    wolf = {"ref": "0xFF0016CC", "base": "0006E912", "dead": 0, "hostile": 1, "hp": 20, "hp_base": 20,
            "pos": [100, 0, 0]}
    s.cur = {"hp": 136, "pos": [0, 0, 0], "nearby": [dict(wolf)]}

    def kill():
        s.cur = {"hp": 122, "pos": [0, 0, 0], "nearby": [{**wolf, "dead": 1, "hp": 0}]}
        return {"outcome": "killed"}
    session.PlaySession._watch_fight(s, "FF0016CC", kill)
    assert s.beaten["0006E912"] == {"name": "Wolf", "hp_base": 20, "you_lost": 14}
    raw = {"nearby": [{"ref": "0xFF00178D", "base": "00094076", "hp": 60, "hp_base": 60},
                      {"ref": "0xFF001800", "base": "0006E912", "hp": 20, "hp_base": 20}]}
    visible = {"nearby": [{"ref": "0xFF00178D", "hostile": True, "dead": False, "health_pct": 100},
                          {"ref": "0xFF001800", "hostile": True, "dead": False, "health_pct": 100}]}
    session.PlaySession._compare_to_beaten(s, visible, raw)
    ogre, other_wolf = visible["nearby"]
    assert "3.0x" in ogre["tougher_than_beaten"] and "Wolf" in ogre["tougher_than_beaten"]
    assert "tougher_than_beaten" not in other_wolf


def test_v17w_sword_damage_is_compared_with_known_touch_spells():
    spells = {
        "000A97EF": {"kind": "spell", "name": "Cold Touch",
                     "effects": [{"code": "FRDG", "range": "touch", "magnitude": 15}]},
        "00000136": {"kind": "spell", "name": "Heal Minor Wounds",
                     "effects": [{"code": "REHE", "range": "self", "magnitude": 8}]},
    }
    s = SimpleNamespace(name_of=lambda ref, base: "Timber Wolf",
                        magic=SimpleNamespace(describe=lambda fid: spells.get(fid, {})))
    wolf = "FF0012B2"

    def at(you, it):
        s.cur = {"hp": you, "pos": [0, 0, 0],
                 "possessions": {"spells": [{"id": "000A97EF"}, {"id": "00000136"}]},
                 "nearby": [{"ref": wolf, "base": "0003DB27", "dead": 0, "hostile": 1, "hp": it,
                             "hp_base": 60, "pos": [100, 0, 0]}]}
    at(144, 60)

    def exchange():
        at(79.6, 53.8)  # v17w t927: two swings, 6.2 of 60 health
        return {"outcome": "hp_low", "swings": 2}
    better = session.PlaySession._watch_fight(s, wolf, exchange)["spells_hit_harder"]
    assert better["spell"] == "Cold Touch" and better["spell_damage"] == 15
    assert better["sword_per_swing"] == 3.1 and 'style "guarded"' in better["hint"]

    at(144, 60)

    def cast_fight():
        at(130, 30)
        return {"outcome": "hp_low", "swings": 1, "casts": [{"spell": "Cold Touch"}]}
    assert "spells_hit_harder" not in session.PlaySession._watch_fight(s, wolf, cast_fight)


def test_v17y_switching_to_spells_starts_a_fresh_fight_record():
    s = SimpleNamespace(name_of=lambda ref, base: "Timber Wolf",
                        magic=SimpleNamespace(describe=lambda fid: {}))
    wolf = "FF0012B2"

    def at(you, it):
        s.cur = {"hp": you, "pos": [0, 0, 0], "nearby": [
            {"ref": wolf, "base": "0003DB27", "dead": 0, "hostile": 1, "hp": it, "hp_base": 60,
             "pos": [100, 0, 0]}]}
    at(144, 60)

    def sword():
        at(69, 50.9)  # v17y t377: 75 HP for 15%
        return {"outcome": "hp_low", "swings": 4}
    assert session.PlaySession._watch_fight(s, wolf, sword)["fight_odds"]["verdict"] == "losing"
    at(75.5, 50.9)

    def cold_touch():
        at(62.3, 40.9)  # t432: one cast, 13 HP for 17%
        return {"outcome": "hp_low", "swings": 0, "casts": [{"name": "Cold Touch"}]}
    odds = session.PlaySession._watch_fight(s, wolf, cold_touch)["fight_odds"]
    # Only the spell exchange counts now; at 62 HP it is still too close to call a win.
    assert odds["you_lost_hp"] == 13 and odds["it_lost_pct"] == 17


def test_v17z_many_short_forward_walks_suggest_travel():
    walk = {"actor": "model", "action": {"type": "move", "dir": "forward", "ms": 3000.0}}
    skill = {"actor": "skill", "action": {"type": "skill_step"}}
    calm = {"mode": "game", "nearby": [{"ref": "horse", "hostile": False}]}
    turns = [{"actor": "model", "action": {"type": "travel"}}] + [walk, skill] * 6
    nudge = session.PlaySession._road_walk_nudge(turns, calm)
    assert nudge["forward_moves_in_a_row"] == 6 and "travel" in nudge["hint"]
    assert session.PlaySession._road_walk_nudge(turns[:-4], calm) is None
    foe = {"mode": "game", "nearby": [{"ref": "wolf", "hostile": True, "dead": False}]}
    assert session.PlaySession._road_walk_nudge(turns, foe) is None


def test_a_hostile_of_a_kind_that_beat_you_is_marked_even_without_kills():
    s = SimpleNamespace(beaten={}, too_strong={"00094076": {"name": "Ogre Groundling", "you_lost": 34,
                                                             "it_lost_pct": 19}})
    raw = {"nearby": [{"ref": "0xFF001790", "base": "00094076", "hp": 60, "hp_base": 60}]}
    visible = {"nearby": [{"ref": "0xFF001790", "hostile": True, "dead": False}]}
    session.PlaySession._compare_to_beaten(s, visible, raw)
    assert "took 34 HP" in visible["nearby"][0]["beat_you_before"]

def test_fight_memory_seeds_same_model_only(tmp_path):
    """A lost fight is remembered by the next session of the same driver and model only,
    and stops applying three levels later (Weatherleah ogres, AI-266)."""
    P = session.PlaySession
    cfg = SimpleNamespace(artifacts_root=tmp_path)
    haiku = SimpleNamespace(name="claude-cli", model="claude-haiku-5-5")
    loser = SimpleNamespace(cfg=cfg, driver=haiku, initial_level=5, id="s1")
    P._save_fight_memory(loser, "0x00012345", {"name": "Ogre", "you_lost": 60, "it_lost_pct": 8})

    same = SimpleNamespace(cfg=cfg, driver=haiku, initial_level=6, too_strong={})
    P._load_fight_memory(same)
    assert same.too_strong == {"00012345": {"name": "Ogre", "you_lost": 60, "it_lost_pct": 8, "level": 5}}

    other = SimpleNamespace(cfg=cfg, driver=SimpleNamespace(name="deepseek", model="deepseek-flash"),
                            initial_level=5, too_strong={})
    P._load_fight_memory(other)
    assert other.too_strong == {}

    stronger = SimpleNamespace(cfg=cfg, driver=haiku, initial_level=8, too_strong={})
    P._load_fight_memory(stronger)
    assert stronger.too_strong == {}


def test_a_second_lost_fight_is_remembered_from_the_level_she_has_now(tmp_path, monkeypatch):
    """batch1_knight lost to Gable the Traitor at level 5 and at 13. The entry still said 5, so the next
    session knew nothing of him, fought with 124 health and died (AI-802)."""
    P = session.PlaySession
    cfg, driver = SimpleNamespace(artifacts_root=tmp_path), SimpleNamespace(name="rt-play", model="m")
    gable = {"ref": "000366BB", "base": "000366BA", "type": "CREA", "hp": 225.0, "hp_base": 264.0}
    for level in (5, 13):
        s = SimpleNamespace(cfg=cfg, driver=driver, initial_level=level, id="s", saved_stats={"level": level},
                            cur={"possessions": {"items": [{"id": "00025220", "ft": 33, "equipped": True}]}})
        said = P._regenerates(s, "000366BB", gable, {
            "swings": 7, "outcome": "hopeless", "exchange": {"opponent_recovered_hp": 83.5}}, 0.0, 151.0)
        assert said["verdict"] == "hopeless"
    later = SimpleNamespace(cfg=cfg, driver=driver, initial_level=13, too_strong={}, cur=s.cur)
    P._load_fight_memory(later)
    assert later.too_strong["000366BA"]["level"] == 13
    assert prospects._stood(later, later.cur, "000366BA", 288.0)  # with this weapon
    later.cur = {"possessions": {"items": [{"id": "00000BAD", "ft": 33, "equipped": True}]}}
    assert not prospects._stood(later, later.cur, "000366BA", 288.0)
    # Plain steel in hand, and he is one for whom she draws the silver again.
    monkeypatch.setattr(immunity, "arms", lambda s: [((True, 9.0), "00025220", "Silver Shortsword", False)])
    ui_memory(later).proved_unfeeling.add("000366BA")
    assert prospects._stood(later, later.cur, "000366BA", 288.0)


def test_a_kill_forgets_the_remembered_loss(tmp_path):
    P = session.PlaySession
    cfg = SimpleNamespace(artifacts_root=tmp_path)
    haiku = SimpleNamespace(name="claude-cli", model="claude-haiku-5-5")
    s = SimpleNamespace(cfg=cfg, driver=haiku, initial_level=3, id="s1")
    P._save_fight_memory(s, "0x00097A17", {"name": "Boar", "you_lost": 81, "it_lost_pct": 11})
    P._save_fight_memory(s, "0x00097A17", None)
    later = SimpleNamespace(cfg=cfg, driver=haiku, initial_level=3, too_strong={})
    P._load_fight_memory(later)
    assert later.too_strong == {}

def test_survey_rows_into_a_place_that_beat_you_are_flagged(tmp_path):
    """Haiku v17ae walked back to Weatherleah from its own old note and died (AI-266)."""
    P = session.PlaySession
    cfg = SimpleNamespace(artifacts_root=tmp_path)
    ogre = {"name": "Ogre Groundling", "you_lost": 47, "it_lost_pct": 16, "cells": ["00007C15"]}
    s = SimpleNamespace(cfg=cfg, driver=SimpleNamespace(name="claude-cli", model="m"), initial_level=5,
                        id="s", too_strong={"0x00094076": ogre})
    P._note_danger_cell(s, "0x00094076", P._cell_key("0x0000F406"))
    assert s.too_strong["0x00094076"]["cells"] == ["00007C15", "0000F406"]
    visible = {"survey": [{"name": "Weatherleah", "type": "PLACE", "cell": "0000F406"},
                          {"name": "Chorrol", "type": "PLACE", "cell": "000008F6"}]}
    P._flag_dangerous_places(s, visible)
    assert "Ogre Groundlings beat you here" in visible["survey"][0]["danger"]
    assert "danger" not in visible["survey"][1]
    later = SimpleNamespace(cfg=cfg, driver=s.driver, initial_level=6, too_strong={})
    P._load_fight_memory(later)
    assert later.too_strong["00094076"]["cells"] == ["00007C15", "0000F406"]


def test_aimless_forward_walking_is_refused_after_most_recent_turns():
    """Haiku v17an walked the same mountain road back and forth for 120 turns."""
    P = session.PlaySession
    walk = {"actor": "model", "action": {"type": "move", "dir": "forward"}}
    back = {"actor": "model", "action": {"type": "move", "dir": "back"}}
    rejoin = {"actor": "model", "action": {"type": "rejoin_path"}}
    other = {"actor": "model", "action": {"type": "survey"}}
    s = SimpleNamespace(new_game=True, cur={"nearby": []}, turns=[walk] * 14 + [other] * 6)
    assert P._aimless_walk(s, {"type": "move", "dir": "forward"}) is None
    s.turns = [walk] * 15 + [other] * 5
    refused = P._aimless_walk(s, {"type": "move", "dir": "forward"})
    assert refused["outcome"] == "refused" and "travel" in refused["hint"]
    # Haiku v17ap: forward, back and rejoin_path mixed together count as well.
    s.turns = [walk] * 8 + [back] * 4 + [rejoin] * 3 + [other] * 5
    assert P._aimless_walk(s, {"type": "move", "dir": "back"})["outcome"] == "refused"
    hostile = {"pos": [0.0, 0.0, 0.0],
               "nearby": [{"ref": "00000A01", "pos": [500.0, 0.0, 0.0], "hostile": 1, "dead": False}]}
    with_foe = SimpleNamespace(new_game=True, cur=hostile, turns=s.turns)
    assert P._aimless_walk(with_foe, {"type": "move", "dir": "back"}) is None


def test_walking_in_one_small_area_is_refused():
    """Haiku v17ao kept going to the Bruma map marker and stepping off it for 12 turns."""
    P = session.PlaySession

    def row(typ, x):
        return {"actor": "model", "action": {"type": typ}, "after": {"pos": [x, 0.0, 0.0]}}

    near = [row("go_to", 10.0 * i) for i in range(10)] + [row("activate", 0.0)] * 2
    s = SimpleNamespace(new_game=True, cur={"nearby": []}, turns=near)
    refused = P._circling(s, {"type": "go_to", "ref": "0006557F"})
    assert refused["outcome"] == "refused" and "map marker" in refused["hint"]
    assert P._circling(s, {"type": "travel", "query": "Chorrol"}) is None
    s.turns = [row("go_to", 100.0 * i) for i in range(10)] + [row("activate", 0.0)] * 2
    assert P._circling(s, {"type": "go_to", "ref": "x"}) is None  # 900 units covered
    s.turns = near[:11]
    assert P._circling(s, {"type": "go_to", "ref": "x"}) is None  # too few turns yet

def test_a_bed_that_never_opens_the_rest_menu_is_refused_and_a_sleeper_is_named():
    """DeepSeek v15bx activated two occupied Fighters Guild beds nine times and stalled."""
    bed = {"ref": "0x00009BBC", "base": "0x0002ED06", "form_type": 32}
    cur = {"mode": 1, "pos": [298, -694, -254], "target": bed, "nearby": [
        {"ref": "0x0000BC89", "ft": 35, "dead": 0, "hostile": 0, "pos": [235, -714, -252]}]}
    tried = {"actor": "model", "action": {"type": "activate"}, "before": {"target": bed},
             "after": {"mode": 1, "top_menu": None}}
    s = SimpleNamespace(new_game=True, cur=cur, turns=[tried],
                        name_of=lambda ref, base: "Bed")
    act = {"type": "activate"}
    assert session.PlaySession._unusable_bed(s, act) is None
    s.turns.append(tried)
    out = session.PlaySession._unusable_bed(s, act)
    assert out["outcome"] == "refused" and "Someone is lying in it" in out["hint"]
    s.name_of = lambda ref, base: "Chair"
    assert session.PlaySession._unusable_bed(s, act) is None


def test_an_activation_that_never_does_anything_is_refused_after_three_tries():
    """AI-284: Haiku v17bf activated a quest journal twelve times; nothing opened and it stalled."""
    book = {"ref": "0x00037A69", "base": "0x00037A68", "form_type": 21}
    cur = {"mode": 1, "cell_id": "0x1", "target": book}
    nothing = {"action": {"type": "activate"}, "before": {"target": book, "cell_id": "0x1"},
             "after": {"mode": 1, "top_menu": 0, "target": book, "cell_id": "0x1"}}
    worked = {**nothing, "after": {"mode": 2, "top_menu": 1026, "target": book, "cell_id": "0x1"}}
    s = SimpleNamespace(new_game=True, cur=cur, turns=[nothing, nothing],
                        name_of=lambda ref, base: "Brenus Astis' Journal")
    act = {"type": "activate"}
    assert inert.refusal(s, act) is None
    s.turns.append(nothing)
    out = inert.refusal(s, act)
    assert out["outcome"] == "refused" and "3 times and nothing happened" in out["hint"]
    s.turns = [nothing] * 6  # still trying: say to set the task aside
    assert "set this task aside" in inert.refusal(s, act)["hint"]
    s.turns = [nothing, nothing, worked, nothing]  # it opened once since: only later failures count
    assert inert.refusal(s, act) is None
    s.turns = [nothing]  # one try from the water: say to get out first
    s.cur = {**cur, "body": {"in_water": 1, "swimming": 1}}
    out = inert.refusal(s, act)
    assert out["outcome"] == "refused" and "You are swimming" in out["hint"]
    assert "Brenus Astis' Journal" in out["hint"]
    s.cur = {**cur, "body": {"in_water": 1, "swimming": 0}}  # wading in shallows is not swimming
    assert inert.refusal(s, act) is None
    s.cur = cur
    taken = {**nothing, "after": {"mode": 1, "top_menu": 0, "target": None, "cell_id": "0x1"}}
    s.turns = [taken] * 4  # picked up each time: the target went away
    assert inert.refusal(s, act) is None


def test_inert_activation_resets_when_a_quest_moves_on():
    """AI-1004: batch1_neutral_182 activated 0x01001C85 3x at ND02 stage 30; once stage 50 hit, refused."""
    stand = {"ref": "0x01001C85", "base": "0x01000E6E", "form_type": 18}
    stage30 = [{"id": "01002D3F", "stage": 30, "completed": 0, "done_stages": [10, 30]}]
    stage50 = [{"id": "01002D3F", "stage": 50, "completed": 0, "done_stages": [10, 30, 50]}]
    try_30 = {
        "action": {"type": "activate"},
        "before": {"target": stand, "cell_id": "0x01001C58",
                   "active_quests": stage30, "active_quests_complete": True},
        "after": {"mode": 1, "top_menu": 0, "target": stand, "cell_id": "0x01001C58",
                  "active_quests": stage30, "active_quests_complete": True},
    }
    try_50 = {
        **try_30,
        "before": {**try_30["before"], "active_quests": stage50},
        "after": {**try_30["after"], "active_quests": stage50},
    }
    act = {"type": "activate"}
    s = SimpleNamespace(
        new_game=True,
        cur={"mode": 1, "cell_id": "0x01001C58", "target": stand,
             "active_quests": stage30, "active_quests_complete": True},
        turns=[try_30] * 3,
        name_of=lambda ref, base: "Cuirass of the Crusader",
    )
    # Still at stage 30 -> refused after 3 inert tries
    assert inert.refusal(s, act)["outcome"] == "refused"
    # Stage advances 30 -> 50 -> pre-stage-50 tries no longer lock out activation
    s.cur["active_quests"] = stage50
    assert inert.refusal(s, act) is None
    # Three new inert tries at stage 50 -> refused again
    s.turns.extend([try_50] * 3)
    assert inert.refusal(s, act)["outcome"] == "refused"
    # Newly started quest when earlier tries had active_quests_complete=True -> resets too
    s.cur["active_quests"] = [
        *stage50,
        {"id": "00099999", "stage": 10, "completed": 0, "done_stages": [10]},
    ]
    assert inert.refusal(s, act) is None

    # HUD-only fallback when active_quests is absent
    inert_hud = {
        "action": {"type": "activate"},
        "before": {"target": stand, "cell_id": "0x01001C58"},
        "after": {"mode": 1, "top_menu": 0, "target": stand, "cell_id": "0x01001C58"},
    }
    hud_move = {
        "action": {"type": "listen"},
        "before": {"target": stand, "cell_id": "0x01001C58"},
        "after": {"mode": 1, "top_menu": 0, "cell_id": "0x01001C58",
                  "hud_since": ["Quest Updated: Priory of the Nine"]},
    }
    popup_move = {
        "action": {"type": "listen"},
        "before": {"target": stand, "cell_id": "0x01001C58"},
        "after": {"mode": 2, "top_menu": 1011, "cell_id": "0x01001C58",
                  "menu_tiles": [{"n": "qadd_quest_name", "s": "Priory of the Nine", "v": 1}]},
    }
    s_hud = SimpleNamespace(
        new_game=True,
        cur={"mode": 1, "cell_id": "0x01001C58", "target": stand},
        turns=[inert_hud] * 3,
        name_of=lambda ref, base: "Cuirass of the Crusader",
    )
    assert inert.refusal(s_hud, act)["outcome"] == "refused"
    s_hud.turns = [*([inert_hud] * 3), hud_move]
    assert inert.refusal(s_hud, act) is None
    s_hud.turns = [*([inert_hud] * 3), popup_move]
    assert inert.refusal(s_hud, act) is None

def test_when_somebody_has_spoken_since_the_thing_is_worth_another_try():
    """The strange door in Niben Bay opens when the voice has said its four lines. Brienne had used it three
    times by then, and was refused at the open door."""
    door = {"ref": "0x000133BD", "form_type": 24}
    shut, come_in = "This door will not yet open to you.", "Really, do come in. It's lovely in the Isles."
    champion = "Bring me a champion! Rend the flesh of my foes!"

    def row(kind, *lines):
        here = {"mode": 1, "target": door, "cell_id": "0x6622"}
        return {"action": {"type": kind}, "before": here, "after": {**here, "hud_since": list(lines)}}

    told = frozenset(map(smalltalk._plain, (champion, come_in)))
    s = SimpleNamespace(new_game=True, cur=row("wait")["after"], name_of=lambda ref, base: "Door",
                        overheard=smalltalk.Overheard(told, frozenset()),
                        turns=[row("activate", shut), row("activate", shut, champion), row("activate", shut)])
    act = {"type": "activate"}
    assert f'Each time the game said: "{shut}"' in inert.refusal(s, act)["hint"]
    s.turns += [row("listen", champion), row("wait", "The Fringe")]  # heard before, and no speech
    assert inert.refusal(s, act)["outcome"] == "refused"
    s.turns.append(row("listen", come_in))
    assert inert.refusal(s, act) is None
    s.turns.append(row("activate", shut))  # one more for a new line, not three
    assert inert.refusal(s, act)["outcome"] == "refused"


def test_running_from_a_nearly_dead_close_foe_is_refused():
    """Haiku v17ba ran from an Imp at 11% with 7 HP and died to its spells."""
    imp = {"ref": "0xFF0012DF", "ft": 36, "dead": 0, "hostile": 1, "hp": 3, "hp_base": 28,
           "pos": [83, 0, 0]}
    s = SimpleNamespace(new_game=True, cur={"hp": 60, "pos": [0, 0, 0], "nearby": [imp],
                                          "possessions": {"max_hp": 144}})
    out = session.PlaySession._finish_instead(s, {"type": "retreat", "ref": "FF0012DF"})
    assert out["outcome"] == "refused" and "11% health" in out["hint"]
    imp["hp"] = 14
    assert session.PlaySession._finish_instead(s, {"type": "retreat", "ref": "FF0012DF"}) is None
    imp.update(hp=3, pos=[900, 0, 0])
    assert session.PlaySession._finish_instead(s, {"type": "retreat", "ref": "FF0012DF"}) is None


def test_backing_away_from_a_lone_archer_in_sight_is_refused():
    """AI-352 sig_p48 t1959-t1988: three retreats from Scout 00033478 cost 45 of 99 HP to arrows."""
    scout = {"ref": "0x00033478", "ft": 35, "dead": 0, "hostile": 1, "hp": 74, "hp_base": 74,
             "pos": [900, 0, 50], "strat": 2, "los": 1}
    s = SimpleNamespace(new_game=True, cur={"hp": 99, "pos": [0, 0, 0], "nearby": [scout],
                                          "possessions": {"max_hp": 176}})
    act = {"type": "retreat", "ref": "00033478"}
    out = session.PlaySession._archer_instead(s, act)
    assert out["outcome"] == "refused" and "archer" in out["hint"]
    s.cur["hp"] = 40  # nearly dead: running for cover is the model's call
    assert session.PlaySession._archer_instead(s, act) is None
    s.cur["hp"] = 99
    scout["los"] = 0  # out of its sight already
    assert session.PlaySession._archer_instead(s, act) is None
    scout.update(los=1, strat=1)  # a swordsman is not an archer
    assert session.PlaySession._archer_instead(s, act) is None
    scout["strat"] = 2
    s.cur["nearby"].append({"ref": "0xFF002082", "ft": 36, "dead": 0, "hostile": 1, "pos": [300, 0, 0]})
    assert session.PlaySession._archer_instead(s, act) is None  # not alone


def test_activate_with_nothing_or_a_foe_under_the_crosshair_is_refused():
    """AI-332: DeepSeek 982d stood still 3 s per activate with bandits on it, and died."""
    bandit = {"ref": "0xFF00262C", "ft": 35, "dead": 0, "hostile": 1, "hp": 22, "pos": [60, 0, 0]}
    s = SimpleNamespace(new_game=True, cur={"mode": 1, "top_menu": 0, "target": None, "nearby": [bandit]})
    act = {"type": "activate"}
    out = session.PlaySession._blind_activation(s, act)
    assert out["outcome"] == "refused" and out["frames"] == 0
    assert "Nothing is under the crosshair" in out["hint"]
    s.cur["target"] = {"ref": "0xFF00262C", "base": "0x00069ADD", "form_type": 35}
    assert "An enemy is under the crosshair" in session.PlaySession._blind_activation(s, act)["hint"]
    bandit["dead"] = 1  # a body is searched with activate
    assert session.PlaySession._blind_activation(s, act) is None
    s.cur["target"] = {"ref": "0x00059056", "form_type": 24}
    assert session.PlaySession._blind_activation(s, act) is None
    s.cur.update(target=None, top_menu=1009)  # in a menu activate is a button
    assert session.PlaySession._blind_activation(s, act) is None


def test_the_practice_list_leaves_out_the_creature_you_are_losing_to():
    # AI-334: "Practice on weaker creatures: rats, mudcrabs, wolves" while losing to a Timber Wolf.
    s = SimpleNamespace(name_of=lambda ref, base: "Timber Wolf")
    _fight(s, 140.3, 100, hostile=0)

    def exchange():
        _fight(s, 63.9, 90)
        return {"outcome": "hp_low"}
    hint = session.PlaySession._watch_fight(s, BOAR, exchange)["fight_odds"]["hint"]
    assert "rats, mudcrabs." in hint and "wolves" not in hint


def test_a_bed_is_refused_while_the_enemies_that_stopped_sleep_are_alive():
    """AI-339: DeepSeek 35ac tried a bedroll five times after "You cannot sleep with enemies nearby"."""
    rat = {"ref": "0xFF0026AA", "base": "0x00025314", "hostile": 1, "dead": 0, "hp": 4.0,
           "pos": [-2109, -3700, -295]}
    bed = {"ref": "0x0001BEEF", "base": "0x00012345", "form_type": 18}
    tried = {"action": {"type": "activate"}, "before": {"target": bed},
             "model_obs_after": {"menu": {"kind": "message",
                                          "text": ["You cannot sleep with enemies nearby."],
                                          "options": [{"i": 0, "label": "Ok"}]}}}
    s = SimpleNamespace(new_game=True, turns=[tried], name_of=lambda ref, base: "Rat",
                        cur={"mode": 1, "target": bed, "nearby": [rat]})
    out = session.PlaySession._bed_blocked_by_foes(s, {"type": "activate"})
    assert out["outcome"] == "refused" and "Rat (FF0026AA)" in out["hint"]
    assert "Kill them first" in out["hint"]
    rat["dead"] = 1  # the rat is dead: try the bed again
    assert session.PlaySession._bed_blocked_by_foes(s, {"type": "activate"}) is None
    rat["dead"] = 0
    s.cur["target"] = {"ref": "0x00001234"}  # another target: not this check's business
    assert session.PlaySession._bed_blocked_by_foes(s, {"type": "activate"}) is None


def test_a_bed_refused_twice_with_no_enemy_in_sight_is_refused_again():
    """AI-342: DeepSeek 2134 saw no live hostile, but the game refused the same bedroll each time."""
    bed = {"ref": "0x00088357", "form_type": 32}
    tried = {"action": {"type": "activate"}, "before": {"target": bed},
             "model_obs_after": {"menu": {"kind": "message",
                                          "text": ["You cannot sleep with enemies nearby."]}}}
    ok = {"action": {"type": "menu_select", "option": 0}}
    s = SimpleNamespace(new_game=True, turns=[tried, ok], name_of=lambda ref, base: None,
                        cur={"mode": 1, "target": bed, "nearby": []})
    assert session.PlaySession._bed_blocked_by_foes(s, {"type": "activate"}) is None  # one more try is fair
    s.turns += [tried, ok]
    out = session.PlaySession._bed_blocked_by_foes(s, {"type": "activate"})
    assert out["outcome"] == "refused" and "out of view" in out["hint"] and "2 times" in out["hint"]



def _overloaded(weight=275.65):
    return {"mode": 1, "pos": [0.0, 0.0, 0.0], "possessions": {
        "carry_weight": weight, "carry_capacity": 275.0, "effects": [
            {"code": "BRDN", "active": True, "magnitude": 20, "remaining_s": 11.8},
            {"code": "BRDN", "active": True, "magnitude": 35, "remaining_s": 6.4}]},
        "nearby": [{"ref": "0xFF001E03", "base": "0x0001E5F6", "ft": 36, "pos": [130.0, 0.0, 0.0],
                    "hostile": 1, "dead": 0, "hp": 60.0, "hp_base": 60.0}]}


def test_over_encumbered_player_is_told_it_cannot_move_and_what_to_drop():
    """AI-343: Haiku 69b6 was 0.65 over its limit from two Burden effects and died chasing a wolf."""
    alert = care.encumbrance(_overloaded())
    assert alert["over_by"] == 0.7 and alert["burden"] == 55 and alert["burden_ends_s"] == 12
    assert "cannot walk" in alert["alert"] and "of 0.7 or more" in alert["alert"]
    assert care.encumbrance(_overloaded(274.0)) is None
    assert care.encumbrance(_overloaded(275.0))["over_by"] == 0.1  # AI-1299: it is added up finer


def test_moves_and_out_of_reach_attacks_are_refused_while_over_encumbered():
    s = SimpleNamespace(new_game=True, cur=_overloaded())
    # AI-673: at 130 it is no walk away. She fights it, or whoever else comes, where she stands.
    assert session.PlaySession._overloaded_move(s, {"type": "attack", "ref": "FF001E03"}) is None
    s.cur["nearby"][0]["pos"] = [900.0, 0.0, 0.0]
    for action in ({"type": "move", "dir": "back"}, {"type": "travel", "option": 0},
                   {"type": "attack", "ref": "FF001E03"}):
        out = session.PlaySession._overloaded_move(s, action)
        assert out["outcome"] == "refused" and "over-encumbered" in out["hint"], action
    assert session.PlaySession._overloaded_move(s, {"type": "press", "key": "inventory"}) is None
    s.cur["nearby"][0]["pos"] = [50.0, 0.0, 0.0]  # in reach: a swing needs no walking
    assert session.PlaySession._overloaded_move(s, {"type": "attack", "ref": "FF001E03"}) is None
    s.cur = _overloaded(270.0)
    assert session.PlaySession._overloaded_move(s, {"type": "move", "dir": "back"}) is None


def test_closing_the_inventory_before_drinking_is_refused_once():
    """AI-344: Haiku 6773 opened and closed the inventory five times beside a drink_now instruction."""
    drink = {"potion": "Weak Potion of Sorcery", "effect": "Restore Magicka", "choose_option": 8,
             "how": "menu_select the Alchemy tab."}
    menu = {"kind": "inventory", "drink_now": [drink]}
    opened = {"actor": "model", "action": {"type": "press", "key": "inventory"},
              "model_obs_after": {"menu": menu}}
    s = SimpleNamespace(turns=[opened])
    out = session.PlaySession._closing_before_drinking(s, {"type": "press", "key": "tab"})
    assert out["outcome"] == "refused" and "option 8" in out["hint"] and "Sorcery" in out["hint"]
    assert session.PlaySession._closing_before_drinking(s, {"type": "menu_select", "option": 8}) is None
    refused = {"actor": "model", "action": {"type": "press", "key": "tab"},
               "result": {"go_to": {"outcome": "refused"}}, "model_obs_after": {"menu": menu}}
    s.turns.append(refused)
    assert session.PlaySession._closing_before_drinking(s, {"type": "press", "key": "tab"}) is None
    s.turns = [{**opened, "model_obs_after": {"menu": {"kind": "inventory"}}}]
    assert session.PlaySession._closing_before_drinking(s, {"type": "press", "key": "tab"}) is None


def test_repeated_last_stand_heals_go_to_the_weakest_foe():
    """AI-346: Haiku 64cd healed six times under a 21% Bandit's attacks and died without a swing."""
    stand = {"actor": "model", "action": {"type": "heal"},
             "result": {"go_to": {"outcome": "unsafe", "emergency": "Last stand: healed ..."}}}
    bandit = {"ref": "0xFF001DFD", "base": "0x0003DB34", "ft": 35, "pos": [150.0, 0.0, 0.0],
              "hostile": 1, "dead": 0, "hp": 15.6, "hp_base": 73.0}
    wolf = {"ref": "0xFF001E03", "base": "0x0001E5F6", "ft": 36, "pos": [300.0, 0.0, 0.0],
            "hostile": 1, "dead": 0, "hp": 60.0, "hp_base": 60.0}
    s = SimpleNamespace(new_game=True, turns=[stand], name_of=lambda ref, base: "Bandit",
                        cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": [wolf, bandit]})
    assert session.PlaySession._heal_spam(s, {"type": "heal"}) is None  # one last stand is allowed
    s.turns.append(stand)
    out = session.PlaySession._heal_spam(s, {"type": "heal"})
    assert out["outcome"] == "refused" and "FF001DFD" in out["hint"] and "21% health" in out["hint"]
    assert session.PlaySession._heal_spam(s, {"type": "attack", "ref": "FF001DFD"}) is None


def _people(weapon_out, *rows):
    return {"mode": 1, "pos": [0.0, 0.0, 0.0], "body": {"weapon_out": weapon_out}, "nearby": list(rows)}


def test_weapon_is_put_away_among_friendly_people_only():
    """AI-348: a drawn weapon lowers disposition; put it away to talk, never with a foe near."""
    merchant = {"ref": "0x0001A0B2", "ft": 35, "pos": [100.0, 0.0, 0.0], "dead": 0, "hostile": 0}
    bandit = {"ref": "0xFF001DFD", "ft": 35, "pos": [900.0, 0.0, 0.0], "dead": 0, "hostile": 1}
    turns = []

    def step(tf, kind):
        turns.append((kind, tf.lines))
        s.cur = {**s.cur, "body": {"weapon_out": 0}, "frames_run": 45}
        return s.cur

    s = SimpleNamespace(new_game=True, seq=1, step=step, cur=_people(1, merchant))
    put = skills.sheathe_if_peaceful(s, ref="0001A0B2")
    assert put == {"steps": 1, "frames": 45, "sheathed": True} and turns[0][0] == "sheathe"
    assert skills.sheathe_if_peaceful(s) is None  # already away: the toggle is not pressed again
    s.cur = _people(1, merchant, bandit)
    assert skills.sheathe_if_peaceful(s, ref="0001A0B2") is None  # a foe 900 away: keep it out
    s.cur = _people(1)
    assert skills.sheathe_if_peaceful(s) is None  # nobody about: a dungeon or the wilds
    s.cur = _people(1, {**merchant, "hostile": 1})
    assert skills.sheathe_if_peaceful(s, ref="0001A0B2") is None
    assert len(turns) == 1


def test_a_lost_fight_is_kept_with_the_weapon_that_lost_it(monkeypatch):
    # The weapon falls out of the hand of the dead: batch1_knight_029 and _032 kept "weapon": null (AI-803).
    monkeypatch.setattr(session.PlaySession, "_save_fight_memory", lambda *_: None)
    sword = {"id": "0x00000AAA", "ft": 33, "equipped": 1}
    s = SimpleNamespace(name_of=lambda ref, base: "Gable the Traitor")
    _fight(s, 200, 100)
    s.cur["possessions"] = {"items": [sword]}

    def lost():
        _fight(s, 0, 98)
        s.cur["possessions"] = {"items": [{**sword, "equipped": 0}]}
        return {"outcome": "dead", "swings": 41, "exchange": {"opponent_recovered_hp": 296.0}}
    session.PlaySession._watch_fight(s, BOAR, lost)
    assert s.too_strong["00023A8E"]["regenerates"] and s.too_strong["00023A8E"]["weapon"] == "00000AAA"
