"""Player advancement evidence from real and deliberately damaged saves."""

from __future__ import annotations

import hashlib
import json
import struct
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests import test_play_checkpoints as checkpoint_fixtures
from tests.test_play_clean_nodes import _fixture, _write
from tests.test_play_magic import _effect, _group, _name, _rec, _spell, _sub
from vibqa.compare.ess_diff import ATTRIBUTE_NAMES, SKILL_NAMES, parse_ess
from vibqa.config import DEFAULT_REPO_ROOT
from vibqa.play import advancement, belongings, checkpoints, cli, magic, protocol
from vibqa.play import session as play_session
from vibqa.play.drivers import MockDriver
from vibqa.play.session import PlayOptions, PlaySession, sessions_root

_SANCTUM = DEFAULT_REPO_ROOT / "docs" / "issues" / "G-108" / "sanctum.ess"


def test_saved_power_timers_need_one_complete_actor_block():
    save = SimpleNamespace(form_ids=(0, 0x1234, 0xABCD))

    def block(*pairs):
        return (
            struct.pack("<fBBB I H", 12.5, 0, 0, 1, 92, len(pairs))
            + b"".join(struct.pack("<If", *p) for p in pairs) + bytes(37)
        )

    def timers(data, **kw):
        rec = SimpleNamespace(data=b"prefix" + data + b"other", flags=0x2A000004, version=125)
        vars(rec).update(kw)
        return advancement._recharging_powers(rec, save)

    valid = block((1, 2700), (2, 30))
    assert timers(valid) == ["00001234", "0000ABCD"]
    assert not timers(valid, version=124)
    assert not timers(valid, flags=0x2A008004)
    assert not timers(valid + valid)
    assert not timers(valid[:-10])
    assert not timers(block((1, 4), (1, 3)))
    for bad in [(0, 10), (3, 10), (1, -10), (1, float("nan")), (1, 0)]:
        assert not timers(block(bad))


def test_saved_standard_class_requires_named_tail_and_resolved_reference():
    save = SimpleNamespace(pc_name="A", form_ids=(0, 0x1234, 0xFF000001))
    tail = b"\x02A\0" + struct.pack("<II", 1, 0)
    assert advancement._class_id(tail, save) == "00001234"
    for invalid in [tail[1:], tail + b"!", tail.replace(b"A", b"B"), tail[:-1] + b"1"]:
        assert advancement._class_id(invalid, save) is None
    for ref in [0, 2, 3]:
        assert advancement._class_id(tail[:-8] + struct.pack("<II", ref, 0), save) is None


def test_a_custom_class_brings_its_majors_from_the_save():
    save = SimpleNamespace(pc_name="A", form_ids=(0, 0x1234))
    majors = [14, 18, 30, 32, 25, 23, 26]

    def tail(skills, based_on=0, label=b"Adventurer"):
        return (b"xx\x02A\x00" + struct.pack("<I3I7I12x", 1, 0, 5, 0, *skills)
                + bytes([len(label)]) + label + b"\x03dds" + struct.pack("<I", based_on))

    fid, made = advancement._custom_class(tail(majors), save)
    assert fid == "00001234" and made["class"] == "Adventurer" and made["specialization"] == "Combat"
    assert made["favored_attributes"] == ["Strength", "Endurance"]
    assert made["major_skills"] == [advancement.SKILL_NAMES[m - 12] for m in majors]
    assert advancement._custom_class(tail(majors, based_on=1), save)
    assert advancement._class_id(tail(majors), save) is None
    for bad in (tail(majors) + b"!", tail(majors[:6] + [14]), tail(majors[:6] + [40]), tail(majors)[:-1]):
        assert advancement._custom_class(bad, save) is None
    training = advancement.Training(classes={}, gear={}, schools={})
    assert training.profile({"class_id": fid, "custom_class": made})["major_skills"] == made["major_skills"]


def test_forecast_uses_the_master_and_omits_the_pre_class_placeholder(tmp_path):
    def setting(fid, name, number):
        return _rec(b"GMST", fid, _sub(b"EDID", name + b"\0") + _sub(b"DATA", struct.pack("<f", number)))

    def clas(fid, playable):
        data = struct.pack("<8xI7II", 0, 25, 13, 14, 22, 16, 17, 18, playable)
        return _rec(b"CLAS", fid, _name("Crusader") + _sub(b"DATA", data))

    def skill(index, attr, group):
        data = struct.pack("<IIIff", index, attr, group, 0, 0)
        return _rec(b"SKIL", index, _sub(b"INDX", struct.pack("<I", index)) + _sub(b"DATA", data))

    path = tmp_path / "forecast.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(
            b"GMST", setting(3, b"fSkillUseFactor", 0.35), setting(4, b"fSkillUseExp", 1.5),
            setting(5, b"fTrainingCostMult", 12),
        )
        + _group(b"CLAS", clas(1, True), clas(2, False))
        + _group(b"SKIL", skill(18, 5, 0), skill(25, 2, 1), skill(15, 5, 0), skill(31, 3, 2))
    )
    catalog = advancement.training(path)
    saved = dict(
        class_id="00000001", level=1, skill_advance_count=8, ready_to_level_up=False,
        skills={"Heavy Armor": 43, "Restoration": 26, "Sneak": 8, "Block": 10},
        skill_usage={"Heavy Armor": 22.0042, "Restoration": 14.1879, "Sneak": 4.2587, "Block": 5.0},
    )
    pct = advancement.query(saved, training=catalog)["rank_progress_pct_estimate"]
    assert catalog.lesson_estimate(8) == 96
    for rank in (None, -1, 0, 100, 12.5, True):
        assert catalog.lesson_estimate(rank) is None
    for invalid in (0, -2, float("nan"), float("inf")):
        catalog.use_settings["ftrainingcostmult"] = invalid
        assert catalog.lesson_estimate(8) is None
    assert pct == {"Heavy Armor": 67, "Restoration": 68, "Sneak": 72, "Block": 81}
    reminders = advancement.training_progress(saved, training=catalog)
    assert reminders["major_progress_pct_estimate"] == {"Restoration": 68, "Heavy Armor": 67}
    assert "major_progress_pct_estimate" not in advancement.training_progress(
        {**saved, "skill_advance_count": 2}, training=catalog
    )
    early = {**saved, "skill_advance_count": 2, "skill_usage": {"Heavy Armor": 32.0}}
    assert advancement.training_progress(early, training=catalog)["major_progress_pct_estimate"] == {
        "Heavy Armor": catalog.rank_progress(early, "Heavy Armor")
    }
    assert catalog.rank_progress({**saved, "class_id": "00000002"}, "Heavy Armor") is None
    for value in (None, -1, 40, float("nan"), float("inf")):
        assert catalog.rank_progress({**saved, "skill_usage": {"Block": value}}, "Block") is None
    assert catalog.rank_progress({**saved, "skills": {"Block": 100}}, "Block") is None
    catalog.use_settings["fskillusespecmult"] = 1
    assert catalog.rank_progress(saved, "Block") == 61
    catalog.use_settings["fskillusemajormult"] = 0
    assert catalog.rank_progress(saved, "Heavy Armor") is None
    catalog.use_settings.clear()
    assert catalog.rank_progress(saved, "Sneak") is None


