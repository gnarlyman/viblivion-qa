"""Which skill to raise when, so that every level gives +5 in three useful attributes (AI-364).

The rules, from PlayerCharacter.cpp:
- Every skill gain adds one to its attribute in the row being filled (AdvanceSkill, 8204).
- A major gain is counted after that. The tenth starts a new row (CheckIncrementedSkillAdvanceCount, 6064),
  so it still counts for its own level, and every later gain belongs to the next one, slept or not.
- Ten gains in an attribute give +5, and more give nothing more. Gains in an attribute that is not chosen are
  gone with the row (ResetAttributeSkillCount, 6260).
- Health is twice Endurance, plus a tenth of Endurance at each level-up, which is never paid back (6342).

This build's ten major gains come from Blade (Strength) and Heavy Armor (Endurance), so they are part of
the thirty gains a perfect level needs. The other twenty have to come from minor skills before the tenth
major one.
"""

from __future__ import annotations

from typing import Any

from vibqa.compare.ess_diff import _attribute_bonus_mult
from vibqa.play import kit
from vibqa.play.state.memory import world_memory

FULL = 10  # gains for +5
ENOUGH = 8  # gains for +4
MAJORS = 10  # major gains in a level
CAP = 100
RESERVE = 2  # one fight can raise both major skills before the next decision (Codex, leveling_review.md)
OVERDUE = 8  # gains past ten in the chosen attributes: from here on +4 is taken, as more is lost than won
LEAST = 4  # a bonus below this is only taken when nothing better is on offer
# What this build gets from each attribute: health, blows and carrying, magicka for healing, then the rest.
VALUE = {"Endurance": 10.0, "Strength": 3.0, "Willpower": 2.5, "Agility": 1.2, "Speed": 1.0,
         "Intelligence": 2.0, "Personality": 0.2, "Luck": 0.6}
TARGETS = ("Endurance", "Strength", "Willpower")
# Ten Strength gains are some 450 landed blows, 90 foes a level. With a Mysticism or Conjuration spell,
# Intelligence takes its place: safe casts of an unused major, and more magicka to heal with.
CASTER = ("Endurance", "Intelligence", "Willpower")
STRENGTH_LEAD = 4  # Strength gains that keep Strength the third attribute of a level
MAJOR = {"Endurance": "Heavy Armor", "Strength": "Blade", "Intelligence": "Mysticism"}
MINOR = {"Endurance": ("Block", "Armorer"), "Strength": ("Blunt",),
         "Willpower": ("Restoration", "Destruction"), "Intelligence": ("Alchemy",),
         "Speed": ("Acrobatics",)}  # leaps.py: on the road, at no cost
ATTRIBUTE = {"Heavy Armor": "Endurance", "Block": "Endurance", "Armorer": "Endurance", "Blade": "Strength",
             "Blunt": "Strength", "Hand To Hand": "Strength", "Restoration": "Willpower",
             "Destruction": "Willpower", "Alteration": "Willpower", "Alchemy": "Intelligence",
             "Conjuration": "Intelligence", "Mysticism": "Intelligence", "Security": "Agility",
             "Sneak": "Agility", "Marksman": "Agility", "Athletics": "Speed", "Acrobatics": "Speed",
             "Light Armor": "Speed", "Mercantile": "Personality", "Speechcraft": "Personality",
             "Illusion": "Personality"}


# Majors this build never fights with. Their spells end a level when its bonuses are ready: about seven casts
# of Starlight a gain, where Blade takes 44 blows. Effect name to skill, self spells only, cheapest first.
FINISHERS = {"Light": "Illusion", "Detect Life": "Mysticism", "Dispel": "Mysticism", "Night-Eye": "Illusion",
             "Summon Skeleton": "Conjuration", "Summon Zombie": "Conjuration", "Summon Ghost": "Conjuration"}


def finisher(session: Any, attribute: str | None = None) -> tuple[str, str] | None:
    """(spell, skill) that raises an unused major skill, from the spells the player knows. With `attribute`,
    one that counts toward it."""
    magic = getattr(session, "magic", None)
    saved = getattr(session, "saved_stats", None) or {}
    majors = (saved.get("custom_class") or {}).get("major_skills") or ()
    order, best = list(FINISHERS), None
    for row in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("spells") or ():
        info = magic.describe(str(row.get("id"))) if magic else {}
        effects = (info or {}).get("effects") or []
        if info and info.get("kind") == "spell" and len(effects) == 1 and effects[0].get("range") == "self":
            name = effects[0].get("effect")
            if attribute and ATTRIBUTE.get(FINISHERS.get(name, "")) != attribute:
                continue
            if FINISHERS.get(name) in majors and (best is None or order.index(name) < best[0]):
                best = order.index(name), info["name"], FINISHERS[name]
    return best[1:] if best else None


