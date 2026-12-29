"""An enchanted weapon runs out, and a filled soul gem fills it again (AI-898).

Veyra fought Mankar Camoran for five minutes with an empty Daedric Dagger of Frost. A blow took 15 of his
health where it takes 40, he healed himself of 910, and nobody won. Seven filled soul gems lay in the pack.

A staff that does more than her blade is filled too, when the blade does not need the soul (AI-901).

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
from vibqa.play import foes, immunity, kit, market, sigil, skills, staffs
from vibqa.play import protocol as P

KIND = "menu_1049"
SOULS = 0, 150, 300, 800, 1200, 1600  # iSoulLevelValue: what each size gives
CHARGE = 0x2E  # of a thing in the save, when it is not full
SOUL = 0x2F  # of a gem in the save, when she has filled it herself: its size
STAR = "00000193"  # Azura's, which is not used up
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


def souls(path: Path) -> dict[str, int]:
    """What the souls give that she has caught herself. The gem has the ID of an empty one."""
    try:
        items, _ = probe_saves._player_contents(
            *probe_saves._read_record(path, probe_saves._PLAYER_REF, (50,)), extras=False)
    except (OSError, ValueError, IndexError, struct.error):
        return {}
    return {f"{base:08X}": SOULS[max(sizes)] for base, count, stacks in items if count and (sizes := [
        value for stack in stacks for tag, value in stack if tag == SOUL and value in range(1, len(SOULS))])}


def _gems(session: Any) -> dict[str, int]:
    """What each filled gem gives, by its ID."""
    return {**(getattr(session, "saved_souls", None) or {}), **(getattr(session, "soul_gems", None) or {})}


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
    """The weapon she fights with, when a soul in her pack fits into what it is missing. Then her staffs."""
    known, bound = _gems(session), market.bound(session)
    source = (getattr(session, "cur", None) or {}).get("possessions") or {}
    if not known or source.get("items_complete") is not True:
        return None
    held = {f: i.get("count") or 0 for f, i in sigil._carried(session)
            if f in known and f not in bound and (i.get("count") or 0) > 0}
    arms = [(w.rating, f, w) for f, w, _ in immunity._held(session) if w.skill == kit.weapon(session)]
    _, arm, weapon = max(arms, key=lambda row: row[:2]) if arms else (0.0, "", None)
    if weapon and weapon.enchanted:
        if now := _fits(session, arm, weapon.name, weapon.charge or UNKNOWN, held):
            return now
        if held:  # one soul stays for it, the greatest
            best = max(held, key=known.get)
            held = {f: n - (f == best and f != STAR) for f, n in held.items()}
    for staff in _staffs(session, weapon.rating if weapon else 0.0):
        if now := _fits(session, staff.form, staff.name, staff.charge, {f: n for f, n in held.items() if n}):
            return now
    return None


def _staffs(session: Any, blow: float) -> list[Any]:
    """Those worth a soul, the best first: a shot does more than a blow, or she has taken it in hand."""
    rods, out = getattr(session, "staffs", None) or {}, []
    for form, item in sigil._carried(session):
        rod = rods.get(form)
        if rod and rod.charge and (rod.damage > blow or item.get("equipped") is True):
            out.append(rod)
    return sorted(out, key=lambda rod: (-rod.damage, rod.form))


def staff_to_fill(session: Any) -> str | None:
    """The staff that a soul in her pack is for. It is no thing to sell or to leave."""
    now = need(session)
    return now.weapon if now and now.weapon in (getattr(session, "staffs", None) or {}) else None


def _fits(session: Any, arm: str, name: str, full: int, gems: dict[str, int]) -> Need | None:
    left = _charges(session).get(arm)
    if left is None:
        return None
    held = {f: _gems(session)[f] for f in gems}
    fits = [f for f, soul in held.items() if soul <= full - left]
    if not fits and left <= LOW * full:
        fits = sorted(held, key=held.get)[:1]
    names = [session.name_of(None, f) for f in sorted(fits, key=held.get, reverse=True)]
    return Need(arm, name, full - left, [n for n in dict.fromkeys(names) if n]) if any(names) else None


def ready(session: Any) -> bool:
    obs = getattr(session, "cur", None) or {}
    return (bool(_gems(session)) and obs.get("mode") == 1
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
        known = _gems(self.s)
        return {f: i.get("count") or 0 for f, i in sigil._carried(self.s) if f in known}

    def fill(self, now: Need) -> str:
        """One soul into this weapon: "done", or where it failed."""
        self.opened = next((name for name in now.gems if self.gem(name)), None)
        if self.opened is None:
            return "gem_not_opened"
        row, had = self.scroll_to(KIND, now.name), self.gems()
        if row is None:
            if (out := self.row(KIND, "Exit", "Cancel")) is not None:
                self.pick(out["i"])
            return "not_listed"
        if self.pick(row["i"]) != "clicked":
            return "not_chosen"
        for _ in range(sigil.loot.OPEN_WAITS):
            used = next((f for f, n in had.items() if self.gems().get(f, 0) < n), None)
            if used is None and self.opened == self.s.name_of(None, STAR) and (  # the star stays in the pack
                    sigil.loot._menu(self.s).get("kind") != KIND):
                used = STAR
            if used:
                _filled(self.s, now, _gems(self.s)[used])
                if getattr(self.s, "saved_souls", None):
                    self.s.saved_souls.pop(used, None)  # the next save tells of a second one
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
    staffs.filled(session, now.weapon)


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