def test_hud_notice_requests_one_sample_without_claiming_a_rank():
    seen = {}

    def request(frame, line="Your Athletics skill increased."):
        return advancement.skill_notice(dict(world_frame=frame, hud_since=[line]), seen)

    assert not request(4000, "Your Imaginary skill increased.")
    assert not request(4001, "Someone said Your Athletics skill increased.")
    assert request(4374)
    assert not any(request(frame) for frame in (4415, 4415, 4438, 4540))
    assert request(4541, "Your Blade skill increased.")
    assert request(4900)
    assert not advancement.skill_notice({"world_frame": 6000, "hud": ["Your Blade skill increased."]}, seen)


def test_combined_rest_notice_requests_a_checkpoint_even_during_another_skill_notice():
    seen = {}
    plain = "Your Restoration skill increased."
    suffix = "You should rest and meditate on what you've learned."

    def request(frame, line):
        return advancement.skill_notice(dict(world_frame=frame, hud_since=[line]), seen)

    assert request(100, plain)
    assert request(120, plain + "  " + suffix)
    assert not request(140, plain + " " + suffix)
    assert not request(500, "I heard " + plain + "  " + suffix)
    assert not request(501, plain + "  That is enough.")
    assert not request(502, "Your Unknown skill increased.  " + suffix)


@pytest.mark.parametrize("index,expected", [(0, "Combat"), (1, "Magic"), (2, "Stealth"), (3, None)])
def test_specialization_uses_the_class_record_only(tmp_path, index, expected):
    data = struct.pack("<8xI7I", index, *range(12, 19))
    entry = _rec(b"CLAS", 1, _name("Scout") + _sub(b"DATA", data))
    path = tmp_path / "class.esm"
    path.write_bytes(_rec(b"TES4", 0) + _group(b"CLAS", entry))
    catalog = advancement.training(path)
    saved = {"class_id": "00000001", "skills": dict.fromkeys(SKILL_NAMES, 5)}
    assert advancement.query(saved, "major", training=catalog).get("specialization") == expected
    assert catalog.profile({"class_id": "00000002"}) == {}


def test_skill_books_require_a_readable_record_and_valid_skill_index(tmp_path):
    def book(fid, data):
        return _rec(b"BOOK", fid, _name("Manual") + _sub(b"DATA", data))

    path = tmp_path / "books.esm"
    path.write_bytes(_rec(b"TES4", 0) + _group(
        b"BOOK", book(1, bytes(10)), book(2, bytes([0, 3]) + bytes(8)),
        book(3, bytes([0, 255]) + bytes(8)), book(4, bytes(9)), book(5, bytes([1]) + bytes(9)),
    ))
    assert advancement.training(path).books == {"00000001": "Armorer", "00000002": "Block"}


def test_book_titles_only_identify_standard_skill_effect_when_records_agree(tmp_path):
    def book(fid, title, skill, flags=0):
        return _rec(b"BOOK", fid, _name(title) + _sub(b"DATA", bytes([flags, skill]) + bytes(8)))

    path = tmp_path / "titles.esm"
    path.write_bytes(_rec(b"TES4", 0) + _group(
        b"BOOK", book(1, "Same", 3), book(2, "Same", 255), book(3, "Journal", 255),
        book(4, "Guide", 3), book(5, "guide", 3), book(6, "Scroll", 255, 1),
    ))
    training = advancement.training(path)
    training.classes["class"] = ("Knight", ("Block",))
    for kind in ("container", "inventory"):
        rows = [dict(category="Books", label=name)
                for name in ("Same", "Journal", "Guide", "Scroll", "Unknown")]
        training.annotate(dict(kind=kind, options=rows), {"class_id": "class"})
        assert rows[2]["skill"] == "Block" and rows[2]["major"] is True
        assert rows[1]["skill_book"] is False
        for i in (0, 3, 4):
            assert set(rows[i]) == {"category", "label"}


def test_book_reading_forecast_uses_current_class_and_ranks_and_never_claims_a_gain():
    tr = advancement.Training({"a": ("Knight", ("Restoration",))}, {}, {})
    tr.books["00000020"] = "Restoration"
    saved = dict(class_id="a", skills=dict(Restoration=29, Alteration=8),
                 ready_to_level_up=False, skill_advance_count=9)
    raw = {"target": dict(ref="00000010", base="00000020", form_type=21)}
    def project(gap, *, known=False, ref="00000010", subjects=("Restoration", "Alteration")):
        view = dict(target=dict(ref=ref, type="BOOK"),
                    survey=[dict(type="BOOK", skill=subject) for subject in subjects],
                    last_checkpoint=dict(ranks_to_plus_4={"Willpower": gap, "Speed": 0, "Endurance": 0}))
        tr.annotate_reading(view, raw, saved, {"00000020"} if known else set())
        return view

    view = project(2)
    assert view["target"]["skill"] == "Restoration" and view["target"]["major"]
    assert view["survey"][1]["major"] is False
    assert view["book_if_rank_gained"] == {
        "Restoration": {"major_gains_left": 0, "still_short_of_plus_4": {"Willpower": 1}}
    }
    assert project(1)["book_if_rank_gained"]["Restoration"]["still_short_of_plus_4"] == {}
    assert "book_if_rank_gained" not in project(1, known=True, subjects=())
    assert "book_if_rank_gained" not in project(1, ref="other", subjects=())
    saved["skill_advance_count"] = 8
    assert "book_if_rank_gained" not in project(2)
    saved["skill_advance_count"] = 9
    saved["skills"]["Restoration"] = 100
    assert "book_if_rank_gained" not in project(2)