# Effects of Alteration on herself, the one she needs least magicka for first.
CHANGES = ("Shield", "Water Walking", "Water Breathing", "Feather", "Fire Shield", "Frost Shield",
           "Shock Shield")
HEAL_GOAL = 49  # readiness.SKILLS
HEAL_RANK = 25  # Restoration for Heal Major Wounds


def slow(session: Any) -> list[str]:
    """The skills that practice hardly raises any more. It never gets faster again, so the list is kept with
    the storage state. rt_shara_11 cast 513 times for two points of Restoration: seven minutes of its first
    fourteen (AI-579)."""
    state = getattr(session, "_stash", None)
    if not isinstance(state, dict):
        return world_memory(session).slow_practice
    return state.setdefault("slow_practice", [])


def heals_enough(session: Any, rank: int | None) -> bool:
    """Restoration 49 is what one character had at Kvatch. What it is for is asked for by itself: a heal of
    25 points, and potions. Practice stops at 90 casts for a point, near 38 for whoever has no talent for it.
    batch1_knight stood at 39 of 49 through fifteen sessions, with all but a hammer ready (AI-792)."""
    return (rank or 0) >= HEAL_GOAL or (rank or 0) >= HEAL_RANK and "Restoration" in slow(session)


def will_spell(session: Any) -> tuple[str, str] | None:
    """(spell, skill) for Willpower once her healing is good enough for Kvatch (AI-392), or as good as
    practice makes it (AI-792).

    The game counts 4.0 points for a cast of Alteration and 0.6 for one of Restoration, and a low rank needs
    few. Shara cast her heal 269 times for one gain at Restoration 74, with Alteration at 5: one cast."""
    magic, saved = getattr(session, "magic", None), current(session)
    skills, majors = saved.get("skills") or {}, (saved.get("custom_class") or {}).get("major_skills") or ()
    if not heals_enough(session, skills.get("Restoration")) or "Alteration" in majors or getattr(
            session, "_will_spell_failed", False):
        return None
    best = None
    for row in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("spells") or ():
        info = magic.describe(str(row.get("id"))) if magic else {}
        effects = (info or {}).get("effects") or []
        if not effects or info.get("kind") != "spell" or any(
                e.get("range") != "self" or e.get("effect") not in CHANGES for e in effects):
            continue
        order = len(effects), CHANGES.index(effects[0]["effect"])
        if best is None or order < best[0]:
            best = order, info["name"]
    return (best[1], "Alteration") if best else None


BLADE_GOAL = 46  # readiness.SKILLS


def blade_short(saved: dict[str, Any]) -> bool:
    """Blade is ranks away from what Kvatch needs: major gains go to it, Intelligence comes from brewing.

    A blow is worth half a point whatever it does, so nine ranks are some 480 blows. Casting Mysticism with
    the same gains only added a level (nat_01_zzd had Blade 37 at level 4)."""
    blade = (saved.get("skills") or {}).get("Blade")
    return saved.get("caster") is True and (saved.get("level") or 0) >= 4 and (
        type(blade) is int and blade < BLADE_GOAL - 1)


BLADE_LEAD = 10.0  # points, some twenty blows


def blade_next(saved: dict[str, Any]) -> bool:
    """Blade is so far ahead of Heavy Armor within its rank that a fight brings Blade first. nat_01_zzzd had
    20 points in Blade, 2 in Heavy Armor, one gain left and one Strength missing: a Blade rank gives both."""
    used = saved.get("skill_usage") or {}
    blade, armor = used.get("Blade"), used.get("Heavy Armor")
    return isinstance(blade, (int, float)) and isinstance(armor, (int, float)) and blade - armor >= BLADE_LEAD


def casting(session: Any) -> bool:
    """Whether to cast for Intelligence now."""
    if blade_short(current(session)):
        return False
    level = plan(current(session))
    return may_cast(level.get("open") or level) and finisher(session, "Intelligence") is not None


