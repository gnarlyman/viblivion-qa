"""A reading probe must show a saved rank and leave the book where it was."""

import hashlib
from types import SimpleNamespace

import pytest

from tests.test_probe_effects import _spec
from vibqa import probe_effects, probes
from vibqa.compare.ess_diff import ATTRIBUTE_NAMES, SKILL_NAMES
from vibqa.runners.retail_oracle import capture_inputs_fingerprint, retail_inputs_current


def test_old_goldens_without_theft_checks_expire_only_for_book_probes(tmp_path):
    cfg = SimpleNamespace(scenarios_dir=tmp_path, standins_dir=tmp_path)
    for kind, old_check in (("skill_book", 4), ("combat", 5), ("inventory", 4)):
        name = f"s_probe_{kind}_test"
        current = capture_inputs_fingerprint(cfg, name, probe=_spec(kind))
        older = {**current, "probe_input_check": old_check}
        run = dict(scenario_name=name, summary={"capture_inputs": older})
        assert retail_inputs_current(cfg, run, current) == (kind != "skill_book")
        run["summary"]["capture_inputs"] = current
        assert retail_inputs_current(cfg, run, current)


@pytest.mark.parametrize("control", [False, True])
def test_book_script_and_archived_snapshot(tmp_path, control):
    spec = _spec("skill_book", control)
    body = probes.script(spec)
    events = probe_effects.timeline(spec)
    assert all(event in body for event in events)
    assert events[-2:] == ["975 key_down 0x3F", "978 key_up 0x3F"]
    assert (len(events) == 2) is control
    fixture = probes.fixture_path(tmp_path, spec)
    fixture.parent.mkdir()
    fixture.write_bytes(b"before")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    name = "s_probe_skill_book_example"
    (scripts / f"{name}.txt").write_text(body, encoding="ascii")
    assert probes.read_probe(tmp_path, name) == spec
    assert probe_effects.archive_snapshot(spec, tmp_path, tmp_path) is None
    (tmp_path / "quicksave.ess").write_bytes(b"after")
    saved = probe_effects.archive_snapshot(spec, tmp_path, tmp_path)
    assert saved == tmp_path / "probe_after.ess"
    assert saved.read_bytes() == b"after"


@pytest.mark.parametrize("changes", [
    {"skill": "armorer"}, {"book_base": "deadbeef"}, {"book_base": "00000000"},
    {"book_base": None}, {"skill": "Strength"},
    {"inputs": ["0 key_down 0x39", "3 key_up 0x39", "1 mouse_button 0 down", "2 mouse_button 0 up"]},
])
def test_book_script_rejects_invalid_metadata_or_input(changes):
    with pytest.raises(ValueError):
        probes.script({**_spec("skill_book"), **changes})


@pytest.fixture
def reading(tmp_path, monkeypatch):
    seed = tmp_path / "before.ess"
    seed.write_bytes(b"before")
    after = tmp_path / "probe_after.ess"
    after.write_bytes(b"after")
    ranks = dict.fromkeys(SKILL_NAMES, 10)
    state = {seed: {"level": 1, "skills": ranks}, after: {"level": 1, "skills": {**ranks, "Armorer": 11}}}
    for i, saved in enumerate(state.values()):
        saved["attribute_skill_counts"] = [dict(dict.fromkeys(ATTRIBUTE_NAMES, 0), Endurance=4 + i)]
        saved["stats"] = {"Skill Increases": 6 + i, "Books Read": 5 + i, "Skill Books Read": 2 + i}
        saved["stats"].update({"Items Stolen": 2, "Current Bounty": 5, "Largest Bounty": 20})
    monkeypatch.setattr(probe_effects.records, "snapshot", lambda path: state[path]["stats"])
    books = {seed: 0, after: 0}
    monkeypatch.setattr(probe_effects.advancement, "snapshot", state.__getitem__)
    monkeypatch.setattr(probe_effects, "inventory_count", lambda path, ident: books[path])

    def check(*, control=False, gap=None):
        spec = _spec("skill_book", control)
        stream = [
            (n, SimpleNamespace(cell_id=spec["source"], mode=2 if not control and 807 <= n < 875 else 1))
            for n in range(805, 1000) if n != gap
        ]
        return probe_effects.verify(spec, stream, 805, seed=seed, output=tmp_path, shim=True)

    return check, after, state, books


