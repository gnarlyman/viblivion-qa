"""Clean gear menu projections using the tile names and layout from recorded Viblivion sessions."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from vibqa.play import skills
from vibqa.play.v3 import menu_of, public_menu


def _tile(i: int, name: str, string: str = "", **traits: Any) -> dict[str, Any]:
    return {"i": i, "n": name, "s": string, "v": 1, "a": 255, **traits}


@pytest.mark.parametrize("change", ["same", "name", "gold", "magicka", "missing", "money", "no_thumb"])
def test_spell_vendor_selects_a_matching_offer_only_after_scrolling(change):
    # L5_terra_92 t0297. The tenth spell is on screen geometrically but below the list.
    def screen(scrolled):
        tiles = [
            _tile(0, "spell_background", id=1, tg=1),
            _tile(1, "player_money_text", "95" if scrolled and change == "money" else "96", p=0, tg=1, id=7),
            _tile(2, "spell_buy_list", x=110, y=160.5, h=1350, p=0, id=3),
            _tile(3, "Spell_9", p=2, id=1009, li=9, x=110, y=460 if scrolled else 835.5,
                  w=640, h=71, tg=1, a=0),
            _tile(4, "spell_gold_cost", "75" if scrolled and change == "gold" else "73", p=3),
            _tile(5, "spell_cost", "15" if scrolled and change == "magicka" else "14", p=3),
            _tile(6, "effect_text", "Other" if scrolled and change == "name" else "Ward", p=3),
            _tile(7, "spell_buy_list_scroll_bar", x=750, y=192.5, w=20, h=536, tg=1),
            _tile(8, "vertical_scroll_marker", p=7, tg=int(change != "no_thumb"),
                  x=750, y=430 if scrolled else 192.5, w=20, h=42),
        ]
        if scrolled and change == "missing":
            tiles.pop(4)
        return dict(mode=2, top_menu=1037, cursor=[148, 452], frames_run=40, menu_tiles=tiles)

    session = SimpleNamespace(
        new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480), cur=screen(False),
    )
    actions = []

    def step(tf, kind):
        actions.append(kind)
        session.cur = screen(True) if len(actions) == 1 else dict(mode=2, top_menu=1001, frames_run=30)
        return session.cur

    session.step = step
    menu = menu_of(session.cur, clean=True)
    public = public_menu(menu)
    assert public["kind"] == "spell_shop" and public["your_gold"] == 96
    if change == "no_thumb":
        assert not public["options"]
        return
    row, = public["options"]
    assert row == {"i": 0, "label": "Ward", "stats": {"gold": 73, "magicka": 14}}
    assert menu["options"][0]["_scroll_px"][0] == 380
    outcome = skills.menu_select(session, 0)
    assert len(actions) == (2 if change == "same" else 1)
    assert outcome["outcome"] == ("clicked" if change == "same" else (
        "menu_changed" if change == "money" else "recheck_list"
    ))


def test_clean_inventory_shows_item_stats_and_clickable_tabs() -> None:
    # X3_explore9/obs_000003: gear rows have a transparent clickable parent and opaque text children.
    obs = {
        "mode": 2,
        "top_menu": 1,
        "menu_class": 1002,
        "menu_tiles": [
            _tile(0, "inv_list_contents", id=10, a=0),
            _tile(1, "Sack_Cloth_Pants", p=0, id=1001, tg=1, a=0, x=67, y=213, w=650, h=81),
            _tile(2, "inv_item_name", "Sack Cloth Pants", p=1, x=147, y=234.5),
            _tile(3, "inv_item_weight", "1", p=1, x=558, y=234.5),
            _tile(4, "inv_item_cost", "1", p=1, x=485, y=234.5),
            _tile(5, "inv_item_damage", "99", p=1, x=618, y=234.5, v=0),
            _tile(6, "inv_apparel_header_text", "Apparel", y=167),
            _tile(7, "inv_weapon_header_text", "Weapons", y=167, v=0),
            _tile(8, "inv_encumberance_text", "4", x=188, y=708),
            _tile(9, "inv_encumberance_slash", "/", x=209, y=708),
            _tile(10, "inv_encumberance_max", "200", x=227, y=708),
            _tile(11, "inv_tabs_p1", id=1, tg=0, a=0, x=55, y=762, w=135, h=85),
            _tile(12, "inv_tabs_p4", id=4, tg=1, a=0, x=470, y=762, w=135, h=85),
            _tile(13, "inv_scroll_bar", id=11, tg=1, x=717, y=221, w=20, h=486),
        ],
    }
    menu = menu_of(obs, clean=True)
    assert menu is not None
    assert [opt["_px"] for opt in menu["options"]] == [[196.0, 126.8], [268.8, 402.2]]
    assert public_menu(menu) == {
        "kind": "inventory",
        "text": ["Apparel"],
        "carry_weight": {"current": 4, "max": 200},
        "options": [
            {"i": 0, "label": "Sack Cloth Pants", "stats": {"weight": 1, "value": 1}, "category": "Apparel"},
            {"i": 1, "label": "Alchemy tab"},
        ],
    }
    assert public_menu(menu_of(obs)) == {
        "kind": "inventory",
        "text": ["Apparel", "4", "/", "200"],
        "options": [{"i": 0, "label": "Sack Cloth Pants", "detail": "1 1"}],
    }


def test_inventory_scroll_exposes_other_sections_without_selecting_an_item():
    def inventory(marker_y=221, offset=0):
        return dict(mode=2, menu_class=1002, cursor=[280, 200], frames_run=40, menu_tiles=[
            _tile(0, "inv_list_contents", id=10, a=0, y=221 - offset),
            _tile(1, "Hidden", p=0, li=9, id=1009, tg=1, a=0, x=67, y=861 - offset, w=650, h=81),
            _tile(2, "inv_item_name", "Hidden", p=1, x=147, y=868 - offset),
            _tile(3, "inv_scroll_bar", x=717, y=221, w=20, h=486),
            _tile(4, "vertical_scroll_marker", p=3, tg=1, x=717, y=marker_y, w=20, h=42),
            _tile(5, "inv_encumberance_text", "91", y=708),
            _tile(6, "inv_misc_header_text", "Misc", y=1301),
        ])

    s = SimpleNamespace(new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480), cur=inventory())
    assert public_menu(menu_of(s.cur, clean=True))["options"] == [
        dict(i=0, label="Scroll down", detail="More below · Hidden, Misc"),
    ]
    assert "Hidden" not in menu_of(s.cur, clean=True)["text"]
    assert not any(o["label"].startswith("Scroll") for o in menu_of(s.cur)["options"])
    drags = []

    def step(tf, kind):
        drags.append(tf.lines)
        s.cur = inventory(665, 400)
        return s.cur

    s.step = step
    assert skills.menu_select(s, 0, drop=True)["outcome"] == "not_inventory"
    assert not drags
    assert skills.menu_select(s, 0)["outcome"] == "scrolled"
    assert len(drags) == 1 and sum("mouse_button" in line for line in drags[0]) == 2
    options = menu_of(s.cur, clean=True)["options"]
    assert [o["label"] for o in options] == ["Hidden", "Scroll up"]
    assert skills.menu_select(s, options[-1]["i"])["outcome"] == "no_change"
    s.cur["menu_tiles"][4]["tg"] = 0
    assert not any(o["label"].startswith("Scroll") for o in menu_of(s.cur, clean=True)["options"])


def test_a_long_list_is_read_page_by_page_once_its_length_is_known():
    """Seesaw: a quarter of the track down and most of it back, 24 clicks for sixty books (AI-631)."""
    rows, row_h, page, travel = 60, 81, 486, 444
    top, seen, clicks = [0.0], set(), []

    def inventory():
        at = top[0]
        seen.update(range(int(at // row_h) + (at % row_h > 0), int((at + page) // row_h)))
        return dict(mode=2, menu_class=1002, cursor=[280, 200], frames_run=40, menu_tiles=[
            _tile(0, "inv_list_contents", id=10, a=0, y=221 - at),
            _tile(3, "inv_scroll_bar", x=717, y=221, w=20, h=page),
            _tile(4, "vertical_scroll_marker", p=3, tg=1, x=717, w=20, h=42,
                  y=221 + travel * at / (rows * row_h - page)),
        ])

    s = SimpleNamespace(new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480), cur=inventory())

    def step(tf, kind):
        moves, held = 0, False
        for line in tf.lines:
            _, what, *rest = line.split()
            held = rest[-1] == "down" if what == "mouse_button" else held
            moves += int(rest[1]) if what == "mouse_move" and held else 0
        clicks.append(moves)
        top[0] = min(rows * row_h - page, max(0.0, top[0] + moves * 2 * (rows * row_h - page) / travel))
        s.cur = inventory()
        return s.cur

    s.step = step
    while down := next((o for o in menu_of(s.cur, clean=True)["options"] if o["label"] == "Scroll down"), 0):
        assert skills.menu_select(s, down["i"])["outcome"] == "scrolled" and len(clicks) < 40
    assert seen == set(range(rows)) and len(clicks) <= 16
    assert sum(c < 0 for c in clicks) == 1  # it went too far once, on the first page


@pytest.mark.parametrize("selling", [False, True])
def test_browse_barter_beyond_sample_without_selecting_or_trading(selling):
    def page(marker_y, offset=0):
        side = "cont_icon_cont_off" if selling else "cont_icon_inv_off"
        return dict(mode=2, top_menu=1008, cursor=[167, 313], frames_run=40, menu_tiles=[
            _tile(1, side, id=42, tg=1, x=365, y=786, w=86, h=78),
            _tile(2, "cont_list_contents", y=148 - offset),
            _tile(3, "Cloth", p=2, li=10, id=51, tg=1, a=0, x=105, y=898 - offset, w=650, h=81),
            _tile(4, "cont_item_name", "Cloth", p=3, x=185, y=905 - offset),
            _tile(5, "cont_player_money_text", "145", x=181, y=641),
            _tile(6, "cont_npc_money_text", "1000", x=680, y=641),
            _tile(7, "cont_scroll_bar", x=764, y=148, w=20, h=480),
            _tile(8, "vertical_scroll_marker", p=7, tg=1, x=764, y=marker_y, w=20, h=42),
        ])

    s = SimpleNamespace(new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480), cur=page(148))
    menu = public_menu(menu_of(s.cur, clean=True))
    assert menu["options"][-1]["label"] == "Scroll down"
    assert menu["options"][-1]["detail"] == "More below · Cloth"
    drags = []

    def step(tf, kind):
        drags.append(tf.lines)
        s.cur = page(586, 400)
        return s.cur

    s.step = step
    assert skills.menu_select(s, menu["options"][-1]["i"])["outcome"] == "scrolled"
    assert len(drags) == 1 and sum("mouse_button" in line for line in drags[0]) == 2
    assert public_menu(menu_of(s.cur, clean=True))["options"][-1]["label"] == "Scroll up"
    assert not any(o["label"].startswith("Scroll") for o in menu_of(s.cur)["options"])
    s.cur["menu_tiles"][-1]["tg"] = 0
    assert not any(o["label"].startswith("Scroll") for o in menu_of(s.cur, clean=True)["options"])


def test_a_plain_container_offers_scrolling_too():
    """AI-347: DeepSeek 4b24 could not reach a clipped Steel Helmet on a body; no Scroll down was offered."""
    def page(marker_y, offset=0):
        return dict(mode=2, top_menu=1008, cursor=[167, 313], frames_run=40, menu_tiles=[
            _tile(1, "cont_icon_inv_off", id=42, tg=1, x=365, y=786, w=86, h=78),
            _tile(2, "cont_list_contents", y=148 - offset),
            _tile(3, "Steel Helmet", p=2, li=10, id=51, tg=1, a=0, x=105, y=898 - offset, w=650, h=81),
            _tile(4, "cont_item_name", "Steel Helmet", p=3, x=185, y=905 - offset),
            _tile(7, "cont_scroll_bar", x=764, y=148, w=20, h=480),
            _tile(8, "vertical_scroll_marker", p=7, tg=1, x=764, y=marker_y, w=20, h=42),
        ])

    menu = public_menu(menu_of(page(148), clean=True))
    assert "barter" not in menu
    assert menu["options"][-1]["label"] == "Scroll down"
    assert menu["options"][-1]["detail"] == "More below · Steel Helmet"

    # A list one row longer than its pane snaps back from the first drag; the second goes to the end.
    s = SimpleNamespace(new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480), cur=page(148))
    pages = iter([page(148), page(586, 81)])
    drags = []

    def step(tf, kind):
        drags.append(tf.lines)
        s.cur = next(pages)
        return s.cur

    s.step = step
    assert skills.menu_select(s, menu["options"][-1]["i"])["outcome"] == "scrolled"
    assert len(drags) == 2
    # The second goes past the end: from 169 to 607 of the tiles, in pixels, and a little more.
    moved = sum(int(line.split()[3]) for line in drags[1][next(
        i for i, line in enumerate(drags[1]) if line.endswith("down")) + 1:] if "mouse_move" in line)
    assert moved > (607 - 169) / 2


def _long_list_page(first, marker_y, *, gear="cont", side="container"):
    # L5_terra_33 t993 showed a 480-unit track, a fixed 42-unit thumb and 81-unit rows.
    tiles = [
        _tile(1, f"{gear}_list_contents", y=148 - 81 * first, a=0),
        _tile(2, f"{gear}_scroll_bar", x=764, y=148, w=20, h=480),
        _tile(3, "vertical_scroll_marker", p=2, tg=1, x=764, y=marker_y, w=20, h=42),
        _tile(4, f"{gear}_potions_header_text", "Potions", x=337, y=507 - 81 * first),
    ]
    if gear == "cont":
        icon = "cont_icon_cont_off" if side == "inventory" else "cont_icon_inv_off"
        tiles.extend([
            _tile(5, icon, id=42, tg=1, x=365, y=786, w=86, h=78),
            _tile(6, "cont_player_money_text", "145", x=181, y=641),
            _tile(7, "cont_npc_money_text", "1000", x=680, y=641),
        ])
    for row in range(max(0, first - 2), first + 11):
        i, y = 10 + 2 * row, 148 + 81 * (row - first)
        name = "Potion of Healing" if row == 10 else f"Item {row}"
        tiles.extend([
            _tile(i, name, p=1, li=row, id=51, tg=1, a=0, x=105, y=y, w=650, h=81),
            _tile(i + 1, f"{gear}_item_name", name, p=i, x=185, y=y + 8),
        ])
    return dict(mode=2, menu_class=1008 if gear == "cont" else 1002, cursor=[110, 452],
                frames_run=43, menu_tiles=tiles)


def _thumb_drag(tf):
    down, up = [i for i, line in enumerate(tf.lines) if "mouse_button" in line]
    held = [line.split() for line in tf.lines[down + 1:up]]
    assert held and all(line[1:3] == ["mouse_move", "0"] for line in held)
    return sum(int(line[3]) for line in held)


@pytest.mark.parametrize("gear", ["cont", "inv"])
def test_long_list_keeps_pages_overlapping_despite_fixed_thumb(gear):
    marker = 148.0
    first = 0
    s = SimpleNamespace(new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480),
                        cur=_long_list_page(first, marker, gear=gear))
    observed = []

    def step(tf, _):
        nonlocal marker, first
        delta = _thumb_drag(tf)
        marker = min(586, max(148, marker + delta * (119.5 / 60)))
        first = round((marker - 148) * 27 / 119.5)
        observed.append(first)
        s.cur = _long_list_page(first, marker, gear=gear)
        return s.cur

    def scroll(label):
        options = menu_of(s.cur, clean=True)["options"]
        choice = next(o["i"] for o in options if o["label"] == label)
        return skills.menu_select(s, choice)

    s.step = step
    assert scroll("Scroll down")["outcome"] == "scrolled"
    assert observed[0] == 27 and 1 <= first <= 5
    first_page = first
    assert scroll("Scroll down")["outcome"] == "scrolled"
    assert 0 < first - first_page <= 5
    assert any(o["label"] == "Potion of Healing" and not o.get("_scroll_px")
               for o in menu_of(s.cur, clean=True)["options"])
    lower_page = first
    assert scroll("Scroll up")["outcome"] == "scrolled"
    assert 0 < lower_page - first <= 5


@pytest.mark.parametrize(("fault", "expected"), [
    ("side", "menu_changed"), ("closed", "menu_changed"), ("missing", "recheck_list"),
    ("only_thumb", "no_change"), ("wrong_direction", "recheck_list"),
])
def test_long_list_does_not_correct_unverified_drag(fault, expected):
    initial = _long_list_page(5, 170)
    after = _long_list_page(32, 289.5)
    if fault == "side":
        after = _long_list_page(32, 289.5, side="inventory")
    elif fault == "closed":
        after = {"mode": 1}
    elif fault == "missing":
        after["menu_tiles"][0].pop("y")
    elif fault == "only_thumb":
        after = _long_list_page(5, 289.5)
    else:
        after = _long_list_page(4, 289.5)
    s = SimpleNamespace(new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480), cur=initial)
    drags = []

    def step(tf, _):
        drags.append(_thumb_drag(tf))
        return after

    s.step = step
    choice = next(o["i"] for o in menu_of(initial, clean=True)["options"] if o["label"] == "Scroll down")
    assert skills.menu_select(s, choice)["outcome"] == expected
    assert len(drags) == 1


def test_long_list_does_not_drag_without_initial_content_measurement():
    raw = _long_list_page(0, 148)
    raw["menu_tiles"][0].pop("y")
    s = SimpleNamespace(new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480), cur=raw)
    s.step = lambda *_: pytest.fail("scroll with unmeasured content sent input")
    opts = menu_of(raw, clean=True)["options"]
    choice = next(o["i"] for o in opts if o["label"] == "Scroll down")
    assert skills.menu_select(s, choice)["outcome"] == "recheck_list"


@pytest.mark.parametrize("change", ["none", "condition", "identity", "no_thumb"])
def test_repair_uses_track_bounds_and_rechecks_the_row(change):
    def screen(scrolled):
        # L5_terra_33 t1560. The pane itself extends behind the hammer count.
        y = 570.5 if scrolled else 650.5
        name = "Other" if scrolled and change == "identity" else "Iron Greaves"
        condition = "73" if scrolled and change == "condition" else "68"
        return dict(mode=2, top_menu=1035, cursor=[320, 240], frames_run=40, menu_tiles=[
            _tile(0, "hammer_number_text", "1"), _tile(1, "rep_title", "Repair"),
            _tile(3, "rep_scroll_bar", x=924, y=282.5, w=20, h=336, tg=0),
            _tile(4, "vertical_scroll_marker", p=3, tg=int(change != "no_thumb"),
                  x=924, y=576.5 if scrolled else 282.5, w=20, h=42),
            _tile(5, "rep_list_pane", y=250.5, h=480),
            _tile(6, "Greaves", p=5, id=56, li=5, x=320, y=y, w=584, h=80, tg=1, a=0),
            _tile(7, "rep_item_name", name, p=6), _tile(8, "rep_item_health", condition, p=6),
        ])

    s = SimpleNamespace(new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480), cur=screen(False))
    actions = []

    def step(tf, kind):
        actions.append(kind)
        s.cur = screen(True) if len(actions) == 1 else dict(mode=1, frames_run=30)
        return s.cur

    s.step = step
    choices = menu_of(s.cur, clean=True)["options"]
    if change == "no_thumb":
        assert not choices
        return
    assert choices[0]["_scroll_px"][-1] == pytest.approx(298.75)
    result = skills.menu_select(s, 0)
    assert result["outcome"] == ("clicked" if change == "none" else "recheck_list")
    assert len(actions) == (2 if change == "none" else 1)


def test_a_repair_list_scrolls_to_the_row_and_not_past_it():
    """nat_01_zl's list of twelve jumped from top to bottom, and rows 6 and 7 were never on the screen."""
    rows = [_tile(10 + n, "row", p=5, id=56, li=n, x=320, y=250.5 + 80 * n, w=584, h=80, tg=1, a=0)
            for n in range(12)]
    names = [_tile(30 + n, "rep_item_name", f"Piece {n}", p=10 + n) for n in range(12)]
    menu = menu_of(dict(mode=2, top_menu=1035, menu_tiles=[
        _tile(1, "rep_title", "Repair"), _tile(2, "hammer_number_text", "228"),
        _tile(8, "rep_button_repair_all", tg=0, v=1),
        _tile(3, "rep_scroll_bar", x=924, y=282.5, w=20, h=336, tg=0),
        _tile(4, "vertical_scroll_marker", p=3, tg=1, x=924, y=282.5, w=20, h=42),
        _tile(5, "rep_list_pane", y=250.5, h=960), *rows, *names]), clean=True)
    ends = [o["_scroll_px"][-1] for o in menu["options"] if o.get("_scroll_px")]
    assert len(ends) == 7 and ends == sorted(ends)
    # Tiles are two pixels here. The thumb runs 294 tiles for the 560 the list can move.
    moved = [(e - 151.75) * 2 * 560 / 294 for e in ends]
    for n, by in zip(range(5, 8), moved, strict=False):
        assert 250.5 <= 250.5 + 80 * n + 40 - by < 650.5


