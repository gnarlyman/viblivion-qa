"""What she set out for outlives a talk, a fight and a reload (AI-463)."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from vibqa.play import errands, goal_board, preparation, tracker
from vibqa.play.drivers import Decision
from vibqa.play.session import PlaySession
from vibqa.play.situation_v1.context import PREPARATION_PROMPT
from vibqa.play.ui.memory import ui_memory

DUST = "Azura wants Glow Dust, 5-7 or 17-19 h: buy it in the Market District, then back to the shrine."


def test_it_is_kept_until_it_is_done():
    s = SimpleNamespace(_stash={})
    assert errands.view(s) is None and errands.take(s, None) is None
    assert errands.take(s, DUST) == DUST
    for _ in range(3):
        assert errands.take(s, None) is None  # a talk, a fight, a blocked wait
    assert errands.take(s, DUST) is None  # said again is no new errand
    assert errands.view(s) == {"errand": DUST, "decisions_since": 4}
    assert errands.view(SimpleNamespace(_stash=dict(s._stash)))["errand"] == DUST  # loaded with the game
    assert errands.take(s, "I carry the dust: be at the shrine at 17 h.").startswith("I carry")
    assert errands.view(s)["decisions_since"] == 0
    assert errands.take(s, "Done.") == "done" and errands.view(s) is None
    assert errands.take(s, "done") is None


def test_the_journal_tells_which_of_the_things_it_names_she_carries():
    names = {"01": "Lesser Soul Gem", "02": "Lettuce", "03": "Yarn", "04": "Letter"}
    items = [dict(id="00000001", count=1), dict(id="00000002", count=2)]
    s = SimpleNamespace(goods_names=set(names.values()), name_of=lambda ref, base: names[base[-2:]],
                        cur={"possessions": dict(items=items, items_complete=True)})
    text = "Ferul has told me I'll need a lesser soul gem, a head of lettuce, and some yarn as an offering."
    assert errands.in_the_pack(s, text) == {
        "you_carry": {"Lesser Soul Gem": 1, "Lettuce": 2}, "not_in_your_pack": ["Yarn"]}
    assert errands.in_the_pack(s, "I should speak to Ferul.") is None
    names |= {"05": "Staff", "06": "Staff of the Everscamp"}
    s.goods_names |= set(names.values())
    items.append(dict(id="00000006", count=1))
    assert errands.in_the_pack(s, "I should find the altar and place the staff near it.") == {
        "you_carry": {"Staff of the Everscamp": 1}, "not_in_your_pack": []}
    s.cur["possessions"]["items_complete"] = False
    assert errands.in_the_pack(s, text) is None


def _asked_for(*texts, live=None, pending=(), done=(), **more):
    """A session whose journal has these entries, newest first, one quest each."""
    return SimpleNamespace(
        goods_names={"Lettuce", "Yarn", "Bear Pelt", "Garlic", "Skooma", "Grand Soul Gem"}, _stash={},
        name_of=lambda ref, base: {"01": "Yarn"}.get((base or "")[-2:]) or ref,
        quest_catalog={i: SimpleNamespace(title=f"Q{i}", entries=[(10, t)], completes=())
                       for i, t in enumerate(texts)},
        saved_journal=SimpleNamespace(entries=tuple((i, 10, 0) for i in range(len(texts))),
                                      done=frozenset(done)),
        quest_updates=SimpleNamespace(live=live or {}, pending=set(pending)),
        cur={"possessions": dict(items=[], items_complete=True)}, saved_stats={"level": 9}, **more)


def test_what_an_open_quest_asks_her_to_bring_counts_like_an_errand():
    s = _asked_for("I'll need a head of lettuce, and some yarn as an offering at the statue.",
                   "She needs six cloves of garlic and five empty Grand Soul Gems.",
                   "I must bring 20 bear pelts to Bralsa.", "He has squandered his fortune away on skooma.")
    assert errands.for_quests(s) == {
        "Lettuce": 1, "Yarn": 1, "Garlic": 6, "Grand Soul Gem": 5, "Bear Pelt": 20}
    assert errands.short(s)["Yarn"] == 1 and errands.saved(s)["Lettuce"] == 1
    s.cur["possessions"]["items"] = [dict(id="00000001", count=1)]
    assert "Yarn" not in errands.short(s) and "Yarn" in errands.things(s)  # she has it, and keeps it
    s.cur["possessions"]["items"] = []
    assert "Yarn" not in errands.short(s)  # handed over
    assert errands.for_quests(_asked_for("I need some yarn.", done=[0])) == {}
    assert errands.for_quests(_asked_for("I need some yarn.", pending=["q0"])) == {}  # it moved on unread
    moved = _asked_for("I need some yarn.", pending=["q0"], live={"q0": "I should bring lettuce."})
    assert errands.for_quests(moved) == {"Lettuce": 1}


def test_only_a_merchant_who_may_have_it_is_searched_for_a_quest():
    from vibqa.play import market

    goods = SimpleNamespace(item=str.casefold, sellers=lambda name, level: {"Ogier": 0.5})
    s = _asked_for("I need some yarn.", shelves=goods)
    assert market.errand_goods(s, "Ogier") == {"Yarn": 1} and market.errand_goods(s, "Rasheda") == {}
    errands.asked(s).setdefault("Ogier", []).append("Yarn")
    assert market.errand_goods(s, "Ogier") == {}
    s._stash["hours"] = 80.0  # the shelves have been filled again
    assert market.errand_goods(s, "Ogier") == {"Yarn": 1}
    errands.take(s, "Buy Yarn for Sheogorath")
    assert market.errand_goods(s, "Rasheda") == {"Yarn": 1}  # she says so herself


def test_what_the_plan_buys_and_what_is_still_missing():
    """rt_life_50 needed five Ectoplasm and wrote down that it had four (AI-744)."""
    from vibqa.play import market

    s = _asked_for("Bring me five yarns.")
    errands.take(s, "Two Yarn confirmed, seek one more from Claudette")
    assert errands.things(s) == {"Yarn": 5}
    s = _asked_for("Nothing.")
    s.plan_buys = {"yarn": 2}
    assert market.errand_goods(s, "Ogier") == {"Yarn": 2}
    ui_memory(s).sold_out["Ogier", "Yarn"] = 0.0
    assert market.errand_goods(s, "Ogier") == {} and market.errand_goods(s, "Rasheda") == {"Yarn": 2}
    s._stash["hours"] = 80.0  # the shelves have been filled again
    assert market.errand_goods(s, "Ogier") == {"Yarn": 2}


def test_an_old_one_is_questioned_and_a_long_one_is_cut():
    s = SimpleNamespace(_stash={})
    errands.take(s, "word " * 200)
    assert len(errands.view(s)["errand"].split()) == errands.MOST_WORDS
    for _ in range(errands.OLD):
        assert "hint" not in errands.view(s)
        errands.take(s, "")
    assert "done" in errands.view(s)["hint"]


@pytest.mark.parametrize("said, kept", [(DUST, DUST), (None, None), (7, None), ("", None)])
def test_the_reply_carries_it_beside_the_action(tmp_path, monkeypatch, said, kept):
    monkeypatch.setattr(preparation, "active", lambda goal: True)
    monkeypatch.setattr(tracker, "serve", lambda session, action, named: named)
    s = object.__new__(PlaySession)
    s.new_game, s.rules, s.dir, s._stash, s.cur = True, "rules", tmp_path, {}, {}
    s.driver, s.opt = SimpleNamespace(name="codex-cli"), SimpleNamespace(senses=3, driver_images=False)
    s.goal, s.turns, s._onward = {"goal_text": "Live"}, [], None
    s._goal_board = goal_board.Board()
    s.progress, s._append = SimpleNamespace(alert=None), MagicMock()
    reply = {"action": {"type": "listen"}, "why": "Listen.", "note": "Wait.", "goal": "quests"}
    s._call_driver = MagicMock(return_value=Decision(
        {**reply, **({"errand": said} if said is not None else {})}, model_id="model"))
    out, decision = s._decide({"mode": "game"}, 0, "")
    assert out["action"]["type"] == "listen" and "errand" not in out
    assert decision.get("errand") == kept and (errands.view(s) or {}).get("errand") == kept


def test_the_prompt_tells_her():
    assert "`errand`" in PREPARATION_PROMPT and "`your_errand`" in PREPARATION_PROMPT


GOODS = {"Glow Dust", "Lady's Mantle Leaves", "Letter", "Ale", "Silver Bowl", "Bowl", "Ebony Shield",
         "Repair Hammer", "Mannimarco, King of Worms", "Apple"}


def shopper(text=None, held=None):
    ids = {n: f"{i + 0x100:08X}" for i, n in enumerate(sorted(GOODS))}
    s = SimpleNamespace(_stash={}, goods_names=GOODS, ids=ids, name_of=lambda ref, base: next(
        (n for n, f in ids.items() if f == base), None), cur={"possessions": {"items": [
            {"id": ids[n], "count": c} for n, c in (held or {}).items()]}})
    errands.take(s, text)
    return s


@pytest.mark.parametrize("text, found", [
    (DUST, {"Glow Dust": 1}),
    ("Bring five Lady's Mantle leaves home.", {"Lady's Mantle Leaves": 5}),
    ("Bring 12 Glow Dust, then rest.", {"Glow Dust": 12}),
    ("Read a letter, drink an ale, find a silver bowl.", {"Silver Bowl": 1}),  # the longest name counts
    ("Take the Letter to Ale.", {"Letter": 1}),
    ("Sell the Ebony Shield and buy Repair Hammers.", {"Repair Hammer": 1}),
    ("Do not sell the Ebony Shield.", {"Ebony Shield": 1}),
    ("Fetch Mannimarco, King of Worms for her.", {"Mannimarco, King of Worms": 1}),
    ("Report to the Count.", {}), (None, {}),
])
def test_the_things_an_errand_is_about(text, found):
    assert errands.things(shopper(text)) == found


def test_what_is_carried_is_no_longer_short_and_brewing_errands_spare_nothing():
    assert errands.short(shopper(DUST)) == {"Glow Dust": 1}
    assert errands.short(shopper(DUST, {"Glow Dust": 3})) == {}
    assert errands.short(shopper("Bring 5 Glow Dust.", {"Glow Dust": 3})) == {"Glow Dust": 2}
    assert errands.saved(shopper(DUST)) == {"Glow Dust": 1}
    assert errands.saved(shopper("Pick ten Lady's Mantle Leaves, then brew.")) == {}


def test_the_shop_is_searched_once_for_it(monkeypatch):
    from vibqa.play import loot, market, skills

    s, calls = shopper(DUST), []
    monkeypatch.setattr(market, "unused", lambda session: {})
    monkeypatch.setattr(market.readiness, "report", lambda session, obs: {"needs": {"gear": {}}})
    monkeypatch.setattr(market, "healing_food", lambda session: (set(), 0))
    monkeypatch.setattr(market, "mind_food", lambda session: (set(), 0))
    monkeypatch.setattr(loot, "_menu", lambda session: {
        "kind": "container", "text": ["Ogier"], "barter": {"your_gold": 900}, "options": []})
    monkeypatch.setattr(skills, "menu_select", lambda session, i: dict(
        outcome="clicked", steps=1, frames=1))
    answers = iter([dict(outcome="not_for_sale"), dict(outcome="dear", price=700),
                    dict(outcome="bought", count=1, your_gold=870)])
    monkeypatch.setattr(market, "buy", lambda session, item, n, **k: calls.append((item, n)) or {
        "steps": 2, "frames": 2, **next(answers)})
    assert any(market.business(s, "Ogier"))
    assert market.visit(s, 7)["errand"] == {"Glow Dust": "not on their shelves"}
    assert not any(market.business(s, "Ogier")) and any(market.business(s, "Falanu"))
    errands.take(s, "Glow Dust for Azura: ask Ogier again.")  # a new errand looks again
    assert "700 gold" in market.visit(s, 7)["errand"]["Glow Dust"]
    errands.take(s, "Glow Dust, whatever it costs.")
    out = market.visit(s, 7)
    assert out["bought"] == {"Glow Dust": 1} and out["your_gold"] == 870 and calls == [("Glow Dust", 1)] * 3


def test_a_dear_thing_is_left_to_the_driver(monkeypatch):
    from vibqa.play import loot, market

    s = shopper(DUST)
    shelf = {"kind": "container", "showing": "container", "barter": {"your_gold": 100}, "options": [
        {"i": 3, "label": "Glow Dust", "stats": {"value": 71}}]}
    monkeypatch.setattr(loot, "_menu", lambda session: shelf)
    monkeypatch.setattr(market, "_purchase", lambda run, label, count: pytest.fail("bought"))
    out = market.buy(s, "Glow Dust", stay=True, share=market.FAIR)
    assert out["outcome"] == "dear" and out["price"] == 71


def test_it_is_taken_from_a_body_and_neither_brewed_nor_sold(monkeypatch):
    from vibqa.play import loot, market

    s = shopper(DUST, {"Glow Dust": 1, "Apple": 9})
    row = {"label": "Glow Dust", "category": "Ingredients", "stats": {"weight": 0.1, "value": 1}}
    s.magic, s.quest_names, s.apparel = None, set(), None
    s.cur["possessions"].update(carry_weight=0.0, carry_capacity=100.0)
    assert loot.wanted(s, row, loot._Pack(s)) is None  # she has it
    s.cur["possessions"]["items"].pop(0)
    errands.take(s, "Another Glow Dust for Azura.")
    assert loot.wanted(s, row, loot._Pack(s)) == "errand"
    both = {"effect": "Restore Fatigue", "code": "REFA", "hostile": False, "detrimental": False}
    s.magic = SimpleNamespace(ingredients={s.ids[n]: (n, [both], n) for n in ("Glow Dust", "Apple")})
    s.saved_stats = {"skills": {"Alchemy": 10}}
    monkeypatch.setattr(preparation.belongings, "_mortar_held", lambda source, catalog: True)
    monkeypatch.setattr(preparation, "mind_short", lambda session: 1)
    monkeypatch.setattr(preparation, "batch_size", lambda session: 5)
    for held, makes in ((1, []), (8, [7])):
        s.cur["possessions"]["items"] = [
            {"id": s.ids["Glow Dust"], "ft": 25, "count": held}, {"id": s.ids["Apple"], "ft": 25, "count": 9}]
        assert [m for m, _ in preparation._batches(s, s.cur["possessions"])] == makes
    s.apparel, s.commerce, s.broken_items = SimpleNamespace(weapons={}, by_id={}), {}, set()
    s.cur["possessions"]["items_complete"] = True
    monkeypatch.setattr(preparation, "useful_ingredients", lambda session: set())
    assert set(market.unused(s)) == {"Apple"}