def test_gear_and_spell_training_uses_actual_class_not_highest_ranks(tmp_path):
    def clas(fid, name, skills):
        return _rec(b"CLAS", fid, _name(name) + _sub(b"DATA", struct.pack("<12x7I", *skills)))

    def school(fid, code, index):
        data = _sub(b"DATA", struct.pack("<12xI", index))
        return _rec(b"MGEF", fid, _name("Effect") + _sub(b"EDID", code + b"\0") + data)

    def weapon(fid, kind):
        return _rec(b"WEAP", fid, _sub(b"DATA", struct.pack("<I26x", kind)))

    p = tmp_path / "Practice.esm"
    heal, fire = _effect(b"REHE", 1, 0), _effect(b"FIDG", 2, 0)
    p.write_bytes(
        _rec(b"TES4", 0)
        + _group(
            b"CLAS",
            clas(1, "Scholar", [12, 13, 14, 18, 19, 25, 32]),
            clas(2, "Scout", [12, 13, 16, 21, 22, 27, 28]),
            clas(3, "Broken", [13] * 7),
        )
        + _group(b"WEAP", weapon(10, 0), weapon(11, 3), weapon(12, 4), weapon(13, 5))
        + _group(
            b"ARMO",
            _rec(b"ARMO", 14, _sub(b"BMDT", b"\x04\0\x80\0")),
            _rec(b"ARMO", 15, _sub(b"BMDT", b"\x04\0\0\0")),
        )
        + _group(b"MGEF", school(20, b"REHE", 5), school(21, b"FIDG", 2))
        + _group(
            b"SPEL",
            _spell(30, "Heal", heal),
            _spell(31, "Both", fire + heal),
            _spell(32, "Power", heal, kind=2),
            _spell(33, "Fire", fire),
        )
    )
    training = advancement.training(p)
    saved = {"class_id": "00000001", "skills": dict.fromkeys(SKILL_NAMES, 5)}
    saved["skills"]["Blunt"] = 94
    major = advancement.query(saved, "major", training=training)
    assert major["class"] == "Scholar" and len(major["ranks"]) == 7
    assert major["ranks"]["Speechcraft"] == 5 and "Blunt" not in major["ranks"]
    assert advancement.query(saved, "minor", training=training)["ranks"]["Blunt"] == 94
    items = [dict(id=f"{i:08X}", count=1, ft=33 if i < 14 else 20) for i in range(10, 16)]
    spells = [dict(id=f"{i:08X}") for i in range(30, 34)]
    session = SimpleNamespace(
        training=training,
        saved_stats=saved,
        magic=magic.catalog(p),
        cur={"possessions": {"items": items, "spells": spells}},
        name_of=lambda _, fid: fid,
    )

    def majors(topic):
        rows = belongings.query(session, {"topic": topic, "query": "major"})["rows"]
        return [row["skill"] for row in rows]

    items[0]["equipped"] = True
    assert belongings.training_examples(session, major["ranks"]) == {
        "Blade": ["0000000A"], "Restoration": ["Heal"]
    }
    training.descriptions["Speechcraft"] = "Persuade listeners."
    assert advancement.query(saved, "speech", training=training)["description"] == "Persuade listeners."
    assert "description" not in advancement.query(saved, "major", training=training)
    assert majors("inventory") == ["Blade", "Heavy Armor"]
    assert majors("spells") == ["Restoration"]
    saved["class_id"] = "00000002"
    assert majors("inventory") == ["Blunt", "Marksman", "Light Armor"]
    assert majors("spells") == ["Destruction"]
    saved["class_id"] = "00000003"
    assert not majors("inventory")
    assert advancement.query(saved, "major", training=training)["outcome"] == "unavailable"


def test_loot_rows_only_match_unambiguous_training_labels(tmp_path):
    def armor(fid, label, heavy):
        return _rec(b"ARMO", fid, _name(label) + _sub(b"BMDT", bytes([4, 0, 128 if heavy else 0, 0])))

    p = tmp_path / "Loot.esm"
    p.write_bytes(
        _rec(b"TES4", 0) + _group(
            b"ARMO", armor(1, "Coat", True), armor(2, "Coat", False), armor(3, "Boots", True)
        )
    )
    training = advancement.training(p)
    training.classes["00000010"] = ("Scout", ("Light Armor",))
    rows = [dict(label=name, category="Apparel") for name in ("Coat", "Boots", "Unknown")]
    rows.append(dict(label="Boots", category="Miscellaneous"))
    training.annotate(dict(kind="container", options=rows), {"class_id": "00000010"})
    assert rows[1]["skill"] == "Heavy Armor" and rows[1]["major"] is False
    assert all("skill" not in rows[i] for i in (0, 2, 3))


def test_real_save_keeps_base_skill_ranks_separate_from_player_counters() -> None:
    result = advancement.snapshot(_SANCTUM)

    assert result["level"] == 1
    assert tuple(result["skills"]) == SKILL_NAMES
    # The player reference's Blade counter is 4. Saved Blade rank is already 14.
    assert result["skills"]["Blade"] == 14
    assert result["skills"]["Restoration"] == 7
    assert result["ready_to_level_up"] is False
    assert result["skill_advance_count"] == 0
    assert result["skill_usage"]["Blade"] == pytest.approx(3.9811697)
    assert tuple(result["attributes"]) == ATTRIBUTE_NAMES
    assert list(result["attributes"].values()) == [40, 40, 30, 30, 40, 40, 50, 50]
    assert list(result["attribute_skill_counts"][0].values()) == [4, 0, 2, 1, 1, 0, 0, 0]