@pytest.mark.parametrize("show_all", [True, False])
def test_smith_repair_has_gold_and_prices_not_personal_hammers(show_all):
    tiles = [
        _tile(0, "hammer_number_text", "2"), _tile(1, "rep_title", "Repair"),
        _tile(2, "rep_list_pane", y=251),
        _tile(3, "Boots", p=2, id=1012, tg=1, a=0, x=320, y=340, w=580, h=60),
        _tile(4, "rep_item_health", "72", p=3), _tile(5, "rep_item_name", "Iron Boots", p=3),
        _tile(6, "rep_item_cost", "6", p=3),
        _tile(7, "rep_button_repair_all", tg=0, v=int(show_all)),
    ]
    obs = dict(mode=2, top_menu=1035, menu_tiles=tiles)
    menu = public_menu(menu_of(obs, clean=True))
    assert "repair_hammers" not in menu
    assert menu["repair_service"] == {"gold": 2, "personal_practice": False}
    assert menu["options"][0]["stats"] == dict(condition=72, repair_gold=6)
    tiles[6]["v"] = 0
    if show_all:
        assert "repair_hammers" not in public_menu(menu_of(obs, clean=True))


def test_empty_personal_repair_list_says_there_is_nothing_to_repair():
    from vibqa.play.v3 import _note_empty_repair

    empty = dict(kind="item_selection", text=["Repair"], repair_hammers=2, options=[dict(i=0, label="Exit")])
    _note_empty_repair(empty)
    assert "nothing to repair" in public_menu(empty)["nothing_to_repair"]
    worn = dict(empty, options=[dict(i=0, label="Iron Boots"), dict(i=1, label="Exit")])
    worn.pop("nothing_to_repair")
    _note_empty_repair(worn)
    assert "nothing_to_repair" not in worn
    smith = dict(kind="item_selection", repair_service={"gold": 2}, options=[dict(i=0, label="Exit")])
    _note_empty_repair(smith)
    assert "never trains your Armorer" in smith["nothing_to_repair"]
    other = dict(kind="item_selection", options=[dict(i=0, label="Exit")])
    _note_empty_repair(other)
    assert "nothing_to_repair" not in other


