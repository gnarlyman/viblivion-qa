"""AI-511: whoever attacks somebody who goes with her is hers to fight, and nobody stays behind at a door."""

from types import SimpleNamespace

import pytest

from vibqa.play import care, companions, reach, skills, truce
from vibqa.play import protocol as P

DAR_MA, BRETHREN, GUARD = 0x000280FA, 0x0002813E, 0x000222AA


def _session():
    return SimpleNamespace(name_of=lambda ref, base: {"000280FA": "Dar-Ma"}.get(ref), peak_hp=277.0, cur=None)


def _obs(frame, *, follows=1, after=DAR_MA, hp=63.0, her=None, far=900.0):
    """Dar-Ma `far` behind, and one of the Brethren at her, as in shara_after_068."""
    who = {"ref": f"0x{DAR_MA:08X}", "base": "0x000280C9", "ft": 35, "pos": [0.0, far, 0.0], "dead": 0,
           "hostile": 0, "hp": hp, "hp_base": 63.0, **({"follows": 1} if follows else {}), **(her or {})}
    foe = {"ref": f"0x{BRETHREN:08X}", "base": "0x000280C6", "ft": 35, "pos": [100.0, far, 0.0], "dead": 0,
           "hostile": 1, "hp": 88.0, "hp_base": 88.0, "can_reach": 1, "act": -1, "los": 1,
           "after": f"0x{after:08X}"}
    return {"world_frame": frame, "pos": [0.0, 0.0, 0.0], "cell_id": "0x1", "mode": 1, "hp": 277.0,
            "nearby": [who, foe]}


def _see(session, obs):
    reach.observe(session, obs)
    session.cur = obs
    return obs


def test_an_enemy_after_somebody_who_goes_with_her_is_hers():
    s = _session()
    obs = _see(s, _obs(100))
    assert skills._hostiles(obs, 1500.0) and not reach.away(obs, "0002813E")
    assert care.friend_needs_her(s)
    row = next(r for r in P.nearby_raw(obs) if r["ref"] == "0002813E")
    assert row["attacks"] == "000280FA"
    # The same enemy at a guard's throat, or at Dar-Ma's while she goes her own way: left to them, as before.
    assert reach.away(_see(_session(), _obs(100, after=GUARD)), "0002813E") == reach.OTHER
    assert reach.away(_see(_session(), _obs(100, follows=0)), "0002813E") == reach.FRIEND


def test_her_walk_stops_once_for_it_and_once_more_at_half_health():
    s = _session()
    told = companions.heed(s, _see(s, _obs(100)))
    assert told["outcome"] == companions.ATTACKED
    assert told["who"] == [{"ref": "000280FA", "name": "Dar-Ma", "health_pct": 100, "dist": 900,
                            "attacked_by": ["0002813E"]}]
    assert companions.heed(s, _see(s, _obs(130, hp=40.0))) is None
    assert companions.heed(s, _see(s, _obs(160, hp=28.0)))["who"][0]["health_pct"] == 44
    assert companions.heed(s, _see(s, _obs(190, hp=12.0))) is None


def test_who_fights_would_stay_behind_at_a_door_and_the_others_come_along():
    s = _session()
    _see(s, _obs(100, after=P.PLAYER_REF))
    assert not companions.fighting(s, s.cur) and companions.view(s, s.cur)["note"] == companions.COMES
    _see(s, _obs(130))
    assert companions.fighting(s, s.cur) and companions.view(s, s.cur)["note"] == companions.STAYS
    # The fight takes the place of what makes them follow, so the game may drop them from its list meanwhile.
    _see(s, _obs(160, follows=0, her={"after": f"0x{BRETHREN:08X}"}))
    assert companions.fighting(s, s.cur)
    _see(s, _obs(160 + companions.KEPT, follows=0, her={"after": f"0x{BRETHREN:08X}"}))
    assert companions.view(s, s.cur) is None


def test_who_stands_up_again_by_itself_needs_no_defence(monkeypatch):
    """Four Everscamps followed Veyrala, every enemy went for them, and each time her walk ended (AI-1194)."""
    monkeypatch.setattr(companions.bestiary, "kind", lambda base: SimpleNamespace(
        rises=base == "0x000280C9", person=False))
    s = _session()
    obs = _see(s, _obs(100, hp=12.0))
    assert companions.heed(s, obs) is None and not companions.fighting(s, obs)
    assert reach.away(obs, "0002813E") == reach.OTHER and not care.friend_needs_her(s)
    assert companions.late(SimpleNamespace(cur={**obs, "nearby": []}, _combat_memory=None)) == []
    seen = companions.view(s, obs)
    assert seen["note"] == companions.COMES and seen["who"][0]["rises"] == companions.RISES


