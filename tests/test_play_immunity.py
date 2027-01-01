"""Ghosts, wraiths and wisps feel no plain weapon (AI-464)."""

import struct
from types import SimpleNamespace

import pytest

from vibqa.play import (
    apparel,
    chores,
    duel,
    immunity,
    leveling,
    loot,
    market,
    preparation,
    session,
)

WISP, REF, WOLF = "000C5401", "000C5403", "00000A01"
KATANA, SILVER, WITS = "000977C9", "00025225", "0006B1C0"
ARMS = {KATANA: apparel.Weapon("Akaviri Katana", "Blade", False, 14, 1.0, 300, 20, False),
        SILVER: apparel.Weapon("Silver Shortsword", "Blade", False, 11, 1.1, 180, 12, False, 0.8, True),
        WITS: apparel.Weapon("Witsplinter", "Blade", False, 9, 1.4, 180, 5, True, 0.6)}


def _rec(kind, fid, *subs):
    data = b"".join(struct.pack("<4sH", tag, len(raw)) + raw for tag, raw in subs)
    return struct.pack("<4sIII4x", kind, len(data), 0, fid) + data


def _group(kind, *records):
    body = b"".join(records)
    return struct.pack("<4sI4sI4x", b"GRUP", 20 + len(body), kind, 0) + body


def _spell(fid, kind, percent, code=b"RSNW"):
    return _rec(b"SPEL", fid, (b"SPIT", struct.pack("<IIII", kind, 0, 0, 0)),
                (b"EFIT", code + struct.pack("<I", percent) + bytes(16)))


def _who(kind, fid, *spells):
    return _rec(kind, fid, *((b"SPLO", struct.pack("<I", s)) for s in spells))


def test_who_feels_nothing_is_read_from_the_game(tmp_path):
    esm = tmp_path / "Oblivion.esm"
    esm.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SPEL", _spell(1, 4, 100), _spell(2, 4, 50), _spell(3, 0, 100), _spell(4, 4, 100, b"REFR"))
        + _group(b"CREA", _who(b"CREA", 0xC5401, 4, 1), _who(b"CREA", 0x11, 2), _who(b"CREA", 0x12, 3),
                 _who(b"CREA", 0x13, 4), _who(b"CREA", 0x14))
        + _group(b"NPC_", _who(b"NPC_", 0x21, 2, 2)))
    # A Vampire's 20 percent only makes the fight longer, and a spell somebody may cast is no trait.
    assert immunity.load(esm) == {WISP, "00000021"}


def test_silver_carries_the_flag():
    raw = struct.pack("<IffIIIfH", 0, 1.1, 0.8, 1, 100, 180, 12.0, 11)
    assert apparel._weapon({b"DATA": raw}, "Silver Shortsword") == ARMS[SILVER]
    assert ARMS[SILVER].gets_through and ARMS[WITS].gets_through and not ARMS[KATANA].gets_through


def _shara(monkeypatch, *pack, base=WISP, hud=(), dist=80.0, hostile=1):
    s = SimpleNamespace(
        goal={}, new_game=True, apparel=apparel.Catalog({}, ARMS), unfeeling=frozenset({WISP}),
        saved_stats={"skills": {"Blade": 60}}, name_of=lambda ref, base: "Will-o-the-Wisp",
        cur={"mode": 1, "hp": 235.0, "pos": [0.0, 0.0, 0.0], "hud_since": list(hud), "possessions": {
            "max_hp": 236.0, "items_complete": True, "items": [
                dict(id=f"0x{f}", ft=33, count=1, equipped=f == pack[0]) for f in pack]},
            "nearby": [dict(ref=f"0x{REF}", base=f"0x{base}", ft=36, pos=[dist, 0.0, 0.0], dead=0,
                            hostile=hostile, hp=110.0, hp_base=110.0)]})

    def wear(self, names, blunt=False):
        for i in self.s.cur["possessions"]["items"]:
            i["equipped"] = ARMS[i["id"][2:]].name in names
        return names

    monkeypatch.setattr(loot._Search, "__init__", lambda self, session: setattr(self, "s", session))
    monkeypatch.setattr(loot._Search, "wear", wear)
    monkeypatch.setattr(preparation, "active", lambda goal: True)
    monkeypatch.setattr(preparation, "refusal", lambda session, action: None)
    monkeypatch.setattr(leveling, "current", lambda session: {})
    monkeypatch.setattr(leveling, "plan", lambda saved: {"hold": True, "weapon": "Blunt"})
    return s


def test_silver_is_drawn_for_a_wisp_and_the_katana_for_a_wolf(monkeypatch):
    s = _shara(monkeypatch, KATANA, SILVER, WITS)
    s.saved_charge = {WITS: 0.0}  # with a charge it would be the best of the three
    assert chores.ready_weapon(s, REF) == "Silver Shortsword"
    assert chores.ready_weapon(s, REF) is None  # in hand already
    monkeypatch.setattr(chores, "practice_fight", lambda session, ref: False)
    monkeypatch.setattr(chores, "spares_the_level", lambda session, ref: False)
    s.cur["nearby"][0]["base"] = "0x00000001"
    assert chores.ready_weapon(s, REF) == "Akaviri Katana"


