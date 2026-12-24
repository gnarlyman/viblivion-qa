"""Read player progression from an earned Oblivion save."""

from __future__ import annotations

import mmap
import struct
from dataclasses import dataclass, field
from itertools import combinations
from math import isfinite
from pathlib import Path
from struct import error as StructError
from typing import Any

from vibqa.compare.ess_diff import (
    ATTRIBUTE_NAMES,
    SKILL_NAMES,
    ChangeRecord,
    EssSaveData,
    _attribute_bonus_mult,
    _parse_actor_tail_fields,
    _parse_npc_change_record,
    _parse_player_achr_tail,
    parse_ess,
    resolve_iref,
)
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.v3 import MENU_NAMES

_PLAYER_BASE = (0x00000007, 35)  # NPC_
_PLAYER_REFERENCE = (0x00000014, 50)  # ACHR
_SCHOOLS = SKILL_NAMES[8:14]
_SPECIALIZATIONS = ("Combat", "Magic", "Stealth")
_USE_SETTINGS = {
    "fskillusefactor", "fskilluseexp", "fskillusemajormult", "fskilluseminormult", "fskillusespecmult",
    "ftrainingcostmult",
}
_SKILL_NOTICES = {f"Your {skill} skill increased.": skill for skill in SKILL_NAMES}
_REST_SUFFIX = " You should rest and meditate on what you've learned."
_GOVERNED_SKILLS = {
    "Strength": ("Blade", "Blunt", "Hand To Hand"),
    "Intelligence": ("Alchemy", "Conjuration", "Mysticism"),
    "Willpower": ("Alteration", "Destruction", "Restoration"),
    "Agility": ("Marksman", "Security", "Sneak"),
    "Speed": ("Acrobatics", "Athletics", "Light Armor"),
    "Endurance": ("Armorer", "Block", "Heavy Armor"),
    "Personality": ("Illusion", "Mercantile", "Speechcraft"),
    "Luck": (),
}