def test_a_summoned_creature_an_enemy_or_a_body_is_no_companion():
    for her in ({"ref": "0xFF0012AB"}, {"hostile": 1}, {"dead": 1}):
        s = _session()
        _see(s, _obs(100, her=her))
        assert companions.view(s, s.cur) is None and not companions.fighting(s, s.cur)


@pytest.mark.parametrize("foe,hers", [
    ({}, False),  # a person with rights: to strike him is a crime
    ({"base": "0x0008521A"}, True), ({"ft": 36}, True),
    ({"base": "0x0008521A", "after": f"0x{GUARD:08X}"}, False), ({"ft": 36, "dead": 1}, False)])
def test_who_attacks_a_friend_is_an_enemy_though_the_game_does_not_say_so(foe, hers):
    """rt_shara_53: two of Mogens' gang killed Mazoga beside Shara, and to her they were nobody (AI-717)."""
    s, obs = _session(), _obs(100)
    s.outlaws = {"0008521A": frozenset({1})}
    obs["nearby"][1].update(hostile=0, **foe)
    _see(s, obs)
    row = obs["nearby"][1]
    assert (row["hostile"] == 1) is hers and ("at_companion" in row) is hers
    assert bool(skills._hostiles(obs, 1500.0)) is hers


def test_she_lets_them_catch_up_before_she_speaks():
    """Erthor came through the door 25 seconds after her. The reward had been refused by then (AI-548)."""
    s = _session()
    _see(s, _obs(100, after=P.PLAYER_REF))
    alone = {**_obs(100), "nearby": []}
    steps = []

    def step():
        steps.append(1)
        now = 100 + 60 * len(steps)
        _see(s, _obs(now, after=P.PLAYER_REF) if len(steps) == 3 else {**alone, "world_frame": now})

    assert not companions.wait_for(s, step)  # here already
    _see(s, {**alone, "world_frame": 110})
    assert companions.late(s) == [DAR_MA]
    s.cur = {**alone, "world_frame": 110, "nearby": [{**_obs(110)["nearby"][1], "hostile": 0}]}
    assert companions.wait_for(s, step) and len(steps) == 3
    _see(s, {**alone, "world_frame": 101 + 180 + companions.LAG})
    assert not companions.wait_for(s, step)  # she has lost them


FARWIL, DREMORA = "00031BC6", "FF003512"