def may_cast(level: dict[str, Any]) -> bool:
    """Not into the last major gains while Endurance or Willpower is short: a fight for them can raise two."""
    need = level.get("need") or {}
    if "Intelligence" not in need:
        return False
    if set(need) == {"Intelligence"}:
        return level["minors"] <= 0 or level["majors_left"] > 1  # the rest of it comes from brewing
    return level["majors_left"] > RESERVE


def finishing(session: Any) -> bool:
    """All bonuses of the open level are ready, and none is waiting for a bed."""
    level = plan(current(session))
    return level.get("state") == "building" and not level["need"]


def add_gain(saved: dict[str, Any], skill: str, majors: set[str]) -> dict[str, Any]:
    """`saved` after one more gain in `skill`, as the game counts it."""
    rows = [dict(r) for r in saved["attribute_skill_counts"]]
    out = {**saved, "attribute_skill_counts": rows, "skills": dict(saved.get("skills") or {})}
    if skill in out["skills"]:
        out["skills"][skill] += 1
    if name := ATTRIBUTE.get(skill):
        rows[0][name] = rows[0].get(name, 0) + 1
    if skill in majors:
        out["skill_advance_count"] = saved["skill_advance_count"] + 1
        if out["skill_advance_count"] % MAJORS == 0:
            rows.insert(0, dict.fromkeys(rows[0], 0))
            out["ready_to_level_up"] = True
    return out


def current(session: Any) -> dict[str, Any]:
    """The last save with the gains the game has announced since. In a fight the save lags behind."""
    saved = getattr(session, "saved_stats", None) or {}
    if not readable(saved):
        return saved
    majors = _majors(saved)
    for skill in getattr(session, "_unsaved_gains", None) or ():
        saved = add_gain(saved, skill, majors)
    return {**saved, "caster": True} if finisher(session, "Intelligence") else saved


OTHER_ARM = {"Blade": "Blunt", "Blunt": "Blade"}


def _majors(saved: dict[str, Any]) -> set[str]:
    return set((saved.get("custom_class") or {}).get("major_skills") or MAJOR.values())


def trainable(session: Any) -> frozenset[str]:
    """The weapon skills in which a weak weapon can still gain her something, in this level or a later one.

    Every blow trains the same, so a weak weapon trains faster, and kills slower. Veyra had Strength 100 and
    Blade 100, still drew a mace for each weak enemy, and took twice as long over it. The skill she fights
    with is worth it for Strength, or as a major skill for the next level. The other one is worth it for
    Strength alone, and only where it spares the major gains."""
    saved, mine = current(session), kit.weapon(session)
    ranks, majors = saved.get("skills") or {}, _majors(saved)
    grows = (saved.get("attributes") or {}).get("Strength", 0) < CAP
    return frozenset(s for s in OTHER_ARM if ranks.get(s, 0) < CAP and (
        grows or s in majors if s == mine else grows and s not in majors))


def arm_to_train(session: Any) -> str | None:
    """The weapon skill to train now on a weak enemy. None: nothing is gained, so it is her best weapon."""
    level, mine = plan(current(session)), kit.weapon(session)
    level, major = level.get("open") or level, mine in _majors(current(session))
    # The plan says "Blunt" for a skill that costs no major gain.
    skill = OTHER_ARM[mine] if major and level.get("weapon") == "Blunt" else mine
    if skill == mine and not major and "Strength" not in level.get("need", ("Strength",)):
        return None
    return skill if skill in trainable(session) else None


def by_the_way(saved: dict[str, Any], ready: bool) -> frozenset[str]:
    """What this level still misses and no trip is worth: what stands in for her own three once those are
    full, when she is fit for a hard fight. batch1_neutral_124, level 33, gathered four times and crossed
    Anvil for ingredients in the middle of a quest, for four gains of Intelligence."""
    level = plan(saved)
    need = (level.get("open") or level).get("need") or {}
    own = CASTER if saved.get("caster") is True else TARGETS
    return frozenset(need).difference(own) if ready else frozenset()


def readable(saved: dict[str, Any]) -> bool:
    rows = saved.get("attribute_skill_counts")
    return bool(rows and saved.get("attributes") and type(saved.get("skill_advance_count")) is int
                and all(isinstance(r, dict) for r in rows))


def best_three(row: dict[str, int], base: dict[str, int]) -> list[str]:
    """What to choose on the level-up screen, by `rank`."""
    names = [n for n in row if base.get(n, CAP) < CAP]
    return sorted(names, key=lambda n: rank(
        n, min(CAP - base[n], _attribute_bonus_mult(row.get(n, 0))), CAP - base[n]))[:3]


