from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from vibqa.play import results as R
from vibqa.play.results import ActionCause, ActionResult, ActionStatus, Retry, StateDelta, Until
from vibqa.rt_play import pilot

SRC = Path(R.__file__).resolve().parents[1]
# Every (action, word) of the newest 160 career sessions on 2026-12-29: 23,227 results.
RECORDED = """
activate: refused
ask: arrived_no_target choice closed done greeting_only hostile_near hp_drop left lost menu_opened
ask: no_safe_route quest_moved_on same_blocked_route stuck timeout wrong_floor
attack: already_dead cell_changed closed_door hopeless hp_low in_lava killed lost low_breath menu_opened
attack: no_effect no_path other_killed outnumbered refused stuck timeout unreachable weapon_broke wrong_floor
brew: done hostile_near mortar_not_opened
buy: bought looked not_for_sale
charm: cast_unconfirmed target_changed unavailable
drink: drunk not_needed
drop: clicked done kept lightened still_over_encumbered
evade: arrived hazard_near hostile_near hp_drop no_option shut_gate stuck
fast_travel: map_unavailable no_match refused_by_game travel_unconfirmed travelled
follow: followed hostile_near lost menu_opened no_safe_route stationary
gather: done fell ground_outside ground_too_far hostile_near hp_drop menu_opened no_room none_left
gather: out_of_reach walking_to_ground
go_to: arrived arrived_no_target cell_changed companion_attacked entered_liquid fell hazard_near hostile_near
go_to: hp_drop lift_away locked_door lost menu_opened no_safe_route out_of_reach over_encumbered refused
go_to: same_blocked_route shut_gate stuck timeout wrong_floor
heal: cast_limit displaced effect_active interrupted no_confirmed_spell no_gain partial restored unsafe
listen: completed danger hp_drop menu_opened quiet time_limit
loot: already_searched done fell hostile_near hp_drop locked menu_opened nothing_here
menu_select: clicked done menu_opened refused scrolled waited
move: cell_changed completed hp_drop
practice: gained level_full too_slow
protect: protected unconfirmed_spell
recover_magicka: low_magicka restored unsafe
rejoin_path: already_on_path arrived hostile_near hp_drop no_pathgrid node_on_other_floor refused stuck
rejoin_path: wrong_floor
repair: action_limit complete enemies_near hammer_unavailable hammers_depleted hostile_near interrupted
repair: no_eligible_gear
retreat: blocked danger interrupted lost refused retreated
sell: done nothing_to_sell
set_hours: set
sit: choice seated
spar: gained level_over no_room people_near
stash: deposited unconfirmed
surface: ceiling not_underwater surfaced
survey: searched
travel: arrived arrived_no_target at_door cell_changed companion_attacked entered_liquid fell ground_hurts
travel: hostile_near hp_drop locked_door lost menu_opened no_route no_safe_route over_encumbered
travel: plant_given_up quest_moved_on refused same_blocked_route shut_gate stuck timeout travelled wrong_floor
wait: completed danger hp_drop menu_opened quiet time_limit
wait_hour: no_gain restored unsafe wait_blocked waited
wear: done not_put_on
"""


def _words(e: ast.expr) -> Iterator[str]:
    if isinstance(e, ast.Constant) and isinstance(e.value, str):
        yield e.value
    elif isinstance(e, ast.IfExp):
        yield from (*_words(e.body), *_words(e.orelse))
    elif isinstance(e, ast.BoolOp):
        for value in e.values:
            yield from _words(value)


def _made() -> dict[str, str]:
    """The words the code gives as an `outcome`, as far as they stand there literally. The soak tools only
    read old recordings, and their own words say on purpose that nothing is known."""
    out: dict[str, str] = {}
    for path in (*sorted((SRC / "play").rglob("*.py")), *sorted((SRC / "rt_play").glob("*.py"))):
        if path.parent.name == "soak":
            continue
        for x in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            found: list[ast.expr] = []
            if isinstance(x, ast.Call):
                found += [k.value for k in x.keywords if k.arg == "outcome"]
                if isinstance(x.func, ast.Name) and x.func.id in ("done", "end", "finish") and x.args:
                    found.append(x.args[0])
            elif isinstance(x, ast.Dict):
                found += [v for k, v in zip(x.keys, x.values, strict=True)
                          if isinstance(k, ast.Constant) and k.value == "outcome"]
            elif isinstance(x, ast.Assign) and any(
                    isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant)
                    and t.slice.value == "outcome" for t in x.targets):
                found.append(x.value)
            for e in found:
                out.update({word: path.stem for word in _words(e) if re.fullmatch(r"[a-z]+(_[a-z]+)*", word)})
    return out


def test_every_word_the_code_makes_has_a_meaning() -> None:
    made = _made()
    assert len(made) > 200  # the scan still finds them
    assert {word: at for word, at in made.items() if not R.known(word)} == {}


def test_every_recorded_result_has_a_meaning() -> None:
    pairs = [(row.split(": ")[0], word) for row in RECORDED.strip().splitlines()
             for word in row.split(": ")[1].split()]
    assert len(pairs) == 220
    for action, word in pairs:
        assert ActionResult.from_legacy(action, {"outcome": word}).cause is not ActionCause.UNKNOWN or (
            word in ("interrupted", "displaced")), (action, word)
        assert R.known(word), word


