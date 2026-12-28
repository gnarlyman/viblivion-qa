"""General statistics recorded in a classic Oblivion player save."""

from __future__ import annotations

import math
import struct
from pathlib import Path

from vibqa.compare.ess_diff import (
    ChangeRecord,
    EssSaveData,
    _parse_active_effect_list_prefix,
    _parse_player_achr_tail,
    parse_ess,
    resolve_iref,
)
from vibqa.probe_saves import player_inventory

# PlayerCharacter::miscStats indices, also listed by GetPCMiscStat/ModPCMiscStat.
# https://github.com/llde/xOBSE/blob/master/obse/obse/GameObjects.h#L899-L935
# https://cs.uesp.net/wiki/ModPCMiscStat
_LABELS = (
    "Days Jailed", None, "Skill Increases", "Training Sessions", "Largest Bounty",
    "Creatures Killed", "People Killed", "Places Discovered", "Locks Picked", "Lockpicks Broken",
    "Souls Trapped", "Ingredients Eaten", "Potions Made", "Oblivion Gates Shut", "Horses Owned",
    "Houses Owned", "Stores Invested In", "Books Read", "Skill Books Read", "Artifacts Found",
    "Hours Slept", "Hours Waited", "Days as a Vampire", None, "People Fed On", "Jokes Told",
    "Diseases Contracted", "Nirnroots Found", "Items Stolen", "Items Pickpocketed", "Trespasses",
    "Assaults", "Murders", "Horses Stolen",
)
_COUNTERS = struct.Struct(f"<{len(_LABELS)}I")
_POST_COUNTERS_ARRAY = struct.pack("<I", 21)
_GAME_DAYS_PASSED = 0x39
_VERSION = 0x7D


def _valid_refs(data: bytes, start: int, count: int, stride: int, form_ids: tuple[int, ...]) -> bool:
    return all(
        ref == 0 or resolve_iref(ref, form_ids) != 0
        for (ref,) in (struct.unpack_from("<I", data, start + i * stride) for i in range(count))
    )


def _active_effects_offset(data: bytes, marker: int, limit: int, form_ids: tuple[int, ...]) -> int | None:
    # The 21-entry array and 48 bytes of fixed fields precede seven nullable references.
    offset = marker + 4 + 21 * 4 + 48
    if offset + 28 > limit or not _valid_refs(data, offset, 7, 4, form_ids):
        return None
    offset += 28
    # Combat references, weather reference, random door map, and conflicting object references.
    for stride, weather_bytes in ((4, 4), (5, 0), (4, 0)):
        if offset + 2 + weather_bytes > limit:
            return None
        (count,) = struct.unpack_from("<H", data, offset)
        offset += 2
        end = offset + count * stride
        if count >= 64 or end + weather_bytes > limit:
            return None
        if not _valid_refs(data, offset, count, stride, form_ids):
            return None
        if weather_bytes and not _valid_refs(data, end, 1, 4, form_ids):
            return None
        offset = end + weather_bytes
    return offset


def _saved_counters(player: ChangeRecord, save: EssSaveData) -> tuple[int, ...] | None:
    tail = _parse_player_achr_tail(player, save)
    if tail is None or tail["level_up_count"] is None or not tail["active_effects_anchored"]:
        return None
    data = player.data
    name = save.pc_name.encode("latin-1") + b"\0"
    if len(name) > 255:
        return None
    # Match _parse_player_achr_tail's allowance for a custom class and two strings.
    name_offset = data.rfind(bytes([len(name)]) + name, max(0, len(data) - 128 - 52 - 2 * 256))
    if name_offset < 0:
        return None

    # Walk back from the name over the sections already measured by the player tail parser.
    usage_offset = name_offset - (
        541                                 # FaceGen
        + 4 + len(tail["known_effects"]) * 4  # Known magic effects
        + 2 + len(tail["quest_log"]) * 6      # Quest journal
        + 2 + tail["topics_count"] * 4       # Dialogue topics
        + 96                                # Skill levels, specialization, and progression fields
        + 84 + 4 + tail["level_up_count"] * 8  # Skill usage and pending level counts
    )
    # Find the post-counter array and require the intervening sections to land
    # on the same active effects and skill usage independently decoded above.
    to_marker = _COUNTERS.size + 18
    candidates = []
    marker = data.find(_POST_COUNTERS_ARRAY, to_marker, usage_offset)
    while marker != -1:
        offset = _active_effects_offset(data, marker, usage_offset - 2, save.form_ids)
        if offset is not None and _parse_active_effect_list_prefix(data, offset, save.form_ids, _VERSION) == (
            tail["active_effects"], usage_offset,
        ):
            candidates.append(marker - to_marker)
        marker = data.find(_POST_COUNTERS_ARRAY, marker + 1, usage_offset)
    if len(candidates) != 1:
        return None
    return _COUNTERS.unpack_from(data, candidates[0])


def snapshot(path: Path) -> dict[str, int | float]:
    """Read the confirmed general statistics, returning an empty mapping for unsupported saves."""
    try:
        save = parse_ess(path)
        if (
            not save.parse_complete or save.header_version != _VERSION
            or not save.plugins or save.plugins[0].casefold() != "oblivion.esm"
        ):
            return {}
        players = [rec for rec in save.change_records if rec.form_id == 0x14]
        if len(players) != 1:
            return {}
        player = players[0]
        if player.form_type != 50 or player.version != _VERSION or len(player.data) != player.data_size:
            return {}
        values = _saved_counters(player, save)
        if values is None:
            return {}
    except (OSError, ValueError, IndexError, OverflowError, struct.error):
        return {}

    result: dict[str, int | float] = {}
    # ExtraCrimeGold is omitted when cleared. Require the complete extra list
    # before interpreting absence. The historical maximum remains in miscStats.
    # https://github.com/llde/xOBSE/blob/master/obse/obse/GameBSExtraData.h#L175
    try:
        _, extras = player_inventory(save, player)
    except (ValueError, IndexError, struct.error):
        pass
    else:
        amounts = [amount for tag, amount in extras if tag == 0x3D]
        if not amounts:
            result["Current Bounty"] = 0
        elif len(amounts) == 1 and 0 <= amounts[0] < 2**32 and amounts[0].is_integer():
            result["Current Bounty"] = int(amounts[0])
    for index, (label, value) in enumerate(zip(_LABELS, values, strict=True)):
        if label is not None:
            result[label] = value
        elif index == 1:
            # The engine leaves miscStat 1 unused. The global holds the whole-day count.
            days = save.globals.get(_GAME_DAYS_PASSED)
            if (
                days is not None and math.isfinite(save.game_days)
                and 0 <= save.game_days and days == int(save.game_days)
            ):
                result["Days Passed"] = int(days)
    return result