def test_attribute_groups_use_the_saved_class_and_checkpoint_counters():
    saved = json.loads(json.dumps(advancement.snapshot(_SANCTUM)))
    saved["class_id"] = "00000001"
    training = advancement.Training(
        {"00000001": ("Scout", ("Block", "Sneak", "Mercantile", "Blunt", "Alchemy", "Blade", "Illusion"))},
        {},
        {},
    )
    result = advancement.attributes(saved, training)
    assert result["class"] == "Scout" and result["source"] == "last checkpoint"
    assert result["level"] == 1 and result["ready_to_level_up"] is False
    rows = result["attributes"]
    assert rows["Endurance"] == {
        "base": 40,
        "gains": 0,
        "bonus": 1,
        "gain_if_chosen": 1,
        "gains_to_4": 8,
        "major": ["Block"],
        "minor": ["Armorer", "Heavy Armor"],
        "plus_4": {"status": "feasible", "major_ranks_required_at_least": 0},
    }
    assert rows["Strength"]["gains"] == 4 and rows["Strength"]["gains_to_4"] == 4
    assert rows["Luck"]["bonus"] == 1 and "gains_to_4" not in rows["Luck"]
    assert sorted(s for row in rows.values() for s in row["major"] + row["minor"]) == sorted(SKILL_NAMES)
    saved["class_id"] = "unresolved"
    strength = advancement.attributes(saved, training)["attributes"]["Strength"]
    assert strength["skills"] == ["Blade", "Blunt", "Hand To Hand"] and "minor" not in strength


@pytest.mark.parametrize("gains, bonus", [(0, 1), (1, 2), (4, 2), (5, 3), (7, 3), (8, 4), (9, 4), (10, 5)])
def test_attribute_thresholds_are_separate_from_the_cap(gains, bonus):
    saved = {
        "ready_to_level_up": False,
        "attributes": {"Endurance": 96, "Agility": 97, "Speed": 100},
        "attribute_skill_counts": [{"Endurance": gains, "Agility": gains, "Speed": gains}],
    }
    rows = advancement.attributes(saved)["attributes"]
    assert rows["Endurance"]["bonus"] == bonus
    assert rows["Endurance"]["gain_if_chosen"] == min(4, bonus)
    assert rows["Endurance"]["gains_to_4"] == max(0, 8 - gains)
    assert rows["Agility"]["gain_if_chosen"] == min(3, bonus) and "gains_to_4" not in rows["Agility"]
    assert rows["Speed"]["gain_if_chosen"] == 0 and "gains_to_4" not in rows["Speed"]


def test_queued_counters_stay_in_save_order_without_training_advice(monkeypatch):
    parse = advancement._parse_player_achr_tail

    def queued(*args):
        tail = parse(*args)
        return {
            **tail,
            "ready_to_level_up": 1,
            "level_up_count": 2,
            "attribute_skill_counts": (*tail["attribute_skill_counts"], (10, 1, 0, 1, 2, 0, 0, 0)),
        }

    monkeypatch.setattr(advancement, "_parse_player_achr_tail", queued)
    saved = advancement.snapshot(_SANCTUM)
    result = advancement.attributes(saved)
    assert result["ready_to_level_up"] and "save order" in result["note"]
    strength = result["attributes"]["Strength"]
    assert strength["saved_rows"] == [{"gains": 4, "bonus": 2}, {"gains": 10, "bonus": 5}]
    assert not {"gains", "bonus", "gains_to_4"} & strength.keys()
    saved["attribute_skill_counts"].pop()
    assert "gains_to_4" not in advancement.attributes(saved)["attributes"]["Strength"]


@pytest.fixture
def one_queued_level():
    # L5_terra_39_t00088 before the level-2 menu and t00105 after it.
    return {
        "level": 1,
        "ready_to_level_up": True,
        "skill_advance_count": 10,
        "attributes": dict(zip(ATTRIBUTE_NAMES, (55, 40, 35, 30, 40, 50, 50, 50), strict=True)),
        "attribute_skill_counts": [
            dict.fromkeys(ATTRIBUTE_NAMES, 0),
            dict(zip(ATTRIBUTE_NAMES, (3, 8, 2, 3, 15, 8, 1, 0), strict=True)),
        ],
    }


def test_queued_offer_projects_the_completed_row_without_credit_or_training_budget(one_queued_level):
    saved = one_queued_level
    focus = ("Intelligence", "Speed", "Endurance")
    result = advancement.attributes(saved)
    estimate = result["queued_gain_if_chosen_estimate"]
    assert [estimate[name] for name in focus] == [4, 5, 4]
    assert "confirm" in result["note"].casefold()
    assert result["attributes"]["Speed"]["saved_rows"] == [
        {"gains": 0, "bonus": 1}, {"gains": 15, "bonus": 5},
    ]
    assert all(
        not {"gain_if_chosen", "gains_to_4", "plus_4"} & row.keys() for row in result["attributes"].values()
    )
    assert advancement.training_progress(saved, prior=saved, focus=focus) == {
        "queued_gain_if_chosen_estimate": estimate, "focus": list(focus),
    }


def test_queued_offer_caps_each_attribute_by_its_saved_base(one_queued_level):
    saved = one_queued_level
    saved["attributes"].update(Intelligence=97, Speed=99, Endurance=100)
    row = advancement.attributes(saved)["queued_gain_if_chosen_estimate"]
    assert (row["Intelligence"], row["Speed"], row["Endurance"], row["Luck"]) == (3, 1, 0, 1)


def test_gain_after_tenth_major_belongs_to_following_level(one_queued_level):
    saved = one_queued_level
    carry, queued = saved["attribute_skill_counts"]
    queued["Willpower"] = 7
    carry["Willpower"] = 1
    result = advancement.attributes(saved)
    assert result["queued_gain_if_chosen_estimate"]["Willpower"] == 3
    assert result["toward_following_level"] == {"Willpower": 1}
    assert "following level" in result["note"]
    focus = ("Willpower", "Speed", "Endurance")
    plan = advancement.training_progress(saved, focus=focus)
    assert plan["toward_following_level"] == {"Willpower": 1}
    assert plan["queued_focus_below_plus_4"] == {"Willpower": 3}
    assert not plan.keys() & {"major_gains_left", "ranks_to_plus_4"}
    carry["Willpower"] = 0
    assert "toward_following_level" not in advancement.attributes(saved)
    assert advancement.training_progress(saved, focus=focus)["queued_focus_below_plus_4"] == {
        "Willpower": 3,
    }


