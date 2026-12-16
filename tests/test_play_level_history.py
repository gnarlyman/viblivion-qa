import hashlib
from copy import deepcopy
from types import SimpleNamespace

import pytest

from vibqa.play import advancement, level_history, opportunities


def _window():
    zero = dict.fromkeys(advancement.ATTRIBUTE_NAMES, 0)
    skills = dict.fromkeys(advancement.SKILL_NAMES, 10)
    old = dict(level=1, class_id="K", skills=skills, skill_advance_count=2, ready_to_level_up=False,
               attribute_skill_counts=[dict(zero, Strength=2)])
    before = dict(old, ready_to_level_up=True, skill_advance_count=10,
                  skills=dict(skills, Athletics=15, **{"Light Armor": 13}, Block=18, Alchemy=18, Blade=13),
                  attribute_skill_counts=[zero, dict(zero, Strength=5, Speed=8, Endurance=8, Intelligence=8)])
    after = dict(before, level=2, ready_to_level_up=False, skill_advance_count=0,
                 attribute_skill_counts=[zero])
    return old, before, after


_GAINS = {"Speed": 4, "Endurance": 4, "Intelligence": 4}
_MAJORS = ("Athletics", "Blade", "Heavy Armor", "Blunt", "Hand To Hand", "Restoration", "Destruction")


def test_skill_example_reconciles_the_queued_window_and_spending():
    lesson = level_history.measure(*_window(), _GAINS, _MAJORS)
    assert lesson["ranks_between_saves"]["Speed"] == {"Athletics": 5, "Light Armor": 3}
    assert lesson["other_major_gains"] == {"Blade": 3}
    assert lesson["majors_already_spent"] == 2


def test_references_pin_the_training_data_including_a_missing_file_control(tmp_path, monkeypatch):
    directory = level_history.REFERENCE.parent
    assert opportunities.reference_sources() == {
        name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
        for name in ("jobs.json", "work_history.json", "level_history.json")
    }
    with monkeypatch.context() as m:
        m.setattr(level_history, "REFERENCE", tmp_path / "missing.json")
        level_history.reference.cache_clear()
        assert len(opportunities.reference_sources()) == 2
    level_history.reference.cache_clear()


@pytest.mark.parametrize("status,assisted", [("failed", False), ("in_progress", True), ("unverified", None)])
def test_history_rejects_assisted_and_unaudited_attempts(tmp_path, monkeypatch, status, assisted):
    monkeypatch.setattr(level_history.qualification, "assess",
                        lambda *_: {"status": status, "assisted": assisted})
    with pytest.raises(ValueError, match="Unverified"):
        level_history.mine(tmp_path, "start", "end", None)


@pytest.mark.parametrize("fault", ["wrong_major", "overflow", "lost_rank", "different_class", "cap"])
def test_unexplained_counters_cannot_teach_a_skill_mix(fault):
    a, b, c = deepcopy(_window())
    if fault == "wrong_major":
        a["skill_advance_count"] = 3
    elif fault == "overflow":
        b["attribute_skill_counts"][0]["Speed"] = 1
    elif fault == "lost_rank":
        a["skills"]["Sneak"] = 11
    elif fault == "different_class":
        c["class_id"] = "Other"
    else:
        b["attribute_skill_counts"][1]["Speed"] = 10
    assert level_history.measure(a, b, c, _GAINS, _MAJORS) is None


def test_compare_uses_only_past_or_same_level_examples_from_matching_build_and_class(monkeypatch):
    row = level_history.measure(*_window(), _GAINS, _MAJORS)
    monkeypatch.setattr(level_history, "reference", lambda: ([dict(row, git_sha="A")], {}))
    monkeypatch.setattr(opportunities.focus_options, "compare", lambda _: {"options": []})
    s = SimpleNamespace(saved_stats=dict(level=2, class_id="K"), build={"git_sha": "A"})
    result = opportunities.query(s, "compare")
    example = result["prior_level_example"]
    assert example["from_level"] == 1 and example["actual_bonuses"] == _GAINS
    assert "start_node" not in example and "git_sha" not in example
    for level, cls, sha in ((2, "K", "X"), (1, "Z", "A"), (0, "K", "A")):
        s.saved_stats.update(level=level, class_id=cls)
        s.build.update(git_sha=sha)
        assert "prior_level_example" not in opportunities.query(s, "compare")
