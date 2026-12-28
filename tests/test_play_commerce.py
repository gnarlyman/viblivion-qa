"""Synthetic master and live-stack controls for vendor-neutral spare-gear assessment."""

import struct
from types import SimpleNamespace

import pytest

from vibqa import probe_saves
from vibqa.play import advancement, belongings, commerce
from vibqa.play.progress import Progress


def test_equipment_recall_prices_one_repair_tool_only_for_relevant_saved_damage():
    quote = dict(item="Repair Hammer", gold_each=18, place="Smithy", vendor="Smith")
    p = Progress()
    p._prices[("01", "repair hammer")] = dict(quote, cell="AA", category="Misc")
    source = dict(items_complete=True, spells_complete=True, spells=[], items=[
        dict(id="00000001", ft=20, count=1, equipped=True),
        dict(id="0000000F", ft=27, count=70, equipped=False),
    ])
    s = SimpleNamespace(
        saved_stats={}, saved_wear={"00000001": 56}, cur=dict(possessions=source), magic=None,
        training=advancement.Training({}, {}, {}, durability={"00000001": ("ARMO", "Shield", 100, False)}),
        name_of=lambda *_: "Shield", progress=p,
    )

    def read(topic="equipment"):
        return belongings.query(s, dict(topic=topic)).get("maintenance", {})

    assert not read("spells")
    assert read()["worn_at_save"][0]["condition_pct"] == 56
    assert read()["previous_offer"] == {**quote, "gold_after_one": 52}
    assert "set_quantity" in read()["check"]
    assert "gold_after_one" not in quote
    p._prices[("01", "repair hammer")]["item"] = "Broken Repair Hammer"
    assert "previous_offer" not in read()
    p._prices[("01", "repair hammer")]["item"] = "Repair Hammer"
    source["items"][1]["count"] = 17
    assert "previous_offer" not in read()
    source["items"][1]["count"] = 18
    assert read()["previous_offer"]["gold_after_one"] == 0
    p._prices[("02", "repair hammer")] = dict(quote, gold_each=15, cell="BB", category="Misc")
    s.world = SimpleNamespace(region=lambda c: {"AA": "Town", "BB": "City", "CC": "Town"}.get(c))
    s.cur["cell_id"] = "CC"
    assert read()["previous_offer"] == {**quote, "gold_after_one": 0, "region": "Town"}
    source["items"][1]["count"] = 17
    assert read()["previous_offer"]["region"] == "City"
    p._prices[("02", "repair hammer")]["category"] = "Weapons"
    assert "previous_offer" not in read()
    source["items"][1]["count"] = 20
    source["items"].append(dict(id="0C", ft=27, count=1, equipped=False))
    assert "previous_offer" not in read()
    source["items"].pop()
    s.training.durability["00000001"] = ("ARMO", "Shield", 100, True)
    assert "previous_offer" not in read()
    s._progress_event = "repair_attempt"
    assert not read()