def test_book_fields_show_the_saved_rank_and_inventory_on_both_sides(reading):
    check, after, state, _ = reading
    result = check()
    assert result == {
        "passed": True, "reason": "verified", "snapshot_sha256": hashlib.sha256(b"after").hexdigest(),
        "skill_before": 10, "skill_after": 11, "book_count_before": 0, "book_count_after": 0,
        "skill": "Armorer", "book_base": "0000004F", "level_before": 1, "level_after": 1,
        "other_rank_changes": {},
        "credit_before": {**dict.fromkeys(ATTRIBUTE_NAMES, 0), "Endurance": 4,
                          "Items Stolen": 2, "Current Bounty": 5, "Largest Bounty": 20,
                          "Skill Increases": 6, "Books Read": 5, "Skill Books Read": 2},
        "credit_after": {**dict.fromkeys(ATTRIBUTE_NAMES, 0), "Endurance": 5,
                         "Items Stolen": 2, "Current Bounty": 5, "Largest Bounty": 20,
                         "Skill Increases": 7, "Books Read": 6, "Skill Books Read": 3},
    }
    assert not check(control=True)["passed"]
    state[after]["skills"]["Armorer"] = 10
    assert not check(control=True)["passed"]
    state[after]["attribute_skill_counts"][0]["Endurance"] = 4
    state[after]["stats"].update({"Skill Increases": 6, "Books Read": 5, "Skill Books Read": 2})
    assert check(control=True)["passed"]
    assert "selected skill" in check()["reason"]
    assert "incomplete" in check(control=True, gap=830)["reason"]


@pytest.mark.parametrize("fault, reason", [
    ("took", "book inventory changed"), ("wrong_skill", "another skill rank"),
    ("extra_rank", "selected skill rank"), ("level", "changed saved level"),
    ("partial", "missing or invalid saved skill ranks"),
])
def test_book_requires_exactly_one_rank_with_no_inventory_or_other_rank_change(reading, fault, reason):
    check, after, state, books = reading
    if fault == "took":
        books[after] = 1
    elif fault == "wrong_skill":
        state[after]["skills"]["Blade"] += 1
    elif fault == "extra_rank":
        state[after]["skills"]["Armorer"] += 1
    elif fault == "level":
        state[after]["level"] += 1
    else:
        state[after]["skills"].pop("Blade")
    result = check()
    assert not result["passed"] and reason in result["reason"]
    assert result["skill_before"] == 10 and result["book_count_after"] == books[after]


@pytest.mark.parametrize("key", [
    "Skill Increases", "Books Read", "Skill Books Read", "Endurance", "Speed",
    "Items Stolen", "Current Bounty", "Largest Bounty",
])
def test_book_rejects_wrong_credit_even_with_the_right_rank(reading, key):
    check, after, state, _ = reading
    saved = state[after]
    counts = saved["stats"] if key in saved["stats"] else saved["attribute_skill_counts"][0]
    counts[key] += 1
    assert not check()["passed"]
    counts.pop(key)
    assert not check()["passed"]


def test_book_does_not_claim_an_unmeasured_inventory_count(reading, monkeypatch):
    check, _, _, _ = reading

    def unreadable(*_):
        raise ValueError("unrecognized player record")

    monkeypatch.setattr(probe_effects, "inventory_count", unreadable)
    result = check()
    assert not result["passed"] and "unreadable save evidence" in result["reason"]
    assert result["skill_after"] == 11 and result["book_count_after"] is None
