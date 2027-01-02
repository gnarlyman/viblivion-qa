"""Player identity and visible affiliations from an Oblivion save.

Optional QA catalog: `_cache/affiliations.json`, version 1. Its `classes`,
`races`, and `factions` mappings use eight-digit form IDs. Only vanilla
master IDs or IDs from a matching `plugins` list are usable. A faction
must explicitly set `player_visible` to true to add it to the display.
"""

from __future__ import annotations

import json
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.compare.ess_diff import SKILL_NAMES, _parse_npc_change_record, parse_ess, resolve_iref
from vibqa.play import esm_names as E
from vibqa.play.advancement import _PLAYER_BASE, _PLAYER_REFERENCE, _class_id, _custom_class, _record

EVIL = 0x02  # in the DATA of a faction


@lru_cache(maxsize=2)
def _evil(paths: E.Files, _: str) -> frozenset[int]:
    return frozenset(form for _, form, record in E.records(paths, {b"FACT"})
                     if (dict(E._subrecords(record)).get(b"DATA") or b"\0")[0] & EVIL)


@lru_cache(maxsize=2)
def _called(paths: E.Files, _: str) -> dict[str, str]:
    return {f"{form:08X}": name for _, form, record in E.records(paths, {b"FACT"})
            if (name := E._zstr(dict(E._subrecords(record)).get(b"FULL", b"")))}


def called(master: Path, plugins: E.Plugins = None) -> dict[str, str]:
    """The name of every faction that has one."""
    return _called(*E.active(master, plugins))


def evil(master: Path, plugins: E.Plugins = None) -> frozenset[int]:
    """The factions that the game itself calls evil."""
    return _evil(*E.active(master, plugins))


# Form IDs: https://morroblivion.com/files/morroblivionobjectids.pdf
# Rank lists from Oblivion 1.2.0416: https://oblivion-db.elderscrolls.top/factions/
_VANILLA_FACTIONS = {
    "000299B9": ("Arena", (
        "Pit Dog", "Brawler", "Bloodletter", "Myrmidon", "Warrior", "Gladiator", "Hero", "Champion",
        "Grand Champion",
    )),
    "000274AB": ("Blades", ({"male": "Knight Brother", "female": "Knight Sister"}, "Captain", "Grandmaster")),
    "0002F872": ("Dark Brotherhood", (
        "Murderer", "Slayer", "Eliminator", "Assassin", "Executioner", "Silencer", "Speaker", "Listener",
    )),
    "0002228F": ("Fighters Guild", (
        "Associate", "Apprentice", "Journeyman", "Swordsman", "Protector", "Defender", "Warder",
        "Guardian", "Champion", "Master",
    )),
    "000335B0": ("Knights of the Thorn", ("Honorary Knight", "Knight-Errant")),
    "000908C0": ("Knights of the White Stallion", ("Knight-Errant",)),
    "00022296": ("Mages Guild", (
        "Associate", "Apprentice", "Journeyman", "Evoker", "Conjurer", "Magician", "Warlock",
        "Wizard", "Master-Wizard", "Arch-Mage",
    )),
    "000223BC": ("Nine Divines", (
        "Pilgrim", "Novice", "Initiate", "Acolyte", "Adept", "Disciple", "Oracle", "Invoker", "Theurgist",
        "Primate",
    )),
    "000ADD4B": ("Order of the Dragon", ("Champion of Cyrodiil",)),
    "000980DD": ("Order of the Virtuous Blood", ({"male": "Brother", "female": "Sister"},)),
    "00024164": ("Thieves Guild", (
        "Pickpocket", "Footpad", "Bandit", "Prowler", "Cat burglar", "Shadowfoot", "Master Thief", "Gray Fox",
    )),
}

# Race IDs: https://elderscrolls.fandom.com/wiki/Races_(Oblivion)
_VANILLA_RACES = {
    "00023FE9": "Argonian",
    "000224FC": "Breton",
    "000191C1": "Dark Elf",
    "00019204": "High Elf",
    "00000907": "Imperial",
    "000223C7": "Khajiit",
    "000224FD": "Nord",
    "000191C0": "Orc",
    "00000D43": "Redguard",
    "000223C8": "Wood Elf",
}