def test_damaged_equipment_matches_only_what_was_and_is_worn(tmp_path, monkeypatch):
    armor = struct.pack("<HIIf", 200, 8, 75, 2)
    blade = struct.pack("<IffIIIfH", 0, 1, 1, 0, 25, 144, 10, 10)
    master = tmp_path / "items.esm"
    master.write_bytes(_rec(b"TES4", 0) + _gear(b"ARMO", 1, armor, "Shield")
                       + _gear(b"WEAP", 2, blade, "Sword") + _gear(b"WEAP", 3, b"bad"))
    training = advancement.training(master)
    assert set(training.durability) == {"00000001", "00000002"}
    stack = ((0x1B, True), (0x2B, 4.315))
    rows = [(1, 1, [stack]), (2, 1, [((0x1B, True), (0x2B, 27.9))]),
            (3, 1, [((0x2B, 2.0),)]), (4, 2, [stack]), (5, 1, [stack, stack]),
            (6, 1, [(*stack, (0x2B, 1.5))]), (7, 1, [((0x1B, True), (0x2B, float("nan")))])]
    monkeypatch.setattr(probe_saves, "_read_record", lambda *_: (None, None))
    monkeypatch.setattr(probe_saves, "_player_contents", lambda *_, **__: (rows, ()))
    saved = probe_saves.worn_health(tmp_path)
    assert saved == {"00000001": 4.315, "00000002": 27.9, "00000004": 4.315}
    assert probe_saves.worn_whole(tmp_path) == set()
    rows += [(8, 1, [((0x1B, True),)]), (9, 1, [((0x12, 0),)])]
    assert probe_saves.worn_whole(tmp_path) == {"00000008"}
    shield = dict(id="00000001", ft=20, count=1, equipped=True)
    sword = dict(id="00000002", ft=33, count=1, equipped=True)
    hammer = dict(id="0000000C", ft=27, count=2, equipped=False)

    def read(*items, complete=True):
        return belongings.maintenance(saved, training, dict(items=list(items), items_complete=complete))

    result = read(shield, sword, hammer)
    assert result["repair_hammers"] == 2
    assert [(i["name"], i["condition_pct"]) for i in result["worn_at_save"]] == [
        ("Shield", 5), ("Sword", 19),
    ]
    assert read(shield)["repair_hammers"] == 0
    assert not read(shield, complete=False)
    for item in (dict(shield, count=0), dict(shield, equipped=False), dict(shield, ft=33)):
        assert not read(item)
    assert not read(shield, shield)
    assert read(dict(shield, count=2)) == dict(read(shield))  # a second copy in the pack hides nothing
    saved["00000001"] = 75
    assert not read(shield)


def test_personal_repair_attempt_requests_recheck_only_for_a_damaged_item():
    option = dict(i=0, label="Armor", stats={"condition": 5})
    menu = dict(kind="item_selection", repair_hammers=2, options=[option])
    rec = dict(action=dict(type="menu_select", option=0), model_obs=dict(menu=menu),
               result=dict(go_to=dict(outcome="clicked")))
    assert belongings.repair_attempt(rec)
    assert not belongings.repair_attempt(dict(rec, result={}))
    assert not belongings.repair_attempt(dict(rec, action=dict(type="menu_select", option=1)))
    menu["repair_service"] = {"gold": 100}
    assert not belongings.repair_attempt(rec)
    del menu["repair_service"]
    option["stats"]["condition"] = 100
    assert not belongings.repair_attempt(rec)


def _sub(kind, raw):
    return struct.pack("<4sH", kind, len(raw)) + raw


def _rec(kind, fid, data=b""):
    return struct.pack("<4sIII4x", kind, len(data), 0, fid) + data


def _gear(kind, fid, raw, name="Spare gear"):
    return _rec(kind, fid, _sub(b"FULL", name.encode() + b"\0") + _sub(b"DATA", raw))


@pytest.fixture
def indexed(tmp_path):
    armor = struct.pack("<HIIf", 500, 35, 100, 12)
    clothing = struct.pack("<If", 20, 1)
    weapon = struct.pack("<IffIIIfH", 0, 1, 1, 0, 75, 100, 8, 10)
    path = tmp_path / "test.esm"
    path.write_bytes(_rec(b"TES4", 0) + _gear(b"ARMO", 1, armor, "Iron armor")
                     + _gear(b"CLOT", 2, clothing, "Robe") + _gear(b"WEAP", 3, weapon, "Sword")
                     + _gear(b"MISC", 4, clothing, "Tool") + _gear(b"ARMO", 5, b"bad"))
    return commerce.catalog(path)


def _session(indexed, items, complete=True):
    return SimpleNamespace(commerce=indexed, cur=dict(possessions=dict(items=items, items_complete=complete)),
                           name_of=lambda *_: "Unused alias")