def test_a_smiths_repair_topic_says_it_does_not_train_armorer_before_it_is_chosen():
    # AI-251 v17c walked back to Rasheda for "Armorer practice" after the empty-list note.
    from vibqa.play.v3 import _note_empty_repair

    labels = ["Chorrol", "Barter", "Repair", "Training", "Goodbye"]
    talk = dict(kind="dialogue", text=["Rasheda"], options=[dict(i=i, label=x) for i, x in enumerate(labels)])
    _note_empty_repair(talk)
    shown = public_menu(talk)["options"]
    assert "never trains your Armorer" in shown[2]["detail"]
    assert all("detail" not in o for i, o in enumerate(shown) if i != 2)


def test_personal_repair_menu_shows_supplies_and_condition_only_on_verified_tiles():
    obs = dict(mode=2, top_menu=1035, menu_tiles=[
        _tile(0, "hammer_number_text", "3"),
        _tile(1, "rep_title", "Repair"),
        _tile(2, "rep_list_pane", y=251),
        _tile(3, "Boots", p=2, id=1012, tg=1, a=0, x=320, y=340, w=580, h=60),
        _tile(4, "rep_item_health", "85", p=3),
        _tile(5, "rep_item_name", "Iron Boots", p=3),
    ])
    menu = public_menu(menu_of(obs, clean=True))
    assert menu["repair_hammers"] == 3
    assert menu["options"] == [dict(i=0, label="Iron Boots", stats=dict(condition=85))]
    assert "repair_hammers" not in menu_of(obs)
    obs["menu_tiles"][4]["v"] = 0
    assert "stats" not in menu_of(obs, clean=True)["options"][0]
    obs["menu_tiles"][0]["v"] = 0
    assert "repair_hammers" not in menu_of(obs, clean=True)


