from types import SimpleNamespace

import pytest

from vibqa.play import attackers


def _foe(ref, pos, *, act=-1, los=1, dead=0, hostile=1, yaw=None, mp=None):
    return {"ref": ref, "ft": 36, "base": "0x000C8924", "pos": pos, "act": act, "los": los,
            "dead": dead, "hostile": hostile, "yaw": yaw, "mp": mp}


def _session():
    names = {"000C8924": "Clannfear Runt", "000CA21D": "Sigil Stone"}
    world = SimpleNamespace(place=lambda cell: {"0001D0C8": "The Blood Feast"}.get(cell, ""))
    return SimpleNamespace(goal={"finish_targets": ["Sigil Stone"]}, world=world,
                           name_of=lambda ref, base: names.get(base) or names.get(ref))


def test_a_spell_aimed_at_us_from_above_counts_even_with_cover():
    session = _session()
    caster = _foe("0xFF002056", [0, 900, 848], act=2, los=0, yaw=3.15, mp=50)
    away = dict(caster, ref="0xFF002058", yaw=1.17)
    obs = dict(pos=[0, 0, 0], hp=176, nearby=[caster, away])
    attackers.observe(session, obs)
    assert not attackers.outstanding(session)
    attackers.observe(session, dict(obs, nearby=[dict(a, act=3, mp=40.1) for a in obs["nearby"]]))
    assert set(attackers.outstanding(session)) == {"FF002056"}


def test_alerted_scamp_remains_selectable_when_other_floors_fill_the_list():
    from vibqa.play import protocol as P
    from vibqa.play import v3

    s = _session()
    doors = [dict(ft=24, ref=f"{i + 30:08X}", pos=[0, i * 20, 2500]) for i in range(12)]
    foe = _foe("FF00208E", [1000, 1000, 0])
    obs = dict(mode=1, pos=[0, 0, 0], rot=[0, 0, 0], nearby=[*doors, foe], cell_id="0001D0C8")

    def refs():
        view = v3.model_observation_v3(
            obs, turn=14, world0=0, names={}, last=None, name_of=s.name_of, clean=True,
            preferred_refs=attackers.preferred_refs(s, obs),
        )
        assert len(view["nearby"]) == P.NEARBY_MAX
        return v3.nearby_refs(view)

    assert "FF00208E" in refs()
    foe["hostile"] = 0
    assert "FF00208E" not in refs()
    s._attackers = {"FF00208E": {"dead": False}}
    assert "FF00208E" in refs()
    foe["dead"] = 1
    assert "FF00208E" not in refs()
    foe.update(hostile=1, dead=0, pos=[0, 4200, 0])
    assert "FF00208E" not in refs()
    s.goal = {}
    foe["pos"] = [1000, 1000, 0]
    assert "FF00208E" not in refs()


def test_a_loosed_arrow_and_a_hit_in_reach_count_but_a_drawn_bow_does_not():
    s = _session()
    far = [0.0, 1000.0, 0.0]
    aim = {"pos": [0.0, 0.0, 0.0], "hp": 100.0, "cell_id": "0x1",
           "nearby": [_foe("0x10", far, act=5, yaw=3.14159)]}
    attackers.observe(s, aim)
    assert not attackers.outstanding(s)
    attackers.observe(s, {**aim, "nearby": [_foe("0x10", far, act=3, yaw=3.14159)]})
    assert attackers.outstanding(s)["00000010"]["reason"] == "aimed_arrow"
    attackers.observe(s, {"pos": [0.0, 0.0, 0.0], "hp": 90.0, "cell_id": "0x1",
                          "nearby": [_foe("0x11", [150.0, 0.0, 0.0], los=0)]})
    assert attackers.outstanding(s)["00000011"]["reason"] == "inferred_hit_in_reach"


def test_an_empty_observation_still_resets_the_hit_baseline():
    # Codex review: HP 100 with an idle foe at 300, then HP 90 with nobody near, then HP 90 with an idle
    # foe at 90. No hit was taken while it was in reach.
    s = _session()
    steps = ((100.0, [_foe("0x12", [300.0, 0.0, 0.0])]), (90.0, []), (90.0, [_foe("0x12", [90.0, 0.0, 0.0])]))
    for hp, near in steps:
        attackers.observe(s, {"pos": [0.0, 0.0, 0.0], "hp": hp, "cell_id": "0x1", "nearby": near})
    assert not attackers.outstanding(s)