@pytest.mark.parametrize("control", ["equipped", "other", "spare", "ambiguous", "stack", "partial"])
def test_sell_rows_and_final_prompt_recheck_what_is_actually_equipped(control):
    items = [dict(ft=33, id="00047ABF", count=2 if control == "stack" else 1, equipped=control != "spare"),
             dict(ft=20, id="01", count=1, equipped=True)]
    if control in ("other", "ambiguous"):
        items.append(dict(ft=33, id="02", count=1, equipped=False))
    held = dict(items=items, items_complete=control != "partial")
    names = {"00047ABF": "Steel Shortsword", "00000001": "Fur Shield",
             "00000002": "Steel Shortsword" if control == "ambiguous" else "Dagger"}

    def lookup(_, fid):
        return names.get(fid)

    shop = dict(kind="container", barter={"your_gold": 6}, showing="inventory",
                options=[dict(label="Steel Shortsword", category="Weapons"),
                         dict(label="Fur Shield", category="Apparel")])
    prompt = dict(kind="message", text=["Sell Steel Shortsword for 2 gold?"])
    for menu in (shop, prompt):
        commerce.annotate_sale(menu, held, lookup)
    row = shop["options"][0]
    if control == "partial":
        assert "equipped" not in row and "sale" not in prompt
        return
    assert shop["options"][1]["equipped"] is True
    if control in ("ambiguous", "stack"):
        assert "equipped" not in row and "equipped" not in prompt["sale"]
        assert row["sale_warning"] == prompt["sale"]["sale_warning"]
        return
    assert row["equipped"] == prompt["sale"]["equipped"] == (control != "spare")
    if control == "spare":
        assert "only weapon" in row["sale_warning"] and not row["equipped"]
    else:
        assert row["sale_warning"] == prompt["sale"]["sale_warning"]
        assert ("only weapon" in row["sale_warning"]) == (control == "equipped")


def test_purchases_and_loot_never_inherit_worn_state():
    held = dict(items_complete=True, items=[dict(ft=33, id="03", count=1, equipped=True)])
    for side, trade in (("container", {"your_gold": 6}), ("inventory", {})):
        row = dict(label="Sword", category="Weapons")
        m = dict(kind="container", showing=side, barter=trade, options=[row])
        commerce.annotate_sale(m, held, lambda *_: "Sword")
        assert set(row) == {"label", "category"}
    m = dict(kind="message", text=["Buy Sword for 2 gold?"])
    commerce.annotate_sale(m, held, lambda *_: "Sword")
    assert "sale" not in m


def test_catalog_uses_exact_layout_values_and_excludes_unsupported_types(indexed):
    assert set(indexed) == {"00000001", "00000002", "00000003"}
    assert [(indexed[f"{i:08X}"]["base_value"], indexed[f"{i:08X}"]["weight"]) for i in (1, 2, 3)] == [
        (35, 12), (20, 1), (75, 8),
    ]


def test_assessment_highlights_spares_without_asserting_sale_price(indexed):
    items = [dict(id="00000001", ft=20, count=1, equipped=False)]
    reply = commerce.assess(_session(indexed, items))
    assert reply["rows"][0]["base_value"] == 35
    assert reply["buyer_terms"] == ["armor merchant"]
    assert "not offers" in reply["check"] and "quest restrictions" in reply["check"]
    assert items == [dict(id="00000001", ft=20, count=1, equipped=False)]


@pytest.mark.parametrize("change", [
    dict(equipped=True), dict(equipped=None), dict(count=True), dict(count=-1),
    dict(count=1.0), dict(ft=27), dict(id="00000004"), dict(id="FF000001"),
])
def test_equipped_resources_unknown_and_invalid_stacks_are_not_candidates(indexed, change):
    row = dict(id="00000001", ft=20, count=1, equipped=False)
    assert not commerce.assess(_session(indexed, [{**row, **change}]))["rows"]


def test_partial_and_duplicate_inventory_is_not_false_absence(indexed):
    row = dict(id="00000001", ft=20, count=1, equipped=False)
    assert not commerce.assess(_session(indexed, [row, row]))["rows"]
    reply = commerce.assess(_session(indexed, [row], complete=False))
    assert reply["rows"] and reply["complete"] is False


def test_ambiguous_records_and_non_master_files_fail_closed(tmp_path):
    path = tmp_path / "bad.esm"
    path.write_bytes(b"Not a TES4 file" * 3)
    with pytest.raises(ValueError, match="TES4"):
        commerce.catalog(path)
    entry = _gear(b"CLOT", 2, struct.pack("<If", 20, 1))
    path.write_bytes(_rec(b"TES4", 0) + entry + entry)
    assert commerce.catalog(path) == {}