@pytest.mark.parametrize("change", ["none", "topic", "index", "speaker"])
def test_hidden_topic_scrolls_before_clicking_over_service_icons(change):
    def dialogue(y, moved=False):
        topic = "Trade" if moved and change == "topic" else "Report"
        return dict(mode=2, top_menu=1009, cursor=[106, 400], frames_run=39, menu_tiles=[
            _tile(1, "dialog_topics_scroll_pane", x=121, y=632, w=1160, h=336, a=0),
            _tile(2, topic, topic, p=1, li=4 if moved and change == "index" else 5, id=106,
                  x=121, y=y, w=96, h=48, tg=1, a=0),
            _tile(3, "topic_text", topic, p=2, x=121, y=y + 2, w=96, h=45),
            _tile(4, "dialog_scroll_bar", x=70, y=632, w=16, h=240, tg=0),
            _tile(5, "vertical_scroll_marker", p=4, tg=1, x=60, y=833 if moved else 632, w=34, h=39),
            _tile(6, "dialog_persuade", tg=1, id=7, x=120, y=878, w=50, h=50),
            _tile(7, "dialog_name", "Other" if moved and change == "speaker" else "Person"),
        ])

    s = SimpleNamespace(new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480), cur=dialogue(872))
    first = menu_of(s.cur, clean=True)["options"][0]
    assert first["label"] == "Report" and first["_list_row"] == ("dialog_topics_scroll_pane", 5)
    assert first["_scroll_px"] == [38.5, 325.75, 337.45]
    assert first["_scroll_edge_y"] == 426.25
    attempts = []

    def step(tf, kind):
        attempts.append(tf.lines)
        s.cur = dialogue(776, True) if len(attempts) == 1 else dict(mode=2, top_menu=1011, menu_tiles=[])
        return s.cur

    s.step = step
    result = skills.menu_select(s, first["i"])
    assert len(attempts) == (2 if change == "none" else 1)
    assert (result["outcome"] == "clicked") is (change == "none")
    missing = dialogue(872)
    missing["menu_tiles"][4]["tg"] = 0
    assert [o["label"] for o in menu_of(missing, clean=True)["options"]] == ["Persuasion"]