def test_no_word_stands_twice() -> None:
    assert sum(len(row) for row in R._ROWS) == len(R.words())


@pytest.mark.parametrize(("words", "allowed"), [
    (pilot.DONE, {ActionStatus.DONE, ActionStatus.NOTHING_TO_DO}),
    (pilot.CUT, {ActionStatus.INTERRUPTED}),
    (pilot.NO_WAY, {ActionStatus.IMPOSSIBLE, ActionStatus.FAILED}),
])
def test_the_pilots_own_sets_agree(words: frozenset[str], allowed: set[ActionStatus]) -> None:
    got = {word: ActionResult.from_legacy("go_to", {"outcome": word}).status for word in words}
    assert {word: status for word, status in got.items() if status not in allowed} == {}


@pytest.mark.parametrize(("action", "word", "status", "cause", "until"), [
    ("travel", "wrong_floor", ActionStatus.IMPOSSIBLE, ActionCause.NO_ROUTE, Until.ELSEWHERE),
    ("travel", "locked_door", ActionStatus.IMPOSSIBLE, ActionCause.LOCKED, Until.KEY),
    ("go_to", "hostile_near", ActionStatus.INTERRUPTED, ActionCause.ENEMY, Until.SAFE),
    ("go_to", "climbed", ActionStatus.DONE, ActionCause.NONE, None),
    ("travel", "timeout", ActionStatus.FAILED, ActionCause.TIME, Until.ELSEWHERE),
    ("attack", "timeout", ActionStatus.INTERRUPTED, ActionCause.TIME, None),
    ("press", None, ActionStatus.DONE, ActionCause.NOT_CHECKED, None),
    ("go_to", "a_new_word", ActionStatus.FAILED, ActionCause.UNKNOWN, None),
])
def test_meanings(action: str, word: str | None, status: ActionStatus, cause: ActionCause,
                  until: Until | None) -> None:
    got = ActionResult.from_legacy(action, {"outcome": word} if word else None)
    assert (got.status, got.cause, got.until) == (status, cause, until)
    assert (got.retry is Retry.WHEN) == (until is not None) and got.goal_met is None


def _obs(**kw: Any) -> dict[str, Any]:
    pack = [{"id": k, "count": n} for k, n in kw.pop("pack", {}).items()]
    return {"cell_id": "0x1", "pos": [0.0, 0.0, 0.0], "hp": 100.0, "top_menu": 0,
            "possessions": {"items": pack}, **kw}


def test_the_effect_is_what_the_game_shows() -> None:
    before = _obs(pack={"0000000F": 100, "0004E940": 6, "000229BB": 1}, active_quest="0x2",
                  active_quest_stage=10)
    after = _obs(pack={"0000000F": 60, "0004E940": 7}, pos=[3.0, 4.0, 0.0], hp=80.0, active_quest="0x2",
                 active_quest_stage=20, top_menu=1002)
    d = StateDelta.between(before, after)
    assert d.moved == 5.0 and d.hp == -20.0 and d.gold == -40 and d.menu == (0, 1002)
    assert d.items == {"000229BB": -1, "0004E940": 1} and d.quest == ("0x2", 10, 20)
    assert StateDelta.between(_obs(), _obs(cell_id="0x2", pos=[9.0, 9.0, 9.0])).cell == ("0x1", "0x2")
    assert not StateDelta.between(before, before) and not StateDelta.between(None, after)
    assert not StateDelta.between({"hp": 5.0}, _obs(pack={"0000000F": 9})).gold  # the pack was not told


def test_the_goal_is_met_when_the_game_says_so_and_not_the_word() -> None:
    def richer(before: Any, after: Any) -> bool:
        return StateDelta.between(before, after).gold > 0

    poor, rich = _obs(pack={"0000000F": 1}), _obs(pack={"0000000F": 9})
    assert ActionResult.from_legacy("sell", {"outcome": "done"}, poor, poor, richer).goal_met is False
    assert ActionResult.from_legacy("sell", {"outcome": "timeout"}, poor, rich, richer).goal_met is True
    assert ActionResult.from_legacy("sell", {"outcome": "done"}, None, rich, richer).goal_met is None


def test_a_retry_with_a_condition_names_it() -> None:
    with pytest.raises(ValueError, match="until"):
        ActionResult(ActionStatus.FAILED, retry=Retry.WHEN)
    with pytest.raises(ValueError, match="until"):
        ActionResult(ActionStatus.FAILED, retry=Retry.NOW, until=Until.KEY)


def test_a_way_through_a_known_door_is_no_failed_step():
    word = {"outcome": "wrong_floor"}
    assert R.meaning("travel", word)[0] is ActionStatus.IMPOSSIBLE
    assert R.meaning("travel", {**word, "via_ref": "00000040"})[:3] == (
        ActionStatus.INTERRUPTED, ActionCause.NO_ROUTE, Retry.NOW)
    assert R.meaning("travel", {"outcome": "arrived", "via_ref": "00000040"})[0] is ActionStatus.DONE