def test_modeled_misc_goods_are_reviewable_but_tools_and_scripted_goods_are_excluded(tmp_path):
    def misc(fid, value=10, weight=1.0, model=True, script=False):
        subs = _sub(b"FULL", b"Goods\0") + _sub(b"DATA", struct.pack("<if", value, weight))
        if model:
            subs += _sub(b"MODL", b"clutter\\goods.nif\0")
        if script:
            subs += _sub(b"SCRI", struct.pack("<I", 123))
        return _rec(b"MISC", fid, subs)

    path = tmp_path / "misc.esm"
    path.write_bytes(_rec(b"TES4", 0) + misc(1) + misc(2, weight=0.1) + misc(3, model=False)
                     + misc(4, script=True) + misc(5, value=-1) + misc(6, weight=float("nan"))
                     + misc(7, weight=0) + misc(0xF) + misc(0xA) + misc(0xC))
    index = commerce.catalog(path)
    assert set(index) == {"00000001", "00000002"}
    reply = commerce.assess(_session(index, [dict(id="00000001", ft=27, count=2, equipped=False)]))
    assert reply["rows"][0]["count"] == 2
    assert reply["buyer_terms"] == ["general merchant"]


@pytest.mark.parametrize("source,scripted", [
    ("scn A\r\n\r\nbegin OnAdd player\r\n\tset MQ01.weapon to 1 ; seen\r\nend", False),  # its notes
    ("scn A\nbegin OnAdd player\n set MQ01.weapon to 1\n player.additem Gold001 1\nend", True),
    ("scn A\nbegin OnAdd player\n setstage MS16B 50\nend", True),
])
def test_gear_from_the_tutorial_is_ordinary_gear_afterwards(tmp_path, source, scripted):
    """onward_try_002 sold her rusty armor piece by piece: the list of unused things left out every piece
    with a script, and the whole first set has one."""
    armor = _sub(b"FULL", b"Rusty\0") + _sub(b"DATA", struct.pack("<HIIf", 500, 35, 100, 12))
    path = tmp_path / "scripts.esm"
    path.write_bytes(_rec(b"TES4", 0) + _rec(b"SCPT", 9, _sub(b"SCTX", source.encode()))
                     + _rec(b"ARMO", 1, armor + _sub(b"SCRI", struct.pack("<I", 9))))
    assert commerce.catalog(path)["00000001"]["scripted"] is scripted


def test_assessment_is_bounded_and_clothing_has_its_own_buyer(indexed):
    index = {f"{i:08X}": indexed["00000002"] for i in range(1, 10)}
    items = [dict(id=f"{i:08X}", ft=22, count=1, equipped=False) for i in range(1, 10)]
    reply = commerce.assess(_session(index, items))
    assert len(reply["rows"]) == 6 and reply["more"] is True
    assert reply["buyer_terms"] == ["clothing merchant"]
    page = commerce.assess(_session(index, items), page=2)
    assert len(page["rows"]) == 3 and not page["more"]
    assert not {r["id"] for r in reply["rows"]}.intersection(r["id"] for r in page["rows"])


def test_trade_is_a_read_only_consult_and_suggests_current_buyer_categories(indexed, monkeypatch):
    from vibqa.play import protocol, session, v3, vision

    s = _session(indexed, [dict(id="00000001", ft=20, count=1, equipped=False)])
    s.world = object()
    s.cur.update(mode=1)
    s.survey = [{"name": "previous route"}]

    def lookup(agent, query):
        assert agent == s and query == "armor merchant"
        return [
            dict(name="No barter", static=True, last_dialogue=dict(service="Barter", shown=False)),
            dict(name="Smith", static=True, cell_name="Forge", region="Market", ref="ABCD"),
        ]

    monkeypatch.setattr(vision, "survey", lookup)
    reply = dict(action=dict(type="consult", topic="trade"), why="Can I afford a lesson?")
    action = v3.validate_reply_v3(reply, clean=True)["action"]
    with pytest.raises(protocol.ActionError):
        v3.validate_reply_v3(reply)
    result = session.PlaySession._skill_for(s, action)()
    assert result["frames"] == result["steps"] == 0
    assert s.survey == [{"name": "previous route"}]
    buyer, = result["possible_buyers"]
    assert buyer["survey"] == "armor merchant" and buyer["cell_name"] == "Forge"
    assert buyer["dead"] is None and "ref" not in buyer
    assert result["rows"][0]["base_value"] == 35
    assert not commerce.assess(s, query="robe")["rows"]
    assert commerce.assess(s, query="IRON")["rows"]