@dataclass
class Training:
    classes: dict[str, tuple[str, tuple[str, ...]]]
    gear: dict[str, str]
    schools: dict[str, str]
    descriptions: dict[str, str] = field(default_factory=dict)
    labels: dict[str, str | None] = field(default_factory=dict)
    specializations: dict[str, str] = field(default_factory=dict)
    playable_classes: set[str] = field(default_factory=set)
    skill_groups: dict[str, str] = field(default_factory=dict)
    use_settings: dict[str, float] = field(default_factory=dict)
    spell_min_skill: dict[str, int] = field(default_factory=dict)
    books: dict[str, str] = field(default_factory=dict)
    durability: dict[str, tuple[str, str, int, bool]] = field(default_factory=dict)
    book_labels: dict[str, str | None] = field(default_factory=dict)

    def profile(self, saved: dict) -> dict:
        key = saved.get("class_id")
        if custom := saved.get("custom_class"):  # its majors are in the save, not in the master file
            return dict(custom)
        entry = self.classes.get(key)
        if not entry:
            return {}
        profile = {"class": entry[0], "major_skills": list(entry[1])}
        if specialization := self.specializations.get(key):
            profile["specialization"] = specialization
        return profile

    def lesson_estimate(self, rank: int) -> int | None:
        """One paid rank at the last saved base skill. Live quotes take precedence."""
        rate = self.use_settings.get("ftrainingcostmult")
        if type(rank) is not int or not 1 <= rank < 100 or rate is None or rate <= 0:
            return None
        price = rank * rate
        return int(price) if isfinite(price) and price == int(price) else None

    def rank_progress(self, saved: dict, skill: str) -> int | None:
        """Whole percent toward the next skill rank, estimated from classic settings at the save."""
        row = self._rank_points(saved, skill)
        return min(99, int(row[0] / row[1] * 100)) if row else None

    def points_left(self, saved: dict, skill: str) -> float | None:
        """Points of use the next rank still takes, as of the save."""
        row = self._rank_points(saved, skill)
        return row[1] - row[0] if row else None

    def _rank_points(self, saved: dict, skill: str) -> tuple[float, float] | None:
        """(points of use in this rank, points the rank takes)."""
        rank = (saved.get("skills") or {}).get(skill)
        usage = (saved.get("skill_usage") or {}).get(skill)
        profile = self.profile(saved)
        group = self.skill_groups.get(skill)
        if (
            type(rank) is not int or not 1 <= rank < 100
            or type(usage) not in (int, float) or not isfinite(usage) or usage < 0
            or (saved.get("class_id") not in self.playable_classes and not saved.get("custom_class"))
            or group not in _SPECIALIZATIONS or "specialization" not in profile
        ):
            return None
        # Oblivion.esm supplies the factor and exponent. Absent multiplier records
        # use the original engine defaults. Never fill in invalid records.
        settings = self.use_settings
        factor, exponent = settings.get("fskillusefactor"), settings.get("fskilluseexp")
        major = skill in profile["major_skills"]
        scale = (
            settings.get("fskillusemajormult", 0.75) if major else settings.get("fskilluseminormult", 1.25)
        )
        spec = settings.get("fskillusespecmult", 0.75) if group == profile["specialization"] else 1.0
        if not all(v is not None and isfinite(v) and v > 0 for v in (factor, exponent, scale, spec)):
            return None
        try:
            threshold = (rank * factor) ** exponent * scale * spec
        except OverflowError:
            return None
        if not isfinite(threshold) or usage >= threshold:
            return None
        return usage, threshold

    def skill(self, item: dict) -> str | None:
        if item.get("kind") != "spell":
            return self.gear.get(item["id"])
        # A spell combining several schools uses its costliest effect. Decline to
        # assign it when the item profile alone cannot identify that effect.
        schools = {self.schools.get(e["code"]) for e in item.get("effects", [])}
        return schools.pop() if len(schools) == 1 else None

    def annotate(self, menu: dict | None, saved: dict) -> None:
        """A visible loot label can identify a skill before pickup when all variants agree."""
        if not menu or menu.get("kind") not in ("inventory", "container"):
            return
        profile = self.profile(saved)
        for row in menu.get("options", ()):
            label = row.get("label", "").casefold()
            if row.get("category") == "Books":
                skill = self.book_labels.get(label)
                if skill == "":
                    row["skill_book"] = False
            elif row.get("category") in ("Weapons", "Apparel", "Armor"):
                skill = self.labels.get(label)
            else:
                continue
            if skill:
                row["skill"] = skill
                if profile:
                    row["major"] = skill in profile["major_skills"]

    def annotate_reading(self, view: dict, raw: dict, saved: dict, opened: set[str]) -> None:
        """Identify a possible closing major before travelling to or opening a book."""
        rows = [r for r in view.get("survey") or () if r.get("type") == "BOOK" and r.get("skill")]
        target, seen = raw.get("target") or {}, view.get("target") or {}
        if (
            seen.get("type") == "BOOK" and target.get("form_type") == 21
            and seen.get("ref") and P.fmt_id(P.parse_hex_id(target.get("ref"))) == seen["ref"]
            and (base := P.fmt_id(P.parse_hex_id(target.get("base")))) in self.books
        ):
            seen["skill"] = self.books[base]
            if base in opened:
                seen["previously_opened"] = True
            else:
                rows.append(seen)
        if not rows or not (profile := self.profile(saved)):
            return
        gaps = (view.get("last_checkpoint") or {}).get("ranks_to_plus_4") or {}
        for row in rows:
            skill = row["skill"]
            row["major"] = skill in profile["major_skills"]
            if (
                not row["major"] or _major_gains_left(saved) != 1 or len(gaps) != 3
                or not 0 < saved.get("skills", {}).get(skill, 100) < 100
            ):
                continue
            left = {name: count - int(skill in _GOVERNED_SKILLS[name]) for name, count in gaps.items()}
            view.setdefault("book_if_rank_gained", {})[skill] = {
                "major_gains_left": 0,
                "still_short_of_plus_4": {name: n for name, n in left.items() if n > 0},
            }


