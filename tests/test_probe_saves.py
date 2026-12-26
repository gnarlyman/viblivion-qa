from __future__ import annotations

import struct

import pytest

from vibqa import probe_saves
from vibqa.compare.ess_diff import (
    CHANGE_REFR_INVENTORY_ONLY,
    ChangeRecord,
    _parse_inventory_changes,
    parse_ess,
)
from vibqa.config import DEFAULT_REPO_ROOT

_SEEDS = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves"
_SANCTUM = DEFAULT_REPO_ROOT / "docs" / "issues" / "G-108" / "sanctum.ess"


def test_inventory_count_from_real_player_records() -> None:
    assert probe_saves.inventory_count(_SEEDS / "weye.ess", "000229BA") == 0
    assert probe_saves.inventory_count(_SEEDS / "weye_fish.ess", "000229BA") == 1
    assert probe_saves.inventory_count(_SEEDS / "weye_wine.ess", "00185DCD") == 6
    assert probe_saves.inventory_count(_SANCTUM, "0000000A") == 9


def test_oblivion_gate_return_extra_follows_worn_gear(monkeypatch) -> None:
    save = parse_ess(_SANCTUM)
    player = next(record for record in save.change_records if record.form_id == 0x14)
    _, end = _parse_inventory_changes(player.data, 905, save.form_ids, save.header_version)
    count, = struct.unpack_from("<H", player.data, end)
    gate = struct.pack("<HBI3f", count + 1, 0x3E, 1, 1.0, 2.0, 3.0)
    player.data = player.data[:end] + gate + player.data[end + 2:]
    player.data_size = len(player.data)
    player.flags |= 0x4000
    monkeypatch.setattr(probe_saves, "parse_ess", lambda _path: save)
    counts, wear = probe_saves.inventory_and_wear(_SANCTUM)
    assert counts["0000000F"] == 20
    assert wear["00047ABF"] == pytest.approx(95.94014)


@pytest.mark.parametrize("bits, package", [(0x8000, False), (0x40000, False), (0x48000, True)])
def test_the_gear_of_a_character_with_a_history_can_be_read(monkeypatch, bits, package) -> None:
    """Changed opinions and a trespass set two more bits, and nothing was known of the wear of her gear in 277
    of 400 saves (AI-535). The package of a trespass follows the inventory, and nobody has decoded it."""
    save = parse_ess(_SANCTUM)
    player = next(record for record in save.change_records if record.form_id == 0x14)
    _, end = _parse_inventory_changes(player.data, 905, save.form_ids, save.header_version)
    if package:
        player.data = player.data[:end] + b"\x03\x00\x4f" + b"\xff" * 40 + player.data[end + 2:]
        player.data_size = len(player.data)
    player.flags |= bits
    monkeypatch.setattr(probe_saves, "parse_ess", lambda _path: save)
    assert probe_saves.worn_health(_SANCTUM)["00047ABF"] == pytest.approx(95.94014)
    if package:
        with pytest.raises(ValueError, match="Invalid or ambiguous"):
            probe_saves.inventory_count(_SANCTUM, "0000000F")


def test_actor_record_must_be_present_and_distinguishable() -> None:
    assert probe_saves.actor_dead(_SANCTUM, "0001FC43") is False
    with pytest.raises(ValueError, match="Missing or ambiguous"):
        probe_saves.actor_dead(_SANCTUM, "12345678")
    with pytest.raises(ValueError, match="Missing or ambiguous"):
        probe_saves.actor_dead(_SANCTUM, "00022282")  # CELL, rather than an actor reference
    with pytest.raises(ValueError, match="uppercase"):
        probe_saves.inventory_count(_SANCTUM, "000229ba")


def test_player_record_without_inventory_bit_proves_zero_change(monkeypatch) -> None:
    save = parse_ess(_SANCTUM)
    player = next(record for record in save.change_records if record.form_id == 0x14)
    start = 905
    parsed = _parse_inventory_changes(player.data, start, save.form_ids, save.header_version)
    assert parsed is not None
    _, end = parsed
    player.data = player.data[:start] + player.data[end:]
    player.data_size = len(player.data)
    player.flags &= ~CHANGE_REFR_INVENTORY_ONLY
    monkeypatch.setattr(probe_saves, "parse_ess", lambda _path: save)
    assert probe_saves.inventory_count(_SANCTUM, "0002CF9F") == 0


@pytest.mark.parametrize(("life", "expected"), [(None, False), (1, True), (2, True)])
def test_life_state_suffix_after_opaque_creature_payload(monkeypatch, life, expected) -> None:
    save = parse_ess(_SANCTUM)
    prefix = b"\xff" * 80
    life_state = bytes([life]) if life is not None else b""
    tail = struct.pack("<fBBB", 12.0, 0, 0, 1) + life_state + bytes(37) + bytes([int(expected), 0])
    data = prefix + tail
    flags = 0x2 if life is None else 0x42
    save.change_records.append(ChangeRecord(0xFF001234, 51, flags, 0x7D, len(data), data))
    monkeypatch.setattr(probe_saves, "parse_ess", lambda _path: save)
    assert probe_saves.actor_dead(_SANCTUM, "FF001234") is expected


def test_missing_save_and_invalid_payloads_fail_closed(tmp_path, monkeypatch) -> None:
    with pytest.raises(ValueError, match="Cannot read save evidence"):
        probe_saves.actor_dead(tmp_path / "missing.ess", "FF001234")

    save = parse_ess(_SANCTUM)
    save.change_records.append(ChangeRecord(0xFF001234, 51, 0x42, 0x7D, 100, b"\xff" * 100))
    monkeypatch.setattr(probe_saves, "parse_ess", lambda _path: save)
    with pytest.raises(ValueError, match="Could not establish life state"):
        probe_saves.actor_dead(_SANCTUM, "FF001234")

    player = next(record for record in save.change_records if record.form_id == 0x14)
    player.flags |= 0x8
    with pytest.raises(ValueError, match="Unsupported player inventory layout"):
        probe_saves.inventory_count(_SANCTUM, "0000000A")


@pytest.mark.parametrize("count,health,broken", [
    (1, (0.0,), True), (1, (43.8,), False), (2, (5.1, 0.0), False), (2, (0.0, 0.0), True),
    (2, (0.0,), False)])
def test_gear_with_a_sound_copy_beside_it_is_not_broken(monkeypatch, tmp_path, count, health, broken) -> None:
    # onward_try_015: two Rusty Iron Daggers, one at 5 and one at 0. A copy at full health has no entry.
    stacks = [((43, value),) for value in health]
    monkeypatch.setattr(probe_saves, "_read_record", lambda *a: (None, None))
    monkeypatch.setattr(probe_saves, "_player_contents", lambda *a, **k: ([(0x47AC2, count, stacks)], ()))
    assert probe_saves.broken_gear(tmp_path) == ({"00047AC2"} if broken else set())