def on_screen(rows: list[dict[str, Any]], base: dict[str, int]) -> list[str]:
    """`best_three` from the bonuses the level-up screen itself shows."""
    room = {r["attribute"]: CAP - base[r["attribute"]] for r in rows}
    bonus = {r["attribute"]: min(r["bonus"], room[r["attribute"]]) for r in rows}
    return sorted((n for n in room if room[n] > 0), key=lambda n: rank(n, bonus[n], room[n]))[:3]


def rank(name: str, points: int, room: int) -> tuple[bool, bool, float]:
    """Order of choice: Endurance always, then full bonuses before poor ones, then the most useful."""
    return name != "Endurance", points < min(LEAST, room), -VALUE.get(name, 0.0) * points


def _targets(row: dict[str, int], base: dict[str, int], caster: bool = False) -> list[str]:
    """The three attributes this level is built for: the useful ones, then whatever is furthest on."""
    strong = row.get("Strength", 0)
    mind = caster and not (strong >= STRENGTH_LEAD and strong > row.get("Intelligence", 0))
    first = CASTER if mind else TARGETS
    open_ = [n for n in first if base.get(n, CAP) < CAP]
    # With Endurance and Willpower at 100 others take their place: first those she has a way to raise. The
    # levels 11 to 13 of Mazgra gave +2 or +3 each, as nothing worked toward Speed and Strength (AI-641).
    rest = sorted((n for n in row if n not in first and n != "Luck" and base.get(n, CAP) < CAP),
                  key=lambda n: (n not in MINOR, -min(row[n], FULL), -VALUE.get(n, 0.0)))
    return (open_ + rest)[:3]


def _gains(name: str, base: dict[str, int]) -> int:
    """Gains that fill this attribute's bonus. Close to 100 fewer are needed."""
    room = CAP - base[name]
    return next((c for c in range(FULL + 1) if _attribute_bonus_mult(c) >= min(room, 5)), FULL)


def plan(saved: dict[str, Any]) -> dict[str, Any]:
    """Where this level stands. `state`:

    building - `need`: gains still missing in each attribute. `majors_left` before the level is fixed.
               `minors`: of those needs, what the major gains left cannot cover, so minor skills have to.
               `safe`: major gains that may still be made while something is missing. At 0, `hold`.
               `weapon`: the skill to fight weak foes with.
    waiting  - the level is earned and fixed: sleep, and `raise` these. `missed` is what fell short.
               `queued` levels wait. `open` is the plan of the next one, which gains already go to.
    unknown  - nothing was read."""
    if not readable(saved):
        return {"state": "unknown"}
    rows, base = saved["attribute_skill_counts"], saved["attributes"]
    if saved.get("ready_to_level_up") is True:
        row = rows[-1]
        chosen = best_three(row, base)
        return {"state": "waiting", "raise": chosen,
                "missed": {n: _gains(n, base) - row[n] for n in chosen if row[n] < _gains(n, base)},
                "bonuses": {n: min(CAP - base[n], _attribute_bonus_mult(row[n])) for n in chosen},
                "queued": max(1, len(rows) - 1), "open": _open_row(saved)}
    return _open_row(saved)