@pytest.mark.parametrize(
    "fault", ["invalid_carry", "missing_carry", "extra_row", "negative", "missing", "surplus",
              "not_ready", "base"],
)
def test_ambiguous_queued_saves_do_not_make_a_projection(one_queued_level, fault):
    saved = one_queued_level
    rows = saved["attribute_skill_counts"]
    if fault == "invalid_carry":
        rows[0]["Intelligence"] = 128
    elif fault == "missing_carry":
        del rows[0]["Luck"]
    elif fault == "extra_row":
        rows.append(rows[-1].copy())
    elif fault == "negative":
        rows[1]["Speed"] = -1
    elif fault == "missing":
        del rows[1]["Luck"]
    elif fault == "surplus":
        saved["skill_advance_count"] = 11
    elif fault == "not_ready":
        saved["ready_to_level_up"] = False
    elif fault == "base":
        del saved["attributes"]["Endurance"]
    assert "queued_gain_if_chosen_estimate" not in advancement.attributes(saved)
    assert "queued_gain_if_chosen_estimate" not in advancement.training_progress(saved)


@pytest.fixture
def training_budget():
    majors = ("Blade", "Blunt", "Hand To Hand", "Heavy Armor", "Restoration", "Athletics", "Illusion")
    training = advancement.Training({"A": ("Crusader", majors)}, {}, {})
    counts = dict(Endurance=4, Strength=3, Agility=3, Willpower=5, Intelligence=7, Personality=10, Luck=0)
    stats = dict(
        level=1, class_id="A", attributes={**dict.fromkeys(counts, 40), "Personality": 97},
        skill_advance_count=3, ready_to_level_up=False, attribute_skill_counts=[counts],
        skills={**dict.fromkeys(SKILL_NAMES, 10), "Armorer": 99, "Block": 100},
    )
    return stats, training


def test_tenth_major_can_supply_the_last_gain_in_the_selected_focus(training_budget):
    stats, training = training_budget
    focus = ("Endurance", "Agility", "Willpower")
    stats["skill_advance_count"] = 9
    counts = stats["attribute_skill_counts"][0]
    counts.update(Endurance=10, Agility=8, Willpower=7)

    def closing():
        return advancement.training_progress(stats, focus=focus, training=training).get(
            "tenth_major_can_complete_focus"
        )

    assert closing() == {
        "if_next_major_is": ["Restoration"],
        "projected_gains": {"Endurance": 5, "Agility": 4, "Willpower": 4},
    }
    stats["skills"]["Restoration"] = 100
    assert not closing()
    stats["skills"].pop("Restoration")
    assert not closing()
    stats["skills"]["Restoration"] = 15
    counts["Agility"] = 7
    assert not closing()
    counts.update(Agility=8, Willpower=6)
    assert not closing()
    counts.update(Willpower=8, Endurance=7)
    assert closing()["if_next_major_is"] == ["Heavy Armor"]
    stats["attributes"]["Endurance"] = 97
    assert not closing()
    stats["attributes"]["Endurance"] = 40
    stats["skill_advance_count"] = 8
    assert not closing()
    stats.update(skill_advance_count=10, ready_to_level_up=True)
    assert not closing()


def test_next_major_warning_distinguishes_travel_from_a_useful_rank(training_budget, monkeypatch):
    stats, training = training_budget
    stats["skill_advance_count"] = 9
    stats["attribute_skill_counts"][0].update(Endurance=8, Agility=10, Willpower=7)
    estimates = {"Athletics": 96, "Restoration": 92, "Blade": 81}
    monkeypatch.setattr(training, "rank_progress", lambda _, name: estimates.get(name))

    def risk():
        plan = advancement.training_progress(stats, focus=("Endurance", "Agility", "Willpower"),
                                             training=training)
        return plan.get("last_major_risk")

    warning = risk()
    assert warning["competing_skills_pct_estimate"] == {"Athletics": 96, "Blade": 81}
    assert warning["would_leave_below_plus_4"] == {"Willpower": 3}
    assert "running" in warning["activity"]
    estimates["Athletics"] = 79
    assert "activity" not in risk()
    estimates.pop("Blade")
    assert not risk()
    estimates["Blade"] = 90
    stats["attribute_skill_counts"][0]["Willpower"] = 8
    assert not risk()
    stats["attribute_skill_counts"][0]["Willpower"] = 7
    stats["skill_advance_count"] = 8
    assert not risk()


def test_focus_respects_shared_major_budget_and_offers_possible_combinations(training_budget):
    stats, training = training_budget
    focus = ("Strength", "Endurance", "Agility")
    rows = advancement.attributes(stats, training)["attributes"]
    assert rows["Strength"]["plus_4"] == {"status": "feasible", "major_ranks_required_at_least": 5}
    assert rows["Endurance"]["plus_4"] == {"status": "feasible", "major_ranks_required_at_least": 3}
    assert rows["Personality"]["plus_4"] == {"status": "impossible", "reason": "Attribute cap"}
    assert rows["Luck"]["plus_4"]["status"] == "impossible"
    plan = advancement.training_progress(stats, focus=focus, training=training)
    assert "Strength needs 5, Endurance needs 3" in plan["focus_limit"]
    assert "minor_ranks_needed_at_least" not in plan
    assert ["Intelligence", "Agility", "Endurance"] in plan["feasible_plus_4_focuses"]
    assert all("Personality" not in candidate for candidate in plan["feasible_plus_4_focuses"])