def test_a_long_list_of_topics_is_scrolled_as_far_as_the_row_needs():
    # shara_after_028: Emfrid's nine topics: 50 units of the thumb are one row, in all 42 recorded drags.
    names = "Bed Bittneld Chorrol Kvatch Earana Oblivion Hackdirt Rumors Weatherleah".split()
    obs = dict(mode=2, top_menu=1009, cursor=[320, 240], menu_tiles=[
        _tile(1, "dialog_topics_scroll_pane", x=121, y=632, w=1160, h=432, a=0),
        *(_tile(10 + k, n, n, p=1, li=k, id=101 + k, x=121, y=632 + 48 * k, w=96, h=48, tg=1, a=0)
          for k, n in enumerate(names)),
        *(_tile(30 + k, "topic_text", n, p=10 + k, x=121, y=634 + 48 * k, w=96, h=45)
          for k, n in enumerate(names)),
        _tile(4, "dialog_scroll_bar", x=70, y=632, w=16, h=240, tg=0),
        _tile(5, "vertical_scroll_marker", p=4, tg=1, x=60, y=632, w=34, h=39)])
    rows = {o["label"]: o for o in menu_of(obs, clean=True)["options"]}
    assert "_scroll_px" not in rows["Earana"]
    for name, k in (("Oblivion", 5), ("Weatherleah", 8)):
        _, start, end = rows[name]["_scroll_px"]
        moved = (end - start) * 2 / ((240 - 39) / (9 * 48 - 240))  # the picture is half as large as the menu
        assert 632 <= 632 + 48 * k + 24 - moved < 872