def training(path: Path) -> Training:
    """Read the seven class skills, gear categories and schools from the running build's master."""
    result = Training({}, {}, {})
    seen_gear = set()
    kinds = {b"CLAS", b"ARMO", b"CLOT", b"WEAP", b"MGEF", b"SKIL", b"GMST", b"SPEL", b"BOOK"}
    with path.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records(kinds, buf, 0, len(buf)):
                subs = dict(E._subrecords(data))
                key = f"{fid:08X}"
                raw = subs.get(b"DATA", b"")
                if kind == b"SPEL" and len(spell := subs.get(b"SPIT", b"")) == 16:
                    spell_type, _, tier = struct.unpack_from("<III", spell)
                    if spell_type == 0 and tier <= 4:
                        result.spell_min_skill[key] = 25 * tier
                elif kind == b"BOOK":
                    title = E._zstr(subs.get(b"FULL", b"")).casefold()
                    subject = None
                    if len(raw) == 10 and raw[0] == 0:
                        if raw[1] < len(SKILL_NAMES):
                            subject = result.books[key] = SKILL_NAMES[raw[1]]
                        elif raw[1] == 255:
                            subject = ""  # No built-in skill. A quest script may still do something.
                    if title and result.book_labels.setdefault(title, subject) != subject:
                        result.book_labels[title] = None
                elif kind == b"GMST":
                    setting = E._zstr(subs.get(b"EDID", b"")).casefold()
                    if setting in _USE_SETTINGS:
                        result.use_settings[setting] = struct.unpack("<f", raw)[0] if len(raw) == 4 else 0
                elif kind == b"SKIL" and len(index := subs.get(b"INDX", b"")) == 4:
                    skill = struct.unpack("<I", index)[0] - 12
                    if 0 <= skill < len(SKILL_NAMES) and len(raw) == 20:
                        actor_value, _, group = struct.unpack_from("<III", raw)
                        if actor_value == skill + 12 and group < len(_SPECIALIZATIONS):
                            result.skill_groups[SKILL_NAMES[skill]] = _SPECIALIZATIONS[group]
                    desc = E._zstr(subs.get(b"DESC", b""))
                    if 0 <= skill < len(SKILL_NAMES) and desc:
                        result.descriptions[SKILL_NAMES[skill]] = desc[:250]
                elif kind == b"CLAS" and len(raw) >= 40:
                    skills = struct.unpack_from("<7I", raw, 12)
                    name = E._zstr(subs.get(b"FULL", b""))
                    if (
                        name
                        and len(set(skills)) == 7
                        and all(12 <= av < 12 + len(SKILL_NAMES) for av in skills)
                    ):
                        result.classes[key] = name, tuple(SKILL_NAMES[av - 12] for av in skills)
                        specialization = struct.unpack_from("<I", raw, 8)[0]
                        if specialization < len(_SPECIALIZATIONS):
                            result.specializations[key] = _SPECIALIZATIONS[specialization]
                        # The temporary chargen class has nominal majors but does not use their rates.
                        if len(raw) >= 44 and struct.unpack_from("<I", raw, 40)[0] & 1:
                            result.playable_classes.add(key)
                elif kind == b"WEAP" and len(raw) == 30:
                    weapon = struct.unpack_from("<I", raw)[0]
                    if weapon <= 3:
                        result.gear[key] = "Blade" if weapon <= 1 else "Blunt"
                    elif weapon == 5:
                        result.gear[key] = "Marksman"
                elif kind == b"ARMO" and len(biped := subs.get(b"BMDT", b"")) == 4:
                    result.gear[key] = "Heavy Armor" if biped[2] & 0x80 else "Light Armor"
                elif kind == b"MGEF" and len(raw) >= 16:
                    school = struct.unpack_from("<I", raw, 12)[0]
                    code = E._zstr(subs.get(b"EDID", b""))
                    if len(code) == 4 and school < len(_SCHOOLS):
                        result.schools[code] = _SCHOOLS[school]
                if kind in (b"ARMO", b"CLOT", b"WEAP"):
                    name = E._zstr(subs.get(b"FULL", b""))
                    label = name.casefold()
                    # Classic armor DATA stores health after rating and value. Weapons
                    # store it immediately after their type, speed, reach, flags and value.
                    if key in seen_gear:
                        result.durability.pop(key, None)
                    elif name and (kind, len(raw)) in ((b"ARMO", 14), (b"WEAP", 30)):
                        maximum = struct.unpack_from("<I", raw, 6 if kind == b"ARMO" else 20)[0]
                        if maximum:
                            result.durability[key] = (kind.decode(), name, maximum, b"ENAM" in subs)
                    seen_gear.add(key)
                    skill_name = result.gear.get(key)
                    if label and result.labels.setdefault(label, skill_name) != skill_name:
                        result.labels[label] = None
    return result


def _class_id(data: bytes, save: EssSaveData) -> str | None:
    """For a standard class the named player tail ends with a class iref and a zero word."""
    name = save.pc_name.encode("latin-1", errors="replace") + b"\x00"
    if len(name) > 255 or len(data) < len(name) + 9:
        return None
    if data[-len(name) - 9 : -8] != bytes([len(name)]) + name:
        return None
    index, extra = struct.unpack_from("<II", data, len(data) - 8)
    fid = resolve_iref(index, save.form_ids)
    return f"{fid:08X}" if not extra and 0 < fid < 0xFF000000 else None


_CLASS_DATA = struct.Struct("<3I7I12x")  # attributes, specialization, majors; then flags, services, training


def _custom_class(data: bytes, save: EssSaveData) -> tuple[str, dict[str, Any]] | None:
    """(class ID, profile) of a class the player made. PlayerCharacter::SaveGame writes the class ID after
    the player's name, and for the custom class TESClass::SaveGame adds its data, name and texture before
    the class it was based on. Every byte to the end of the record has to fit that."""
    name = save.pc_name.encode("latin-1", errors="replace") + b"\x00"
    if len(name) > 255:
        return None
    marker, found = bytes([len(name)]) + name, []
    at = data.find(marker)
    while at >= 0:
        pos = at + len(marker)
        at = data.find(marker, at + 1)
        if pos + 4 + _CLASS_DATA.size + 1 > len(data):
            continue
        fid = resolve_iref(struct.unpack_from("<I", data, pos)[0], save.form_ids)
        first, second, spec, *majors = _CLASS_DATA.unpack_from(data, pos + 4)
        end = pos + 4 + _CLASS_DATA.size
        texts = []
        for _ in range(2):
            size = data[end] if end < len(data) else len(data)
            texts.append(data[end + 1 : end + 1 + size])
            end += 1 + size
        if (
            end + 4 != len(data) or not 0 < fid < 0xFF000000 or not texts[0]
            or max(first, second) >= len(ATTRIBUTE_NAMES) or first == second or spec >= len(_SPECIALIZATIONS)
            or len(set(majors)) != 7 or not all(12 <= m < 12 + len(SKILL_NAMES) for m in majors)
        ):
            continue
        found.append((f"{fid:08X}", {
            "class": texts[0].decode("latin-1"), "major_skills": [SKILL_NAMES[m - 12] for m in majors],
            "specialization": _SPECIALIZATIONS[spec],
            "favored_attributes": [ATTRIBUTE_NAMES[first], ATTRIBUTE_NAMES[second]]}))
    return found[0] if len(found) == 1 else None