def test_focus_exposes_competing_majors_before_the_plan_becomes_impossible(training_budget):
    stats, training = training_budget
    stats["skill_advance_count"] = 5
    focus = ("Strength", "Agility", "Intelligence")
    plan = advancement.training_progress(stats, focus=focus, training=training)
    assert plan["major_ranks_reserved"] == {"Strength": 5}
    assert plan["minor_ranks_needed_at_least"] == 6
    assert plan["minor_skills_for_focus"]["Agility"] == ["Marksman", "Security", "Sneak"]
    assert "Strength" not in plan["minor_skills_for_focus"]
    stats["skills"]["Sneak"] = 100
    stats["attribute_skill_counts"][0]["Intelligence"] = 8
    revised = advancement.training_progress(stats, focus=focus, training=training)
    assert revised["minor_skills_for_focus"] == {"Agility": ["Marksman", "Security"]}
    stats["skill_advance_count"] = 6
    impossible = advancement.training_progress(stats, focus=focus, training=training)
    assert "focus_limit" in impossible and "major_ranks_reserved" not in impossible
    assert "minor_skills_for_focus" not in impossible


def test_checkpoint_shows_which_minor_gains_are_unavoidable(training_budget):
    stats, _ = training_budget
    majors = ("Blade", "Blunt", "Hand To Hand", "Heavy Armor", "Restoration", "Athletics", "Destruction")
    training = advancement.Training({"A": ("Example", majors)}, {}, {})
    stats["skill_advance_count"] = 7
    stats["skills"].update(Armorer=12, Block=18)
    stats["attributes"]["Speed"] = 40
    stats["attribute_skill_counts"][0].update(Speed=8, Endurance=6, Willpower=3)
    focus = ("Speed", "Endurance", "Willpower")
    plan = advancement.training_progress(stats, focus=focus, training=training)
    assert plan["minor_ranks_needed_at_least"] == 4
    assert plan["minor_ranks_required_by_attribute"] == {"Willpower": 2}
    assert plan["minor_skills_for_focus"]["Willpower"] == ["Alteration"]
    # Enough shared slots to fill either gap individually, but not both.
    stats["skill_advance_count"] = 5
    plan = advancement.training_progress(stats, focus=focus, training=training)
    assert plan["minor_ranks_needed_at_least"] == 2
    assert "minor_ranks_required_by_attribute" not in plan


def test_changing_opportunities_can_shorten_a_viable_focus_without_spending_more_majors(training_budget):
    stats, training = training_budget
    stats["skill_advance_count"] = 6
    stats["skills"].update(Armorer=12, Block=10)
    stats["attributes"]["Speed"] = 40
    counts = stats["attribute_skill_counts"][0]
    counts.update(Endurance=3, Intelligence=3, Agility=3, Speed=5, Willpower=4)
    focus = ("Endurance", "Agility", "Intelligence")

    def plan():
        return advancement.training_progress(stats, focus=focus, training=training)

    assert plan()["closer_attribute"] == {
        "name": "Speed", "ranks_to_plus_4": 3, "could_replace": list(focus), "fewer_ranks": 2,
    }
    assert plan()["focus"] == list(focus)
    counts["Speed"] = 4
    assert "closer_attribute" not in plan()
    counts["Strength"] = 6  # Closer, but every Strength gain must come from majors.
    assert "closer_attribute" not in plan()
    counts["Speed"] = 8
    stats["attributes"]["Speed"] = 97
    assert "closer_attribute" not in plan()
    stats["attributes"]["Speed"] = 95
    assert plan()["closer_attribute"]["ranks_to_plus_4"] == 0
    counts.update(Agility=8, Endurance=8, Intelligence=8)
    assert "closer_attribute" not in plan()


def test_rank_caps_constrain_usable_majors_and_missing_ranks_remain_unknown(training_budget):
    stats, training = training_budget
    stats["skills"].update({"Heavy Armor": 98, "Block": 99})
    focus = ("Endurance", "Agility", "Willpower")
    plan = advancement.training_progress(stats, focus=focus, training=training)
    assert plan["minor_ranks_needed_at_least"] == 7

    stats["skills"]["Heavy Armor"] = 99
    rows = advancement.attributes(stats, training)["attributes"]
    assert rows["Endurance"]["plus_4"] == {"status": "impossible", "reason": "Governing skill rank caps"}
    stats["skills"].pop("Block")
    rows = advancement.attributes(stats, training)["attributes"]
    assert rows["Endurance"]["plus_4"] == {"status": "unknown", "major_ranks_required_at_least": 0}

    stats["attribute_skill_counts"] *= 2
    assert "plus_4" not in advancement.attributes(stats, training)["attributes"]["Endurance"]
    plan = advancement.training_progress(stats, focus=focus, training=training)
    assert "feasible_plus_4_focuses" not in plan


def test_attributes_never_fill_missing_or_bad_evidence_with_defaults():
    assert advancement.attributes({"level": 2}) == {"outcome": "unavailable", "level": 2}
    rows = advancement.attributes(
        {
            "attributes": {"Strength": 55, "Luck": 255},
            "attribute_skill_counts": [{"Endurance": 8, "Strength": -1}],
        }
    )["attributes"]
    assert rows["Strength"]["base"] == 55 and "bonus" not in rows["Strength"]
    assert rows["Endurance"]["bonus"] == 4 and "base" not in rows["Endurance"]
    assert set(rows) == {"Strength", "Endurance"}


def test_observation_compares_only_ranks_recorded_at_both_checkpoints():
    prior = dict(skills={"Alchemy": 5, "Restoration": 25}, skill_usage={"Restoration": 0.75})
    current = dict(level=1, skills={"Alchemy": 6, "Restoration": 25, "Block": 12})
    assert advancement.summary(current, prior) == {
        "level": 1,
        "rank_changes_since_previous_save": {"Alchemy": {"from": 5, "to": 6}},
    }
    assert advancement.summary(current, {}) == {"level": 1}
    assert advancement.summary(current, current) == {"level": 1}


def test_missing_or_torn_file_provides_no_evidence(tmp_path: Path) -> None:
    path = tmp_path / "quicksave.ess"
    assert advancement.snapshot(path) == {}

    raw = _SANCTUM.read_bytes()
    for damaged in (b"not a save", raw[:64], raw[:-1], raw + b"x"):
        path.write_bytes(damaged)
        assert advancement.snapshot(path) == {}


