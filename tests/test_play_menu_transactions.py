from dataclasses import replace

import pytest

from vibqa.play import replay_gate
from vibqa.play.results import ActionCause, ActionStatus, Retry
from vibqa.play.state import ItemRecord, WorldSnapshot
from vibqa.play.ui import MenuTransactions, Search

ITEM = "0000000C"


def snapshot(*pieces, gold=5, complete=True):
    stacks = [dict(id=ITEM, count=1) | p for p in pieces]
    if gold:
        stacks.append(dict(id="0000000F", count=gold))
    return WorldSnapshot.from_obs({"possessions": {"stacks": stacks, "stacks_complete": complete}})


@pytest.mark.parametrize(
    ("verb", "change", "cost"),
    [("use", -1, 0), ("drop", -1, 0), ("sell", -1, 2), ("buy", 1, -2), ("store", -1, 0), ("take", 1, 0)],
)
def test_exact_trade_and_count_deltas(verb, change, cost):
    request = MenuTransactions(verb, ITEM, count=2)
    before = snapshot(dict(count=2))
    after = snapshot(dict(count=4), gold=5 + cost) if change > 0 else snapshot(gold=5 + cost)
    result = request.verify(before, after)
    assert result.status == ActionStatus.DONE and result.goal_met
    assert result.effect.gold == cost and result.effect.items == {ITEM: change * 2}
    assert not request.verify(before, before).goal_met
    assert not request.verify(after, before).goal_met
    assert not request.verify(before, snapshot(dict(count=2 + change), gold=5 + cost)).goal_met
    wrong = snapshot(dict(count=4), gold=7) if change > 0 else snapshot(gold=4)
    assert not request.verify(before, wrong).goal_met
    assert not request.verify(before, replace(after, stacks_complete=False)).goal_met
    assert not request.verify(before, WorldSnapshot.from_obs({})).goal_met


@pytest.mark.parametrize(
    ("verb", "field", "old", "new"),
    [
        ("equip", "worn", False, True),
        ("unequip", "worn", True, False),
        ("repair", "health", 30, 45),
        ("recharge", "charge", 0, 25),
    ],
)
def test_correct_instance_must_change(verb, field, old, new):
    request = MenuTransactions(verb, ITEM, stack_index=1)
    piece = {field: old}
    before = snapshot(piece, piece)
    after = snapshot(piece, {field: new})
    result = request.verify(before, after)
    assert result.goal_met and result.detail[field] == (old, new)
    assert not request.verify(before, snapshot({field: new}, piece)).goal_met
    assert not request.verify(before, before).goal_met
    assert not request.verify(after, before).goal_met
    assert not request.verify(before, replace(after, stacks_detailed=False)).goal_met


def test_full_repair_and_recharge_require_known_maxima():
    record = ItemRecord(ITEM, "Weapon", "WEAP", max_health=100, max_charge=50)
    for verb, field in (("repair", "health"), ("recharge", "charge")):
        request = MenuTransactions(verb, ITEM)
        before, after = snapshot({field: 25}), snapshot({})
        assert not request.verify(before, after).goal_met
        assert request.verify(before, after, record=record).goal_met
        assert not request.verify(before, after, record=replace(record, form_id="000000AB")).goal_met


def test_stack_indices_close_after_removal():
    before = snapshot({"health": 40}, {"health": 60})
    request = MenuTransactions("drop", ITEM)
    assert request.verify(before, snapshot({"health": 60})).goal_met
    assert not request.verify(before, snapshot({"health": 40})).goal_met


def page(start, target=None):
    return dict(
        top_menu=1002,
        menu_tiles=[
            dict(
                i=i,
                li=start + i,
                tg=1,
                v=1,
                form_id=ITEM if start + i == target else "00000BAD",
                stack_index=0,
            )
            for i in range(3)
        ],
    )


def test_recycled_tiles_and_bounded_scroll():
    request = MenuTransactions("drop", ITEM, count=2)
    cursor = Search()
    for start, direction in ((3, -1), (0, 1), (3, 1)):
        step = request.plan(page(start), cursor)
        assert step.kind == "scroll" and step.direction == direction
        cursor = step.search
    hit = request.plan(page(6, 7), cursor)
    assert (hit.kind, hit.tile, hit.count) == ("drop", 1, 2)
    cursor = Search()
    for _ in range(2):
        step = request.plan(page(0), cursor)
        assert step.kind == "scroll"
        cursor = step.search
    stop = request.plan(page(0), cursor)
    assert stop.kind == "stop" and not stop.result.goal_met
    assert replace(request, max_pages=1).plan(page(3), cursor).kind == "stop"


def test_ambiguous_hidden_and_off_pane_targets_are_never_clicked():
    request = MenuTransactions("equip", ITEM)
    obs = page(0, 0)
    obs["menu_tiles"][1]["form_id"] = ITEM
    assert request.plan(obs).kind == "stop"
    obs["menu_tiles"][0]["v"] = 0
    obs["menu_tiles"][1]["y"] = 300
    obs["menu_tiles"].append(dict(n="inv_scroll_bar", y=5, h=150))
    assert request.plan(obs).kind == "stop"
    assert request.plan({"top_menu": 0}).kind == "open_inventory"
    assert request.plan(page(0, 0)).kind == "equip"
    assert replace(request, stack_index=1).plan(page(0, 0)).kind != "equip"


