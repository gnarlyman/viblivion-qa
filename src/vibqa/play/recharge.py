"""An enchanted weapon runs out, and a filled soul gem fills it again (AI-898).

Veyra fought Mankar Camoran for five minutes with an empty Daedric Dagger of Frost. A blow took 15 of his
health where it takes 40, he healed himself of 910, and nobody won. Seven filled soul gems lay in the pack.

The game does not allow it in a fight, so it is done before: whenever a soul fits into what is missing. The
save tells the charge of each weapon, and the game says when it is not enough for another blow."""

from __future__ import annotations

import math
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa import probe_saves
from vibqa.play import esm_names as E
from vibqa.play import foes, immunity, kit, market, sigil, skills
from vibqa.play import protocol as P

KIND = "menu_1049"
SOULS = 0, 150, 300, 800, 1200, 1600  # iSoulLevelValue: what each size gives
CHARGE = 0x2E  # of a thing in the save, when it is not full
EMPTY = "does not have enough charge"
LOW = 0.25  # so little left, and any soul will do
UNKNOWN = 1600  # the charge of a weapon that nobody has read yet
TRIES = 2  # failures in a session, and then no more
MOST = 5  # souls in a row


class Need(NamedTuple):
    weapon: str
    name: str
    missing: float
    gems: list[str]  # their names, the best first


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[str, int]:
    out = {}
    buf = memoryview(master.read_bytes())
    for _, fid, data in E.group_records({b"SLGM"}, buf, 0, len(buf)):
        subs = dict(E._subrecords(data))
        soul = subs.get(b"SOUL", b"\0")[0]
        if 0 < soul < len(SOULS) and b"SCRI" not in subs:
            out[f"{fid:08X}"] = SOULS[soul]
    return out


