"""The one way to a row of an open list, and the one way to do something with it.

`rows` and `pages` scroll. `transact` clicks: it asks `MenuTransactions` whether the right menu is open, and
counts nothing as done but what the pack shows afterwards.

A `run` is whatever clicks for her: `Clicks`, or what is built on it.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterator
from typing import Any

from vibqa.play.results import ActionCause, ActionResult, ActionStatus, Retry
from vibqa.play.state import ItemRecord, StackView, WorldSnapshot
from vibqa.play.ui.transactions import MenuTransactions

UP, DOWN = "Scroll up", "Scroll down"
MOVED = ("clicked", "scrolled")
GOLD = "0000000F"
LOOKS = 40  # at one list: 84 rows are 21 pages
TRIES = 3  # clicks on one row: at the edge of the list the first may only scroll
ANSWERS = 4  # questions after one click: how many, for how much, and a notice
ALL = ("All items tab", "All magic tab")  # it has no button while it is open
AGAIN = ("scrolled", "recheck_list")  # what a click on a row can do instead
TRADES = ("sell", "buy", "store", "take")
_LOAD = re.compile(r"\bload(ing)?\b", re.IGNORECASE)
Row = dict[str, Any]
Test = Callable[[str], bool]


class Clicks:
    """Her hand in the menus, with what each move of it cost. `name`: what the steps are called."""

    def __init__(self, session: Any, name: str = "menu"):
        self.s, self.name = session, name
        self.steps = self.frames = 0
        self.notices: list[str] = []

    def _spent(self, out: Row) -> str:
        self.steps += out["steps"]
        self.frames += out["frames"]
        return out["outcome"]

    def press(self, key: str) -> None:
        from vibqa.play import protocol

        turn = protocol.compile_action({"type": "press", "key": key}, self.s.seq)
        self._spent({"steps": 1, "outcome": "", "frames": int(
            self.s.step(turn, f"{self.name}_{key}").get("frames_run", 0))})

    def menu(self) -> Row:
        from vibqa.play import care, v3

        shown = v3.menu_of(self.s.cur, width=self.s.opt.width, height=self.s.opt.height, clean=True) or {}
        if shown:
            care.annotate(shown, self.s.magic)
        return shown

    def pick(self, i: int) -> str:
        from vibqa.play import skills

        return self._spent(skills.menu_select(self.s, i))

    def bring_up(self, wanted: Any, below: bool = False) -> str:
        """`skills.bring_up`: "shown", "absent" from this list, or "unknown"."""
        from vibqa.play import skills

        return self._spent(skills.bring_up(self.s, wanted, below=below))

    def past(self, menu: Row) -> bool:
        """Click away a notice: one with one answer, or of a quest that has moved on. The game puts it over
        the mortar and the counter when a skill reaches its next rank: rt_life_51 stopped brewing for it, and
        clicked ten times by hand."""
        from vibqa.play import belongings, onward

        choices = menu.get("options") or ()
        if notice := onward._notice({"menu": menu}):
            self.notices.append(notice)
            return self.pick(0) == "clicked"
        if len(choices) != 1 or menu.get("kind") not in belongings.NOTICES:
            return False
        self.notices.append(" ".join(map(str, menu.get("text") or ())))
        return self.pick(choices[0]["i"]) == "clicked"

    def close(self) -> bool:
        if self.menu().get("kind") in ("inventory", "magic"):
            self.press("tab")
        return self.s.cur.get("mode") == 1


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
        # A row half hidden at the edge is not in view yet: a click there only scrolls
        ready = found and not any(o.get("_clipped") or o.get("_scroll_px") for o in found)
        copies = sum(test(name) for _, name in menu.get("_rows") or ())
        if found and (whole or ready and len(found) >= copies):
            return found
        there = run.bring_up(test)
        if there == "shown":
            if whole:
                return found
            whole = True
            continue
        menu = run.menu()
        if there == "absent" and option(menu, *ALL) is None:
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
            if row is None or click(run, row["i"], drop=verb == "drop") not in AGAIN:
                break
            row = which(rows(run, kind, name), verb, stack, record)
        answer(run, verb, name, count)
        step = deal.settle(session.cur, before, WorldSnapshot.from_obs(session.cur), record=record)
    if step.kind == "cancel":
        run.close()
    return step.result or ActionResult(ActionStatus.FAILED, ActionCause.MENU, goal_met=False)


def obtain(run: Any, verb: str, row: Row, count: int = 1, *, say: str | None = None) -> ActionResult:
    """Buy, take or use one row. The menu shows no form, so what comes into the pack or leaves it tells what
    it was. `say`: her answer to a question of the game's own."""
    session, sign = run.s, -1 if verb == "use" else 1
    before = WorldSnapshot.from_obs(session.cur)
    if MenuTransactions(verb, "1").open_tab(session.cur).kind != "ready":
        run.close()
        return ActionResult(ActionStatus.INTERRUPTED, ActionCause.MENU, goal_met=False)
    if click(run, row["i"]) in AGAIN:
        return ActionResult(ActionStatus.FAILED, ActionCause.MENU, goal_met=False, retry=Retry.NOW)
    answer(run, verb, str(row.get("label")), count, say)
    after = WorldSnapshot.from_obs(session.cur)
    moved = Counter()
    for snapshot, way in ((after, sign), (before, -sign)):
        for s in snapshot.stacks or ():
            moved[s.form] += way * s.count
    form, got = next(((f, n) for f, n in moved.items() if n > 0 and f != GOLD), ("1", 1))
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