@pytest.mark.parametrize(("title", "selected"), [
    ("Apparel", "Armor and clothing"), ("Misc", "Miscellaneous"), ("Weapons", "Weapons"),
])
def test_empty_sale_category_distinguishes_merchant_interest_from_ownership(title, selected):
    from vibqa.play import opportunities

    controls = ["All items", "Weapons", "Armor and clothing", "Alchemy", "Miscellaneous"]
    options = [dict(label=t + " tab") for t in controls if t != selected]
    options.extend([dict(label="Show container contents"), dict(label="Haggle"), dict(label="Exit")])
    tab = dict(kind="container", showing="inventory", barter=dict(your_gold=7, merchant_gold=50),
               text=[title, "50", "Innkeeper", "7"], options=options)
    result = opportunities.empty_shelf(None, tab)
    assert result["sell_tab"] == selected and "no offers" in result["check"]
    assert "previous_offer" not in result
    for invalid in (
        dict(showing="container"), dict(barter={}), dict(text=[]), dict(kind="inventory"),
        dict(options=options + [dict(label="Iron armor", stats={"value": 2})]),
        dict(options=options + [dict(label="Scroll up")]),
        dict(options=options + [dict(label=selected + " tab")]),
    ):
        assert not opportunities.empty_shelf(None, {**tab, **invalid})


def _scroll_master(tmp_path, *, flags=1, skill=255, link=True, scripted=False, enchantment=True,
                   duplicate=False):
    data = bytes([flags, skill]) + struct.pack("<If", 0, 0.1)
    body = _sub(b"FULL", b"Flash Bolt\0") + _sub(b"DATA", data)
    if link:
        body += _sub(b"ENAM", struct.pack("<I", 0x1000))
    if scripted:
        body += _sub(b"SCRI", struct.pack("<I", 11))
    book = _rec(b"BOOK", 0x888BF, body)
    effect = _sub(b"EFID", b"DGHE") + _sub(b"EFIT", struct.pack("<4sIIIIi", b"DGHE", 10, 0, 1, 2, 8))
    ench = _rec(b"ENCH", 0x1000, _sub(b"ENIT", bytes(16)) + effect) if enchantment else b""
    path = tmp_path / "scrolls.esm"
    path.write_bytes(_rec(b"TES4", 0) + book + (book if duplicate else b"") + ench)
    return commerce.catalog(path)


def test_carried_unambiguous_scroll_is_explicitly_unpriced_and_consumable(tmp_path):
    index = _scroll_master(tmp_path)
    items = [dict(id="000888BF", ft=21, count=1, equipped=False)]
    for term in ("", "scroll", "scrolls", "consumables", "Flash Bolt", "000888BF"):
        reply = commerce.assess(_session(index, items), query=term)
        row, = reply["rows"]
        assert row["base_value"] is None and row["kind"] == "scroll" and row["consumable"] is True
        assert "shop" in row["price_check"]
        assert reply["buyer_terms"] == ["book merchant"]
    assert commerce.assess(_session(index, []))["rows"] == []
    assert commerce.assess(_session(index, [*items, *items]))["rows"] == []
    assert commerce.assess(_session(index, [{**items[0], "equipped": True}]))["rows"] == []
    gear = dict(name="Armor", type="ARMO", base_value=35, weight=12, enchanted=False, scripted=False)
    mixed = _session({**index, "00000001": gear}, [*items, dict(
        id="00000001", ft=20, count=1, equipped=False,
    )])
    assert [r["base_value"] for r in commerce.assess(mixed)["rows"]] == [35, None]


