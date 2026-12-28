"""Short-range spell selection with the game's own magic menu and live MP cost."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import danger, skills, v3
from vibqa.play import protocol as P

SHIELD_CODES = frozenset(("SHLD", "FISH", "FRSH", "LISH"))


def silenced(obs: dict[str, Any]) -> bool:
    """A Silence works on her: the game lets her cast nothing, no spell and no power. It lasts for a while,
    or as long as she wears what it comes from, like the amulet of Henantier's dream (AI-637)."""
    for e in (obs.get("possessions") or {}).get("effects") or ():
        if isinstance(e, dict) and e.get("code") == "SLNC" and e.get("active"):
            left = e.get("remaining_s")
            if e.get("state") != "timed" or not isinstance(left, (int, float)) or left > 0:
                return True
    return False


def active_shield(book: dict, fid: str, code: str) -> dict:
    """Require a live, timed effect from this exact spell."""
    if book.get("effects_valid") is not True or book.get("effects_complete") is not True:
        return {}
    for effect in book.get("effects") or []:
        if (
            effect.get("active") is True and effect.get("code") == code
            and effect.get("spell_id") == fid and effect.get("state") == "timed"
        ):
            state = {"active": True}
            for key in ("magnitude", "remaining_s"):
                value = effect.get(key)
                if type(value) in (float, int) and math.isfinite(value) and value >= 0:
                    state[key] = value
            return state
    return {}


def protection(session, obs: dict) -> dict:
    """Surface one self-protection option under threat. Never take a turn or assume a cast succeeded."""
    book = obs.get("possessions") or {}
    hp, cap, mp = obs.get("hp"), book.get("max_hp"), obs.get("mp")
    if (
        obs.get("mode") != 1 or not session.magic or skills.swims(obs)
        or not all(type(n) in (float, int) and math.isfinite(n) and n > 0 for n in (hp, cap, mp))
        or hp <= cap / 2 or book.get("effects_valid") is not True
        or book.get("effects_complete") is not True or not isinstance(book.get("effects"), list)
        or not any(
            r["type"] in ("CREA", "NPC_") and r["hostile"] == 1 and r["dead"] == 0
            and danger.within_reach(obs, r, 2 * skills.HOSTILE_NEAR) for r in P.nearby_raw(obs)
        )
    ):
        return {}
    choices = []
    for row in book.get("spells") or []:
        fid = row.get("id")
        spell = session.magic.describe(fid)
        effects = spell.get("effects") or []
        if spell.get("kind") != "spell" or len(effects) != 1:
            continue
        effect = effects[0]
        if (
            effect.get("code") not in SHIELD_CODES
            or effect.get("range") != "self" or effect.get("area") != 0
            or effect.get("hostile") is not False or effect.get("detrimental") is not False
            or not (effect.get("magnitude", 0) > 0 and effect.get("duration", 0) > 0)
        ):
            continue
        info = dict(id=fid, spell=spell["name"], effect=effect["effect"], base_magnitude=effect["magnitude"])
        if session.training and (skill := session.training.skill(spell)):
            info["skill"] = skill
            saved = getattr(session, "saved_stats", None)
            if saved and (profile := session.training.profile(saved)):
                info["major"] = skill in profile["major_skills"]
        if state := active_shield(book, fid, effect["code"]):
            return {**info, **state}
        choices.append(dict(**info, selected=book.get("selected_spell") == fid, duration=effect["duration"]))
    if not choices:
        return {}
    choice = next((item for item in choices if item["selected"]), choices[0])
    if book.get("spells_complete") is True:
        choice["action"] = "protect"
    return {**choice, "check": "Optional before contact. Casting takes time. Preserve magicka for healing."}


def protection_context(session, offer: dict, plan: dict) -> dict:
    """Give the driver the earlier price and current training relevance before deciding to fight."""
    if offer.get("action") != "protect":
        return {}
    info = {}
    if price := session.progress.practice.shield_cost(offer["id"]):
        info["previous_menu_cost"] = price
    if offer.get("major") is not False:
        return info
    skill = offer.get("skill")
    for name, subjects in plan.get("minor_skills_for_focus", {}).items():
        needed = plan.get("minor_ranks_required_by_attribute", {}).get(name)
        if skill in subjects and needed:
            info.update(minor_for=name, minor_ranks_needed=needed)
            if (pct := session.training.rank_progress(session.saved_stats, skill)) is not None:
                info["saved_rank_progress_pct_estimate"] = pct
            break
    return info