def test_barter_gold_footer_protects_rows_under_the_tabs():
    obs = {
        "mode": 2, "top_menu": 1008,
        "menu_tiles": [
            _tile(1, "cont_icon_inv_off", id=42, tg=1, x=365, y=786, w=86, h=78),
            _tile(2, "cont_potion_header_text", "Potions", x=337, y=399),
            _tile(3, "Potion_of_Healing", id=51, tg=1, a=0, x=105, y=715, w=650, h=81),
            _tile(4, "cont_item_name", "Potion of Healing", p=3, x=185, y=722),
            _tile(5, "cont_player_money_text", "202", x=181, y=641),
            _tile(6, "cont_npc_money_text", "800", x=680, y=641),
        ],
    }
    menu = menu_of(obs, clean=True)
    assert public_menu(menu)["barter"] == {"your_gold": 202, "merchant_gold": 800}
    assert next(row for row in menu["options"] if row["label"] == "Potion of Healing")["_clipped"]
    obs["menu_tiles"][2].update(p=7, li=7)
    obs["menu_tiles"].extend([
        _tile(7, "cont_list_contents", y=148),
        _tile(8, "cont_scroll_bar", x=764, y=148, w=20, h=480),
        _tile(9, "vertical_scroll_marker", p=8, tg=1, x=764, y=148, w=20, h=42),
    ])
    row = next(o for o in menu_of(obs, clean=True)["options"] if o["label"] == "Potion of Healing")
    assert row["_list_row"] == ("cont_list_contents", 7)
    x, start, end = row["_scroll_px"]
    assert (x, start) == (387, 84.5) and 99 < end < 102
    obs["menu_tiles"][5]["v"] = 0
    assert "barter" not in public_menu(menu_of(obs, clean=True))
    assert "barter" not in public_menu(menu_of(obs))


@pytest.mark.parametrize("change", ["price", "side", "balance", "none"])
@pytest.mark.parametrize("short_drag_ignored", [False, True])
def test_merchant_scroll_revalidates_the_offer_before_selection(change, short_drag_ignored):
    def menu(y, moved=False):
        side = "cont_icon_cont_off" if moved and change == "side" else "cont_icon_inv_off"
        price = "210" if moved and change == "price" else "161"
        gold = "41" if moved and change == "balance" else "202"
        return dict(mode=2, top_menu=1008, cursor=[112, 452], menu_tiles=[
            _tile(1, side, id=42, tg=1, x=365, y=786, w=86, h=78),
            _tile(2, "cont_list_contents", y=148),
            _tile(3, "Potion_of_Healing", p=2, li=7, id=51, tg=1, a=0, x=105, y=y, w=650, h=81),
            _tile(4, "cont_item_name", "Potion of Healing", p=3, x=185, y=y + 5),
            _tile(5, "cont_item_cost", price, p=3, x=500, y=y + 5),
            _tile(6, "cont_player_money_text", gold, x=181, y=641),
            _tile(7, "cont_npc_money_text", "800", x=680, y=641),
            _tile(8, "cont_scroll_bar", x=764, y=148, w=20, h=480),
            _tile(9, "vertical_scroll_marker", p=8, tg=1, x=764, y=148, w=20, h=42),
        ])

    s = SimpleNamespace(new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480), cur=menu(715))
    clicks = []

    def step(tf, kind):
        clicks.append(kind)
        if short_drag_ignored and len(clicks) == 1:
            s.cur["cursor"] = [387, 101]
            return s.cur
        if len(clicks) == 1 + short_drag_ignored:
            if short_drag_ignored:
                # Move back to the marker, then drag three times as far.
                dy = sum(int(line.split()[-1]) for line in tf.lines if "mouse_move" in line)
                assert 101 + dy == pytest.approx(84.5 + 3 * 16.4, abs=1.5)
            s.cur = menu(390, moved=True)
        else:
            s.cur = {"mode": 2, "top_menu": 1016}
        return s.cur

    s.step = step
    result = skills.menu_select(s, 0)
    assert len(clicks) == (2 if change == "none" else 1) + short_drag_ignored
    assert (result["outcome"] == "clicked") == (change == "none")