@pytest.mark.parametrize("change", [
    dict(flags=0), dict(flags=3), dict(skill=1), dict(link=False), dict(scripted=True),
    dict(enchantment=False), dict(duplicate=True),
])
def test_books_letters_scripted_skill_or_unresolved_scrolls_are_not_trade_candidates(tmp_path, change):
    index = _scroll_master(tmp_path, **change)
    source = _session(index, [dict(id="000888BF", ft=21, count=1, equipped=False)])
    assert commerce.assess(source)["rows"] == []

def test_purchase_shows_what_you_already_carry():
    held = dict(items_complete=True, items=[
        dict(id="000105E3", ft=19, count=1), dict(id="0000000F", ft=27, count=44),
    ])
    names = {"000105E3": "Novice Mortar & Pestle", "0000000F": "Gold"}

    def name_of(_, fid):
        return names.get(fid)

    stock = dict(kind="container", showing="container", barter=dict(your_gold=44), options=[
        dict(i=0, label="Novice Mortar & Pestle", stats=dict(value=44, count=2)),
        dict(i=1, label="Novice Calcinator", stats=dict(value=88)),
        dict(i=2, label="Exit"),
    ])
    commerce.annotate_sale(stock, held, name_of)
    mortar, calcinator, leave = stock["options"]
    assert mortar["you_carry"] == 1 and "buy_warning" in mortar
    assert "you_carry" not in calcinator and "you_carry" not in leave
    question = dict(kind="message", text=["Buy Novice Mortar & Pestle for 44 gold?"], options=[])
    commerce.annotate_sale(question, held, name_of)
    assert question["purchase"]["you_carry"] == 1
    other = dict(kind="message", text=["Buy Novice Calcinator for 88 gold?"], options=[])
    commerce.annotate_sale(other, held, name_of)
    assert "purchase" not in other


def test_healing_potion_purchase_warns_when_a_heal_spell_is_known():
    held = dict(items_complete=True, items=[dict(id="0000000F", ft=27, count=90)])

    def name_of(_, fid):
        return {"0000000F": "Gold"}.get(fid)

    stock = dict(kind="container", showing="container", barter=dict(your_gold=90), options=[
        dict(i=0, label="Light Potion of Healing", stats=dict(value=30)),
        dict(i=1, label="Potion of Fortify Speed", stats=dict(value=40)),
    ])
    commerce.annotate_sale(stock, held, name_of, "Heal Minor Wounds")
    potion, other = stock["options"]
    assert "Heal Minor Wounds" in potion["buy_warning"] and "you_carry" not in potion
    assert "buy_warning" not in other
    question = dict(kind="message", text=["Buy Light Potion of Healing for 30 gold?"], options=[])
    commerce.annotate_sale(question, held, name_of, "Heal Minor Wounds")
    assert "planned dangerous fight" in question["purchase"]["buy_warning"]
    plain = dict(kind="message", text=["Buy Light Potion of Healing for 30 gold?"], options=[])
    commerce.annotate_sale(plain, held, name_of)
    assert "purchase" not in plain


def test_another_grade_of_a_carried_apparatus_is_warned_against():
    held = dict(items_complete=True, items=[
        dict(id="000105E3", ft=19, count=1), dict(id="0000000F", ft=27, count=11),
    ])
    names = {"000105E3": "Apprentice Mortar & Pestle", "0000000F": "Gold"}
    question = dict(kind="message", text=["Buy Novice Mortar and Pestle for 11 gold?"], options=[])
    commerce.annotate_sale(question, held, lambda _, fid: names.get(fid))
    assert "already carry a mortar" in question["purchase"]["buy_warning"]
    other = dict(kind="message", text=["Buy Novice Retort for 30 gold?"], options=[])
    commerce.annotate_sale(other, held, lambda _, fid: names.get(fid))
    assert "purchase" not in other


def test_repair_hammer_purchase_says_to_look_for_a_free_one_first():
    held = dict(items_complete=True, items=[dict(id="0000000F", ft=27, count=29)])
    question = dict(kind="message", text=["Buy Repair Hammer for 20 gold?"], options=[])
    commerce.annotate_sale(question, held, lambda _, fid: {"0000000F": "Gold"}.get(fid))
    assert 'Survey "supplies repair"' in question["purchase"]["buy_warning"]