def _open_row(saved: dict[str, Any]) -> dict[str, Any]:
    """The plan of the row being filled."""
    row, base = saved["attribute_skill_counts"][0], saved["attributes"]
    want = _targets(row, base, saved.get("caster") is True)
    # The user, at 19 Endurance and 14 Willpower gains with Strength at 7, asked whether this was planned
    # efficiency or poor planning. Every further minor gain is lost until the level is over.
    late = sum(max(0, row.get(n, 0) - FULL) for n in want) >= OVERDUE
    # Agility and the like stand in once the useful ones are full. She has no way to train them on purpose, so
    # they take what came by itself, and the level does not wait for more.
    goal = {n: _gains(n, base) if n in MINOR else min(row.get(n, 0), _gains(n, base)) for n in want}
    if late:
        # Keep the full bonus on the card if it is already secured, even if +4 would now suffice.
        for n in want:
            if n != "Endurance" and row.get(n, 0) < goal[n]:
                goal[n] = min(goal[n], ENOUGH)
    need = {n: goal[n] - row.get(n, 0) for n in want if row.get(n, 0) < goal[n]}
    left = max(0, MAJORS - saved["skill_advance_count"] % MAJORS)
    by_major = sum(n for name, n in need.items() if name in MAJOR)
    # The last major gains are not counted on: in a fight nobody chooses whether Blade or Heavy Armor rises.
    # With only Strength missing the heavy pieces come off for practice (chores.ready_armor), so a fight
    # raises one of the two at most, and one gain in hand is enough.
    reserve = {("Strength",): 1, ("Intelligence",): 0}.get(tuple(need), RESERVE)
    if need == {"Strength": 1} and blade_next(saved):
        reserve = 0
    minors = sum(need.values()) - min(by_major, max(0, left - reserve))
    safe = left - reserve if need else left
    if tuple(need) == ("Intelligence",) and blade_short(saved):
        safe = left - 1  # brewing fills it. The last gain waits for that
    elif tuple(need) == ("Intelligence",):
        safe = max(0, left - need["Intelligence"])  # cast the rest: a fight would take gains from it
    # Blade can cover Strength only with the major gains Heavy Armor does not need.
    blunt = need.get("Strength", 0) > max(0, left - reserve - need.get("Endurance", 0))
    return {"state": "building", "raise": want, "counts": {n: row.get(n, 0) for n in want}, "need": need,
            "target_gains": goal,
            "target_bonus": {n: min(CAP - base[n], _attribute_bonus_mult(goal[n])) for n in want},
            "majors_left": left, "minors": minors, "safe": safe, "hold": safe <= 0,
            "tight": minors > 0, "weapon": "Blunt" if blunt or safe <= 0 else "Blade"}


def strength_training(level: dict[str, Any]) -> str:
    """Keep both cards aligned with the planned weapon for a lone practice foe (nat_01_y)."""
    if level["weapon"] == "Blunt":
        return "Train Blunt first with a club or mace on a lone weak foe. Blunt adds no major gains."
    return "Train Blade on a lone weak foe. Each Blade gain uses one major gain."


def health(base_endurance: int, level_bonus: float) -> int:
    return int(2 * base_endurance + level_bonus)


def forecast(
    saved: dict[str, Any], goals: dict[str, int], max_hp: float | None, levels: int = 12,
    *, finish_with_spell: bool = False,
) -> dict[str, Any]:
    """Take earned levels oldest first, then project perfect levels starting with the open row.

    Major goals share ten gains a level. A minor goal gets the ten its attribute can use, no more."""
    if not readable(saved):
        return {}
    skills, base = dict(saved.get("skills") or {}), dict(saved["attributes"])
    level = saved.get("level") or 1
    extra = (max_hp or 2 * base["Endurance"]) - 2 * base["Endurance"]
    now = plan(saved)
    queued = now.get("queued", 0)
    # The spell consumes the remaining major gains in this row. Later rows still get all ten.
    majors = 0 if finish_with_spell else now.get("open", now)["majors_left"]
    rows = saved["attribute_skill_counts"]
    room = {n: max(0, FULL - rows[0].get(n, 0)) for n in TARGETS}
    out: list[dict[str, Any]] = []
    reached: dict[str, int] = {}
    for i in range(levels):
        if i < queued:
            # The saved skills already include these gains. Leave the open row's budget intact.
            row = rows[-1 - i]
            bonuses = {n: _attribute_bonus_mult(row[n]) for n in best_three(row, base)}
        else:
            for name in sorted((n for n in goals if n in MAJOR.values()),
                               key=lambda n: skills.get(n, 0) - goals[n]):
                step = min(majors, max(0, goals[name] - skills.get(name, 0)))
                skills[name] = skills.get(name, 0) + step
                majors -= step
            for name in goals:
                if name not in MAJOR.values():
                    left = room.get(ATTRIBUTE.get(name, ""), FULL)
                    step = min(left, max(0, goals[name] - skills.get(name, 0)))
                    skills[name] = skills.get(name, 0) + step
            majors, room = MAJORS, dict.fromkeys(TARGETS, FULL)
            bonuses = dict.fromkeys(TARGETS, 5)
        for name, target in goals.items():
            if skills.get(name, 0) >= target:
                reached.setdefault(name, level)
        for name, points in bonuses.items():
            base[name] = min(CAP, base[name] + points)
        level += 1
        extra += int(0.1 * base["Endurance"])
        out.append({"level": level, "Endurance": base["Endurance"],
                    "health": health(base["Endurance"], extra)})
        if all(n in reached for n in goals) and len(out) >= max(4, queued):
            break
    slowest = max(goals, key=lambda n: reached.get(n, 99)) if goals else None
    return {"levels": out, "reached_at_level": reached, "slowest": slowest}