def _record(save: EssSaveData, form_id: int, form_type: int) -> ChangeRecord | None:
    matches = [record for record in save.change_records if record.form_id == form_id]
    if len(matches) != 1:
        return None
    record = matches[0]
    return record if record.form_type == form_type and len(record.data) == record.data_size else None


def _recharging_powers(player: ChangeRecord, save: EssSaveData) -> list[str]:
    """Positive evidence only. A missing or expired timer cannot establish readiness."""
    if player.version != 125 or player.flags & (0x8000 | 0x00200000):
        return []  # Unknown version or variable disposition/modifier lists.
    # The player appends its own fields after Actor::SaveGame. Locate a unique
    # actor block with a nonempty cast list and verify both sides of that list.
    data = player.data
    header = 7 + int(bool(player.flags & 0x40)) + 4 * int(bool(player.flags & 0x20000000))
    found = []
    for pos in range(header, len(data) - 46):
        count = data[pos]
        if not 1 <= count <= 64 or data[pos + 1]:
            continue
        end = pos + 2 + 8 * count + 37  # Fixed actor suffix in save version 125.
        if end > len(data):
            continue
        timers = (struct.unpack_from("<f", data, pos + 6 + i * 8)[0] for i in range(count))
        if not all(0.0001 < t <= 2880 for t in timers):
            continue
        tail = _parse_actor_tail_fields(
            data[:end], pos - header, player.flags, save.form_ids, player.version, is_acre=False
        )
        if (
            not tail or any(b not in (0, 1) for b in tail["flags_bytes"])
            or tail["dead_flag"] or tail["set_on_death"] or tail["life_state"] not in (None, 0)
            or tail["in_water"] not in (0, 1) or tail["quest_targ"] not in (0, 1)
        ):
            continue
        ids = tail["cast_powers"]
        if not all(ids) or len(set(ids)) != count:
            continue
        if found:
            return []
        found = [f"{fid:08X}" for fid in ids]
    return found


def snapshot(path: Path) -> dict[str, Any]:
    """Return available saved progression fields, or an empty mapping for an unreadable save.

    The NPC record contains base attributes and skill ranks. The player reference contains separate
    advancement counters and usage in the engine's saved units.
    """
    try:
        save = parse_ess(path)
    except (OSError, ValueError, IndexError, OverflowError, StructError):
        return {}
    if not save.parse_complete or save.pc_level < 1:
        return {}

    evidence: dict[str, Any] = {"level": save.pc_level}
    base = _record(save, *_PLAYER_BASE)
    if base is not None:
        npc = _parse_npc_change_record(base, save)
        if npc is not None and "skills" in npc:
            evidence["skills"] = dict(zip(SKILL_NAMES, npc["skills"], strict=True))
        if npc is not None and "attributes" in npc:
            evidence["attributes"] = dict(zip(ATTRIBUTE_NAMES, npc["attributes"], strict=True))
        if npc is not None and "factions" in npc:
            factions = npc["factions"]
            if len(dict(factions)) == len(factions) and all(form for form, _ in factions):
                evidence["faction_ranks"] = {f"{form:08X}": rank for form, rank in factions if rank >= 0}

    player = _record(save, *_PLAYER_REFERENCE)
    if player is not None:
        try:
            progress = _parse_player_achr_tail(player, save)
        except (ValueError, IndexError, StructError):
            progress = None
        if progress is not None:
            if powers := _recharging_powers(player, save):
                evidence["recharging_powers"] = powers
            if ref := _class_id(player.data, save):
                evidence["class_id"] = ref
            elif made := _custom_class(player.data, save):
                evidence["class_id"], evidence["custom_class"] = made
            evidence["ready_to_level_up"] = bool(progress["ready_to_level_up"])
            evidence["skill_advance_count"] = progress["skill_advance_count"]
            counts = progress["attribute_skill_counts"]
            if counts is not None:
                # Preserve row order across a JSON round trip, even when a level is pending.
                evidence["attribute_skill_counts"] = [
                    dict(zip(ATTRIBUTE_NAMES, row, strict=True)) for row in counts
                ]
            if progress["skill_usage"] is not None:
                evidence["skill_usage"] = dict(zip(SKILL_NAMES, progress["skill_usage"], strict=True))
    return evidence


