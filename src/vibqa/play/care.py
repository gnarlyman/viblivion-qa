"""Use the character's own resources through normal menus. Check health after each use."""

from __future__ import annotations

from typing import Any

from vibqa.play import protocol as P
from vibqa.play import skills, v3

MAX_CASTS = 8
MAX_WAIT_S = 6


def annotate(menu: dict[str, Any] | None, catalog: Any) -> None:
    """The menu proves availability and cost. The master file only supplies effect descriptions."""
    if not menu or not catalog:
        return
    for row in menu["options"]:
        potion = row.get("category") == "Potions"
        if potion or (menu["kind"] == "magic" and "magicka_cost" in row.get("stats", {})):
            effects = catalog.lookup(row["label"], potion=potion)
            if effects:
                row["effects"] = effects


def _remedy(row: dict[str, Any], potion: bool) -> bool:
    if row.get("category") != ("Potions" if potion else "Spells"):
        return False
    if not potion and not isinstance(row.get("stats", {}).get("magicka_cost"), (int, float)):
        return False
    effects = row.get("effects")
    return bool(effects) and all(
        e.get("effect") == "Restore Health"
        and e.get("range") == "self"
        and e.get("hostile") is False
        and e.get("detrimental") is False
        and e.get("magnitude", 0) > 0
        for e in effects
    )


def target_hp(obs: dict[str, Any], peak: float) -> float:
    maximum = (obs.get("possessions") or {}).get("max_hp")
    return maximum if isinstance(maximum, (int, float)) and maximum > 0 else peak


def risk(obs: dict[str, Any]) -> str | None:
    if obs.get("mode") != 1 or not isinstance(obs.get("hp"), (int, float)) or obs["hp"] <= 0:
        return "interrupted"
    if skills.swimming(obs) or skills._hostiles(obs, skills.HOSTILE_NEAR):
        return "unsafe"
    return None