def _damage(effects: list[dict]) -> int:
    """Only immediate, single-target damage. Ignore mixed, area, utility and timed effects."""
    if len(effects) != 1:
        return 0
    effect = effects[0]
    if (
        effect.get("range") == "touch"
        and effect.get("hostile")
        and effect.get("detrimental")
        and effect.get("code") in {"ABHE", "DGHE", "FRDG", "FIDG", "SHDG"}
        and effect.get("area") == 0
        and effect.get("duration") == 0
    ):
        return int(effect.get("magnitude", 0))
    return 0


def prepare(session, ref: str) -> tuple[dict | None, int, int]:
    """Pick an affordable learned spell, verify selection, and leave unexpected menus alone."""
    obs = session.cur
    target = skills._find(obs, ref)
    mp = obs.get("mp")
    if (
        not target
        or not target["hostile"]
        or target["dead"] != 0
        or skills.chase_gap(obs, target)
        or not session.magic
        or not isinstance(mp, (float, int))
        or not math.isfinite(mp)
        or mp <= 0
        or skills.swims(obs)
        or obs.get("mode") != 1
    ):
        return None, 0, 0
    learned = {}
    book = obs.get("possessions") or {}
    known = {}
    for item in book.get("spells", []):
        spell = session.magic.describe(item.get("id"))
        known[item.get("id")] = spell
        if spell.get("kind") == "spell" and _damage(spell.get("effects", [])) > 0:
            learned[item["id"]] = spell
    if not learned:
        return None, 0, 0

    steps = frames = 0

    def tap(key):
        nonlocal steps, frames
        sample = session.step(P.compile_action({"type": "press", "key": key}, session.seq), "battle_" + key)
        steps += 1
        frames += sample.get("frames_run", 0)

    def menu():
        opts = session.opt
        view = v3.menu_of(session.cur, width=opts.width, height=opts.height, clean=True)
        return view["options"] if view and view["kind"] == "magic" else []

    def click(row):
        nonlocal steps, frames
        out = skills.menu_select(session, row["i"])
        steps += out["steps"]
        frames += out["frames"]

    tap("magic")
    rows = menu()
    names = {s["name"] for s in learned.values()}
    heal_cost(session, rows)
    if not any(r["label"] in names for r in rows):
        if tab := next((r for r in rows if r["label"] == "Touch magic tab"), None):
            click(tab)
            rows = menu()
    # AI-292: Haiku v17bq spent 66 of 78 magicka on three 9-point Cold Touches against a Timber
    # Wolf, then could not cast its heal and died. Keep one heal's magicka out of the attack.
    reserve = heal_cost(session, rows) or 0.0
    candidates = []
    for row in rows:
        cost = (row.get("stats") or {}).get("magicka_cost")
        if (
            row.get("category") != "Spells"
            or row["label"] not in names
            or not isinstance(cost, (float, int))
            or not 0 < cost <= mp - reserve
        ):
            continue
        effects = session.magic.lookup(row["label"])
        # Distinct spells may share a label in the entire game. A complete spellbook
        # can disambiguate the one learned variant. Verify its ID again after selection.
        if not effects and book.get("spells_complete") and all(s.get("name") for s in known.values()):
            matches = [s for s in known.values() if s["name"] == row["label"]]
            if len(matches) == 1:
                effects = matches[0].get("effects", [])
        if (hit := _damage(effects)) > 0:
            # Prefer finishing in one cast or two affordable casts over a single stronger one.
            score = (min(2, int((mp - reserve) // cost)) * hit, hit, -cost)
            candidates.append((score, row, cost, effects))
    choice = None
    if candidates:
        _, row, cost, effects = max(candidates, key=lambda candidate: candidate[0])
        if not row.get("equipped"):
            click(row)
        if any(r["label"] == row["label"] and r.get("equipped") for r in menu()):
            choice = dict(name=row["label"], cost=cost, effects=effects)
    if menu():
        tap("tab")
    selected = (session.cur.get("possessions") or {}).get("selected_spell")
    if (
        not choice
        or selected not in learned
        or learned[selected]["name"] != choice["name"]
        or learned[selected].get("effects") != choice["effects"]
    ):
        return None, steps, frames
    return dict(id=selected, name=choice["name"], cost=choice["cost"], reserve=reserve), steps, frames


def heal_cost(session: Any, rows: list[dict]) -> float | None:
    """The cheapest restorative self spell in these magic menu rows, remembered on the session."""
    from vibqa.play.care import restores_health

    costs = []
    for row in rows or ():
        cost = (row.get("stats") or {}).get("magicka_cost")
        if (
            row.get("category") == "Spells" and isinstance(cost, (int, float)) and cost > 0
            and session.magic and restores_health(session.magic.lookup(row.get("label", "")))
        ):
            costs.append(float(cost))
    if costs:
        session.heal_cost = min(costs)
    return getattr(session, "heal_cost", None)


SELECT_TRIES = 6
LIST_PAGES = 12  # a quarter of the track each, or one row of a long list
DRINK_PAGES = 16  # to the end of a full pack, and from there back to its top


def select(session: Any, name: str, *, power: bool = False) -> tuple[bool, int, int]:
    """Make the learned spell `name` (or, with `power`, the power `name`) the one cast by the cast key,
    through the Magic menu (the game is paused while it is open). Returns (selected, steps, frames)."""
    steps = frames = 0
    if silenced(session.cur):
        return False, 0, 0

    def tap(key: str) -> None:
        nonlocal steps, frames
        sample = session.step(P.compile_action({"type": "press", "key": key}, session.seq), "select_" + key)
        steps += 1
        frames += sample.get("frames_run", 0)

    def menu() -> list[dict]:
        opts = session.opt
        view = v3.menu_of(session.cur, width=opts.width, height=opts.height, clean=True)
        return view["options"] if view and view["kind"] == "magic" else []

    def click(row: dict) -> None:
        nonlocal steps, frames
        out = skills.menu_select(session, row["i"])
        steps += out["steps"]
        frames += out["frames"]

    tap("magic")
    rows = menu()
    tabs_tried: set[str] = set()
    turned = 0
    while rows and not any(r["label"] == name for r in rows):
        there = skills.bring_up(session, name)
        steps, frames = steps + there["steps"], frames + there["frames"]
        if there["outcome"] == "shown":
            rows = menu()
            break
        if there["outcome"] == "absent":
            turned = LIST_PAGES
        # The game tells of the nine rows in view and no others. rt_life_29 knew 19 spells, looked for Summon
        # Skeleton on every tab, and could not train (AI-669).
        if turned < LIST_PAGES and (down := next((r for r in rows if r["label"] == "Scroll down"), None)):
            turned += 1
            click(down)
            rows = menu()
            continue
        turned = 0
        fresh = [r for r in rows if str(r["label"]).endswith(" tab") and r["label"] not in tabs_tried]
        tab = fresh[0] if fresh else None
        if tab is None:
            break
        tabs_tried.add(tab["label"])
        click(tab)
        rows = menu()
    # The All tab lists spells without a category header; scrolls and powers carry theirs.
    def kind_ok(r: dict) -> bool:
        cat = r.get("category")
        return cat not in ("Scrolls",) if power else cat in ("Spells", None)

    # A click on a row out of view only scrolls to it, and may go past it. cast_live_02: with eleven spells
    # Minor Life Detection was clicked twice and never selected.
    for _ in range(SELECT_TRIES):
        row = next((r for r in menu() if r["label"] == name and kind_ok(r)), None)
        if row is None or row.get("equipped"):
            break
        click(row)
    ok = any(r["label"] == name and r.get("equipped") for r in menu())
    if menu():
        tap("tab")
    return ok and session.cur.get("mode") == 1, steps, frames


def healing_potions(session: Any, obs: dict[str, Any]) -> list[dict[str, Any]]:
    """Carried potions that restore our health and do no harm, strongest first (AI-364). A home-brewed one
    heals over seconds and can carry a second, helpful effect. `total` is the health one restores."""
    out = []
    magic = getattr(session, "magic", None)
    for item in ((obs.get("possessions") or {}).get("items") or ()) if magic is not None else ():
        count = item.get("count")
        if item.get("ft") != 40 or type(count) is not int or count < 1:
            continue
        info = magic.describe(P.fmt_id(P.parse_hex_id(item.get("id"))) or "")
        effects = info.get("effects") or []
        if not info.get("name") or info.get("kind", "potion") != "potion" or not all(
            e.get("range") == "self" and e.get("hostile") is False and e.get("detrimental") is False
            for e in effects
        ):
            continue
        total = seconds = 0.0
        for e in effects:
            if e.get("effect") == "Restore Health" and isinstance(e.get("magnitude"), (int, float)):
                lasts = e.get("duration") if isinstance(e.get("duration"), (int, float)) else 0
                total += e["magnitude"] * max(1, lasts)
                seconds = max(seconds, float(lasts))
        if total > 0:
            out.append({"id": item["id"], "name": info["name"], "count": count,
                        "total": total, "seconds": seconds})
    return sorted(out, key=lambda p: -p["total"])


def healing_to_come(obs: dict[str, Any]) -> tuple[float, int]:
    """The health that potions and spells working in her will still restore, and how many there are."""
    rows = [e for e in (obs.get("possessions") or {}).get("effects") or ()
            if isinstance(e, dict) and e.get("active") and e.get("code") == "REHE"
            and e.get("state") == "timed" and (e.get("remaining_s") or 0) > 0]
    return sum((e.get("magnitude") or 0) * e["remaining_s"] for e in rows), len(rows)


def full(session: Any) -> bool:
    """Whether the game refused the last potion because four are at work (iMagicMaxPotions*). That passes by
    itself: batch1_good_057 took it for a potion it could not get at, and died with 24 of them (AI-840)."""
    return bool(session.__dict__.get("_potions_full"))


def drink_health(session: Any, *, quick: bool = False) -> tuple[dict[str, Any] | None, int, int]:
    """Drink the strongest carried healing potion. Returns the one the inventory lost, or None. `quick`: one
    that heals at once goes before a stronger one that takes its time."""
    from vibqa.play.magic import _key

    def counts() -> dict[str, dict[str, Any]]:
        return {p["id"]: p for p in healing_potions(session, session.cur)}

    before = counts()
    if not before:
        return None, 0, 0
    # Two brews can have one name: "Restore Fatigue" with and without healing. onward_try drank the wrong one,
    # and nothing more in that fight (AI-504). The list shows how many there are of each.
    others = {
        (_key((session.magic.describe(P.fmt_id(P.parse_hex_id(i.get("id"))) or "") or {}).get("name") or ""),
         i.get("count")) for i in (session.cur.get("possessions") or {}).get("items") or ()
        if i.get("ft") == 40 and i.get("id") not in before}
    alike = {name for name, _ in others}
    best = max(before.values(), key=lambda p: (
        (_key(p["name"]), p["count"]) not in others, quick and not p["seconds"], p["total"],
        _key(p["name"]) not in alike, p["count"]))
    want = _key(best["name"])

    def fits(row: dict) -> bool:
        return row.get("category") == "Potions" and _key(row["label"]) == want and (
            want not in alike or ((row.get("stats") or {}).get("count") or 1) == best["count"])

    _, steps, frames = drink(session, "Restore Health", fits=fits, names={want},
                             stock=lambda: sum(p["count"] for p in counts().values()))
    after = counts()
    drunk = next((p for fid, p in before.items() if after.get(fid, {}).get("count", 0) < p["count"]), None)
    return drunk, steps, frames


def drink(session: Any, effect: str, *, fits: Any = None, stock: Any = None,
          names: set[str] | None = None, answer: str | None = None,
          ) -> tuple[str | None, int, int]:
    """Drink one carried potion whose only effect is the beneficial self effect `effect` (for example
    "Restore Magicka"), through the inventory (the game is paused while it is open). Returns the
    potion's name (None when none was drunk), steps and frames. `fits` and `stock` choose another kind of
    row and its count (see drink_health), and `names` what it is called. `answer`: what to say to the
    question that comes up (poisons)."""
    from vibqa.play.care import annotate, self_restoration
    from vibqa.play.magic import _key

    steps = frames = 0

    def tap(key: str) -> None:
        nonlocal steps, frames
        sample = session.step(P.compile_action({"type": "press", "key": key}, session.seq), "drink_" + key)
        steps += 1
        frames += sample.get("frames_run", 0)

    def menu() -> list[dict]:
        opts = session.opt
        view = v3.menu_of(session.cur, width=opts.width, height=opts.height, clean=True)
        if not view or view["kind"] != "inventory":
            return []
        annotate(view, session.magic)
        return view["options"]

    def restores(row: dict) -> bool:
        return row.get("category") == "Potions" and self_restoration(row.get("effects"), effect)

    def restoring() -> list[tuple[int, str]] | None:
        book = session.cur.get("possessions") or {}
        if not book.get("items_complete") or not isinstance(book.get("items"), list):
            return None
        told = ((item["count"], session.magic.describe(item.get("id"))) for item in book["items"]
                if item.get("ft") == 40 and item.get("count"))
        return [(count, str(info.get("name") or "")) for count, info in told
                if self_restoration(info.get("effects"), effect)]

    def carried() -> int | None:
        rows = restoring()
        return None if rows is None else sum(count for count, _ in rows)

    session._potions_full = False
    if fits is None:
        names = {_key(name) for _, name in restoring() or () if name}
    fits, stock = fits or restores, stock or carried
    before = stock()
    if not before:
        return None, 0, 0
    tap("inventory")
    rows = menu()
    if rows and not any(fits(r) for r in rows):
        tab = next((r for r in rows if r["label"] == "Alchemy tab"), None)
        if tab is not None:
            out = skills.menu_select(session, tab["i"])
            steps += out["steps"]
            frames += out["frames"]
            rows = menu()
    # c28 t4791. Restore Magicka was just below the visible Restore Fatigue
    # stacks. The inventory remembers its scroll position across visits.
    # Veyra's 30 Restore Health stood just above the pane. Six pages down and six up again brought the list
    # back to where it was, and the pack was closed at 88 of 488 health, three times in a row (AI-882).
    there = "unknown"
    if names and rows and not any(fits(r) for r in rows):
        out = skills.bring_up(session, lambda name: _key(name) in names)
        there, steps, frames = out["outcome"], steps + out["steps"], frames + out["frames"]
        rows = menu()
    for direction in ("Scroll down", "Scroll up") if there != "absent" else ():
        for _ in range(DRINK_PAGES):
            if any(fits(r) or r["label"] == "Alchemy tab" for r in rows):
                break
            scroll = next((r for r in rows if r["label"] == direction and r.get("_scroll_only")), None)
            if not scroll:
                break
            out = skills.menu_select(session, scroll["i"])
            steps += out["steps"]
            frames += out["frames"]
            rows = menu()
            if out["outcome"] != "scrolled":
                break
    row = next((r for r in rows if fits(r)), None)
    if row is not None:
        out = skills.menu_select(session, row["i"])
        steps += out["steps"]
        frames += out["frames"]
        asks = v3.menu_of(session.cur, width=session.opt.width, height=session.opt.height, clean=True) or {}
        if asks.get("kind") == "message" and asks["options"]:
            session._potions_full = "any more potions" in str(asks).casefold()
            # With something on the blade already, or nothing in hand, there is only an "Ok". The same for
            # a fifth potion while four work. It stayed open, and ended a fight at 109 health (AI-519).
            said = next((r for r in asks["options"] if r["label"] == answer), asks["options"][0])
            out = skills.menu_select(session, said["i"])
            steps += out["steps"]
            frames += out["frames"]
    if menu():
        tap("tab")
    return (row["label"] if row is not None and stock() == before - 1 else None), steps, frames