def test_clean_container_distinguishes_loot_from_the_hidden_inventory_side() -> None:
    # S7_full_r2/obs_000966: one visible item and a hidden list of the player's possessions.
    obs = {
        "mode": 2,
        "top_menu": 1008,
        "menu_tiles": [
            _tile(1, "cont_icon_inv_off", id=42, tg=1, x=365, y=786, w=86, h=78),
            _tile(2, "cont_list_contents", id=13, a=0),
            _tile(3, "Rumare_Slaughterfish_Scales", p=2, id=51, tg=1, a=0, x=105, y=148, w=650, h=81),
            _tile(8, "cont_item_name", "Rumare Slaughterfish Scales", p=3, x=185, y=155.5),
            _tile(9, "cont_item_count", "2", p=3, x=174, y=199),
            _tile(10, "Steel_Longsword", p=2, id=51, tg=1, v=0, y=-14, w=650, h=81),
            _tile(11, "cont_item_name", "Steel Longsword", p=10, y=7.5, v=0),
            _tile(12, "cont_item_damage", "5", p=10, y=7.5, v=0),
            _tile(56, "cont_ingr_header_text", "Ingredients", x=337, y=102),
            _tile(79, "cont_button_take_all", id=32, tg=1, x=106, y=808, w=177, h=44),
            _tile(80, "cont_button_exit_text", "Take All", p=79, x=190.5, y=808),
            _tile(81, "cont_encumberance_max", "200", x=692, y=641),
            _tile(83, "cont_encumberance_text", "28", x=638, y=641),
        ],
    }
    menu = public_menu(menu_of(obs, clean=True))
    assert menu is not None
    assert menu["showing"] == "container" and menu["carry_weight"] == {"current": 28, "max": 200}
    assert menu["options"] == [
        {"i": 0, "label": "Rumare Slaughterfish Scales", "stats": {"count": 2}, "category": "Ingredients"},
        {"i": 1, "label": "Show your inventory"},
        {"i": 2, "label": "Take All"},
    ]
    assert menu["text"] == ["Ingredients"]


@pytest.mark.parametrize("change", ["same", "name", "cost", "index", "no_thumb"])
def test_clipped_power_requires_scroll_and_same_spell_before_click(change):
    def state(scrolled):
        top = 245 if scrolled else -30
        tiles = [
            _tile(0, "magic_list_contents", id=10, a=0),
            _tile(41, "Test_Power", p=0, id=1001, li=2 if scrolled and change == "index" else 1,
                  tg=1, a=0, x=67, y=top, w=650, h=81),
            _tile(42, "magic_item_cost", "3" if scrolled and change == "cost" else "0",
                  p=41, x=667, y=top+21.5, w=17, h=38),
            _tile(45, "magic_item_name", "Other" if scrolled and change == "name" else "Test Power",
                  p=41, x=147, y=top+21.5, w=352, h=38),
            _tile(50, "magic_scroll_bar", x=717, y=221, w=20, h=479),
            _tile(51, "vertical_scroll_marker", p=50, tg=1, x=717, y=280 if scrolled else 512, w=20, h=42),
        ]
        if change == "no_thumb":
            tiles.pop()
        return dict(mode=2, top_menu=1, menu_class=1022, cursor=[320, 240], frames_run=40, menu_tiles=tiles)

    session = SimpleNamespace(
        new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480), cur=state(False),
    )
    actions = []

    def step(tf, kind):
        actions.append(kind)
        session.cur = state(True) if len(actions) == 1 else dict(mode=1, frames_run=37)
        return session.cur

    session.step = step
    options = menu_of(session.cur, clean=True)["options"]
    if change == "no_thumb":
        assert not options
        return
    assert options[0]["_scroll_px"][0] == 363.5
    result = skills.menu_select(session, 0)
    assert len(actions) == (2 if change == "same" else 1)
    assert result["outcome"] == ("clicked" if change == "same" else "recheck_list")


