"""Those whom one hit with a certain thing kills (quests/fated.py), and the arrow for them (archery.py)."""

import math
import re
import struct
from types import SimpleNamespace

import pytest

from vibqa.play import archery, quest_spots, quest_uses, shed, skills
from vibqa.play import protocol as P
from vibqa.play.quest_uses import Uses
from vibqa.play.quests import fated

ADAMUS = """Scriptname Dark09AdamusScript
short Arrow
Begin OnHitWith Dark09RoseofSithis
if Arrow == 0
	if AdamusPhillidaRef.GetArmorRating == 0
		AdamusPhillidaRef.Kill
		set Dark09Retirement.PhillidaDie to 1
	endif
endif
end
Begin OnDeath
if GetStage Dark09Retirement == 10
	SetStage Dark09Retirement 20
endif
End
"""
REF, BASE, QUEST = "00015EB0", "0002FB2B", 0x253C1
ROSE = fated.Fate("Adamus Phillida", "0003266D", "Rose of Sithis", True, True, ((2, 4), (15, 6)), QUEST)
BLADE = ROSE._replace(who="Francois Motierre", form="00028277", name="Languorwine Blade", arrow=False,
                      bare=False, hours=())


@pytest.mark.parametrize("script, found", [
    (ADAMUS, ("dark09roseofsithis", True)),
    ("begin OnHitWith Dark05Blade\nif Slash == 0\nFrancoisRef.kill\nendif\nend", ("dark05blade", False)),
    ("begin OnHitWith Dark05Blade\nset Slash to 1\nend\nbegin OnDeath\nkill\nend", None),  # it only counts it
    ("begin OnHit\nkill\nend", None),  # any blow does
])
def test_the_script_of_somebody_says_what_kills_them(script, found):
    assert fated.read(script) == found


def _sub(tag, data):
    return tag + struct.pack("<H", len(data)) + data


def _rec(tag, form, **subs):
    body = b"".join(_sub(k[:4].encode(), v) for k, v in subs.items())
    return tag + struct.pack("<IIII", len(body), 0, form, 0) + body


def _group(label, *rows):
    body = b"".join(rows)
    return b"GRUP" + struct.pack("<I4sII", 20 + len(body), label, 0, 0) + body


def _day(form, flags, start, lasts):
    return _rec(b"PACK", form, PKDT=struct.pack("<II", flags, 5),
                PSDT=struct.pack("<bbBbi", -1, -1, 0, start, lasts))


def test_the_daily_packages_say_when_they_wear_no_armor(tmp_path):
    master = tmp_path / "Oblivion.esm"
    master.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", _rec(b"SCPT", 0x10, SCTX=ADAMUS.encode() + b"\0"))
        + _group(b"AMMO", _rec(b"AMMO", 0x3266D, EDID=b"Dark09RoseofSithis\0", FULL=b"Rose of Sithis\0"))
        + _group(b"PACK", _day(0x21, 0x340000, 15, 5), _day(0x22, 0x300204, 20, 0), _day(0x23, 0, 21, 4),
                 _day(0x24, 0x300006, 2, 4), _day(0x25, 0x340000, 9, 1))  # the last one is somebody else's
        + _group(b"NPC_", _rec(
            b"NPC_", 0x2FB2B, FULL=b"Adamus Phillida\0", SCRI=struct.pack("<I", 0x10),
            PKID=struct.pack("<I", 0x21), PKID2=struct.pack("<I", 0x22), PKID3=struct.pack("<I", 0x23),
            PKID4=struct.pack("<I", 0x24)))
        + _group(b"QUST", _rec(b"QUST", QUEST, EDID=b"Dark09Retirement\0")))
    assert fated.load((master,), "test") == {BASE: ROSE}


@pytest.mark.parametrize("fate, hour, dressed", [
    (ROSE, 15.6, False), (ROSE, 20.9, False), (ROSE, 21.1, True), (ROSE, 1.9, True), (ROSE, 2.0, False),
    (ROSE, None, False), (ROSE._replace(hours=()), 12.0, False), (BLADE, 12.0, False)])
