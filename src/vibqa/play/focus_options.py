"""Compare whole open-window training plans without choosing one."""

from itertools import combinations
from typing import Any

from vibqa.play import advancement, belongings

_ACTIVITY = {
    "Athletics": "Travel on foot when useful",
    "Sneak": "Scout an occupied area when needed",
}


def _work_sources(session, obs, ranks):
    inventory = obs.get("possessions") or {}
    sources = {
        skill: {"activity": activity}
        for skill, activity in _ACTIVITY.items() if skill in ranks
    }
    for skill, gear in belongings.training_examples(session, ranks).items():
        sources[skill] = {"equipped_or_known": gear[0]}
    if "Block" in ranks:
        # The observed shield or weapon is a prerequisite, not proof a particular fight will train Block.
        worn = [
            row for row in belongings._rows(session, inventory, False)
            if row.get("equipped") is True and row["name"] != "unknown"
        ]
        shield = next((row["name"] for row in worn if "shield" in row.get("slots", ())), None)
        guard = shield or next((row["name"] for row in worn if row.get("skill") in ("Blade", "Blunt")), None)
        if guard:
            sources["Block"] = {"guard_with": guard}
    if "Alchemy" in ranks and getattr(session, "magic", None):
        # Only a held pair qualifies here. The wider recipe query can look for missing ingredients.
        if recipe := belongings.field_recipe(session, dict(obs, nearby=[])):
            sources["Alchemy"] = {"held_recipe": recipe["effect"]}
    return sources


def _card(names, rows, ranks, major_left, sources, local_leads):
    plan = advancement._focus_progress(names, rows, ranks, major_left)
    card: dict[str, Any] = {
        "focus": list(names),
        "ranks_to_plus_4": plan.get("ranks_to_plus_4", {}),
    }
    if "focus_limit" in plan:
        card["limit"] = plan["focus_limit"]
    for key in ("minor_ranks_needed_at_least", "major_ranks_reserved", "minor_ranks_required_by_attribute"):
        if key in plan:
            card[key] = plan[key]
    for group in ("minor", "major"):
        work = {
            name: skills for name in names if card["ranks_to_plus_4"].get(name)
            if (skills := [skill for skill in rows[name].get(group, ()) if skill in sources])
        }
        if work:
            card[f"{group}_work"] = work
    gaps = [name for name, left in card["ranks_to_plus_4"].items() if left]
    if "minor_ranks_needed_at_least" in card:
        # Optimistically spend every rank available from identified minor work
        # first, then allocate the shared major budget once across all attributes.
        # One-off leads are invitations to check availability, never guaranteed gains.
        remaining = {
            name: max(0, card["ranks_to_plus_4"][name] - sum(
                100 - ranks[s] for s in card.get("minor_work", {}).get(name, ())
            )) for name in gaps
        }
        major_capacity = sum(
            min(left, sum(100 - ranks[s] for s in card.get("major_work", {}).get(name, ())))
            for name, left in remaining.items()
        )
        if short := sum(remaining.values()) - min(major_left, major_capacity):
            card["ranks_lacking_work"] = short
    missing = [
        name for name in gaps if name not in card.get("minor_work", {})
        and any(ranks[skill] < 100 for skill in rows[name]["minor"])
    ]
    if missing and plan.get("minor_ranks_needed_at_least"):
        card["no_minor_work_identified"] = missing
    leads = {
        name: next(local_leads[skill] for skill in rows[name]["minor"] if skill in local_leads)
        for name in missing if any(skill in local_leads for skill in rows[name]["minor"])
    }
    if leads:
        card["possible_one_rank_leads"] = leads
    spill = [
        skill for name, row in rows.items() if name not in names or name not in gaps
        for skill in row.get("major", ()) if skill in sources
    ]
    if spill:
        card["major_work_outside_remaining_goals"] = spill
    return card


def _rank(card, sources):
    minor = card.get("minor_work", {})
    major = card.get("major_work", {})
    return (
        -sum(gap == 0 for gap in card["ranks_to_plus_4"].values()),
        card.get("ranks_lacking_work", 0),
        -len(minor),
        -sum(any("activity" not in sources[skill] for skill in skills) for skills in minor.values()),
        -len(minor.keys() | major.keys()),
        sum(card["ranks_to_plus_4"].values()),
        card["minor_ranks_needed_at_least"],
        -len(card.get("possible_one_rank_leads", {})),
    )


