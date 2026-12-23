import json
import struct
from types import SimpleNamespace

import pytest

from vibqa.compare.ess_diff import ChangeRecord
from vibqa.play import affiliations


def _fake_save(tmp_path, monkeypatch, sex=0, *, base_sex=None, plugins=("Oblivion.esm",)):
    path = tmp_path / "player.ess"
    path.touch()
    appearance = struct.pack("<III f BBBBB", 1, 0, 0, 0, 0, 0, 0, 0, sex)
    reference = bytes(520) + appearance + b"\x05Test\x00" + struct.pack("<II", 2, 0)
    records = [ChangeRecord(20, 50, 0, 1, len(reference), reference)]
    if base_sex is not None:
        base = struct.pack("<I", base_sex) + bytes(12)
        records.append(ChangeRecord(7, 35, 0x10, 1, len(base), base))
    parsed = SimpleNamespace(
        parse_complete=True, change_records=records, form_ids=(0, 0x907, 0x23789),
        plugins=list(plugins), pc_name="Test",
    )
    monkeypatch.setattr(affiliations, "parse_ess", lambda _: parsed)
    return path


@pytest.mark.parametrize(("appearance", "base", "blade_title"), [
    (0, None, "Knight Brother"), (1, None, "Knight Sister"), (0, 1, "Knight Sister"), (4, None, None),
])
def test_vanilla_profile_uses_saved_gender_and_discards_internal_factions(
    tmp_path, monkeypatch, appearance, base, blade_title,
):
    save = _fake_save(tmp_path, monkeypatch, appearance, base_sex=base)
    stats = {
        "class_id": "00023789",
        "faction_ranks": {
            "000299B9": 0, "000274ab": 0, "0002228F": 2, "00022296": 0, "0001DBCD": 0,
            "0800173E": 0, "00024164": -1, "0002F872": False,
        },
    }
    assert affiliations.profile(tmp_path, save, stats) == {
        "guilds": [
            {"name": "Arena", "rank": 0, "title": "Pit Dog"},
            {"name": "Blades", "rank": 0, "title": blade_title},
            {"name": "Fighters Guild", "rank": 2, "title": "Journeyman"},
            {"name": "Mages Guild", "rank": 0, "title": "Associate"},
        ],
        "class_name": "Crusader",
        "race": "Imperial",
        "specialization": "Combat",
        "major_skills": [
            "Restoration", "Athletics", "Blade", "Destruction", "Blunt", "Hand To Hand", "Heavy Armor",
        ],
    }


def test_class_falls_back_to_verified_save_when_progression_fields_are_missing(tmp_path, monkeypatch):
    save = _fake_save(tmp_path, monkeypatch)

    assert affiliations.profile(tmp_path, save, {})["class_name"] == "Crusader"


def test_profile_only_uses_explicitly_visible_catalog_factions_in_matching_load_order(tmp_path, monkeypatch):
    plugins = ("Oblivion.esm", "Guilds.esp")
    save = _fake_save(tmp_path, monkeypatch, sex=1, plugins=plugins)
    catalog = {
        "version": 1,
        "plugins": list(plugins),
        "factions": {
            "01000001": {"name": "Explorers", "player_visible": True, "ranks": {"2": {"female": "Guide"}}},
            "01000002": {"name": "Shop owners", "player_visible": False},
            "0001DBCD": {"name": "Player"},
            "000299B9": {"name": "Arena"},
        },
        "classes": {"01000003": {"name": "Explorer", "specialization": "Stealth", "major_skills": ["Fake"]}},
        "races": {"00000907": {"name": "Cyrodiil"}},
    }
    cache = tmp_path / "_cache"
    cache.mkdir()
    path = cache / "affiliations.json"
    path.write_text(json.dumps(catalog), encoding="utf-8")
    stats = {"class_id": "01000003", "faction_ranks": {
        "01000001": 2, "01000002": 0, "0001DBCD": 0, "000299B9": 0,
    }}
    assert affiliations.profile(tmp_path, save, stats) == {
        "guilds": [{"name": "Arena", "rank": 0, "title": "Pit Dog"},
                   {"name": "Explorers", "rank": 2, "title": "Guide"}],
        "class_name": "Explorer", "specialization": "Stealth", "race": "Cyrodiil",
    }
    catalog["plugins"][1] = "Different.esp"
    path.write_text(json.dumps(catalog), encoding="utf-8")
    assert affiliations.profile(tmp_path, save, stats) == {
        "guilds": [{"name": "Arena", "rank": 0, "title": "Pit Dog"}], "race": "Cyrodiil",
    }


def test_missing_identity_keeps_known_membership_without_inventing_titles(tmp_path):
    stats = {"class_id": "000230E6", "faction_ranks": {"000980DD": 0, "000299B9": 99}}
    assert affiliations.profile(tmp_path, tmp_path / "missing.ess", stats) == {
        "guilds": [{"name": "Arena", "rank": 99, "title": None},
                   {"name": "Order of the Virtuous Blood", "rank": 0, "title": None}],
    }


def test_a_custom_class_is_shown_from_the_save(tmp_path, monkeypatch):
    majors = ["Blade", "Conjuration", "Heavy Armor", "Illusion", "Mysticism", "Security", "Speechcraft"]
    monkeypatch.setattr(affiliations, "_cached_catalog", lambda root: {})
    monkeypatch.setattr(affiliations, "_identity", lambda save: (None, None, "00022843", ()))
    sheet = affiliations.profile(tmp_path, tmp_path / "save.ess", {
        "class_id": "00022843",
        "custom_class": {"class": "Adventurer", "specialization": "Combat", "major_skills": majors}})
    assert sheet["class_name"] == "Adventurer" and sheet["specialization"] == "Combat"
    assert sheet["major_skills"] == majors
