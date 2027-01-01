"""What came of an action, in types (`ActionResult`) instead of a word that every reader sorts for itself.

The skills still end with an outcome word. `ActionResult.from_legacy` is the one place that knows what each
of them means. A new word belongs into `_ROWS`, and nowhere else. A skill that says by itself what it did
needs no word: it builds its `ActionResult`.

`goal_met` is only ever told by a look at the game (`goal`, from the observations before and after). None:
nobody looked. A word is no proof: a loot that ends `done` may have taken nothing.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

GOLD = 0x0000000F
SOME = 0.5  # health or magicka: less is the game's own slow healing between two looks


class ActionStatus(StrEnum):
    DONE = "done"
    NOTHING_TO_DO = "nothing_to_do"  # it is so already, or there is nothing of it here
    IMPOSSIBLE = "impossible"  # not from here, or not in this state: the same try ends the same way
    INTERRUPTED = "interrupted"  # something else came first. The step still stands
    FAILED = "failed"  # tried, and it did not come about


class ActionCause(StrEnum):
    NONE = "none"
    ALREADY = "already"
    BAD_REQUEST = "bad_request"  # the action does not fit what is on the screen, or names nothing
    BURDEN = "burden"
    CELL_CHANGED = "cell_changed"
    CHOICE = "choice"  # somebody waits for an answer
    ENEMY = "enemy"
    FRIEND = "friend"  # one of her own is in need, or in the way
    HAZARD = "hazard"  # lava, water, a trap, a fall
    HURT = "hurt"
    LEARNED_OUT = "learned_out"  # practice gives nothing more
    LOCKED = "locked"
    MENU = "menu"  # the menu is another one than expected, or did not do as told
    MISSING = "missing"  # an item, a spell, a person or money she does not have
    NO_ROUTE = "no_route"
    NOT_CHECKED = "not_checked"  # carried out, and no word on what it did
    OUT_OF_REACH = "out_of_reach"
    PLAN_CHANGED = "plan_changed"
    REFUSED = "refused"  # the game, a person or a rule of the harness said no
    SHUT = "shut"  # a gate or door that is closed, not locked
    TARGET_GONE = "target_gone"
    TIME = "time"
    TOO_STRONG = "too_strong"
    UNCONFIRMED = "unconfirmed"  # done as far as we know, and the game does not show it
    UNKNOWN = "unknown"


class Retry(StrEnum):
    """When the same action is worth another try. `WHEN` waits for `ActionResult.until`."""

    NEVER = "never"
    WHEN = "when"
    NOW = "now"


class Until(StrEnum):
    """What has to change first."""

    KEY = "key"  # a key, a lockpick, or somebody who opens
    OPEN = "open"
    ELSEWHERE = "elsewhere"  # she stands somewhere else
    SAFE = "safe"
    HEALED = "healed"
    STRONGER = "stronger"
    SUPPLIED = "supplied"  # the item, spell, money or room in the pack that was missing
    MENU = "menu"  # the right menu, or none
    LATER = "later"  # time passes, or they change their mind


@dataclass(frozen=True, slots=True)
class StateDelta:
    """What changed in the game between two observations."""

    moved: float | None = None  # units, within one cell
    cell: tuple[str, str] | None = None
    hp: float = 0.0
    mp: float = 0.0
    gold: int = 0
    items: Mapping[str, int] = field(default_factory=dict)  # by form, without gold
    quest: tuple[str, int, int] | None = None  # the active one: its form, stage before and after
    menu: tuple[int, int] | None = None

    def __bool__(self) -> bool:
        return bool(self.moved or self.cell or self.hp or self.mp or self.gold or self.items or self.quest
                    or self.menu)

    @classmethod
    def between(cls, before: Mapping[str, Any] | None, after: Mapping[str, Any] | None) -> StateDelta:
        """From two raw observations. What one of them does not tell counts as unchanged."""
        if not before or not after:
            return cls()
        cells = tuple(str(o.get("cell_id") or "") for o in (before, after))
        cell = (cells[0], cells[1]) if all(cells) and cells[0] != cells[1] else None
        moved = None
        if cell is None and before.get("pos") and after.get("pos"):
            moved = round(math.dist(before["pos"], after["pos"]), 1)
        had, has = _counts(before), _counts(after)
        items = {} if had is None or has is None else {
            f"{form:08X}": has.get(form, 0) - had.get(form, 0)
            for form in sorted({*had, *has}) if has.get(form, 0) != had.get(form, 0)}
        quest, stages = after.get("active_quest"), [o.get("active_quest_stage") for o in (before, after)]
        forward = (quest and quest == before.get("active_quest") and stages[0] != stages[1]
                   and all(isinstance(s, int) for s in stages))
        menus = [int(o.get("top_menu") or 0) for o in (before, after)]
        return cls(moved=moved, cell=cell, hp=_change(before, after, "hp"), mp=_change(before, after, "mp"),
                   gold=items.pop(f"{GOLD:08X}", 0), items=items,
                   quest=(str(quest), int(stages[0]), int(stages[1])) if forward else None,
                   menu=(menus[0], menus[1]) if menus[0] != menus[1] else None)


def _change(before: Mapping[str, Any], after: Mapping[str, Any], key: str) -> float:
    a, b = before.get(key), after.get(key)
    if not isinstance(a, int | float) or not isinstance(b, int | float) or abs(b - a) < SOME:
        return 0.0
    return round(float(b - a), 1)


def _counts(obs: Mapping[str, Any]) -> dict[int, int] | None:
    rows = (obs.get("possessions") or {}).get("items")
    if rows is None:
        return None
    out: dict[int, int] = {}
    for row in rows:
        form = int(str(row["id"]), 16)
        out[form] = out.get(form, 0) + int(row.get("count") or 0)
    return out


_S, _C, _U = ActionStatus, ActionCause, Until
_Meaning = tuple[ActionStatus, ActionCause, Retry, Until | None]


def _means(status: ActionStatus, cause: ActionCause, again: Retry | Until, words: str) -> dict[str, _Meaning]:
    retry, until = (Retry.WHEN, again) if isinstance(again, Until) else (again, None)
    return {word: (status, cause, retry, until) for word in words.split()}


_ROWS = (
    # done
    _means(_S.DONE, _C.NONE, Retry.NEVER, """
        accepted advanced arrived at_door bought carried cast climbed clicked closed complete completed
        crossed deposited done drunk effect_active escaped followed found focus_set foe_gone gained
        healed heard_reply killed kited landed let_in level_earned lightened loaded location_clicked
        looked looted menu_closed name_verified opened other_killed past planned protected pulled quiet
        ran reached read restored rested retreated scrolled searched seated set shown snapped sold
        surfaced toggled topics travelled trusted verified view waited withdrawn worn wait_over"""),
    _means(_S.DONE, _C.TIME, Retry.NEVER, "time_limit"),
    _means(_S.DONE, _C.PLAN_CHANGED, Retry.NEVER, "instruction_changed"),  # what she waited for
    _means(_S.DONE, _C.UNCONFIRMED, Retry.NEVER, "bind_sent"),
    # nothing to do
    _means(_S.NOTHING_TO_DO, _C.ALREADY, Retry.NEVER, """
        already_active already_dead already_here already_on_path already_searched breathing clear
        hp_full known mp_full no_eligible_gear not_needed not_over_encumbered not_underwater nothing_new
        nothing_to_heal pending_checkpoint repeated_line says_the_same"""),
    _means(_S.NOTHING_TO_DO, _C.MISSING, Retry.NEVER, """
        found_nothing no_batch no_plants none_left nothing_here nothing_to_enchant nothing_to_sell
        nothing_to_store nothing_used"""),
    _means(_S.NOTHING_TO_DO, _C.LEARNED_OUT, Retry.NEVER, """
        level_full level_over nothing_to_train practice_over too_slow"""),
    _means(_S.NOTHING_TO_DO, _C.ALREADY, _U.LATER, "stationary"),  # she stands beside a leader who stands
    _means(_S.NOTHING_TO_DO, _C.CHOICE, Retry.NEVER, "greeting_only no_topics"),
    # impossible as things are
    _means(_S.IMPOSSIBLE, _C.NO_ROUTE, _U.ELSEWHERE, """
        arrived_no_target ceiling ground_hurts ground_outside ground_too_far ground_unreachable no_hold
        no_path no_pathgrid no_route no_safe_route no_trail no_way node_on_other_floor
        not_reachable_here same_blocked_route wrong_floor"""),
    _means(_S.IMPOSSIBLE, _C.OUT_OF_REACH, _U.ELSEWHERE, """
        blocked_view lift_away not_reached out_of_reach plant_given_up target_given_up unreachable"""),
    _means(_S.IMPOSSIBLE, _C.LOCKED, _U.KEY, "escape_locked locked locked_door"),
    _means(_S.IMPOSSIBLE, _C.SHUT, _U.OPEN, "closed_door door_shut gate_refused held_door shut shut_gate"),
    _means(_S.IMPOSSIBLE, _C.TOO_STRONG, _U.STRONGER, "hits_too_hard hopeless"),
    _means(_S.IMPOSSIBLE, _C.BURDEN, _U.SUPPLIED, "no_room over_encumbered still_over_encumbered"),
    _means(_S.IMPOSSIBLE, _C.MISSING, _U.SUPPLIED, """
        dear empty hammer_unavailable hammers_depleted hammers_kept low_magicka merchant_has_no_gold
        no_confirmed_spell no_hammers no_heal no_mortar no_shield not_carried not_enough no_effect"""),
    _means(_S.IMPOSSIBLE, _C.MISSING, _U.LATER, """
        no_free_seat no_partner no_shop no_show no_smith not_for_sale not_in_saved_log"""),
    _means(_S.IMPOSSIBLE, _C.REFUSED, _U.LATER, """
        cannot_create console_not_allowed kept recharging refused refused_by_game refused_peace silenced
        unavailable unsuitable_leader visit_on_foot wait_blocked"""),
    _means(_S.IMPOSSIBLE, _C.FRIEND, _U.LATER, "people_near"),
    _means(_S.IMPOSSIBLE, _C.BAD_REQUEST, Retry.NEVER, """
        absent ambiguous goals_are_tracked invalid_goal no_change no_match no_option not_in_game
        not_inventory not_listed outside_list recheck_list"""),
    _means(_S.IMPOSSIBLE, _C.MENU, _U.MENU, """
        console_not_opened magic_menu_required map_unavailable name_not_ready no_button no_conversation
        no_cursor no_list no_name_field no_slider open_world_map wrong_container"""),
    # something else came first
    _means(_S.INTERRUPTED, _C.ENEMY, _U.SAFE, """
        attacked danger enemies_near escape_aborted escape_reassess exchange_reversed hostile_near
        kited_away outnumbered pull_alone second_foe under_attack under_fire unsafe"""),
    _means(_S.INTERRUPTED, _C.HURT, _U.HEALED, "health_low hp_drop hp_low hurt low_hp"),
    _means(_S.INTERRUPTED, _C.HAZARD, _U.SAFE, """
        entered_liquid fell hazard_near in_lava in_water low_breath"""),
    _means(_S.INTERRUPTED, _C.FRIEND, _U.SAFE, "companion_attacked friend_hit"),
    _means(_S.INTERRUPTED, _C.MENU, _U.MENU, "menu_changed menu_opened selection_changed selected_instead"),
    _means(_S.INTERRUPTED, _C.CELL_CHANGED, Retry.NOW, "cell_changed"),
    _means(_S.INTERRUPTED, _C.CHOICE, _U.MENU, "choice"),
    _means(_S.INTERRUPTED, _C.PLAN_CHANGED, Retry.NEVER, "quest_moved_on"),
    _means(_S.INTERRUPTED, _C.TARGET_GONE, _U.LATER, """
        foe_keeps_away gone left lost lost_sight marker_gone target_changed"""),
    _means(_S.INTERRUPTED, _C.TIME, Retry.NOW, """
        action_limit cast_limit cut_short lift_waited_for max_lines pan_limit partial walking_to_ground"""),
    _means(_S.INTERRUPTED, _C.MISSING, _U.SUPPLIED, "disarmed weapon_broke"),
    _means(_S.INTERRUPTED, _C.UNKNOWN, Retry.NOW, "displaced interrupted invalid_sample realigned"),
    # it did not come about
    _means(_S.FAILED, _C.NO_ROUTE, _U.ELSEWHERE, """
        blocked escape_door_failed motion_blocked pull_door_failed stuck"""),
    _means(_S.FAILED, _C.TIME, _U.ELSEWHERE, "timeout"),
    _means(_S.FAILED, _C.MISSING, _U.SUPPLIED, "hit missed"),  # the one arrow is shot
    _means(_S.FAILED, _C.OUT_OF_REACH, _U.ELSEWHERE, "in_their_sight no_hit no_shot"),
    _means(_S.FAILED, _C.MENU, Retry.NOW, """
        console_still_open enchanting_failed gem_not_opened menu_stays mortar_not_opened not_chosen
        not_named pan_blocked"""),
    _means(_S.FAILED, _C.UNCONFIRMED, Retry.NOW, """
        attempted cast_failed cast_unconfirmed condition_unconfirmed effects_unknown inconclusive
        mixture_failed name_unconfirmed no_gain no_input no_progress not_bought not_drunk not_put_on
        not_held nothing_made slipped too_late travel_unconfirmed unconfirmed unconfirmed_aim
        unconfirmed_hostile unconfirmed_spell unknown wait_unconfirmed"""),
)
_MEANING: dict[str, _Meaning] = {word: meaning for row in _ROWS for word, meaning in row.items()}
_UNKNOWN: _Meaning = (_S.FAILED, _C.UNKNOWN, Retry.NOW, None)
# Words that mean something else after this action.
_AFTER: dict[tuple[str, str], _Meaning] = {
    ("attack", "timeout"): (_S.INTERRUPTED, _C.TIME, Retry.NOW, None),  # the foe still stands: go on
    ("ask", "already_dead"): (_S.IMPOSSIBLE, _C.TARGET_GONE, Retry.NEVER, None),
    ("ask", "opened"): (_S.DONE, _C.NONE, Retry.NEVER, None),  # the counter of a service, by its name
}


@dataclass(frozen=True, slots=True)
class ActionResult:
    status: ActionStatus
    cause: ActionCause = ActionCause.NONE
    effect: StateDelta = field(default_factory=StateDelta)
    goal_met: bool | None = None
    retry: Retry = Retry.NEVER
    until: Until | None = None
    detail: Mapping[str, Any] = field(default_factory=dict)  # for the log and the planner only

    def __post_init__(self) -> None:
        if (self.retry is Retry.WHEN) != (self.until is not None):
            raise ValueError("`until` belongs to Retry.WHEN, and only to it")

    @classmethod
    def from_legacy(cls, action: str, result: Mapping[str, Any] | None,
                    before: Mapping[str, Any] | None = None, after: Mapping[str, Any] | None = None,
                    goal: Callable[[Mapping[str, Any], Mapping[str, Any]], bool] | None = None,
                    ) -> ActionResult:
        """The meaning of a skill's result with an outcome word in it. `goal` looks whether the step is
        reached. A word that nobody has entered in the table is FAILED for an UNKNOWN cause."""
        detail = dict(result or {})
        status, cause, retry, until = meaning(action, detail)
        met = goal(before, after) if goal is not None and before and after else None
        return cls(status, cause, StateDelta.between(before, after), met, retry, until, detail)


def meaning(action: str, result: Mapping[str, Any]) -> _Meaning:
    word = result.get("outcome")
    if not word:
        if result.get("ingredient") == "no_observed_gain":
            return _S.FAILED, _C.UNCONFIRMED, Retry.NOW, None
        return _S.DONE, _C.NOT_CHECKED, Retry.NEVER, None  # a key pressed, a thing activated
    word = str(word).replace(" ", "_")
    if result.get("via_ref") and _MEANING.get(word, _UNKNOWN)[1] is _C.NO_ROUTE:
        # No walk leads there, but the door that does is known. In the guild tower of Chorrol that was called
        # a failure three steps before the character stood there, and a new plan led to Anvil.
        return _S.INTERRUPTED, _C.NO_ROUTE, Retry.NOW, None
    return _AFTER.get((action, word)) or _MEANING.get(word) or _UNKNOWN


def known(word: str) -> bool:
    return word.replace(" ", "_") in _MEANING


def words() -> frozenset[str]:
    return frozenset(_MEANING)