# Class IDs from the FormID index above. Skill lists and specialization:
# https://oblivion-db.elderscrolls.top/character/?category=class
_VANILLA_CLASSES = {
    "000237A8": (
        "Acrobat", "Stealth", "Security,Sneak,Acrobatics,Marksman,Block,Blade,Speechcraft",
    ),
    "00023792": (
        "Agent", "Stealth", "Security,Sneak,Acrobatics,Marksman,Illusion,Mercantile,Speechcraft",
    ),
    "0002378B": (
        "Archer", "Combat", "Armorer,Marksman,Blade,Sneak,Blunt,Hand To Hand,Light Armor",
    ),
    "00023793": (
        "Assassin", "Stealth", "Security,Sneak,Acrobatics,Marksman,Light Armor,Alchemy,Blade",
    ),
    "00023788": (
        "Barbarian", "Combat", "Armorer,Athletics,Blade,Block,Blunt,Hand To Hand,Light Armor",
    ),
    "0001C824": (
        "Bard", "Stealth", "Blade,Block,Illusion,Alchemy,Light Armor,Mercantile,Speechcraft",
    ),
    "00023997": (
        "Battlemage", "Magic", "Destruction,Alteration,Blunt,Conjuration,Blade,Mysticism,Alchemy",
    ),
    "00023789": (
        "Crusader", "Combat", "Restoration,Athletics,Blade,Destruction,Blunt,Hand To Hand,Heavy Armor",
    ),
    "00000910": (
        "Healer", "Magic", "Destruction,Alteration,Illusion,Speechcraft,Restoration,Mercantile,Alchemy",
    ),
    "00000836": (
        "Knight", "Combat", "Block,Illusion,Heavy Armor,Blunt,Blade,Speechcraft,Hand To Hand",
    ),
    "000105D6": (
        "Mage", "Magic", "Destruction,Alteration,Restoration,Illusion,Mysticism,Conjuration,Alchemy",
    ),
    "000237A9": (
        "Monk", "Stealth", "Security,Sneak,Acrobatics,Marksman,Alteration,Hand To Hand,Athletics",
    ),
    "00023C08": (
        "Nightblade", "Magic", "Destruction,Alteration,Blade,Athletics,Restoration,Light Armor,Acrobatics",
    ),
    "00000832": (
        "Pilgrim", "Stealth", "Security,Block,Armorer,Blunt,Light Armor,Mercantile,Speechcraft",
    ),
    "0002378C": (
        "Rogue", "Combat", "Illusion,Athletics,Blade,Mercantile,Alchemy,Block,Light Armor",
    ),
    "0002378A": (
        "Scout", "Combat", "Armorer,Athletics,Alchemy,Block,Light Armor,Acrobatics,Blade",
    ),
    "000237AC": (
        "Sorcerer", "Magic", "Destruction,Alteration,Heavy Armor,Conjuration,Restoration,Mysticism,Alchemy",
    ),
    "00023C07": (
        "Spellsword", "Magic", "Destruction,Alteration,Blade,Block,Restoration,Heavy Armor,Illusion",
    ),
    "0002378F": (
        "Thief", "Stealth", "Security,Sneak,Acrobatics,Marksman,Light Armor,Mercantile,Speechcraft",
    ),
    "00023787": (
        "Warrior", "Combat", "Armorer,Athletics,Blade,Block,Blunt,Hand To Hand,Heavy Armor",
    ),
    "00023998": (
        "Witchhunter", "Magic", "Destruction,Marksman,Security,Conjuration,Athletics,Mysticism,Alchemy",
    ),
}

_READ_ERRORS = (OSError, ValueError, IndexError, OverflowError, struct.error)


@lru_cache(maxsize=8)
def _catalog(path: Path, stamp: int, size: int) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) and data.get("version") == 1 else {}


def _cached_catalog(root: Path) -> dict:
    path = root / "_cache" / "affiliations.json"
    try:
        stat = path.stat()
    except OSError:
        return {}
    return _catalog(path, stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=32)
def _saved_identity(
    path: Path, stamp: int, size: int,
) -> tuple[str | None, str | None, str | None, tuple[str, ...]]:
    try:
        save = parse_ess(path)
    except _READ_ERRORS:
        return None, None, None, ()
    if not save.parse_complete:
        return None, None, None, ()

    race, gender, player_class = None, None, None
    if player := _record(save, *_PLAYER_REFERENCE):
        # ACHR stores a 21-byte race/appearance block immediately before
        # the player's length-prefixed name. Wrye Bash PCFaces documents
        # the layout and the actor-base gender override.
        name = save.pc_name.encode("latin-1", errors="replace") + b"\0"
        if 1 < len(name) <= 255:
            marker = bytes([len(name)]) + name
            index = player.data.rfind(marker)
            if index >= 541 and player.data.find(marker) == index:
                race_id = resolve_iref(struct.unpack_from("<I", player.data, index - 21)[0], save.form_ids)
                race = f"{race_id:08X}" if race_id else None
                sex = player.data[index - 1]
                gender = {0: "male", 1: "female"}.get(sex)
        player_class = _class_id(player.data, save) or (_custom_class(player.data, save) or (None,))[0]
    if base := _record(save, *_PLAYER_BASE):
        npc = _parse_npc_change_record(base, save)
        if npc and (data := npc.get("base_data")):
            gender = "female" if data[0] & 1 else "male"
    return race, gender, player_class, tuple(plugin.casefold() for plugin in save.plugins)


