from pathlib import Path

import pytest

from vibqa.play import walkthrough


def _guide(name="field_training.txt"):
    return walkthrough.Walkthrough(walkthrough.load_plan(
        Path(walkthrough.__file__).parent / "walkthroughs" / name
    ))


def test_off_quest_lock_and_requested_help_use_only_the_shared_reference():
    guide = _guide()
    original = guide.read(page=1)
    for hint in (guide.match_lock("Weynon House", "Jauffre's Chest"),
                 guide.read("Jauffre assistance supplies"), guide.read("Jauffre assistance chest")):
        assert hint and "stand clear" in hint["instruction"].casefold()
        assert "Kvatch" not in hint["instruction"]
        assert guide.guidance(8, hint)["source"]["file"] == "shared.txt"
    assert not guide.match_lock("Elsewhere", "Jauffre's Chest")
    assert not guide.match_lock("Weynon House", "Unrelated Chest")
    assert not guide.read("Jauffre", reason="arrival")
    assert guide.read(page=1) == original and original["instruction"].startswith("Opportunities.")
    assert guide.resolved() == []
    main = _guide("find_heir.txt")
    assert "Kvatch" in main.match_lock("Weynon House", "Jauffre's Chest")["instruction"]


def test_custom_guide_has_no_implicit_library_and_ambiguous_entries_are_silent(tmp_path):
    path = tmp_path / "local.txt"
    path.write_text("Castle. Hold your position.", encoding="utf-8")
    plan = walkthrough.load_plan(path)
    assert not walkthrough.Walkthrough(plan).read("Jauffre assistance chest")
    source = tmp_path / "shared.txt"
    source.write_text("Hill. A door key at dawn.\n\nWood. A door key after sunset.", encoding="utf-8")
    plan["supplement"] = walkthrough.load_plan(source)
    guide = walkthrough.Walkthrough(plan)
    assert not guide.read("door key")
    assert not guide.read("key")
    assert guide.read("door key dawn")["instruction"] == "Hill. A door key at dawn."
    assert "Castle" in guide.read("Castle")["instruction"]
    plan["supplement"]["text"] += "A new command"
    with pytest.raises(ValueError):
        walkthrough.Walkthrough(plan)