def test_no_fight_is_begun_with_nothing_that_hurts_it(monkeypatch):
    s = _shara(monkeypatch, KATANA)
    out = immunity.refusal(s, REF)
    assert out["outcome"] == "refused" and "do nothing to Will-o-the-Wisp" in out["hint"]
    row = {"ref": REF, "type": "CREA", "dead": False}
    immunity.annotate(s, {"nearby": [row]})
    assert "keep away" in row["hurt_by"]
    s.broken_items = {SILVER}
    s.cur["possessions"]["items"].append(dict(id=f"0x{SILVER}", ft=33, count=1, equipped=False))
    assert immunity.refusal(s, REF)  # broken: as good as none
    s.broken_items = set()
    immunity.annotate(s, {"nearby": [row]})
    assert immunity.refusal(s, REF) is None and "Silver Shortsword" in row["hurt_by"]
    s.cur["nearby"][0]["base"] = "0x00000001"
    s.cur["possessions"]["items"].pop()
    assert immunity.refusal(s, REF) is None


def _attack(monkeypatch, s, outcomes):
    """The attack action with a duel that goes by the weapon in hand."""
    fought = []

    def strike(session, ref, style):
        held = next(ARMS[i["id"][2:]].name for i in session.cur["possessions"]["items"] if i["equipped"])
        fought.append(held)
        return {"outcome": outcomes[held], "swings": 3, "steps": 5, "frames": 50}

    monkeypatch.setattr("vibqa.play.care.attack", strike)
    monkeypatch.setattr(chores, "around", lambda session, run, ref: run())
    monkeypatch.setattr(chores, "ready_armor", lambda session, ref: {})
    monkeypatch.setattr(chores, "redress", lambda session, before, during: [])
    monkeypatch.setattr(chores, "practice_fight", lambda session, ref: False)
    monkeypatch.setattr(chores, "weak_shooter", lambda obs, ref: False)
    s._known_too_strong, s._watch_fight = (lambda ref: None), (lambda ref, run: run())
    return session.PlaySession._skill_for(s, {"type": "attack", "ref": REF})(), fought


def test_the_games_own_word_changes_the_weapon_in_the_fight(monkeypatch):
    # Of a kind the data say nothing about, and the first magic blade has no charge left.
    monkeypatch.setitem(ARMS, SILVER, apparel.Weapon("Ember Dagger", "Blade", False, 5, 1.4, 90, 3, True))
    s = _shara(monkeypatch, KATANA, SILVER, WITS)
    s.unfeeling = frozenset()
    out, fought = _attack(monkeypatch, s, {
        "Akaviri Katana": "no_effect", "Witsplinter": "no_effect", "Ember Dagger": "killed"})
    assert fought == ["Akaviri Katana", "Witsplinter", "Ember Dagger"]
    assert out["outcome"] == "killed" and out["swings"] == 9 and out["fought_with"] == "Ember Dagger"
    assert immunity.proof(s, WISP)  # known from here on


def test_without_another_weapon_the_fight_ends(monkeypatch):
    s = _shara(monkeypatch, KATANA)
    s.unfeeling = frozenset()
    out, fought = _attack(monkeypatch, s, {"Akaviri Katana": "no_effect"})
    assert fought == ["Akaviri Katana"] and out["outcome"] == "no_effect" and "walk away" in out["hint"]
    assert immunity.refusal(s, REF)  # and is not begun again


def test_the_blow_without_effect_went_into_the_ghost_beside_him(monkeypatch):
    # AI-489: shara_after_060 (303) fought an Undead Blade, who feels steel, with a ghost beside her.
    ghost = "FF002A8C"
    s = _shara(monkeypatch, KATANA, WITS, base="00000001", dist=100.0)
    s.cur["nearby"].append(dict(s.cur["nearby"][0], ref=ghost, base=WISP, pos=[0.0, 180.0, 0.0]))
    assert immunity.unhurt(s, REF)["ref"] == ghost
    s.cur["nearby"][1]["pos"] = [0.0, 900.0, 0.0]
    assert immunity.unhurt(s, REF)["ref"] == REF
    # And what could not be drawn is still in the pack.
    monkeypatch.setattr(loot._Search, "wear", lambda self, names, blunt=False: [])
    out, _ = _attack(monkeypatch, s, {"Akaviri Katana": "no_effect"})
    assert "your Witsplinter does" in out["hint"] and "Attack again" in out["hint"]


