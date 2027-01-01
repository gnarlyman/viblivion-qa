"""Dry ground is where a fish cannot follow (AI-1213)."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from vibqa.play import bestiary, duel, getaway, navguide, shallows, skills

FISH, WOLF = "000000F1", "000000A2"
KIND = 0x185FE0


@pytest.fixture
def lake(monkeypatch):
    """The bottom rises by one unit in ten to the west. The water ends at x = 0, the shore goes on up."""
    bestiary.use(replace(bestiary.BOOK, swimmers=frozenset({KIND})))

    def make(x, *wolves, hostile=1, swims=True):
        def row(ref, base, at):
            return {"ref": f"0x{ref}", "base": f"0x{base:08X}", "ft": 36, "pos": [at, 0.0, -30.0],
                    "hostile": hostile, "dead": 0, "hp": 200.0}

        s = SimpleNamespace(
            cur={"mode": 1, "cell_id": "0x7B81", "cflags": 0, "pos": [x, 0.0, -102.0], "hp": 300.0,
                 "body": {"swimming": int(swims), "underwater": 0},
                 "nearby": [row(FISH, KIND, x + 300), *(row(WOLF, 0x111, x + at) for at in wolves)]},
            world=SimpleNamespace(water=lambda cell: 0.0, worldspace=lambda cell: "0000003C"),
            ground=SimpleNamespace(height=lambda space, x, y: -x / 10), walks=[])

        def walk(session, grid, points, *, through=False):
            assert through and session._past_enemies
            s.walks.append(points[-1])
            return {"outcome": "arrived", "steps": 5, "frames": 200}

        monkeypatch.setattr(navguide, "_walk_points", walk)
        monkeypatch.setattr(skills, "nav_for", lambda session, obs: object())
        return s
    return make


def test_away_from_a_fish_is_up_the_shore(lake):
    s = lake(1500.0)
    out = getaway.away(s, FISH)
    assert out["outcome"] == "escaped" and "cannot leave the water" in out["hint"] and out["steps"] == 5
    (x, _, z), = s.walks
    assert x <= 0.4 * 1000 - shallows.OUT + shallows.STEP and z >= 0  # and not in biting distance of the deep


def test_with_a_wolf_about_the_shore_is_no_refuge(lake, monkeypatch):
    s = lake(1500.0, 200)
    monkeypatch.setattr(duel, "escape_door", lambda *a: None)
    monkeypatch.setattr(getaway, "_spot", lambda *a: None)
    monkeypatch.setattr(duel, "_followed", lambda *a: False)
    assert getaway.away(s, FISH)["outcome"] == "blocked" and not s.walks


def test_indoors_nobody_knows_how_deep_it_is(lake):
    s = lake(1500.0)
    s.cur["cflags"] = 1
    assert shallows.ashore(s) is None