class _Recovery:
    def __init__(self, session: Any):
        self.s = session
        self.goal = target_hp(session.cur, session.peak_hp)
        self.hp = session.cur.get("hp")
        self.frames = self.steps = 0
        self.uses: list[dict[str, Any]] = []

    def step(self, key: str, frames: int = 0) -> None:
        turn = (
            P.TurnFile(self.s.seq, frames, False)
            if frames
            else P.compile_action({"type": "press", "key": key}, self.s.seq)
        )
        obs = self.s.step(turn, "heal_" + key)
        self.frames += int(obs.get("frames_run", 0))
        self.steps += 1

    def click(self, row: dict[str, Any]) -> None:
        result = skills.menu_select(self.s, row["i"])
        self.steps += result["steps"]
        self.frames += result["frames"]

    def options(self, kind: str) -> list[dict[str, Any]]:
        menu = v3.menu_of(self.s.cur, width=self.s.opt.width, height=self.s.opt.height, clean=True)
        if not menu or menu["kind"] != kind:
            return []
        annotate(menu, self.s.magic)
        return menu["options"]

    def pick(self, potion: bool) -> dict[str, Any] | None:
        kind = "inventory" if potion else "magic"
        self.step(kind)
        rows = self.options(kind)
        tab = "Alchemy tab" if potion else "Self magic tab"
        if not any(_remedy(row, potion) for row in rows):
            if button := next((row for row in rows if row["label"] == tab), None):
                self.click(button)
                rows = self.options(kind)
        candidates = [r for r in rows if _remedy(r, potion)]
        if not potion:
            candidates.sort(key=lambda r: r["stats"]["magicka_cost"])
        choice = next(iter(candidates), None)
        if choice:
            if potion or not choice.get("equipped"):
                self.click(choice)
            if not potion and not any(
                r["label"] == choice["label"] and r.get("equipped") and _remedy(r, False)
                for r in self.options(kind)
            ):
                choice = None
        # Never dismiss an intervening question, conversation or other unexpected menu.
        if self.s.cur.get("mode") == 2 and self.options(kind):
            self.step("tab")
        return choice

    def stop(self) -> str | None:
        if reason := risk(self.s.cur):
            return reason
        if self.s.cur["hp"] >= self.goal - 0.5:
            return "restored"
        return None

    def measure(self, row: dict[str, Any], before: dict[str, Any]) -> str | None:
        # Both casting and timed effects can land well after the key is released.
        seconds = max(e["duration"] for e in row["effects"])
        for _ in range(min(MAX_WAIT_S, seconds + 2)):
            if self.stop() or self.s.cur["hp"] < before["hp"]:
                break
            self.step("settle", P.SHIM_FPS)
            if not seconds and (self.s.cur.get("hp") or 0) > before["hp"]:
                break
        after = self.s.cur
        self.uses.append(
            {
                "name": row["label"],
                "hp": [before["hp"], after.get("hp")],
                "mp": [before.get("mp"), after.get("mp")],
            }
        )
        if reason := self.stop():
            return reason
        if after["hp"] <= before["hp"]:
            return "no_gain"
        if seconds > MAX_WAIT_S:
            return "effect_active"
        return None

    def may_have_potion(self) -> bool:
        source = self.s.cur.get("possessions") or {}
        if not source.get("items_complete") or "items" not in source:
            return True
        for item in source["items"]:
            if item.get("ft") != 40:
                continue
            info = self.s.magic.describe(item["id"])
            if not info.get("effects") or _remedy({**info, "category": "Potions"}, True):
                return True
        return False

    def run(self) -> str:
        if reason := self.stop():
            return reason
        if not self.s.magic:
            return "effects_unknown"
        if any(
            e.get("active")
            and e.get("code") == "REHE"
            and e.get("state") == "timed"
            and (e.get("remaining_s") or 0) > 0
            for e in (self.s.cur.get("possessions") or {}).get("effects", [])
        ):
            return "effect_active"
        # Allow the last swing to finish. A key tap during the animation can be lost.
        self.step("settle", P.SHIM_FPS)
        if reason := self.stop():
            return reason
        before = self.s.cur
        if self.may_have_potion() and (potion := self.pick(True)):
            if reason := self.measure(potion, before):
                return reason
        if reason := self.stop():
            return reason
        spell = self.pick(False)
        if reason := self.stop():
            return reason
        if not spell:
            return "no_confirmed_spell"
        self.spell = {k: spell[k] for k in ("label", "effects", "stats")}
        cost = spell["stats"]["magicka_cost"]
        for attempt in range(MAX_CASTS):
            # The health increase precedes the end of the casting animation.
            if attempt:
                self.step("recover", P.SHIM_FPS)
                if reason := self.stop():
                    return reason
            if not isinstance(self.s.cur.get("mp"), (float, int)) or self.s.cur["mp"] < cost:
                return "low_magicka"
            before = self.s.cur
            self.step("cast")
            if reason := self.measure(spell, before):
                return reason
        return "cast_limit"


def heal(session: Any) -> dict[str, Any]:
    recovery = _Recovery(session)
    outcome = recovery.run()
    return dict(
        outcome=outcome,
        steps=recovery.steps,
        frames=recovery.frames,
        hp_before=recovery.hp,
        hp_after=session.cur.get("hp"),
        target_hp=recovery.goal,
        uses=recovery.uses,
        **({"spell": recovery.spell} if hasattr(recovery, "spell") else {}),
    )


def attack(session: Any, ref: str) -> dict[str, Any]:
    result = skills.attack(session, ref)
    if (
        result["outcome"] == "killed"
        and not risk(session.cur)
        and session.cur["hp"] < target_hp(session.cur, session.peak_hp) - 0.5
    ):
        recovery = heal(session)
        result["care"] = recovery
        for key in ("steps", "frames"):
            result[key] += recovery[key]
    return result
