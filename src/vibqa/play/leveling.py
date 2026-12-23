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

FULL = 10  # gains for +5
MAJORS = 10  # major gains in a level
CAP = 100
RESERVE = 2  # one fight can raise both major skills before the next decision (Codex, leveling_review.md)
LEAST = 4  # a bonus below this is only taken when nothing better is on offer
# What this build gets from each attribute: health, blows and carrying, magicka for healing, then the rest.
VALUE = {"Endurance": 10.0, "Strength": 3.0, "Willpower": 2.5, "Agility": 1.2, "Speed": 1.0,
         "Intelligence": 1.0, "Personality": 0.2, "Luck": 0.6}
TARGETS = ("Endurance", "Strength", "Willpower")
MAJOR = {"Endurance": "Heavy Armor", "Strength": "Blade"}
MINOR = {"Endurance": ("Block", "Armorer"), "Strength": ("Blunt",),
         "Willpower": ("Restoration", "Destruction")}
ATTRIBUTE = {"Heavy Armor": "Endurance", "Block": "Endurance", "Armorer": "Endurance", "Blade": "Strength",
             "Blunt": "Strength", "Hand To Hand": "Strength", "Restoration": "Willpower",
             "Destruction": "Willpower", "Alteration": "Willpower", "Alchemy": "Intelligence",
             "Conjuration": "Intelligence", "Mysticism": "Intelligence", "Security": "Agility",
             "Sneak": "Agility", "Marksman": "Agility", "Athletics": "Speed", "Acrobatics": "Speed",
             "Light Armor": "Speed", "Mercantile": "Personality", "Speechcraft": "Personality",
             "Illusion": "Personality"}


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
    majors = set((saved.get("custom_class") or {}).get("major_skills") or MAJOR.values())
    for skill in getattr(session, "_unsaved_gains", None) or ():
        saved = add_gain(saved, skill, majors)
    return saved


def readable(saved: dict[str, Any]) -> bool:
    rows = saved.get("attribute_skill_counts")
    return bool(rows and saved.get("attributes") and type(saved.get("skill_advance_count")) is int
                and all(isinstance(r, dict) for r in rows))


def best_three(row: dict[str, int], base: dict[str, int]) -> list[str]:
    """What to choose on the level-up screen, by `rank`."""
    names = [n for n in row if base.get(n, CAP) < CAP]
    return sorted(names, key=lambda n: rank(
        n, min(CAP - base[n], _attribute_bonus_mult(row.get(n, 0))), CAP - base[n]))[:3]


def rank(name: str, points: int, room: int) -> tuple[bool, bool, float]:
    """Order of choice: Endurance always, then full bonuses before poor ones, then the most useful."""
    return name != "Endurance", points < min(LEAST, room), -VALUE.get(name, 0.0) * points


def _targets(row: dict[str, int], base: dict[str, int]) -> list[str]:
    """The three attributes this level is built for: the useful ones, then whatever is furthest on."""
    open_ = [n for n in TARGETS if base.get(n, CAP) < CAP]
    rest = sorted((n for n in row if n not in TARGETS and n != "Luck" and base.get(n, CAP) < CAP),
                  key=lambda n: (-min(row[n], FULL), -VALUE.get(n, 0.0)))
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
    want = _targets(row, base)
    need = {n: _gains(n, base) - row.get(n, 0) for n in want if row.get(n, 0) < _gains(n, base)}
    left = max(0, MAJORS - saved["skill_advance_count"] % MAJORS)
    by_major = sum(n for name, n in need.items() if name in MAJOR)
    # The last major gains are not counted on: in a fight nobody chooses whether Blade or Heavy Armor rises.
    # With only Strength missing the heavy pieces come off for practice (chores.ready_armor), so a fight
    # raises one of the two at most, and one gain in hand is enough.
    reserve = 1 if set(need) == {"Strength"} else RESERVE
    minors = sum(need.values()) - min(by_major, max(0, left - reserve))
    safe = left - reserve if need else left
    # Blade can cover Strength only with the major gains Heavy Armor does not need.
    blunt = need.get("Strength", 0) > max(0, left - reserve - need.get("Endurance", 0))
    return {"state": "building", "raise": want, "counts": {n: row.get(n, 0) for n in want}, "need": need,
            "majors_left": left, "minors": minors, "safe": safe, "hold": safe <= 0,
            "tight": minors > 0, "weapon": "Blunt" if blunt or safe <= 0 else "Blade"}


def health(base_endurance: int, level_bonus: float) -> int:
    return int(2 * base_endurance + level_bonus)


def forecast(
    saved: dict[str, Any], goals: dict[str, int], max_hp: float | None, levels: int = 12,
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
    majors = now.get("open", now)["majors_left"]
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