def test_the_armor_is_on_at_every_other_hour(fate, hour, dressed):
    assert fated.dressed(fate, hour) is dressed


class _Pond:
    """She stands on the bank with a bow, and he swims 500 units off."""

    def __init__(self, monkeypatch, *, hour=15.6, hostile=0, bow=True, arrow=True, moves=(0.0, 0.0),
                 armor=False, swims=False, guard=None, fate=ROSE):
        self.seq, self.held, self.string, self.shots, self.hands, self.walks = 1, False, 0, [], [], []
        self.moves, self.armor, self.wet, self.fate = moves, armor, swims, fate
        items = [{"id": "0x00000C0D", "count": 1, "equipped": True}]
        items += [{"id": "0x000229B7", "count": 1, "equipped": False}] if bow else []
        items += [{"id": f"0x{fate.form}", "count": 1, "equipped": False}] if arrow else []
        him = {"ref": f"0x{REF}", "base": f"0x{BASE}", "ft": 35, "pos": [300.0, 400.0, -102.0], "dead": 0,
               "hostile": hostile, "hp": 286.0}
        others = [{**him, "ref": "0x000078DE", "base": "0x00000999", "pos": guard}] if guard else []
        self.cur = {"mode": 1, "pos": [0.0, 0.0, 20.0], "rot": [0.0, 0.0], "cell_id": "0x0000613F",
                    "game_hour": hour, "hp": 277.0, "nearby": [him, *others],
                    "body": {"act": -1, "weapon_out": 0},
                    "possessions": {"items": items}}
        self.him = him
        weapons = {"0x000229B7": SimpleNamespace(name="Steel Bow", skill="Marksman", damage=10),
                   "0x00000C0D": SimpleNamespace(name="Ebony Shortsword", skill="Blade", damage=17)}
        self.apparel = SimpleNamespace(weapons=weapons, wielded=lambda _: (weapons["0x00000C0D"], []))
        self.quest_uses = Uses({}, frozenset(), fates={BASE: fate})
        self.world = SimpleNamespace(water=lambda cell: 0.0, worldspace=lambda cell: "0001C31B")
        self.ground = SimpleNamespace(height=lambda world, x, y: -30.0 if x == 100.0 else -140.0)
        monkeypatch.setattr(quest_spots, "open_stages", lambda s: [(QUEST, "Permanent Retirement", 10)])
        monkeypatch.setattr(shed, "put_on", lambda s, name: self.hands.append(name) or {"outcome": "done"})
        monkeypatch.setattr(skills, "go_to", self.walk)
        monkeypatch.setattr(skills, "travel", self.walk)
        monkeypatch.setattr(skills, "swims", lambda obs: self.wet)
        monkeypatch.setattr(skills, "nav_for", lambda s, obs: SimpleNamespace(
            pts=[(0.0, 0.0, 4.0), (40.0, 50.0, 4.0), (100.0, 100.0, 4.0)], adj=[[1, 2], [0], [0]]))
        monkeypatch.setattr(archery.navguide, "_nearest_node", lambda grid, pos: 0)

    def walk(self, _, goal, **__):
        self.walks.append(goal)
        if isinstance(goal, list):
            self.wet, self.cur["pos"] = False, goal
        return {"outcome": "arrived", "steps": 1, "frames": 60}

    def step(self, turn, kind):
        for line in turn.lines:
            if match := re.match(r"\d+ mouse_move (-?\d+) (-?\d+)", line):
                self.cur["rot"][1] += int(match[1]) * P.MOUSE_SENSITIVITY
                self.cur["rot"][0] += int(match[2]) * P.MOUSE_SENSITIVITY
            self.held |= line.endswith("mouse_button 0 down")
        for axis in (0, 1):
            self.him["pos"][axis] += self.moves[axis] * turn.frames / P.SHIM_FPS
        self.string = self.string + turn.frames if self.held else 0
        if self.held and not turn.keep_buttons:
            self.held = False
            self.fly(self.string)
        self.cur["body"] = {"act": 5 if self.held and self.string > 20 else -1, "weapon_out": 1}
        return {**self.cur, "frames_run": turn.frames}

    def fly(self, drawn):
        """Where the arrow is when it has come as far as he is."""
        yaw, pitch, me = self.cur["rot"][1], self.cur["rot"][0], self.cur["pos"]
        far = math.dist(me[:2], self.him["pos"][:2])
        t = far / archery.SPEED
        x, y = me[0] + math.sin(yaw) * far, me[1] + math.cos(yaw) * far
        z = me[2] + skills.EYE_HEIGHT - math.tan(pitch) * far - archery.FALL * t * t / 2
        him = [self.him["pos"][0] + self.moves[0] * t, self.him["pos"][1] + self.moves[1] * t]
        above = z - self.him["pos"][2]
        hit = math.dist((x, y), him) < 20.0 and 100.0 < above < 130.0  # what is out of the water
        self.shots.append((drawn, hit))
        rows = self.cur["possessions"]["items"]
        rows[:] = [row for row in rows if row["id"] != f"0x{self.fate.form}"]
        if hit and self.armor:
            self.him["hp"] -= 20.0
        elif hit:
            self.him["dead"] = 1


