from types import SimpleNamespace

import pytest

from vibqa.play import arrest

FREE = "40 gold of your 1,200, and you go free at once."


def _caught(gold=1200, heard=("Current Bounty: 40", "It's all over, lawbreaker!"), labels=(
        "Go to Jail", "Resist Arrest", "Pay Gold"), stolen=False):
    items = [{"id": "0x0000000F", "count": gold}, {"id": "0x00012345", "count": 1, "stolen": stolen}]
    session = SimpleNamespace(cur={"possessions": {"items": items, "items_complete": True}})
    return session, {"heard": list(heard), "menu": {"options": [
        {"i": i, "label": label, "lowers_disposition": {"up_to": 10}} for i, label in enumerate(labels)]}}


def _costs(session, visible):
    arrest.annotate(session, visible)
    return {o["label"]: o.get("costs") for o in visible["menu"]["options"]}


@pytest.mark.parametrize("more, pays", [
    ({}, FREE),
    ({"stolen": True}, FREE + " They take the stolen goods you carry."),
    ({"gold": 12}, "40 gold of your 12, too little to pay it."),
    ({"heard": ()}, "The fine of your 1,200, and you go free at once."),
])
def test_each_answer_to_an_arrest_says_what_it_costs(more, pays):
    """vanilla_new_evil_122 died in Castle Bruma for a fine of 40 gold."""
    session, visible = _caught(**more)
    costs = _costs(session, visible)
    assert costs["Pay Gold"] == pays
    assert "to the death" in costs["Resist Arrest"] and "skills can drop" in costs["Go to Jail"]
    assert not any("lowers_disposition" in o for o in visible["menu"]["options"])


def test_other_talk_is_left_alone():
    session, visible = _caught(labels=("Pay Gold", "Goodbye"))
    assert set(_costs(session, visible).values()) == {None}
    arrest.annotate(session, {"menu": None})