def skill_notice(obs: dict, seen: dict[str, int]) -> bool:
    """A repeated HUD line can request a quiet sample once. Only the save proves a gain."""
    frame = obs.get("world_frame")
    if type(frame) is not int or frame < 0:
        return False
    fresh = False
    for line in obs.get("hud_since") or ():
        if not isinstance(line, str):
            continue
        text = " ".join(line.split())
        if skill := _SKILL_NOTICES.get(text.removesuffix(_REST_SUFFIX)):
            # The threshold notification supersedes an earlier ordinary gain in the same skill.
            key = "rest:" + skill if text.endswith(_REST_SUFFIX) else skill
            prior = seen.get(key)
            # The same notification can span several actions and a paused menu.
            if prior is None or frame < prior or frame - prior >= 300:
                fresh = True
            seen[key] = frame
    return fresh


def fresh_gains(obs: dict, seen: dict[str, int]) -> list[str]:
    """Skills the HUD says rose, each announcement once. `seen` is kept between calls."""
    frame = obs.get("world_frame")
    if type(frame) is not int or frame < 0:
        return []
    out = []
    for line in obs.get("hud_since") or ():
        text = " ".join(line.split()) if isinstance(line, str) else ""
        if skill := _SKILL_NOTICES.get(text.removesuffix(_REST_SUFFIX)):
            prior = seen.get(text)  # a line with the rest reminder is another gain than one without
            if prior is None or frame < prior or frame - prior >= 300:
                out.append(skill)
            seen[text] = frame
    return out


def gained(obs: dict, skill: str) -> bool:
    """The HUD just said this skill rose."""
    return any(
        isinstance(line, str)
        and _SKILL_NOTICES.get(" ".join(line.split()).removesuffix(_REST_SUFFIX)) == skill
        for line in obs.get("hud_since") or ())


def annotate_level_menu(menu: dict | None, saved: dict) -> None:
    """The screen previews each toggle immediately. Only the post-sleep save proves a gain."""
    if not menu or menu.get("kind") != "level_up":
        return
    options = menu.get("options", [])
    menu["can_confirm"] = any(row.get("label") == "Exit" for row in options)
    for row in options:
        label, detail = row.get("label", ""), row.get("detail", "")
        if label in ("+2", "+3", "+4", "+5"):
            value, _, name = detail.partition(" ")
            bonus = int(label)
        else:
            value, name, bonus = label, detail, 1
        if name not in ATTRIBUTE_NAMES or not value.isdecimal() or len(value) > 3:
            continue
        row.update(attribute=name, bonus=bonus, displayed=int(value))
        base = saved.get("attributes", {}).get(name)
        if saved.get("ready_to_level_up") is True and type(base) is int and 0 <= base < 100:
            delta = int(value) - base
            if delta in (0, min(bonus, 100 - base)):
                row["selected"] = delta > 0


def level_menu_edge(before: dict, after: dict, pending: bool = False) -> tuple[bool, bool]:
    """Return pending menu state and the edge into playable control, including blank fade samples."""
    previous = MENU_NAMES.get(before.get("menu_class") or before.get("top_menu"))
    current = MENU_NAMES.get(after.get("menu_class") or after.get("top_menu"))
    mode = after.get("mode")
    if current == "level_up":
        return True, False
    if mode == 2 or current is not None:
        return False, False
    saw_level_menu = pending or previous == "level_up"
    if after.get("fade_lock") or mode == 3:
        return saw_level_menu, False
    return False, saw_level_menu and mode == 1


def summary(saved: dict[str, Any], prior: dict[str, Any] | None = None) -> dict[str, Any]:
    """Small reminder from the last known save. Never infer readiness from a rank or counter."""
    result = {k: saved[k] for k in ("level", "ready_to_level_up", "skill_advance_count") if k in saved}
    old = (prior or {}).get("skills") or {}
    changed = {
        skill: {"from": old[skill], "to": rank}
        for skill, rank in (saved.get("skills") or {}).items()
        if skill in old and rank != old[skill]
    }
    if changed:
        result["rank_changes_since_previous_save"] = changed
    return result


def focus_names(value: object) -> tuple[str, ...]:
    """A preference, never evidence of a gain. Validate on both selection and resume."""
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return ()
    if not all(isinstance(name, str) and name in _GOVERNED_SKILLS for name in value):
        return ()
    return tuple(value) if len(set(value)) == 3 else ()


def _major_gains_left(saved: dict) -> int | None:
    used = saved.get("skill_advance_count")
    if type(used) is int and 0 <= used < 10 and saved.get("ready_to_level_up") is False:
        return 10 - used
    return None


def _headroom(skills: list[str], ranks: dict, unknown: int) -> int:
    total = 0
    for skill in skills:
        rank = ranks.get(skill)
        total += 100 - rank if type(rank) is int and 0 <= rank <= 100 else unknown
    return total


def _major_range(row: dict, ranks: dict, unknown: int) -> tuple[int, int]:
    gap = row["gains_to_4"]
    return max(0, gap - _headroom(row["minor"], ranks, unknown)), min(
        gap, _headroom(row["major"], ranks, unknown)
    )


