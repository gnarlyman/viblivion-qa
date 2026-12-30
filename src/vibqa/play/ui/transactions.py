"""Plan one menu input per observation. Only a subsequent inventory delta can finish an action."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from vibqa.play.results import ActionCause, ActionResult, ActionStatus, Retry, StateDelta
from vibqa.play.state import ItemRecord, StackView, WorldSnapshot

_INVENTORY, _CONTAINER = 1002, 1008
_BIG_FOUR = 1  # `top_menu` while one of the four pages of her own menu is open
_MENUS = {
    "equip": _INVENTORY,
    "unequip": _INVENTORY,
    "use": _INVENTORY,
    "drop": _INVENTORY,
    "sell": _CONTAINER,
    "buy": _CONTAINER,
    "store": _CONTAINER,
    "take": _CONTAINER,
    "repair": 1035,
    "recharge": 1049,
}
_GOLD = "0000000F"
_LOAD = re.compile(r"\bload(?:ing)?\b|load[_ ]?(?:game|menu|confirm)", re.I)
Observation = Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class Search:
    """Carry only this cursor to the next observation of the same transaction."""

    pages: tuple[tuple, ...] = ()
    direction: int = 0
    stalls: int = 0
    opens: int = 0


@dataclass(frozen=True, slots=True)
class MenuStep:
    kind: str
    tile: int | None = None
    direction: int = 0
    search: Search = Search()
    result: ActionResult | None = None
    count: int = 1


def _cancel() -> MenuStep:
    # A cancel intent only. Never select a default button, even on a one-button message.
    return MenuStep(
        "cancel",
        result=ActionResult(ActionStatus.INTERRUPTED, ActionCause.MENU, goal_met=False, retry=Retry.NOW),
    )


def _stop(cause: ActionCause) -> MenuStep:
    return MenuStep("stop", result=ActionResult(ActionStatus.FAILED, cause, goal_met=False))


def _visible(obs):
    return [t for t in obs.get("menu_tiles") or () if t.get("v", True)]


def screen(obs: Observation) -> int | None:
    """The menu in front. Only the class tells her four own pages apart."""
    top = obs.get("top_menu")
    return obs["menu_class"] if top == _BIG_FOUR and obs.get("menu_class") else top


def _hijacked(obs: Observation, expected: int, *, allow_closed=False) -> bool:
    top = screen(obs)
    if top != expected and not (allow_closed and top == 0):
        return True
    if top == 0 and obs.get("mode") == 2:
        return True
    if obs.get("menu_class") not in (None, 0, top) or obs.get("modal") or obs.get("load_confirm"):
        return True
    return any(
        _LOAD.search(str(t.get("n", "")))
        or t.get("n") in ("message_text", "prompt", "confirm")
        or _LOAD.search(str(t.get("s", "")))
        for t in _visible(obs)
        if not str(t.get("n")).endswith("_item_name")  # a scroll is called "Lighten Load"
    )


def _rows(obs):
    """Read row containers and their child labels, excluding off-pane previews and footer controls."""
    tiles = _visible(obs)
    labels = {t.get("p"): t.get("s") for t in tiles if str(t.get("n")).endswith("_item_name")}
    top, bottom = 0, float("inf")
    for t in tiles:
        name = str(t.get("n"))
        if name.endswith("_scroll_bar") and "y" in t and t.get("h", 0) > 0:
            top = t["y"]
            bottom = min(bottom, top + t["h"])
        if name.endswith(("_encumberance_text", "_money_text", "_tab")) and "y" in t:
            bottom = min(bottom, t["y"])
    if len(tiles) >= 160 and bottom == float("inf"):
        return
    for t in tiles:
        if t.get("li", -1) < 0 or not t.get("tg") or "i" not in t:
            continue
        center = t.get("y", 0) + t.get("h", 0) / 2
        if not top <= center < bottom:
            continue
        label = labels.get(t["i"]) or t.get("s") or str(t.get("n", "")).replace("_", " ")
        yield t, str(label).strip().casefold()


@dataclass(frozen=True, slots=True)
class MenuTransactions:
    """One immutable request. The caller owns input execution and supplies fresh observations.

    list_index is the menu's logical row, distinct from the per-form inventory stack index.
    Old tiles lack form IDs. For those, require a caller-resolved logical row and its label.
    """

    verb: str
    form_id: str
    stack_index: int = 0
    count: int = 1
    label: str = ""
    list_index: int | None = None
    tab: int | None = None
    max_pages: int = 32
    max_stalls: int = 2

    def __post_init__(self):
        if self.verb not in _MENUS or not re.fullmatch(r"(?:0[xX])?[a-fA-F0-9]{1,8}", self.form_id):
            raise ValueError("Invalid inventory request")
        object.__setattr__(self, "form_id", f"{int(self.form_id, 16):08X}")
        if (
            self.form_id in (_GOLD, "00000000")
            or any(
                type(v) is not int for v in (self.count, self.stack_index, self.max_pages, self.max_stalls)
            )
            or self.stack_index < 0
            or self.count < 1
            or self.max_pages < 1
            or self.max_stalls < 1
            or (self.tab is not None and (type(self.tab) is not int or self.tab not in range(1, 6)))
            or (self.list_index is not None and (type(self.list_index) is not int or self.list_index < 0))
        ):
            raise ValueError("Invalid transaction bounds")
        if self.verb in ("equip", "unequip", "repair", "recharge") and self.count != 1:
            raise ValueError("Select one piece of equipment")

    @property
    def menu(self) -> int:
        return _MENUS[self.verb]

    def _wrong_pane(self, obs: Observation) -> bool:
        # Barter and storage share menu 1008: only a shop haggles, and only storage tells the weight. The
        # visible switch names the *other* side.
        if self.menu != _CONTAINER:
            return False
        names = {t.get("n") for t in _visible(obs)}
        if self.verb in ("store", "take") and "cont_button_haggle" in names:
            return True
        if self.verb in ("buy", "sell") and "cont_encumberance_text" in names:
            return True
        wrong = "cont_icon_inv_off" if self.verb in ("sell", "store") else "cont_icon_cont_off"
        return wrong in names

    def open_tab(self, obs: Observation) -> MenuStep:
        if _hijacked(obs, self.menu, allow_closed=self.menu == _INVENTORY) or self._wrong_pane(obs):
            return _cancel()
        if obs["top_menu"] == 0:
            return MenuStep("open_inventory")
        if self.tab is None:
            return MenuStep("ready")
        prefix = "inv" if self.menu == _INVENTORY else "cont"
        tabs = [t for t in _visible(obs) if t.get("n") == f"{prefix}_p{self.tab}_tab"]
        if len(tabs) != 1 or "i" not in tabs[0]:
            return _stop(ActionCause.MENU)
        tile = tabs[0]
        if tile.get("tg") == 0 or tile.get("selected"):
            return MenuStep("ready")
        return MenuStep("open_tab", tile["i"]) if tile.get("tg") else _stop(ActionCause.MENU)

    def _matches(self, tile, label):
        if self.list_index is not None and tile["li"] != self.list_index:
            return False
        if "stack_index" in tile and tile["stack_index"] != self.stack_index:
            return False
        if "form_id" in tile:
            return str(tile["form_id"]).upper().removeprefix("0X").zfill(8) == self.form_id and (
                "stack_index" in tile or self.stack_index == 0
            )
        return self.list_index is not None and bool(label) and label == self.label.strip().casefold()

    def find_row(self, obs: Observation, search: Search = Search()) -> MenuStep:
        if _hijacked(obs, self.menu) or self._wrong_pane(obs):
            return _cancel()
        rows = sorted(_rows(obs), key=lambda pair: pair[0]["li"])
        hits = [t for t, label in rows if self._matches(t, label)]
        if len(hits) == 1:
            return MenuStep("row", hits[0]["i"])
        if len(hits) > 1:
            return _stop(ActionCause.BAD_REQUEST)
        if not rows or len(search.pages) >= self.max_pages:
            return _stop(ActionCause.MISSING)
        # Virtualized lists reuse tile IDs. Progress is a change of logical contents.
        page = tuple((t["li"], label, t.get("form_id"), t.get("stack_index")) for t, label in rows)
        first, last = page[0][0], page[-1][0]
        if self.list_index is not None:
            if first <= self.list_index <= last:
                return _stop(ActionCause.MISSING)
            direction = -1 if self.list_index < first else 1
        else:
            # Start from the top even if the menu opened halfway down the list.
            direction = -1 if first > 0 and search.direction != 1 else 1
        signature = (direction, page)
        stalls = search.stalls + 1 if signature in search.pages else 0
        if stalls >= self.max_stalls:
            return _stop(ActionCause.MENU)
        cursor = Search(search.pages + (signature,), direction, stalls)
        return MenuStep("scroll", direction=direction, search=cursor)

    def plan(self, obs: Observation, search: Search = Search()) -> MenuStep:
        step = self.open_tab(obs)
        if step.kind in ("open_tab", "open_inventory"):
            if search.opens >= self.max_stalls * 2:
                return _stop(ActionCause.MENU)
            return replace(step, search=replace(search, opens=search.opens + 1))
        if step.kind != "ready":
            return step
        step = self.find_row(obs, search)
        return replace(step, kind=self.verb, count=self.count) if step.kind == "row" else step

    def settle(
        self,
        obs: Observation,
        before: WorldSnapshot,
        after: WorldSnapshot,
        *,
        record: ItemRecord | None = None,
    ) -> MenuStep:
        if _hijacked(obs, self.menu, allow_closed=True):
            return _cancel()
        return MenuStep("stop", result=self.verify(before, after, record=record))

    def verify(
        self, before: WorldSnapshot, after: WorldSnapshot, *, record: ItemRecord | None = None
    ) -> ActionResult:
        """No success from a click, a vanished row, partial telemetry or the wrong stack."""
        if (
            any(s.stacks is None or not s.stacks_complete for s in (before, after))
            or before.stacks_detailed != after.stacks_detailed
        ):
            return ActionResult(ActionStatus.FAILED, ActionCause.UNCONFIRMED, goal_met=False)
        old, new = before.held(self.form_id), after.held(self.form_id)
        changes = Counter()
        for state, sign in ((before, -1), (after, 1)):
            for stack in state.stacks:
                changes[stack.form] += sign * stack.count
        gold = changes.pop(_GOLD, 0)
        effect = StateDelta(gold=gold, items={k: v for k, v in changes.items() if v})
        change = changes[self.form_id]
        met = False
        detail = {"form": self.form_id, "stack_index": self.stack_index}
        if self.verb in ("buy", "take"):
            met = change == self.count and (gold < 0 if self.verb == "buy" else gold == 0)
        elif self.stack_index < len(old):
            target = old[self.stack_index]
            if self.verb in ("use", "drop", "sell", "store"):
                met = (
                    change == -self.count
                    and target.count >= self.count
                    and (gold > 0 if self.verb == "sell" else gold == 0)
                    and _removed(old, new, target, self.count)
                )
            elif not change and self.stack_index < len(new):
                current = new[self.stack_index]
                if self.verb in ("equip", "unequip"):
                    met = (
                        target.worn != current.worn
                        and current.worn == (self.verb == "equip")
                        and replace(target, worn=current.worn) == current
                        and sum(s.worn for s in new) - sum(s.worn for s in old) == (1 if current.worn else -1)
                    )
                    detail.update(worn=(target.worn, current.worn))
                elif before.stacks_detailed and after.stacks_detailed:
                    field = "health" if self.verb == "repair" else "charge"
                    start, end = getattr(target, field), getattr(current, field)
                    if end is None and record and record.form_id == self.form_id:
                        end = getattr(record, "max_" + field) or None
                    detail.update({field: (start, end)})
                    met = (
                        start is not None
                        and end is not None
                        and end > start
                        and replace(target, **{field: getattr(current, field)}) == current
                        and all(a == b for a, b in zip(old, new, strict=False) if a.index != target.index)
                        and len(old) == len(new)
                    )
        return ActionResult(
            ActionStatus.DONE if met else ActionStatus.FAILED,
            ActionCause.NONE if met else ActionCause.UNCONFIRMED,
            effect,
            goal_met=met,
            detail=detail,
        )


def _piece(stack: StackView):
    return stack.health, stack.charge, stack.soul, stack.poison


def _removed(old, new, target, count):
    """Stack indices can close up on removal. Compare remaining units by instance extras."""
    remaining = Counter()
    for stack in old:
        remaining[stack.worn, _piece(stack)] += stack.count
    for stack in new:
        remaining[stack.worn, _piece(stack)] -= stack.count
    return remaining == Counter({(target.worn, _piece(target)): count})
