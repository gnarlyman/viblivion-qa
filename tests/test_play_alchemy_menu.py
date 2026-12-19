from types import SimpleNamespace

import pytest

from vibqa.play import skills, v3


def menu_sample(menu_id, label, *, name="control"):
    return {
        "mode": 2,
        "top_menu": menu_id,
        "cursor": [20, 20],
        "menu_tiles": [dict(i=0, p=-1, n=name, id=1, v=1, tg=1, x=200, y=200, w=220, h=32, s=label)],
    }


def click(sample, *responses):
    session = SimpleNamespace(
        cur=sample,
        seq=0,
        new_game=True,
        opt=SimpleNamespace(width=640, height=480),
    )
    replies = iter(responses)
    inputs = []

    def step(turn, kind):
        inputs.append((turn.lines, kind))
        session.seq += 1
        session.cur = {**next(replies, session.cur), "frames_run": turn.frames}
        return session.cur

    session.step = step
    result = skills.menu_select(session, 0)
    clicks = sum(line.endswith("mouse_button 0 down") for lines, _ in inputs for line in lines)
    assert clicks == sum(line.endswith("mouse_button 0 up") for lines, _ in inputs for line in lines)
    return result, clicks


@pytest.mark.parametrize("label", ["Add Ingredient", "Create"])
def test_alchemy_exposes_clickable_options_without_repeating_unchanged_labels(label):
    sample = menu_sample(1040, label)
    public = v3.public_menu(v3.menu_of(sample, clean=True))
    assert public["kind"] == "alchemy"
    assert public["options"] == [{"i": 0, "label": label}]
    reply = {"action": {"type": "menu_select", "option": 0}, "why": "Select the visible control"}
    assert (
        v3.validate_reply_v3(reply, clean=True, menu_kind="alchemy", n_options=1)["action"] == reply["action"]
    )

    result, clicks = click(sample)
    assert result["outcome"] == "unconfirmed"
    assert result["steps"] == clicks == 1


def test_alchemy_observes_a_changed_ingredient_after_one_click():
    result, clicks = click(menu_sample(1040, "Add Ingredient"), menu_sample(1040, "Ginseng"))
    assert result["outcome"] == "clicked"
    assert result["steps"] == clicks == 1


@pytest.mark.parametrize("label", ["Add Ingredient", "Mushroom Cap"])
def test_transparent_ingredient_button_uses_the_visible_child_label(label):
    raw = menu_sample(1040, "IngredientOne", name="ingredient_one")
    tile = raw["menu_tiles"][0]
    tile["a"] = 0
    raw["menu_tiles"].append(dict(tile, i=1, p=0, tg=0, n="ingredient_one_text", s=label, a=255))
    menu = v3.menu_of(raw, clean=True)
    assert v3.public_menu(menu)["options"] == [{"i": 0, "label": label}]
    assert menu["options"][0]["_tile"] == 0
    assert v3.menu_of(raw)["options"][0]["label"] == "IngredientOne"
    raw["menu_tiles"][1]["a"] = 0
    assert not v3.menu_of(raw, clean=True)["options"]


def test_item_selection_cannot_send_a_second_click_to_a_new_list():
    sample = menu_sample(1035, "Mushroom Cap")
    result, clicks = click(sample)
    assert result["outcome"] == "unconfirmed" and clicks == 1


def test_ingredient_filter_distinguishes_dimmed_rows_from_selectable_ingredients():
    sample = menu_sample(1035, "View All", name="rep_button_filter")
    tiles = sample["menu_tiles"]
    tiles.append(dict(i=1, p=-1, n="rep_list_pane", v=1))
    for i, label, opacity in [(2, "Fresh", 255), (4, "In use", 128)]:
        tiles.append(dict(i=i, p=1, n="row", id=100+i, tg=1, v=1, a=0, x=60, y=60*i, w=475, h=40))
        tiles.append(dict(i=i+1, p=i, n="rep_item_name", s=label, tg=0, v=1, a=opacity))
    public = v3.public_menu(v3.menu_of(sample, clean=True))
    assert [o["label"] for o in public["options"]] == ["Fresh", "View All"]
    assert public["dimmed"] == ["In use"]
    assert "In use" not in public["text"]
    assert "In use" in [o["label"] for o in v3.menu_of(sample)["options"]]
    tiles[0]["v"] = 0
    # Repair uses the same numeric menu. Do not infer a recipe there.
    assert "In use" in [o["label"] for o in v3.menu_of(sample, clean=True)["options"]]
    tiles[0]["v"] = 1
    tiles[-1]["a"] = 255
    assert "In use" in [o["label"] for o in v3.menu_of(sample, clean=True)["options"]]


def test_existing_container_stays_single_click_and_dialogue_can_retry():
    container = menu_sample(1008, "Take All", name="cont_button_take_all")
    result, clicks = click(container)
    assert result["outcome"] == "unconfirmed"
    assert result["steps"] == clicks == 1

    dialogue = menu_sample(1009, "Continue")
    result, clicks = click(dialogue, dialogue, {"mode": 1})
    assert result["outcome"] == "clicked"
    assert result["steps"] == clicks == 2