def compare(session: Any) -> dict:
    """Return possible focus tradeoffs using earned counters and positive resource evidence."""
    # Reuse the local offer checks also used by the opportunities consult.
    from vibqa.play import opportunities

    saved = getattr(session, "saved_stats", None) or {}
    training = getattr(session, "training", None)
    ranks = saved.get("skills") or {}
    major_left = advancement._major_gains_left(saved)
    if (
        not training or not training.profile(saved) or major_left is None
        or len(saved.get("attribute_skill_counts") or []) != 1
        or not all(
            type(ranks.get(skill)) is int and 1 <= ranks[skill] <= 100
            for skill in advancement.SKILL_NAMES
        )
    ):
        return {}
    rows = advancement.attributes(saved, training)["attributes"]
    if any(
        "gain_if_chosen" not in rows.get(name, {})
        for name, skills in advancement._GOVERNED_SKILLS.items() if skills
    ):
        return {}
    candidates = [
        name for name, row in rows.items()
        if row.get("plus_4", {}).get("status") in ("earned", "feasible")
    ]
    obs = session.cur
    purse = obs.get("possessions") or {}
    gold = belongings.gold_count(purse) if purse.get("items_complete") is True else None
    usable = {skill: rank for skill, rank in ranks.items() if rank < 100}
    sources = _work_sources(session, obs, usable)
    leads = {}
    for skill in usable:
        if (
            (price := training.lesson_estimate(usable[skill])) and gold is not None and price <= gold
            and opportunities.lesson_ok(session, gold, price)  # AI-261: lessons keep the gold reserve
        ):
            leads[skill] = {"skill": skill, "lesson_gold_estimate": price}
    trainers = opportunities._trainers(session, obs, leads.keys())
    leads = {
        skill: {**leads[skill], "trainer": trainer["name"]} for skill, trainer in trainers.items()
        if trainer["distance_xy"] <= 1500
    }
    for skill, book in opportunities._books(session, obs, set(usable)).items():
        if book["distance_xy"] <= 1500:
            leads[skill] = {"skill": skill, "book": book["name"]}

    focus = advancement.focus_names(getattr(session, "training_focus", ()))
    options = [
        _card(names, rows, ranks, major_left, sources, leads) for names in combinations(candidates, 3)
        if set(names) != set(focus)
    ]
    options = [card for card in options if "minor_ranks_needed_at_least" in card]
    options.sort(key=lambda card: _rank(card, sources))
    result = {"major_gains_left": major_left, "options": options[:3]}
    if len(focus) == 3:
        result["current"] = _card(focus, rows, ranks, major_left, sources, leads)
    if not options and "current" not in result:
        return {}
    if gold is not None:
        result["gold"] = gold

    displayed = [*result["options"], *([result["current"]] if "current" in result else [])]
    # Owning a tool doesn't establish an available lock or a damaged item.
    # Keep these leads out of the repeatable sources used in the rank budget.
    if purse.get("items_complete") is True:
        wanted = {
            skill for card in displayed for name, gap in card["ranks_to_plus_4"].items() if gap
            for skill in rows[name]["minor"] if skill in usable
        }
        if "Security" in wanted and (picks := belongings.item_count(purse, 0xA)):
            result.setdefault("tool_leads", {})["Security"] = {
                "lockpicks": picks, "survey": "locks",
                "check": "Check access and remaining picks before opening a useful container.",
            }
        gear_full = getattr(getattr(session, "progress", None), "gear_full_hp", None) is not None
        if "Armorer" in wanted and gear_full:
            result.setdefault("tool_leads", {})["Armorer"] = {
                "nothing_to_repair": "Your repair list was empty: all gear is at full condition. Armorer "
                                     "practice waits until gear wears in combat.",
            }
        elif "Armorer" in wanted:
            if wear := belongings.repair_options(session, purse):
                result.setdefault("tool_leads", {})["Armorer"] = wear
            elif hammers := belongings.item_count(purse, 0xC):
                result.setdefault("tool_leads", {})["Armorer"] = {
                    "repair_hammers": hammers,
                    "check": "Inspect worn gear with a Repair Hammer in Miscellaneous.",
                }
    used = {
        skill for card in displayed for group in ("minor_work", "major_work")
        for skills in card.get(group, {}).values() for skill in skills
    }
    result["work_sources"] = {}
    for skill, info in sources.items():
        if skill in used:
            if (pct := training.rank_progress(saved, skill)) is not None and pct >= 50:
                info["next_rank_pct_estimate"] = pct
            result["work_sources"][skill] = info
    return result