def _attack(s, strike=lambda: {"outcome": "struck"}):
    act = archery.plan(s, REF, strike)
    return act and act()


@pytest.mark.parametrize("moves", [(0.0, 0.0), (60.0, -40.0)])
def test_she_draws_the_bow_all_the_way_and_shoots_him(monkeypatch, moves):
    """vanilla_new_evil_052 stood there with the arrow on the bow, and was told that he was too strong."""
    s = _Pond(monkeypatch, moves=moves)
    out = _attack(s)
    (drawn, hit), = s.shots
    assert out["outcome"] == "killed" and hit and drawn >= archery.FULL * P.SHIM_FPS
    assert s.hands == ["Steel Bow", "Rose of Sithis", "Ebony Shortsword"]  # and her own weapon again


def test_she_does_not_shoot_while_swimming(monkeypatch):
    s = _Pond(monkeypatch, swims=True)
    assert _attack(s)["outcome"] == "killed"
    assert s.walks == [[100.0, 100.0, 4.0]]  # not the nearer place, where the path goes over deep water


def test_nobody_else_stands_before_the_arrow(monkeypatch):
    s = _Pond(monkeypatch, guard=[150.0, 200.0, 0.0])
    assert _attack(s)["outcome"] == "no_shot"


def test_while_he_wears_armor_she_is_told_when_he_does_not(monkeypatch):
    s = _Pond(monkeypatch, hour=12.0)
    out = _attack(s)
    assert out["outcome"] == "refused" and "from 15:00 to 21:00" in out["hint"] and not s.shots
    assert _attack(_Pond(monkeypatch, hour=12.0, hostile=1)) is None  # she defends herself as ever


def test_an_arrow_that_did_not_kill_says_why(monkeypatch):
    out = _attack(_Pond(monkeypatch, armor=True))
    assert out["outcome"] == "hit" and "no armor" in out["hint"]


def test_without_the_arrow_it_is_an_ordinary_fight(monkeypatch):
    assert _attack(_Pond(monkeypatch, arrow=False)) is None
    assert "no bow" in _attack(_Pond(monkeypatch, bow=False))["hint"]


def test_a_blade_that_kills_is_what_she_strikes_with(monkeypatch):
    s = _Pond(monkeypatch, fate=BLADE)
    assert _attack(s)["outcome"] == "struck" and s.hands == ["Languorwine Blade"]


def test_the_journal_says_how_it_is_done(monkeypatch):
    said = quest_uses.how(_Pond(monkeypatch), "Permanent Retirement")
    assert said.startswith("One hit with Rose of Sithis kills Adamus Phillida, but only while they wear no")
    assert "attack" in said