def _bridge(*, foe=(0.0, 168.0), friend=(-14.0, 207.0), foe_hp=5.8, friend_hp=153.0, turned=0, dead=0):
    """rt_shara_16 at step 16293: Farwil behind a Dremora with 6 of 84 health, both straight ahead."""
    row = {"ft": 35, "dead": 0, "hp_base": 153.0}
    here = {"world_frame": 1, "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0], "mode": 1, "hp": 294.0}
    return {**here, "nearby": [
        {**row, "ref": f"0x{DREMORA}", "base": "0x0003EE71", "pos": [*foe, 0.0], "hostile": 1, "hp": foe_hp,
         "hp_base": 84.0, "dead": dead},
        {**row, "ref": f"0x{FARWIL}", "base": "0x00031BC5", "pos": [*friend, 0.0], "hostile": turned,
         "hp": friend_hp, "follows": 1}]}


def test_no_blow_goes_where_a_friend_stands():
    """Her power attack at the Dremora went on into Farwil, whom she had come to save (AI-614)."""
    s = SimpleNamespace(outlaws=())
    assert companions.in_the_way(s, _bridge(), DREMORA) == -1
    assert companions.in_the_way(s, _bridge(friend=(14.0, 207.0)), DREMORA) == 1
    assert companions.in_the_way(s, _bridge(friend=(14.0, 100.0)), DREMORA) == -1  # before the foe
    assert companions.in_the_way(s, _bridge(foe_hp=80.0), DREMORA) == -1  # beside it
    assert not companions.in_the_way(s, _bridge(foe_hp=80.0, friend=(0.0, 230.0)), DREMORA)  # well behind it
    assert not companions.in_the_way(s, _bridge(friend=(200.0, 60.0)), DREMORA)  # off to the side
    assert not companions.in_the_way(SimpleNamespace(outlaws={"00031BC5"}), _bridge(), DREMORA)
    # A heavy blow takes a second: a sound foe in between is no shield for one it would kill.
    behind = _bridge(foe_hp=80.0, friend=(0.0, 230.0), friend_hp=7.0)
    assert not companions.in_the_way(s, behind, DREMORA)
    assert companions.in_the_way(s, behind, DREMORA, heavy=True)
    assert not companions.in_the_way(s, _bridge(foe_hp=80.0, friend=(0.0, 230.0)), DREMORA, heavy=True)
    assert not companions.in_the_way(
        s, _bridge(foe_hp=80.0, friend=(200.0, 60.0), friend_hp=7.0), DREMORA, heavy=True)


def _hit(s, strikes_at=DREMORA):
    s.__dict__["_strikes_at"] = strikes_at
    for obs in (_bridge(), _bridge(friend_hp=130.0, turned=1, dead=1)):
        companions.observe(s, obs)
        s.cur = obs
    return truce.due(s, s.cur)


def test_a_friend_whom_her_blow_hit_is_known_from_a_foe():
    assert _hit(SimpleNamespace(outlaws=())) == FARWIL
    assert _hit(SimpleNamespace(outlaws=()), strikes_at=FARWIL) is None  # she meant them
    assert _hit(SimpleNamespace(outlaws={"00031BC5"})) is None  # a bandit who had not noticed her


def test_one_who_attacks_after_the_fight_is_a_foe():
    # batch1_good_143: Sir Gregory was beaten, and 1,600 frames later Sir Casimir came for her (AI-951)
    s = SimpleNamespace(outlaws=())
    s.__dict__["_strikes_at"] = DREMORA
    for obs in (_bridge(), _bridge(dead=1), _bridge(friend_hp=150.0, turned=1, dead=1)):
        companions.observe(s, obs)
    assert not companions.turned(s, obs) and truce.due(s, obs) is None


def test_she_yields_and_they_are_friends_again():
    s = SimpleNamespace(outlaws=(), seq=1)
    assert _hit(s) == FARWIL
    sent = []

    def step(turnfile, kind):
        sent.append(turnfile.lines)
        use = any("key_down 0x39" in line for line in turnfile.lines)
        s.cur = {**_bridge(friend=(0.0, 120.0), friend_hp=130.0, turned=0 if use else 1, dead=1),
                 "target": {"ref": f"0x{FARWIL}"}, "frames_run": turnfile.frames}
        return s.cur

    s.step = step
    assert truce.offer(s, FARWIL)["outcome"] == "accepted" and truce.due(s, s.cur) is None
    assert all("mouse_button 1 down" in " ".join(lines) for lines in sent)  # behind the shield all the time
    assert not any("mouse_button 0" in line for lines in sent for line in lines)

    def refuses(turnfile, kind):
        s.cur = {**_bridge(friend=(0.0, 120.0), friend_hp=130.0, turned=1, dead=1),
                 "target": {"ref": f"0x{FARWIL}"}, "frames_run": turnfile.frames}
        return s.cur

    assert _hit(s) == FARWIL
    s.step = refuses
    for _ in range(truce.TRIES - 1):
        assert truce.offer(s, FARWIL)["outcome"] == "refused_peace"
    assert truce.due(s, s.cur) is None and companions.turned(s, s.cur)


def test_whom_she_goes_with_is_hers_to_defend_too():
    """Martin follows nobody. The plan was to stay beside him, and up to five Daedra on him were left to him
    as somebody else's (AI-913)."""
    s = _session()
    s.cur = _obs(100, follows=0)
    companions.go_with(s, "000280FA")
    obs = _see(s, _obs(110, follows=0))
    assert skills._hostiles(obs, 1500.0) and not reach.away(obs, "0002813E")
    assert care.friend_needs_her(s)
    assert companions.heed(s, obs)["hint"] == companions.GOES_WITH == companions.view(s, obs)["note"]
    assert not companions.fighting(s, obs)  # the way on may be a door, and he was never to come along
    s.cur = {**obs, "nearby": [], "world_frame": 200}
    assert companions.late(s) == []
    # Back in sight half a minute later he is still hers, much later he is not.
    assert not reach.away(_see(s, _obs(110 + companions.KEPT, follows=0)), "0002813E")
    assert reach.away(_see(s, _obs(120 + 3 * companions.KEPT, follows=0)), "0002813E") == reach.FRIEND


def test_a_lead_who_begins_to_follow_her_is_a_companion_like_others():
    s = _session()
    s.cur = _obs(100, follows=0)
    companions.go_with(s, "000280FA")
    obs = _see(s, _obs(110))
    assert companions.fighting(s, obs) and companions.view(s, obs)["note"] == companions.STAYS
    dead = _see(s, _obs(120, her={"dead": 1}))
    assert companions.view(s, dead) is None and not s.__dict__["_companions"]


def test_an_enemy_she_cannot_get_to_does_not_end_her_walk(monkeypatch):
    """Three Dremora a floor above shot at Burd. Each ended her walk, and the attack on them was refused."""
    s = _session()
    monkeypatch.setattr(reach, "_above_her", lambda *a: True)
    assert companions.heed(s, _see(s, _obs(100))) is None
    monkeypatch.setattr(reach, "_above_her", lambda *a: False)  # it has found a way down
    assert companions.heed(s, _see(s, _obs(130)))["who"][0]["attacked_by"] == ["0002813E"]