def choose(run: Any, name: str, fits: Callable[[Row], bool]) -> ActionResult:
    """Make this spell or power in the open magic menu the one that the cast key casts. The game tells which
    one that is, and only its word counts."""
    session = run.s

    def chosen(row: Row | None) -> bool:
        told = (session.cur.get("possessions") or {}).get("selected_spell")
        describe = getattr(getattr(session, "magic", None), "describe", None)
        if told and describe and (known := (describe(told) or {}).get("name")):
            return known == name
        return bool(row and row.get("equipped"))

    row = None
    for _ in range(2 * TRIES):
        row = next((r for r in rows(run, "magic", name, tab=ALL[1]) if fits(r)), None)
        if row is None or row.get("equipped") or run.pick(row["i"]) not in (*MOVED, *AGAIN):
            break
    if row is None:
        return ActionResult(ActionStatus.FAILED, ActionCause.MISSING, goal_met=False)
    met = chosen(row)
    return ActionResult(ActionStatus.DONE if met else ActionStatus.FAILED,
                        ActionCause.NONE if met else ActionCause.UNCONFIRMED, goal_met=met)


def _health(row: Row) -> float:
    return (row.get("stats") or {}).get("condition") or 0.0


def _turn(run: Any, name: str, tab: str, pick: Callable[[list[Row]], Row], on: bool) -> bool:
    """Put this copy on or take it off, by the mark on its own row: two copies have one name."""
    for left in reversed(range(TRIES + 1)):
        row = pick(rows(run, "inventory", name, tab=tab) or [{}])
        if not row or bool(row.get("equipped")) == on:
            return bool(row)
        if not left or run.pick(row["i"]) not in (*MOVED, *AGAIN):
            break
        run.read_message()
    return False


def exchange(run: Any, name: str, tab: str) -> bool | None:
    """Put the best copy of a worn piece on in place of it. Whether it is on; None: no better copy is there.

    The game refuses a piece whose enchantment works on her already, and that of the worn copy does. So the
    worn one comes off first. Refused all the same, it goes back on."""
    alike = rows(run, "inventory", name, tab=tab)
    worn = next((o for o in alike if o.get("equipped")), None)
    if worn is None or max(map(_health, alike)) <= _health(worn):
        return None

    def old(found: list[Row]) -> Row:
        return min(found, key=lambda o: abs(_health(o) - _health(worn)))

    def best(found: list[Row]) -> Row:
        return max(found, key=_health)

    if _turn(run, name, tab, old, on=False) and _turn(run, name, tab, best, on=True):
        return True
    _turn(run, name, tab, old, on=True)
    return False


def answer(run: Any, verb: str, name: str, count: int, say: str | None = None) -> bool:
    """What the game asks after a click: how many, and whether for this price. Yes only to its own question,
    and never to one about loading a game. `say`: her answer to another one, as to a poison for her blade."""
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
        elif say and not _LOAD.search(text) and menu.get("kind") == "message" and (
                option(menu, say) is not None):
            at = option(menu, say)
        elif not _LOAD.search(text) and run.past(menu):
            continue
        elif menu.get("kind") == "message":
            at = option(menu, "no") if _LOAD.search(text) else option(menu, "no", "ok")
        else:
            return True
        if at is None or run.pick(at) not in MOVED:
            return False
    return run.menu().get("kind") not in ("quantity", "message")