def _plus_four(row: dict, skills: tuple[str, ...], ranks: dict, major_left: int) -> dict:
    if not skills or row["base"] > 96:
        return {"status": "impossible", "reason": "Attribute cap" if skills else "Luck gains at most 1"}
    if row["gains_to_4"] == 0:
        return {"status": "earned"}
    if _headroom(list(skills), ranks, 100) < row["gains_to_4"]:
        return {"status": "impossible", "reason": "Governing skill rank caps"}
    if "major" not in row:
        return {"status": "unknown"}
    required, _ = _major_range(row, ranks, 100)
    status = {"status": "unknown", "major_ranks_required_at_least": required}
    if required > major_left:
        status.update(status="impossible", reason="Remaining major ranks")
        return status
    known_min, known_max = _major_range(row, ranks, 0)
    if known_min <= min(known_max, major_left):
        status["status"] = "feasible"
    return status


def _closer_attribute(rows: dict, ranks: dict, gaps: dict, ranges: dict, major_left: int) -> dict | None:
    """Compare one swap against a feasible plan without changing the driver's priorities."""
    if len(gaps) != 3 or any(rows[k].get("plus_4", {}).get("status") == "unknown" for k in gaps):
        return None
    potential = sum(high for _, high in ranges.values())
    minor_min = sum(gaps.values()) - min(major_left, potential)
    best = None
    for name, row in rows.items():
        if name in gaps or row.get("plus_4", {}).get("status") not in ("earned", "feasible"):
            continue
        needed = row["gains_to_4"]
        lo, hi = _major_range(row, ranks, 0)
        for old, gap in gaps.items():
            saved = gap - needed
            old_lo, old_hi = ranges[old]
            minor_after = sum(gaps.values()) - saved - min(major_left, potential - old_hi + hi)
            if saved < 2 or lo > old_lo or minor_after > minor_min:
                continue
            if not best or saved > best["fewer_ranks"]:
                best = dict(name=name, ranks_to_plus_4=needed, could_replace=[old], fewer_ranks=saved)
            elif name == best["name"] and saved == best["fewer_ranks"]:
                best["could_replace"].append(old)
    return best


def _focus_progress(focus: tuple[str, ...], rows: dict, ranks: dict, major_left: int) -> dict:
    selected = {name: rows.get(name, {}) for name in focus}
    gaps = {name: row["gains_to_4"] for name, row in selected.items() if "gains_to_4" in row}
    out = {"ranks_to_plus_4": gaps} if gaps else {}
    limits = []
    for name, row in selected.items():
        forecast = row.get("plus_4", {})
        if forecast.get("status") != "impossible":
            continue
        if forecast["reason"] == "Remaining major ranks":
            if len(gaps) != len(focus):
                limits.append(f"{name} needs {forecast['major_ranks_required_at_least']} major ranks for +4")
        else:
            limits.append(f"{name}: {forecast['reason']}")
    if len(gaps) == len(focus) and all("major" in row for row in selected.values()):
        ranges = {name: _major_range(row, ranks, 100) for name, row in selected.items()}
        min_major = sum(low for low, _ in ranges.values())
        if min_major > major_left:
            needs = ", ".join(f"{name} needs {low}" for name, (low, _) in ranges.items() if low)
            limits.append(f"{needs} major ranks for +4. Only {major_left} remain.")
        elif not limits:
            out["minor_ranks_needed_at_least"] = sum(gaps.values()) - min(
                sum(high for _, high in ranges.values()), major_left
            )
            # The tenth major contributes to the level it closes. A zero minor
            # minimum alone doesn't tell the driver which rank would do that.
            if major_left == 1 and len(gaps) == 3 and sum(gaps.values()) == 1:
                last = next(name for name, gap in gaps.items() if gap)
                majors = [
                    skill for skill in selected[last]["major"]
                    if type(ranks.get(skill)) is int and 0 < ranks[skill] < 100
                ]
                if majors:
                    out["tenth_major_can_complete_focus"] = {
                        "if_next_major_is": majors,
                        "projected_gains": {
                            name: min(100 - row["base"], _attribute_bonus_mult(row["gains"] + gaps[name]))
                            for name, row in selected.items()
                        },
                    }
            if min_major:
                out["major_ranks_reserved"] = {name: lo for name, (lo, _) in ranges.items() if lo}
            if alternative := _closer_attribute(rows, ranks, gaps, ranges, major_left):
                out["closer_attribute"] = alternative
            if out["minor_ranks_needed_at_least"]:
                # Give each attribute every unreserved major slot in turn. Only
                # the remaining gap is compulsory there. The total is shared.
                free = major_left - min_major
                required = {
                    name: gaps[name] - possible for name, (low, high) in ranges.items()
                    if (possible := min(high, free + low)) < gaps[name]
                }
                if required:
                    out["minor_ranks_required_by_attribute"] = required
                options = {}
                for name, row in selected.items():
                    minors = [skill for skill in row["minor"] if ranks.get(skill, 100) < 100]
                    if gaps[name] and minors:
                        options[name] = minors
                if options:
                    out["minor_skills_for_focus"] = options
    if not limits:
        return out
    out["focus_limit"] = ". ".join(limits)
    candidates = [
        name for name, row in rows.items() if row.get("plus_4", {}).get("status") in ("earned", "feasible")
    ]
    alternatives = []
    for names in combinations(candidates, 3):
        required = sum(_major_range(rows[name], ranks, 0)[0] for name in names if "major" in rows[name])
        if required <= major_left:
            alternatives.append(names)
    if alternatives:
        alternatives.sort(key=lambda names: (
            -len(set(names).intersection(focus)), sum(rows[name]["gains_to_4"] for name in names), names,
        ))
        out["feasible_plus_4_focuses"] = [list(names) for names in alternatives[:3]]
    return out