@pytest.mark.parametrize("count", [7, 17, 60])
def test_any_spell_of_a_list_that_moves_by_whole_rows_is_found(count):
    """rt_life_23 had 17 spells and Heal Minor Wounds one row below the pane. The first drag snapped back, and
    the second went to the end of the list (AI-655)."""
    fits, high = 6, 81.0
    last = count - fits + 1  # so many rows up stands the list at its end
    row_of_track = (479 - 42) / last

    def state(at, cursor):
        tiles = [
            _tile(0, "magic_list_contents", id=10, a=0, y=213 - high * at),
            _tile(1, "magic_scroll_bar", x=717, y=221, w=20, h=479),
            _tile(2, "vertical_scroll_marker", p=1, tg=1, x=717, y=221 + at * row_of_track, w=20, h=42),
        ]
        for i in range(max(0, at - 3), min(count, at + fits + 3)):  # the sample ends soon after the pane
            top = 213 + high * (i - at)
            tiles += [_tile(10 + 3 * i, f"Spell_{i}", p=0, id=1001 + i, li=i, tg=1, a=0, x=67, y=top, w=650,
                            h=high),
                      _tile(11 + 3 * i, "magic_item_name", f"Spell {i}", p=10 + 3 * i, x=147, y=top + 21.5,
                            w=352, h=38)]
        return dict(mode=2, top_menu=1, menu_class=1022, cursor=cursor, frames_run=40, menu_tiles=tiles)

    for begin in {0, last // 2, last}:
        for want in range(max(0, begin - 3), min(count, begin + fits + 3)):
            s = SimpleNamespace(new_game=True, seq=1, opt=SimpleNamespace(width=640, height=480),
                                cur=state(begin, [320, 240]), at=begin, steps=0)

            def step(tf, kind, s=s):
                s.steps += 1
                x, y = s.cur["cursor"]
                pressed = None
                for line in tf.lines:
                    _, what, *more = line.split()
                    if what == "mouse_move":
                        x, y = x + int(more[0]), y + int(more[1])
                    elif more[-1] == "down":
                        pressed = (x, y)
                if pressed and abs(pressed[0] - 363.5) <= 5:
                    thumb = 221 + s.at * row_of_track + 2 * (y - pressed[1])
                    s.at = max(0, min(last, int((thumb - 221) / row_of_track + 0.02)))
                    s.cur = state(s.at, [x, y])
                else:
                    s.hit = s.at + int((2 * y - 213) // high)
                    s.cur = dict(mode=1, frames_run=37)
                return s.cur

            s.step = step
            rows = menu_of(s.cur, clean=True)["options"]
            out = skills.menu_select(s, next(r["i"] for r in rows if r["label"] == f"Spell {want}"))
            assert (out["outcome"], s.hit) == ("clicked", want), (begin, want, out, s.at)
            assert s.steps <= 5


def test_clean_magic_reports_spell_costs_and_keeps_the_offscreen_header_out() -> None:
    # X3_explore8/obs_000337: visible magicka cost plus an out-of-bounds Scrolls section header.
    obs = {
        "mode": 2,
        "top_menu": 1,
        "menu_class": 1022,
        "menu_tiles": [
            _tile(0, "magic_list_contents", id=10, a=0),
            _tile(21, "Flare", p=0, id=1002, tg=1, a=0, x=67, y=375, w=650, h=81),
            _tile(22, "magic_item_cost", "14", p=21, x=667, y=396.5),
            _tile(23, "magic_item_duration", " ", p=21, x=623, y=396.5),
            _tile(25, "magic_item_name", "Flare", p=21, x=147, y=396.5),
            _tile(31, "magic_scrolls_header_text", "Scrolls", x=299, y=81000168),
            _tile(32, "magic_spells_header_text", "Spells", x=299, y=329),
            _tile(36, "magic_p1234_header_top", "Greater Power", id=13, tg=1, x=302, y=181),
            _tile(40, "magic_tabs_p4", id=4, tg=1, a=0, x=470, y=762, w=135, h=85),
            _tile(46, "magic_effectivness", "Spell effectiveness: 100%", x=397, y=710),
        ],
    }
    menu = public_menu(menu_of(obs, clean=True))
    assert menu == {
        "kind": "magic",
        "text": ["Spells", "Greater Power", "Spell effectiveness: 100%"],
        "options": [
            {"i": 0, "label": "Flare", "stats": {"magicka_cost": 14}, "category": "Spells"},
            {"i": 1, "label": "Self magic tab"},
        ],
    }


def test_weapon_and_armor_rows_use_the_visible_category_to_label_the_same_stat_column() -> None:
    obs = {
        "mode": 2,
        "top_menu": 1002,
        "menu_tiles": [
            _tile(0, "inv_weapon_header_text", "Weapons", y=100),
            _tile(1, "Iron_Sword", id=1001, tg=1, a=0, y=110),
            _tile(2, "inv_item_name", "Iron Sword", p=1, y=110),
            _tile(3, "inv_item_damage", "5", p=1, y=110),
            _tile(4, "inv_item_health", "83", p=1, y=110),
            _tile(5, "inv_apparel_header_text", "Apparel", y=200),
            _tile(6, "Iron_Helmet", id=1002, tg=1, a=0, y=210),
            _tile(7, "inv_item_name", "Iron Helmet", p=6, y=210),
            _tile(8, "inv_item_damage", "3", p=6, y=210),
            _tile(9, "inv_encumberance_text", "80", y=700),
            _tile(10, "inv_encumberance_max", "200", y=700, v=0),
        ],
    }
    menu = public_menu(menu_of(obs, clean=True))
    assert menu is not None and "carry_weight" not in menu
    assert menu["options"][0]["stats"] == {"damage": 5, "condition": 83}
    assert menu["options"][1]["stats"] == {"armor": 3}


def test_equipment_state_is_taken_from_the_item_row_only():
    for cls, prefix in [(1002, "inv"), (1022, "magic")]:
        row = _tile(1, "Test", id=1001, tg=1, a=0, x=67, y=213, w=650, h=81)
        text = _tile(2, f"{prefix}_item_name", "Test", p=1, x=147, y=234.5, equipped=True)
        raw = {"mode": 2, "top_menu": 1, "menu_class": cls, "menu_tiles": [row, text]}
        assert "equipped" not in menu_of(raw, clean=True)["options"][0]
        for state in (True, False):
            row["equipped"] = state
            assert public_menu(menu_of(raw, clean=True))["options"][0]["equipped"] is state


def test_full_pack_cannot_click_greaves_behind_the_weight_display():
    # MQ03_gear_02 turn 119 and MQ03_gear_03 turn 0. The rendered list ends
    # before y=699, although the next row is still flagged visible by the game.
    row = _tile(134, "Iron_Greaves", li=6, id=1007, tg=1, a=0, x=67, y=699, w=650, h=81, equipped=False)
    name = _tile(135, "inv_item_name", "Iron Greaves", p=134, x=147, y=720.5, h=38)
    overrun = [_tile(i, "other", li=i, y=1100 + i * 81, h=81) for i in range(158) if i not in (134, 135)]
    tiles = [row, name, *overrun, _tile(158, "filler"), _tile(159, "filler")]
    raw = {"mode": 2, "top_menu": 1, "menu_class": 1002, "menu_tiles": tiles}
    assert len(tiles) == 160
    assert menu_of(raw, clean=True)["options"] == []
    raw["menu_tiles"] = [
        row, name, _tile(138, "inv_apparel_header_text", "Apparel", y=495),
        _tile(139, "inv_encumberance_text", "94", y=708),
        _tile(140, "inv_tabs_p3", id=3, tg=1, x=370, y=770, w=70, h=78),
    ]
    gear, tab = menu_of(raw, clean=True)["options"]
    assert gear["category"] == "Apparel" and gear["_clipped"] and gear["_px"] == [196.0, 369.8]
    assert tab["label"] == "Armor and clothing tab"
