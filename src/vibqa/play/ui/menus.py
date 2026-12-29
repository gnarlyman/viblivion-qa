"""The one way to a row of an open list, and the one way to do something with it.

`rows` and `pages` scroll. `transact` clicks: it asks `MenuTransactions` whether the right menu is open, and
counts nothing as done but what the pack shows afterwards.

A `run` is whatever clicks for her: it has `s` (the session), `menu()`, `pick(i)` and `bring_up(test)`.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterator
from typing import Any

from vibqa.play.results import ActionCause, ActionResult, ActionStatus
from vibqa.play.state import ItemRecord, StackView, WorldSnapshot
from vibqa.play.ui.transactions import MenuTransactions

UP, DOWN = "Scroll up", "Scroll down"
MOVED = ("clicked", "scrolled")
GOLD = "0000000F"
LOOKS = 40  # at one list: 84 rows are 21 pages
TRIES = 3  # clicks on one row: at the edge of the list the first may only scroll
ANSWERS = 4  # questions after one click: how many, for how much, and a notice
ALL = "All items tab"  # it has no button while it is open
TRADES = ("sell", "buy", "store", "take")
_LOAD = re.compile(r"\bload(ing)?\b", re.IGNORECASE)
Row = dict[str, Any]
Test = Callable[[str], bool]


def option(menu: Row, *labels: str) -> int | None:
    """The first of these buttons that the menu has."""
    low = {str(o.get("label")).casefold(): o["i"] for o in reversed(menu.get("options") or ())}
    return next((low[label.casefold()] for label in labels if label.casefold() in low), None)


def _named(wanted: str | set[str] | Test) -> Test:
    if callable(wanted):
        return wanted
    names = {wanted} if isinstance(wanted, str) else wanted
    return lambda name: name in names


def rows(run: Any, kind: str, wanted: str | set[str] | Test, *, tab: str = "") -> list[Row]:
    """What is `wanted` of the open list, in view and with all its copies. [] when the list has none, or when
    another menu is open. `tab`: where to look when the list that is open does not have it.

    The shim tells the whole list, so one turn of the wheel brings the row up. An older one tells of the rows
    in view alone: then page by page down, and up again, for a list opens where it was left."""
    test, looked, whole = _named(wanted), not tab, False
    ways, seen = [DOWN, UP], set()
    for _ in range(LOOKS):
        menu = run.menu()
        if menu.get("kind") != kind:
            return []
        found = [o for o in menu.get("options") or ()
                 if not o.get("_scroll_only") and test(str(o.get("label")))]
        if found and (whole or len(found) >= sum(test(name) for _, name in menu.get("_rows") or ())):
            return found
        there = run.bring_up(test)
        if there == "shown":
            if whole:
                return found
            whole = True
            continue
        menu = run.menu()
        if there == "absent" and option(menu, ALL) is None:
            return found
        if not looked:
            looked = True
            if (at := option(menu, tab)) is not None and run.pick(at) in MOVED:
                continue
        if found or there == "absent":
            return found
        if not seen and option(menu, UP) is None:
            ways = ways[:1]  # at the top: the way down shows all of it
        view = ways[0], tuple(o.get("label") for o in menu.get("options") or ())
        at = None if view in seen else option(menu, ways[0])
        seen.add(view)
        if at is None or run.pick(at) not in MOVED:
            ways.pop(0)
            if not ways:
                return []
    return []


def to_top(run: Any, kind: str) -> None:
    for _ in range(LOOKS):
        menu = run.menu()
        if menu.get("kind") != kind or run.bring_up(lambda _: True) in ("shown", "absent"):
            return
        if (at := option(menu, UP)) is None or run.pick(at) not in MOVED:
            return


def pages(run: Any, kind: str) -> Iterator[Row]:
    """The open list, from what is in view to its end: for whoever needs the figures beside each name."""
    seen = set()
    for _ in range(LOOKS):
        menu = run.menu()
        view = tuple((o.get("label"), str(o.get("stats"))) for o in menu.get("options") or ())
        if menu.get("kind") != kind or view in seen:
            return
        seen.add(view)
        yield menu
        at = option(run.menu(), DOWN)
        if at is None or run.pick(at) not in MOVED:
            return


def which(alike: list[Row], verb: str, stack: StackView | None = None,
          record: ItemRecord | None = None) -> Row | None:
    """The row of this very stack among those with its name, by condition and count."""
    alike = [o for o in alike if verb in ("unequip", "repair") or not o.get("equipped")]
    if stack is None or len(alike) < 2:
        return alike[0] if alike else None
    top = record.max_health if record else 0
    health = 100.0 if stack.health is None or not top else 100 * stack.health / top

    def far(row: Row) -> tuple[bool, float]:
        stats = row.get("stats") or {}
        return (stats.get("count") or 1) != stack.count, abs((stats.get("condition") or 0.0) - health)

    return min(alike, key=far)


def transact(run: Any, verb: str, stack: StackView, name: str, count: int = 1, *,
             record: ItemRecord | None = None, tab: str = "", row: Row | None = None) -> ActionResult:
    """Do one thing with one stack in the menu that is open for it. `effect.items` tells what has moved, also
    when that is not all that was asked for."""
    session = run.s
    kind = "container" if verb in TRADES else "inventory"
    row = row or which(rows(run, kind, name, tab=tab), verb, stack, record)
    if row is None:
        return ActionResult(ActionStatus.FAILED, ActionCause.MISSING, goal_met=False)
    deal = MenuTransactions(verb, stack.form, stack.index, count, name, list_index=row.get("_place"))
    before = WorldSnapshot.from_obs(session.cur)
    step = deal.open_tab(session.cur)
    if step.kind == "ready":
        for _ in range(TRIES):
            if row is None or click(run, row["i"], drop=verb == "drop") not in ("scrolled", "recheck_list"):
                break
            row = which(rows(run, kind, name), verb, stack, record)
        answer(run, verb, name, count)
        step = deal.settle(session.cur, before, WorldSnapshot.from_obs(session.cur), record=record)
    if step.kind == "cancel":
        run.close()
    return step.result or ActionResult(ActionStatus.FAILED, ActionCause.MENU, goal_met=False)


def obtain(run: Any, verb: str, row: Row, count: int = 1) -> ActionResult:
    """Buy or take one row. The menu shows no form, so what comes into the pack tells what it was."""
    session = run.s
    before = WorldSnapshot.from_obs(session.cur)
    if MenuTransactions(verb, "1").open_tab(session.cur).kind != "ready":
        run.close()
        return ActionResult(ActionStatus.INTERRUPTED, ActionCause.MENU, goal_met=False)
    click(run, row["i"])
    answer(run, verb, str(row.get("label")), count)
    after = WorldSnapshot.from_obs(session.cur)
    had = Counter()
    for s in before.stacks or ():
        had[s.form] += s.count
    now = Counter()
    for s in after.stacks or ():
        now[s.form] += s.count
    form, got = next(((f, n - had[f]) for f, n in now.items() if n > had[f] and f != GOLD), ("1", 1))
    step = MenuTransactions(verb, form, count=got).settle(session.cur, before, after)
    if step.kind == "cancel":
        run.close()
    return step.result


def click(run: Any, i: int, *, drop: bool = False) -> str:
    if not drop:
        return run.pick(i)
    from vibqa.play import skills

    out = skills.menu_select(run.s, i, drop=True)
    run.steps, run.frames = run.steps + out["steps"], run.frames + out["frames"]
    return out["outcome"]


def answer(run: Any, verb: str, name: str, count: int) -> bool:
    """What the game asks after a click: how many, and whether for this price. Yes only to its own question,
    and never to one about loading a game."""
    from vibqa.play import skills

    for _ in range(ANSWERS):
        menu = run.menu()
        text = " ".join(map(str, menu.get("text") or ()))
        if menu.get("kind") == "quantity":
            most = next((int(t) for t in menu.get("text") or () if str(t).isdigit()), count)
            said = "ok"
            if count < most:  # it opens with the whole stack chosen
                out = skills.set_quantity(run.s, count)
                run.steps, run.frames = run.steps + out["steps"], run.frames + out["frames"]
                said = "ok" if out["outcome"] == "set" else "cancel"
            at = option(run.menu(), said)
        elif menu.get("kind") == "message" and text.casefold().startswith(f"{verb} ") and name in text:
            at = option(menu, "yes")
        elif not _LOAD.search(text) and run.past(menu):
            continue
        elif menu.get("kind") == "message":
            at = option(menu, "no") if _LOAD.search(text) else option(menu, "no", "ok")
        else:
            return True
        if at is None or run.pick(at) not in MOVED:
            return False
    return run.menu().get("kind") not in ("quantity", "message")