def training_progress(
    saved: dict, prior: dict | None = None, focus: tuple[str, ...] = (), training: Training | None = None,
) -> dict:
    """Keep the feedback small between outings. Consult attributes for the full breakdown."""
    attribute_view = attributes(saved, training)
    current = attribute_view.get("attributes", {})
    projected = {k: row["gain_if_chosen"] for k, row in current.items() if "gain_if_chosen" in row}
    out = {}
    if projected:
        out["gain_if_chosen"] = projected
    if estimate := attribute_view.get("queued_gain_if_chosen_estimate"):
        out["queued_gain_if_chosen_estimate"] = estimate
        if carry := attribute_view.get("toward_following_level"):
            out["toward_following_level"] = carry
        if short := {k: estimate[k] for k in focus if k in estimate and estimate[k] < 4}:
            out["queued_focus_below_plus_4"] = short
            out["bonus_timing"] = attribute_view["note"]
    major_left = _major_gains_left(saved)
    near = {}
    if major_left is not None:
        out["major_gains_left"] = major_left
        if training:
            threshold = 50 if major_left <= 3 else 90
            near = {
                name: value for name in training.profile(saved).get("major_skills", [])
                if (value := training.rank_progress(saved, name)) is not None and value >= threshold
            }
            if near:
                out["major_progress_pct_estimate"] = dict(
                    sorted(near.items(), key=lambda item: -item[1])[:3]
                )
    if focus:
        out["focus"] = list(focus)
        if major_left is not None and len(saved.get("attribute_skill_counts") or []) == 1:
            # The next improvement can still be useful when +4 is out of reach.
            # This is a threshold per attribute, not a promise that all will fit.
            next_ranks = {}
            for name in focus:
                row = current.get(name, {})
                if (
                    name not in projected or not _GOVERNED_SKILLS[name]
                    or projected[name] >= 100 - row["base"]
                ):
                    continue
                for gains in range(row["gains"] + 1, 11):
                    if _attribute_bonus_mult(gains) > projected[name]:
                        next_ranks[name] = gains - row["gains"]
                        break
            if next_ranks:
                out["ranks_to_next_bonus"] = next_ranks
            out.update(_focus_progress(focus, current, saved.get("skills") or {}, major_left))
            if closing := out.get("tenth_major_can_complete_focus"):
                # A minor skill could still fill the gap. Those plans have no
                # reserved major, but an unrelated major now closes the window.
                competing = {
                    skill: pct for skill, pct in near.items()
                    if pct >= 80 and skill not in closing["if_next_major_is"]
                }
                if competing:
                    out["last_major_risk"] = {
                        "competing_skills_pct_estimate": competing,
                        "would_leave_below_plus_4": {
                            k: projected[k] for k in focus if k in projected and projected[k] < 4
                        },
                    }
                    if "Athletics" in competing:
                        out["last_major_risk"]["activity"] = "Travel by running or swimming raises Athletics."
            if training and (reserved := out.get("major_ranks_reserved")):
                margin = major_left - sum(reserved.values())
                competing = {
                    skill: pct for name, row in current.items() if name not in reserved
                    for skill in row.get("major", ())
                    if (pct := training.rank_progress(saved, skill)) is not None and pct >= 80
                }
                if competing and len(competing) >= margin:
                    out["major_pressure"] = {
                        "available_outside_reservations": margin,
                        "competing_skills_pct_estimate": competing,
                        "if_each_gains_one": "focus impossible" if len(competing) > margin else "no margin",
                    }
    previous = (prior or {}).get("attributes") or {}
    changed = {
        k: v - previous[k] for k, v in (saved.get("attributes") or {}).items()
        if k in previous and v != previous[k]
    }
    if changed:
        out["base_attribute_changes"] = changed
    return out


def _queued_offer_estimate(saved: dict, rows: dict) -> dict[str, int]:
    if (
        saved.get("ready_to_level_up") is not True
        or type(saved.get("skill_advance_count")) is not int
        or saved["skill_advance_count"] != 10
        or len(saved.get("attribute_skill_counts") or []) != 2
    ):
        return {}
    # At exactly ten advances the second row supplies the offers. AI-221
    # also verified that later minor gains in the first row survive sleep.
    offer = {}
    for name in ATTRIBUTE_NAMES:
        row = rows.get(name, {})
        pending = row.get("saved_rows", [])
        if (
            "base" not in row or len(pending) != 2 or not 0 <= pending[0].get("gains", -1) <= 127
            or not 0 <= pending[1].get("gains", -1) <= 127
        ):
            return {}
        offer[name] = min(pending[1]["bonus"], 100 - row["base"])
    return offer