def load(master: Path) -> dict[str, int]:
    """What the soul in each filled gem gives. One that she filled herself is not told from an empty one."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


def saved(path: Path) -> dict[str, float]:
    """The charge of each thing that is not full, the least of several alike."""
    try:
        items, _ = probe_saves._player_contents(
            *probe_saves._read_record(path, probe_saves._PLAYER_REF, (50,)), extras=False)
    except (OSError, ValueError, IndexError, struct.error):
        return {}
    return {f"{base:08X}": min(left) for base, count, stacks in items if count and (left := [
        value for stack in stacks for tag, value in stack if tag == CHARGE and math.isfinite(value)])}


def empty(obs: dict[str, Any]) -> bool:
    """The game says it once, at the first blow without magic."""
    return any(EMPTY in str(line).casefold() for line in obs.get("hud_since") or ())


def observe(session: Any, obs: dict[str, Any], before: dict[str, Any] | None = None) -> None:
    # The line stays for a few looks, and by the last of them she may hold another weapon.
    if empty(obs) and not empty(before or {}) and (arm := immunity.in_hand(obs)):
        _charges(session)[arm] = 0.0


def _charges(session: Any) -> dict[str, float]:
    if getattr(session, "saved_charge", None) is None:
        session.saved_charge = {}
    return session.saved_charge


def annotate(session: Any, view: dict[str, Any], obs: dict[str, Any]) -> None:
    """How much magic is left in what she can fight with. "261 shots left", the model read of a staff that
    had none (AI-900). The save tells it, so a fight since then is not in it, but for the last drop."""
    weapon = (view.get("gear_priorities") or {}).get("1_weapon")
    if not isinstance(weapon, dict):
        return
    charges, rods = _charges(session), getattr(session, "staffs", None) or {}
    arms = getattr(getattr(session, "apparel", None), "weapons", None) or {}
    held, rows = immunity.in_hand(obs), {}
    for item in (obs.get("possessions") or {}).get("items") or ():
        form = P.fmt_id(P.parse_hex_id(item.get("id"))) or ""
        rod, arm = rods.get(form), arms.get(form)
        full, left = getattr(rod or arm, "charge", 0) or 0, charges.get(form)
        if item.get("ft") != immunity.WEAPON or not item.get("count") or (
                left is None and not (full and form == held)):
            continue
        name = (rod or arm).name if rod or arm else session.name_of(None, form) or f"item {form}"
        text = "full" if left is None else f"{left:.0f} of {full}" if full else f"{left:.0f} left"
        spent = left is not None and (left < rod.cost if rod else left <= 0)
        rows[name] = text + (": empty, " + ("it does not shoot" if rod else "it strikes without magic")
                             if spent else "")
        if spent and rod and form == held:
            weapon["wielding"] = f"{name}: empty, it does not shoot. Any blade is better"
    if rows:
        weapon["charge_at_last_save"] = rows


def need(session: Any) -> Need | None:
    """The weapon she fights with, when a soul in her pack fits into what it is missing."""
    known, bound = getattr(session, "soul_gems", None) or {}, market.bound(session)
    source = (getattr(session, "cur", None) or {}).get("possessions") or {}
    if not known or source.get("items_complete") is not True:
        return None
    arms = [(w.rating, f, w) for f, w, _ in immunity._held(session) if w.skill == kit.weapon(session)]
    if not arms:
        return None
    _, arm, weapon = max(arms, key=lambda row: row[:2])
    left = _charges(session).get(arm)
    if not weapon.enchanted or left is None:
        return None
    full = weapon.charge or UNKNOWN
    held = {f: known[f] for f, i in sigil._carried(session)
            if f in known and f not in bound and (i.get("count") or 0) > 0}
    fits = [f for f, soul in held.items() if soul <= full - left]
    if not fits and left <= LOW * full:
        fits = sorted(held, key=held.get)[:1]
    names = [session.name_of(None, f) for f in sorted(fits, key=held.get, reverse=True)]
    return Need(arm, weapon.name, full - left, [n for n in dict.fromkeys(names) if n]) if any(names) else None


def ready(session: Any) -> bool:
    obs = getattr(session, "cur", None) or {}
    return (bool(getattr(session, "soul_gems", None)) and obs.get("mode") == 1
            and session.__dict__.get("_recharge_failed", 0) < TRIES
            and not skills._hostiles(obs, skills.HOSTILE_NEAR) and need(session) is not None
            and not foes.hint(session))


def tend(session: Any) -> dict[str, Any] | None:
    """Fill her weapon if there is need and nothing against it now. None: nothing was done."""
    if not ready(session):
        return None
    run = _Work(session)
    done, why = work(run)
    if why:
        session.__dict__["_recharge_failed"] = session.__dict__.get("_recharge_failed", 0) + 1
    return {"steps": run.steps, "frames": run.frames, "recharged": done, **({"failed": why} if why else {})}


class _Work(sigil._Work):
    """Through the pack to a gem, and from its menu to the weapon."""

    def gems(self) -> dict[str, int]:
        known = self.s.soul_gems
        return {f: i.get("count") or 0 for f, i in sigil._carried(self.s) if f in known}

    def fill(self, now: Need) -> str:
        """One soul into this weapon: "done", or where it failed."""
        if not any(self.gem(name) for name in now.gems):
            return "gem_not_opened"
        row, had = self.scroll_to(KIND, now.name), self.gems()
        if row is None:
            if (out := self.row(KIND, "Exit", "Cancel")) is not None:
                self.pick(out["i"])
            return "not_listed"
        if self.pick(row["i"]) != "clicked":
            return "not_chosen"
        for _ in range(sigil.loot.OPEN_WAITS):
            if used := next((f for f, n in had.items() if self.gems().get(f, 0) < n), None):
                _filled(self.s, now, self.s.soul_gems[used])
                if (out := self.row(KIND, "Exit", "Cancel")) is not None:  # there is more to recharge
                    self.pick(out["i"])
                return "done" if self.wait_for("inventory") else "menu_stays"
            self.step(None, "recharge_wait")
        return "nothing_used"

    def gem(self, name: str) -> bool:
        """Open the first filled gem of this name. An empty one looks the same, and gives a notice."""
        tried: set[Any] = set()
        for _ in range(8):
            before = len(tried)
            if self.another(name, tried, KIND):
                return True
            while self.past(sigil.loot._menu(self.s)):
                pass
            if len(tried) == before or sigil.loot._menu(self.s).get("kind") != "inventory":
                return False
        return False


def _filled(session: Any, now: Need, soul: int) -> None:
    charges = _charges(session)
    if soul >= now.missing:
        charges.pop(now.weapon, None)
    else:
        charges[now.weapon] = charges.get(now.weapon, 0.0) + soul
    immunity._dull(session).discard(now.weapon)


def work(run: _Work) -> tuple[list[str], str | None]:
    """One soul after another. (the weapon, once for each soul; why it ended early)"""
    done: list[str] = []
    why = None
    if not run.open_pack():
        run.close()
        return done, "pack_not_opened"
    for _ in range(MOST):
        if (now := need(run.s)) is None:
            break
        if (why := run.fill(now)) != "done":
            break
        why = None
        done.append(now.name)
    run.leave()
    return done, why
