"""AI-511: whoever attacks somebody who goes with her is hers to fight, and nobody stays behind at a door."""

from types import SimpleNamespace

from vibqa.play import care, companions, reach, skills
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


def test_a_summoned_creature_an_enemy_or_a_body_is_no_companion():
    for her in ({"ref": "0xFF0012AB"}, {"hostile": 1}, {"dead": 1}):
        s = _session()
        _see(s, _obs(100, her=her))
        assert companions.view(s, s.cur) is None and not companions.fighting(s, s.cur)