def attributes(saved: dict, training: Training | None = None) -> dict:
    """Show saved base attributes and the bonuses earned from skill increases in each saved row."""
    bases = saved.get("attributes") or {}
    counts = saved.get("attribute_skill_counts") or []
    profile = training.profile(saved) if training else {}
    major_left = _major_gains_left(saved)
    ranks = saved.get("skills") or {}
    rows = {}
    for name, skills in _GOVERNED_SKILLS.items():
        row: dict[str, Any] = {}
        base = bases.get(name)
        if type(base) is int and 1 <= base <= 100:
            row["base"] = base
        bonuses = []
        for level in counts:
            gains = level.get(name)
            # Signed bytes can wrap. Never interpret missing or negative counters as zero.
            if type(gains) is int and gains >= 0 and (skills or gains == 0):
                bonuses.append({"gains": gains, "bonus": _attribute_bonus_mult(gains)})
            else:
                bonuses.append({})
        if len(bonuses) == 1 and bonuses[0]:
            row.update(bonuses[0])
            if "base" in row:
                row["gain_if_chosen"] = min(row["bonus"], 100 - base)
                if skills and base <= 96 and saved.get("ready_to_level_up") is False:
                    row["gains_to_4"] = max(0, 8 - row["gains"])
        elif len(bonuses) > 1 and any(bonuses):
            row["saved_rows"] = bonuses
        if not row:
            continue
        if profile:
            row["major"] = [skill for skill in skills if skill in profile["major_skills"]]
            row["minor"] = [skill for skill in skills if skill not in profile["major_skills"]]
        else:
            row["skills"] = list(skills)
        if major_left is not None and "gain_if_chosen" in row:
            row["plus_4"] = _plus_four(row, skills, ranks, major_left)
        rows[name] = row
    if not rows:
        return {"outcome": "unavailable", **summary(saved)}
    result = {"outcome": "read", "source": "last checkpoint", **summary(saved), "attributes": rows}
    if profile:
        result["class"] = profile["class"]
        if "specialization" in profile:
            result["specialization"] = profile["specialization"]
    if estimate := _queued_offer_estimate(saved, rows):
        result["queued_gain_if_chosen_estimate"] = estimate
        if carry := {k: v for k, v in counts[0].items() if k in ATTRIBUTE_NAMES and v}:
            result["toward_following_level"] = carry
        result["note"] = (
            "The tenth major fixed the pending bonuses. Further gains count toward the following level. "
            "Confirm the estimates in the level-up menu."
        )
    elif len(counts) > 1:
        result["note"] = "Rows follow save order. Which row accepts new gains is unverified."
    return result


def query(
    saved: dict[str, Any], term: str = "", page: int = 1, training: Training | None = None,
    prior: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Ranks are checkpoint observations. Usage counters are neither ranks nor percentages."""
    ranks = saved.get("skills")
    if not ranks:
        return {"outcome": "unavailable", **summary(saved)}
    profile = training.profile(saved) if training else {}
    if term.casefold() in ("major", "minor"):
        if not profile:
            return {"outcome": "unavailable", **summary(saved)}
        major = term.casefold() == "major"
        matched = sorted((k, v) for k, v in ranks.items() if (k in profile["major_skills"]) == major)
    else:
        matched = sorted((k, rank) for k, rank in ranks.items() if term.casefold() in k.casefold())
    start = (page - 1) * 7
    selected = dict(matched[start : start + 7])
    notes = {}
    if training:
        progress = {
            name: pct for name in selected if (pct := training.rank_progress(saved, name)) is not None
        }
        if progress:
            notes["rank_progress_pct_estimate"] = progress
    if training and term and len(selected) == 1:
        skill = next(iter(selected))
        if skill in training.descriptions:
            notes["description"] = training.descriptions[skill]
    prior_ranks = (prior or {}).get("skills") or {}
    prior_usage = (prior or {}).get("skill_usage") or {}
    usage = saved.get("skill_usage") or {}
    changes = {}
    for skill, rank in selected.items():
        if type(rank) is not int or rank != prior_ranks.get(skill):
            continue
        before, after = prior_usage.get(skill), usage.get(skill)
        if before != after and all(type(value) in (int, float) and isfinite(value) and value >= 0
                                   for value in (before, after)):
            changes[skill] = {"from": before, "to": after}
    if changes:
        notes["raw_skill_usage_changes_since_previous_save"] = changes
    return {
        "outcome": "read",
        "source": "last checkpoint",
        **profile,
        **summary(saved),
        "page": page,
        "more": len(matched) > start + 7,
        "ranks": selected,
        **notes,
    }