@pytest.mark.parametrize("fault", ["absent", "duplicate", "wrong_type", "torn_payload"])
@pytest.mark.parametrize("form_id", [0x00000007, 0x00000014])
def test_unsupported_player_record_leaves_only_independent_evidence(monkeypatch, fault, form_id) -> None:
    save = parse_ess(_SANCTUM)
    rec = next(record for record in save.change_records if record.form_id == form_id)
    if fault == "absent":
        save.change_records = [record for record in save.change_records if record.form_id != form_id]
    elif fault == "duplicate":
        save.change_records.append(replace(rec, form_type=49))
    elif fault == "wrong_type":
        rec.form_type = 49
    elif fault == "torn_payload":
        rec.data = rec.data[:-1]
    monkeypatch.setattr(advancement, "parse_ess", lambda _: save)

    result = advancement.snapshot(_SANCTUM)
    assert result["level"] == 1
    assert ("skills" in result) is (form_id != 0x00000007)
    assert ("attributes" in result) is (form_id != 0x00000007)
    for field in ("ready_to_level_up", "skill_advance_count", "skill_usage", "attribute_skill_counts"):
        assert (field in result) is (form_id != 0x00000014)


def test_unrecognized_optional_payload_is_omitted(monkeypatch) -> None:
    save = parse_ess(_SANCTUM)
    for rec in save.change_records:
        if rec.form_id in (0x00000007, 0x00000014):
            rec.data = b""
            rec.data_size = 0
    monkeypatch.setattr(advancement, "parse_ess", lambda _: save)

    assert advancement.snapshot(_SANCTUM) == {"level": 1}


def test_nodes_shows_saved_progress_without_fabricating_older_values(tmp_path, monkeypatch, capsys):
    stats = dict(level=1, ready_to_level_up=False, skill_advance_count=3, skills={"Restoration": 26})
    rows = [dict(node_id="old"), dict(node_id="new", advancement=stats)]
    monkeypatch.setattr(checkpoints, "list_nodes", lambda *_: rows)
    args = SimpleNamespace(play_cmd="nodes", goal="find_heir")
    assert cli.play_main(SimpleNamespace(artifacts_root=tmp_path), args) == 0
    old, new = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert old["advancement"] == {}
    assert new["advancement"] == dict(level=1, ready_to_level_up=False, skill_advance_count=3)


def test_summary_does_not_infer_readiness_from_rank_or_counter() -> None:
    saved = {"level": 2, "skills": {"Blade": 70}, "skill_usage": {"Blade": 84.5}, "skill_advance_count": 10}
    assert advancement.summary(saved) == {"level": 2, "skill_advance_count": 10}
    assert advancement.summary({**saved, "ready_to_level_up": False}) == {
        "level": 2,
        "skill_advance_count": 10,
        "ready_to_level_up": False,
    }


def test_query_paginates_saved_ranks_and_does_not_expose_usage_as_progress() -> None:
    saved = advancement.snapshot(_SANCTUM)
    pages = [advancement.query(saved, page=page) for page in (1, 2, 3, 4)]
    for page, result in enumerate(pages, 1):
        assert set(result) == {
            "outcome",
            "source",
            "level",
            "ready_to_level_up",
            "skill_advance_count",
            "page",
            "more",
            "ranks",
        }
        assert result["outcome"] == "read" and result["source"] == "last checkpoint"
        assert result["page"] == page
    assert [page["more"] for page in pages] == [True, True, False, False]
    assert [len(page["ranks"]) for page in pages] == [7, 7, 7, 0]
    assert [name for page in pages for name in page["ranks"]] == sorted(SKILL_NAMES)
    assert advancement.query(saved, "aRmOr")["ranks"] == {"Armorer": 5, "Heavy Armor": 15, "Light Armor": 5}
    assert advancement.query(saved, "Unarmed")["ranks"] == {}


def test_query_reports_raw_usage_changes_only_for_visible_same_rank_skills() -> None:
    prior = {
        "skills": {"Armorer": 10, "Heavy Armor": 25, "Light Armor": 10, "Restoration": 10},
        "skill_usage": {"Armorer": 1.5, "Heavy Armor": 35.2, "Light Armor": 0, "Restoration": 1},
    }
    current = {
        "skills": {**prior["skills"], "Heavy Armor": 26},
        "skill_usage": {"Armorer": 2.25, "Heavy Armor": 0.01, "Light Armor": float("nan"), "Restoration": 2},
    }
    result = advancement.query(current, "armor", prior=prior)
    assert result["raw_skill_usage_changes_since_previous_save"] == {"Armorer": {"from": 1.5, "to": 2.25}}
    assert "raw_skill_usage_changes_since_previous_save" not in advancement.query(
        current, "armor", page=2, prior=prior
    )


def test_query_with_no_ranks_retains_only_observed_summary() -> None:
    assert advancement.query({}) == {"outcome": "unavailable"}
    assert advancement.query({"level": 3, "skill_usage": {"Blade": 80.0}}) == {
        "outcome": "unavailable",
        "level": 3,
    }


@pytest.mark.parametrize("page", [0, -1, True, 100001])
def test_invalid_skill_page_is_rejected_before_consult(page) -> None:
    reply = {
        "action": {"type": "consult", "topic": "skills", "page": page},
        "why": "Inspect",
        "note": "Continue",
    }
    with pytest.raises(protocol.ActionError, match="page"):
        protocol.validate_reply(reply, senses=3, clean=True)


def _session(cfg, *, goal="new_game", from_node=""):
    return PlaySession(
        cfg,
        exe_path=Path("C:/fake/Oblivion64.exe"),
        build={"id": 135},
        driver=MockDriver("noop"),
        options=PlayOptions(goal=goal, senses=3, from_node=from_node, walkthrough="off"),
    )


def _skill_consult(session: PlaySession, term: str) -> dict:
    reply = {
        "action": {"type": "consult", "topic": "skills", "query": term},
        "why": "Inspect",
        "note": "Continue",
    }
    clean = protocol.validate_reply(reply, senses=3, clean=True)
    return session._skill_for(clean["action"])()