def test_the_inventory_opens_when_the_blow_is_over(monkeypatch):
    s = SimpleNamespace(cur={"mode": 1, "body": {"act": 2}}, seq=0, apparel=apparel.Catalog({}, ARMS))
    did = []

    def step(turn, kind):
        did.append(kind)
        s.cur = {"mode": 1, "body": {"act": -1 if len(did) > 4 else 3}, "frames_run": 6}
        return s.cur

    s.step = step
    monkeypatch.setattr(loot._Search, "show", lambda self, name, tab, worn=False: None)
    monkeypatch.setattr(loot._Search, "close", lambda self: None)
    search = loot._Search(s)
    search.wear([ARMS[WITS].name], blunt=True)
    assert did == ["blow_over"] * 5 + ["loot_wear"]


def test_the_duel_stops_at_the_first_blow_without_effect():
    foe = dict(ref=REF, ft=36, base=WISP, hp_base=110.0, hp=110.0, pos=[80.0, 0.0, 0.0], dead=0, hostile=1,
               act=duel.ACT_NONE, strat=0, los=1)
    s = SimpleNamespace(nav=None, seq=0, peak_hp=236.0, opt=SimpleNamespace(width=640, height=480), swung=0)

    def obs(*hud):
        return dict(pos=[0.0, 0.0, 0.0], cflags=0, mode=1, hp=236.0, fatigue=250.0, nearby=[dict(foe)],
                    body={"weapon_out": 1}, rot=[0.0, 1.5708], frames_run=10, hud_since=list(hud))

    def step(turn, kind):
        s.swung += any("mouse_button 0 down" in ln for ln in turn.lines)
        s.cur = obs(*["Your attack has no effect."] if s.swung else [])
        return s.cur

    s.cur, s.step = obs("Your attack has no effect."), step  # that one is from the fight before
    out = duel.duel(s, REF)
    assert out["outcome"] == "no_effect" and out["swings"] == 1


def test_one_such_weapon_is_taken_and_never_sold(monkeypatch):
    s = _shara(monkeypatch, KATANA, SILVER)
    assert SILVER in market.kept(s)
    row = {"category": "Weapons", "label": "Silver Shortsword",
           "stats": dict(weight=12, value=50, condition=100)}
    s.magic, s.name_of = None, lambda ref, base: None
    s.cur["possessions"].update(carry_weight=100.0, carry_capacity=260.0)
    assert loot.wanted(s, row, loot._Pack(s)) is None
    s.cur["possessions"]["items"].pop()
    assert loot.wanted(s, row, loot._Pack(s)) == "hurts ghosts"


@pytest.mark.parametrize("pack, told", [((KATANA, SILVER), "hurts ghosts and wisps too"), ((KATANA,), None)])
def test_the_card_names_what_helps_against_ghosts(monkeypatch, pack, told):
    s = _shara(monkeypatch, *pack)
    arms = preparation._arms(s, s.cur)
    assert any("ghosts" in a for a in arms) is bool(told)


@pytest.mark.parametrize("base, broke, carried, drawn", [
    (WOLF, SILVER, (KATANA, WITS), "Akaviri Katana"),
    (WISP, SILVER, (KATANA, WITS), "Witsplinter"),  # the best one would do nothing to it
    (WISP, SILVER, (KATANA,), None),
    (WOLF, SILVER, (), None),
])
def test_when_her_weapon_breaks_she_draws_another(monkeypatch, base, broke, carried, drawn):
    """AI-506: life_01_048 went on against three zombies with bare hands."""
    items = [dict(id=f"0x{f}", count=1, ft=33, equipped=False) for f in (broke, *carried)]
    s = SimpleNamespace(apparel=apparel.Catalog({}, ARMS), unfeeling=frozenset({WISP}),
                        broken_items=set(), saved_stats={}, cur={"mode": 1, "possessions": {"items": items}},
                        saved_charge={WITS: 0.0 if base == WOLF else 200.0})
    assert immunity.in_hand(s.cur) is None
    monkeypatch.setattr(loot, "_Search", lambda session: SimpleNamespace(
        steps=3, frames=18, wear=lambda names, blunt=False: names))
    name, steps, _ = immunity.another(s, base, broke)
    assert name == drawn and bool(steps) is bool(drawn) and broke in s.broken_items


def test_whatever_she_holds_counts_as_a_weapon():
    items = [dict(id="0x0000000F", ft=30, equipped=True), dict(id=f"0x{KATANA}", ft=33, equipped=True)]
    assert immunity.in_hand({"possessions": {"items": items}}) == KATANA and immunity.in_hand({}) is None


def test_who_only_tests_her_is_not_fought(monkeypatch):
    """Whatever mind chose the fight: Andragil's test of the shield is borne (AI-1151)."""
    s = _shara(monkeypatch, KATANA)
    monkeypatch.setattr(session.quest_guide, "to_bear", lambda s, name: name == "Will-o-the-Wisp")
    monkeypatch.setattr(session.skills, "endure", lambda s: {"outcome": "quiet"})
    monkeypatch.setattr(session.companions, "turned", lambda s, obs: [])
    assert session.PlaySession._skill_for(s, {"type": "attack", "ref": REF})() == {"outcome": "quiet"}