@pytest.mark.parametrize("change", [dict(hostile=0), dict(hostile=0, hostile_game=1, away="no_way"),
                                    dict(hostile=0, hostile_game=1, away="after_someone_else")])
def test_an_attacker_that_is_no_longer_after_us_is_let_go_until_it_comes_back(change):
    """The user: if an enemy is not targeting her, she should not be focusing on it."""
    s = _session()
    foe = _foe("0xFF00186C", [300, 0, 0], act=2)
    obs = dict(cell_id="0x00021082", pos=[0, 0, 0], nearby=[foe], world_frame=90)
    attackers.observe(s, obs)
    assert "FF00186C" in attackers.outstanding(s)
    attackers.observe(s, dict(obs, nearby=[dict(foe, **change)], world_frame=150))
    assert not attackers.outstanding(s)
    attackers.observe(s, dict(obs, nearby=[], world_frame=200))
    assert not attackers.outstanding(s)
    attackers.observe(s, dict(obs, world_frame=250))
    assert "FF00186C" in attackers.outstanding(s)


def test_no_goal_makes_her_go_back_for_an_enemy():
    """The user: she should primarily seek to complete the quest, always, any quest. AI-377."""
    from pathlib import Path

    from vibqa.play import session as S

    folder = Path(S.__file__).parent
    files = [*folder.glob("goals/*.json"), *folder.glob("prompts/*.txt")]
    texts = [p.read_text(encoding="utf-8") for p in files]
    assert texts and not any("must die" in t for t in texts)
    assert not any(hasattr(attackers, name) for name in ("finish_refusal", "reminder", "objective_enabled"))


def test_a_quest_item_in_the_room_is_listed_whoever_else_is_about():
    from vibqa.play import protocol as P
    from vibqa.play import v3

    guests = [dict(ft=35, ref=f"{i + 48:08X}", base="7", pos=[0, 150 + i * 90, -178], dead=0, hostile=0)
              for i in range(10)]
    thing = {"mug": [0, 100, -110], "bowl": [0, 160, 50], "journal": [0, 165, 14], "letter": [0, 90, -200]}
    rows = [dict(ft=21, ref=f"{n + 80:08X}", base=f"{n + 80:08X}", pos=at)
            for n, at in enumerate(thing.values())]
    obs = dict(mode=1, pos=[0, 0, 0], rot=[0, 0, 0], nearby=[*guests, *rows], cell_id="000302F4")
    names = {r["ref"]: name for r, name in zip(rows, thing, strict=True)}

    def listed(**kw):
        view = v3.model_observation_v3(
            obs, turn=1, world0=0, names={}, last=None, clean=True,
            name_of=lambda r, b: names.get(b, "Guest"), **kw)
        return [r["name"] for r in view["nearby"] if r["name"] != "Guest"], len(view["nearby"])

    assert listed() == (["letter", "mug"], P.NEARBY_MAX)  # both in the bar below
    sought = {r["base"] for r in rows if names[r["ref"]] in ("journal", "letter")}
    assert listed(quest_things=sought) == (["letter", "bowl", "journal"], P.NEARBY_MAX + 1)
    assert listed(quest_things=set())[0] == ["bowl", "journal"]

    def marked(*held):  # shara_after_055 had read the journal, and went to show it to Carius without it
        obs["possessions"] = {"items": [{"id": f"0x{int(i, 16):08X}"} for i in held]}
        view = v3.model_observation_v3(obs, turn=1, world0=0, names={}, last=None, clean=True,
                                       name_of=lambda r, b: names.get(b, "Guest"), quest_things=sought)
        return [r["name"] for r in view["nearby"] if r.get("quest_item") == "not in your pack"]

    assert marked("F") == ["letter", "journal"]
    assert marked("F", next(b for b in sought if names[b] == "journal")) == ["letter"]