def test_the_goals_are_worked_out_for_a_choice_and_not_after_an_action(tmp_path, monkeypatch) -> None:
    """They take half of the time of a look, and she stands there meanwhile (AI-960)."""
    session = _session(checkpoint_fixtures._cfg(tmp_path))
    session.goal, session._entered_world = {**session.goal, "success": {"ready": True}}, True
    session.model_world0 = 0
    asked = []
    monkeypatch.setattr(play_session.afoot, "note", lambda *_: None)
    monkeypatch.setattr(play_session.stash, "summary", lambda *_: None)
    monkeypatch.setattr(play_session.errands, "view", lambda *_: None)
    monkeypatch.setattr(play_session.preparation, "view",
                        lambda *_: asked.append("readiness") or {"score": 1})
    monkeypatch.setattr(play_session.tracker, "view", lambda *_: asked.append("goals") or ["a goal"])
    obs = checkpoint_fixtures._obs([10])
    seen = session._model_obs(obs, 1, None)
    assert seen["readiness"] == {"score": 1} and seen["your_goals"] == ["a goal"]
    done = {"action": {"type": "wait"}, "model_obs": seen, "result": {"outcome": "completed"}}
    after = session._model_obs(obs, 2, {"result": done["result"]}, decision_turn=done)
    assert asked == ["readiness", "goals"] and "readiness" not in after and "your_goals" not in after


def test_checkpoint_publishes_saved_ranks_and_model_only_gets_stamped_summary(tmp_path, monkeypatch) -> None:
    cfg = checkpoint_fixtures._cfg(tmp_path)
    session = _session(cfg)
    stub = checkpoint_fixtures.StubSession(tmp_path)
    monkeypatch.setattr(checkpoint_fixtures, "SAVE", _SANCTUM.read_bytes())
    monkeypatch.setattr(session, "execute", stub.execute)
    session.sandbox = stub.sandbox
    session.cur = checkpoint_fixtures._obs([10])
    session.model_world0 = 0
    session.turn_index = 7

    assert _skill_consult(session, "Blade")["outcome"] == "unavailable"
    node = session._maybe_checkpoint()
    assert node is not None
    stored = checkpoints.load(sessions_root(cfg), node["node_id"], verify=True)
    assert stored["advancement"] == advancement.snapshot(_SANCTUM)
    assert session._model_obs(session.cur, 1, None)["last_checkpoint"] == {
        "level": 1,
        "ready_to_level_up": False,
        "skill_advance_count": 0,
    }
    assert "last_checkpoint" not in session._model_obs({**session.cur, "mode": 2, "top_menu": 1001}, 2, None)
    physical_calls = list(stub.acts)
    assert _skill_consult(session, "bLaDe") == {
        "topic": "skills",
        "frames": 0,
        "steps": 0,
        "outcome": "read",
        "source": "last checkpoint",
        "level": 1,
        "ready_to_level_up": False,
        "skill_advance_count": 0,
        "page": 1,
        "more": False,
        "ranks": {"Blade": 14},
    }
    assert stub.acts == physical_calls


def test_only_same_goal_and_saved_level_restore_a_valid_training_focus(tmp_path):
    cfg = checkpoint_fixtures._cfg(tmp_path)
    root = sessions_root(cfg)
    root.mkdir(parents=True)
    parent, _ = _fixture(root, "new_game", plan=None)
    node, _ = _fixture(root, "training", parent=parent, plan=None)
    manifest = root / "training" / "manifest.json"
    _write(manifest, {**json.loads(manifest.read_bytes()), "goal": "field_training"})
    saved = checkpoints.nodes_root(root) / node["node_id"]
    raw = _SANCTUM.read_bytes()
    (saved / "save.ess").write_bytes(raw)
    focus = ["Endurance", "Speed", "Agility"]
    node.update(goal="field_training", save_sha256=hashlib.sha256(raw).hexdigest(),
                training_focus=focus, focus_level=1)

    def load(goal="field_training", **changes):
        _write(saved / "node.json", {**node, **changes})
        return _session(cfg, goal=goal, from_node=node["node_id"]).training_focus

    assert load() == tuple(focus)
    assert not load("deliver_amulet")
    assert not load(focus_level=2)
    assert not load(training_focus=["Endurance", "Endurance", "Luck"])


def test_continuation_reads_verified_save_bytes_even_if_metadata_claims_other_ranks(tmp_path) -> None:
    cfg = checkpoint_fixtures._cfg(tmp_path)
    root = sessions_root(cfg)
    root.mkdir(parents=True)
    node, _ = _fixture(root, "new_game", plan=None)
    saved = checkpoints.nodes_root(root) / node["node_id"]
    raw = _SANCTUM.read_bytes()
    node["save_sha256"] = hashlib.sha256(raw).hexdigest()
    node["advancement"] = {"level": 88, "skills": {"Blade": 100}, "ready_to_level_up": True}
    (saved / "save.ess").write_bytes(raw)
    _write(saved / "node.json", node)

    session = _session(cfg, goal="deliver_amulet", from_node=node["node_id"])
    assert _skill_consult(session, "Blade")["ranks"] == {"Blade": 14}
    assert advancement.summary(session.saved_stats) == {
        "level": 1,
        "ready_to_level_up": False,
        "skill_advance_count": 0,
    }

    (saved / "save.ess").write_bytes(raw + b"x")
    with pytest.raises(ValueError, match="sha256"):
        _session(cfg, goal="deliver_amulet", from_node=node["node_id"])


def test_a_gain_with_the_rest_reminder_is_another_gain():
    line, seen = "Your Blade skill increased.", {}
    assert advancement.fresh_gains({"world_frame": 100, "hud_since": [line]}, seen) == ["Blade"]
    assert advancement.fresh_gains({"world_frame": 120, "hud_since": [line]}, seen) == []  # still on screen
    rest = line + "  You should rest and meditate on what you've learned."
    tenth = {"world_frame": 200, "hud_since": [rest]}
    assert advancement.fresh_gains(tenth, seen) == ["Blade"]