def interrupted(step):
    assert step.kind == "cancel" and step.tile is None
    result = step.result
    assert (result.status, result.cause, result.goal_met, result.retry) == (
        ActionStatus.INTERRUPTED,
        ActionCause.MENU,
        False,
        Retry.NOW,
    )


@pytest.mark.parametrize(
    "obs",
    [
        {"top_menu": 1038},
        {"top_menu": "LoadMenu"},
        {"top_menu": 1001},
        {"top_menu": 1013},
        {"top_menu": 1002, "modal": True},
        {"top_menu": 1002, "menu_class": 1038},
        {
            "top_menu": 1002,
            "menu_tiles": [dict(n="message_text", s="Load this game?"), dict(n="yes", i=0, tg=1)],
        },
    ],
)
def test_hijack_preempts_every_step_and_even_a_matching_delta(obs):
    request = MenuTransactions("drop", ITEM)
    for method in (request.plan, request.open_tab, request.find_row):
        interrupted(method(obs))
    interrupted(request.settle(obs, snapshot({}), snapshot()))


def test_recorded_tiles_tabs_and_delayed_load_picker():
    cases, _ = replay_gate.load(replay_gate.DEFAULT)

    def inputs(key):
        return cases["menu/" + key]["inputs"]

    trade = inputs("batch1_good_003/181")
    request = MenuTransactions("buy", ITEM, label="Repair Hammer", list_index=2)
    tab = replace(request, tab=1).open_tab(trade["before"])
    assert (tab.kind, tab.tile) == ("open_tab", 46)
    assert request.find_row(trade["before"]).tile == 13
    assert request.plan(trade["before"]).kind == "buy"
    assert replace(request, list_index=1).plan(trade["before"]).kind == "stop"
    assert replace(request, list_index=None).plan(trade["before"]).kind != "buy"
    assert request.plan(inputs("batch1_neutral_118/163")["before"]).kind == "stop"
    interrupted(request.plan(trade["settlement"]))
    interrupted(replace(request, verb="sell").plan(trade["before"]))
    interrupted(replace(request, verb="take").find_row(trade["before"]))
    unchanged = request.verify(*(WorldSnapshot.from_obs(trade[p]) for p in ("before", "after")))
    assert not unchanged.goal_met
    sale = inputs("batch1_neutral_118/163")
    bought = MenuTransactions("buy", "000CA11B").settle(
        sale["settlement"], WorldSnapshot.from_obs(sale["before"]), WorldSnapshot.from_obs(sale["after"])
    )
    assert bought.result.goal_met and bought.result.effect.gold == -10288
    assert bought.result.effect.items == {"000CA11B": 1}
    for key, phase in [
        ("batch1_good_003/474", "before"),
        ("batch1_good_003/475", "after"),
        ("batch1_good_003/476", "before"),
        ("batch1_good_111/87", "after"),
        ("batch1_good_111/88", "before"),
        ("batch1_good_111/88", "settlement"),
        ("batch1_good_114/119", "after"),
    ]:
        interrupted(request.plan(inputs(key)[phase]))


@pytest.mark.parametrize("names, allowed", [
    (("cont_encumberance_text", "cont_icon_inv_off"), "take"),
    (("cont_encumberance_text", "cont_icon_cont_off"), "store"),
    (("cont_button_haggle", "cont_icon_inv_off"), "buy"),
    (("cont_button_haggle", "cont_icon_cont_off"), "sell"),
])
def test_a_shop_and_a_chest_are_told_apart_as_7205_recorded_screens_show_them(names, allowed):
    """inv_lab_m_loot took nothing from five places: her gold is told in both."""
    tiles = [dict(n=n, v=1) for n in (*names, "cont_player_money_text")]
    obs = dict(mode=2, top_menu=1008, menu_class=1008, menu_tiles=tiles)
    ready = [v for v in ("take", "store", "buy", "sell")
             if MenuTransactions(v, ITEM).open_tab(obs).kind == "ready"]
    assert ready == [allowed]


def test_the_open_pack_is_known_by_its_menu_class():
    """inv_lab_m_store: `top_menu` is 1 for all four pages of her own menu, and nothing was dropped."""
    request = MenuTransactions("drop", ITEM)
    assert request.open_tab(dict(mode=2, top_menu=1, menu_class=1002)).kind == "ready"
    interrupted(request.open_tab(dict(mode=2, top_menu=1, menu_class=1022)))
    interrupted(request.open_tab(dict(mode=2, top_menu=1)))
    scroll = dict(n="inv_item_name", v=1, s="Lighten Load")
    assert request.open_tab(dict(mode=2, top_menu=1, menu_class=1002, menu_tiles=[scroll])).kind == "ready"