def _identity(path: Path) -> tuple[str | None, str | None, str | None, tuple[str, ...]]:
    try:
        stat = path.stat()
    except OSError:
        return None, None, None, ()
    return _saved_identity(path, stat.st_mtime_ns, stat.st_size)


def _label(value: object) -> str | None:
    return (value.strip() or None) if isinstance(value, str) else None


def _entry(catalog: dict, kind: str, form: str, plugins: tuple[str, ...]) -> dict:
    if not form.startswith("00"):
        catalog_plugins = catalog.get("plugins")
        if (
            not isinstance(catalog_plugins, list)
            or not all(isinstance(plugin, str) for plugin in catalog_plugins)
            or tuple(plugin.casefold() for plugin in catalog_plugins) != plugins
            or not plugins
        ):
            return {}
    records = catalog.get(kind)
    row = records.get(form) if isinstance(records, dict) else None
    return row if isinstance(row, dict) else {}


def _title(value: object, gender: str | None) -> str | None:
    if isinstance(value, dict):
        if gender is not None:
            return _label(value.get(gender))
        male, female = _label(value.get("male")), _label(value.get("female"))
        return male if male == female else None
    return _label(value)


def _guilds(stats: dict, catalog: dict, gender: str | None, plugins: tuple[str, ...]) -> list[dict]:
    guilds = []
    ranks = stats.get("faction_ranks")
    if not isinstance(ranks, dict):
        return guilds
    for form, rank in ranks.items():
        if not isinstance(form, str) or type(rank) is not int or rank < 0:
            continue
        form = form.upper()
        fallback_name, fallback_titles = _VANILLA_FACTIONS.get(form, (None, ()))
        row = _entry(catalog, "factions", form, plugins)
        if row.get("player_visible") is False:
            continue
        use_cache = row.get("player_visible") is True
        name = (_label(row.get("name")) if use_cache else None) or fallback_name
        if not name:
            continue
        titles = row.get("ranks") if use_cache else None
        title = titles.get(str(rank)) if isinstance(titles, dict) and str(rank) in titles else (
            fallback_titles[rank] if rank < len(fallback_titles) else None
        )
        guilds.append({"name": name, "rank": rank, "title": _title(title, gender)})
    return sorted(guilds, key=lambda guild: guild["name"].casefold())


def profile(root: Path, save: Path, stats: dict) -> dict[str, Any]:
    """Describe available identity and membership fields without reading the game install."""
    catalog = _cached_catalog(root)
    race_id, gender, saved_class, plugins = _identity(save)
    result: dict[str, Any] = {"guilds": _guilds(stats, catalog, gender, plugins)}

    if race_id:
        race = _label(_entry(catalog, "races", race_id, plugins).get("name")) or _VANILLA_RACES.get(race_id)
        if race:
            result["race"] = race

    if class_id := _label(stats.get("class_id")) or saved_class:
        class_id = class_id.upper()
        name, specialization, majors = _VANILLA_CLASSES.get(class_id, (None, None, ""))
        row = _entry(catalog, "classes", class_id, plugins)
        if name := _label(row.get("name")) or name:
            result["class_name"] = name
        if spec := _label(row.get("specialization")) or specialization:
            if spec in ("Combat", "Magic", "Stealth"):
                result["specialization"] = spec
        skills = row.get("major_skills")
        if (
            not isinstance(skills, list) or len(skills) != 7
            or not all(isinstance(skill, str) and skill in SKILL_NAMES for skill in skills)
            or len(set(skills)) != 7
        ):
            skills = majors.split(",") if majors else []
        if skills:
            result["major_skills"] = list(skills)
    if isinstance(custom := stats.get("custom_class"), dict):  # the save describes it, not the master file
        result.update(class_name=custom["class"], specialization=custom["specialization"],
                      major_skills=list(custom["major_skills"]))
    return result
