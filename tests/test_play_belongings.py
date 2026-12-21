from types import SimpleNamespace

import pytest

from vibqa.play import belongings, protocol, v3
from vibqa.play.progress import Progress


def test_trade_pick_requires_current_clear_permission_and_matching_target():
    take = {"action": {"type": "activate"}}
    target = dict(type="MISC", ref="00000027", crime_warning=False)
    raw = dict(target=dict(ref="0x00000027", form_type=27), crime_warning=False, valid=dict(target=True))
    view = dict(mode="game", target=target)
    belongings.annotate_pickup(view, raw)
    belongings.check_transfer_action(view, take)
    for changed in [dict(target={}), dict(target=dict(ref="0x28", form_type=27)),
                    dict(valid={}), dict(crime_warning=True), dict(crime_warning=None)]:
        v = dict(view, target=dict(target))
        belongings.annotate_pickup(v, dict(raw, **changed))
        with pytest.raises(protocol.ActionError, match="permission"):
            belongings.check_transfer_action(v, take)
        belongings.check_transfer_action(v, {"action": {"type": "look"}})
    for kind in ("BOOK", "CONT"):
        v = dict(view, target=dict(target, type=kind, crime_warning=True))
        belongings.annotate_pickup(v, dict(raw, crime_warning=True))
        belongings.check_transfer_action(v, take)


def test_payment_during_spoken_reply_is_counted_once_and_requests_a_save():
    def sample(n, portrait=1, complete=True):
        return {"cell_id": "AA", "top_menu": 1009, "possessions": {
            "items_complete": complete,
            "items": [{"id": "F", "count": n}, {"id": "34E52", "count": portrait}],
        }}

    last = {"action": "menu_select", "result": {"outcome": "clicked"}}
    rec = {"before": sample(44), "after": sample(44)}
    final = sample(244, 0)
    final["top_menu"] = 0
    result = belongings.after_reply(last, rec, final, lambda *_: None)
    assert result["during"] == "dialogue"
    assert {r["id"]: r["delta"] for r in result["inventory_change"]["items"]} == {
        "0000000F": 200, "00034E52": -1,
    }
    assert belongings.progress_event(result) == "inventory_exchange"
    assert "inventory_change" not in last["result"]
    for wrong in (sample(44), sample(244, complete=False), dict(final, cell_id="BB")):
        assert belongings.after_reply(last, rec, wrong, lambda *_: None) == last["result"]
    # A reward already present at the first click should keep its original receipt.
    receipt = {"during": "greeting", "inventory_change": {"items": [{"id": "0000000F", "delta": 200}]}}
    immediate = {"action": "activate", "result": receipt}
    assert belongings.after_reply(immediate, dict(rec, after=sample(244)), sample(244), None) == receipt
    # A second change during speech reports the net of the entire decision.
    net = belongings.after_reply(immediate, dict(rec, after=sample(244)), sample(249), lambda *_: None)
    assert net["inventory_change"]["items"][0]["delta"] == 205


@pytest.mark.parametrize("warning", [True, None, False])
def test_read_without_taking_keeps_the_book_menu_indices_and_allows_exit(warning):
    book = dict(type="BOOK", ref="0000001D", crime_warning=warning)
    look = dict(mode="game", target=book)
    raw = dict(target=dict(form_type=21, ref="1D"), crime_warning=warning)
    decision = dict(action=dict(type="activate"), before=raw, model_obs=look)
    assert not belongings.book_permission(look, True, None)
    assert "read" in book["inspection"].lower()
    options = [dict(i=0, label="Take"), dict(i=1, label="Exit")]
    view = dict(mode="menu", menu=dict(kind="book", options=options))
    allowed = belongings.book_permission(view, False, decision)
    assert allowed is (warning is False)
    assert belongings.book_permission(view, allowed, None) is allowed
    belongings.check_book_action(view, dict(action=dict(type="menu_select", option=1)))
    take = dict(action=dict(type="menu_select", option=0))
    if allowed:
        belongings.check_book_action(view, take)
        raw["target"]["ref"] = "2D"
        assert not belongings.book_permission(view, False, decision)
    else:
        with pytest.raises(protocol.ActionError, match="Exit"):
            belongings.check_book_action(view, take)
        with pytest.raises(protocol.ActionError, match="Exit"):
            belongings.check_book_action(view, dict(action=dict(type="activate")))
    assert not belongings.book_permission(dict(mode="game"), allowed, None)


def test_owned_container_preserves_inspection_context_until_exit():
    target = {"type": "CONT", "ref": "00001234", "crime_warning": True}
    look = {"mode": "game", "target": target}
    assert not belongings.inspect_property(look, False)
    assert "without taking" in target["inspection"]
    for wrong in ({"type": "DOOR"}, {"crime_warning": False}, {"crime_warning": None},
                  {"lock_prompt": "Very Easy"}):
        fresh = {"type": "CONT", "crime_warning": True, **wrong}
        assert not belongings.inspect_property({"mode": "game", "target": fresh}, False)
        assert "inspection" not in fresh
    open_record = {"action": {"type": "activate"}, "model_obs": look}
    view = {"mode": "menu", "menu": {"kind": "container", "showing": "container", "options": [
        {"i": 1, "label": "Exit"}, {"i": 2, "category": "Weapons"},
    ]}}
    assert belongings.inspect_property(view, False, open_record)
    assert "Exit" in view["menu"].pop("inspection")
    assert belongings.inspect_property(view, True)
    belongings.annotate_unarmed(view, {"items_complete": True, "items": []}, lambda *_: None)
    assert "unarmed_loot_options" not in view
    assert not belongings.inspect_property({"mode": "game"}, True)
    assert not belongings.inspect_property({"menu": {"kind": "container", "barter": True}}, True)
    assert not belongings.inspect_property({"menu": {"kind": "container"}}, False)
    assert not belongings.inspect_property({"menu": {"kind": "container"}}, True, {
        "action": {"type": "activate"}, "model_obs": {"target": {**target, "crime_warning": False}},
    })


def test_prices_belong_to_a_seen_seller_and_only_the_seller_side():
    progress = Progress()
    session = SimpleNamespace(cur={"possessions": {"items": [], "items_complete": True}},
                              progress=progress, magic=None)
    dialogue = dict(kind="dialogue", text=["Vendor"], options=[dict(label="Barter"), dict(label="Goodbye")])
    target = dict(name="Vendor", ref="000000A1", dead=False, type="NPC_")
    progress.remember_visit(dict(
        action=dict(type="activate"), model_obs=dict(cell="AA", target=target),
        model_obs_after=dict(menu=dialogue),
    ))

    def see(price, side="container", speaker="Vendor", cell="AA"):
        remedy = dict(effect="Restore Health", range="self", magnitude=8, hostile=False, detrimental=False)
        options = [dict(label="Remedy", effects=[remedy], stats=dict(value=price)),
                   dict(label="Tool", stats=dict(value=5))]
        page = dict(kind="container", showing=side, text=[speaker], options=options, barter={"your_gold": 30})
        progress.remember_visit(dict(
            action=dict(type="menu_select"), model_obs=dict(menu=dialogue),
            model_obs_after=dict(menu=page, cell=cell, place="Shop"),
        ))

    def read(query=""):
        return belongings.query(session, dict(topic="supplies", query=query)).get("past_prices", [])

    see(1, "inventory")
    see(2, speaker="Other")
    see(3, cell="BB")
    assert not read()
    see(70)
    see(42)
    see(4, "inventory")
    assert read() == [dict(item="Remedy", vendor="Vendor", place="Shop", gold_each=42)]
    assert read("tool")[0]["gold_each"] == 5 and not read("missing")
    progress.annotate_answers(dialogue)
    assert dialogue["options"][0]["past_healing_price"]["gold_each"] == 42
    other = dict(dialogue, text=["Another"], options=[dict(label="Barter")])
    progress.annotate_answers(other)
    assert "past_healing_price" not in other["options"][0]


def test_barter_offer_follows_the_live_quantity_and_expires_on_exit():
    menu = dict(
        kind="container", showing="container", barter=dict(your_gold=402, merchant_gold=600),
        options=[dict(i=3, label="Healing", stats=dict(value=159, count=3), effects=[{"magnitude": 35}])],
    )
    action = dict(type="menu_select", option=3)
    result = dict(outcome="clicked")
    obs = dict(top_menu=1016, menu_tiles=[dict(n="quantity_count_text", v=1, s="3")])
    offer = belongings.pending_trade(menu, action, result, obs)
    quantity = dict(kind="quantity")
    belongings.show_trade(quantity, offer, obs)
    selected = quantity["offer"]
    assert selected["side"] == "buy" and selected["effects"] == [{"magnitude": 35}]
    assert selected["selected"] == 3 and selected["estimated_total"] == 477
    assert selected["affordable_count"] == 2 and "set_quantity" in selected["adjust"]
    obs["menu_tiles"][0]["s"] = "1"
    offer = belongings.pending_trade(quantity, dict(type="set_quantity", count=2), {}, obs)
    belongings.show_trade(quantity, offer, obs)
    assert quantity["offer"]["selected"] == 1 and quantity["offer"]["estimated_total"] == 159
    assert "adjust" not in quantity["offer"]
    offer = belongings.pending_trade(quantity, dict(type="consult"), {}, obs)
    obs["menu_tiles"][0]["v"] = 0
    belongings.show_trade(quantity, offer, obs)
    assert quantity["offer"]["item"] == "Healing" and "selected" not in quantity["offer"]
    assert not belongings.pending_trade(quantity, action, result, dict(top_menu=1008))
    assert not belongings.pending_trade(menu, action, dict(outcome="recheck_list"), obs)
    assert not belongings.pending_trade({**menu, "barter": {}}, action, result, obs)
    assert not belongings.pending_trade(menu, {**action, "option": 4}, result, obs)
    sell = belongings.pending_trade({**menu, "showing": "inventory"}, action, result, obs)
    assert sell["side"] == "sell" and "affordable_count" not in sell


def test_plant_feedback_checks_exact_yield_complete_samples_and_only_new_text():
    catalog = SimpleNamespace(harvests={"00000031": ("00000032", "Plant")})
    before = dict(target=dict(base="0x31"), possessions=dict(items=[], items_complete=True))
    acquired = dict(ft=25, id="32", count=1)
    after = dict(possessions=dict(items=[acquired], items_complete=True), hud_since=["Harvested Root."])

    def result():
        return belongings.plant_result(before, after, catalog, lambda ref, base: "Root")

    assert result()["ingredient"] == "added"
    assert result()["inventory_change"]["items"][0]["delta"] == 1
    assert belongings.progress_event(result()) == "ingredient_added"
    acquired["id"] = "F"
    assert result()["ingredient"] == "no_observed_gain"
    assert not belongings.progress_event(result())
    after.update(hud=["You find nothing of use."], hud_since=[])
    assert result()["ingredient"] == "no_observed_gain"
    after["hud_since"] = after["hud"]
    assert result()["ingredient"] == "nothing_found"
    after["possessions"]["items_complete"] = False
    assert result()["ingredient"] == "unknown"
    assert not belongings.progress_event(result())
    after["possessions"]["items_complete"] = True
    acquired["id"] = "32"
    before["target"]["base"] = "0xFF"
    assert result()["ingredient"] == "unknown"
    assert not belongings.progress_event(result())


def test_ingredient_use_must_produce_an_actual_player_creation_to_request_a_save():
    sources = [dict(ft=25, id="000A7927", count=1)]
    product = [dict(ft=40, id="FF000984", count=1)]
    before = dict(top_menu=1040, possessions=dict(items=sources, items_complete=True))
    after = dict(possessions=dict(items=product, items_complete=True))

    def brewed(old, new):
        delta = belongings.inventory_change(old, new, lambda *_: None)
        return belongings.brewed(old, new, delta)

    assert brewed(before, after)
    assert not brewed(before, before)
    assert not brewed({**before, "top_menu": 1008}, after)
    assert not brewed(before, dict(possessions=dict(items=product, items_complete=False)))
    assert not brewed(before, dict(possessions=dict(items=product + sources, items_complete=True)))
    product[0]["ft"] = 27
    assert not brewed(before, after)


def test_progress_event_requires_actual_change():
    gold = dict(id="0000000F", delta=-159)
    item = dict(id="00098496", delta=1)
    assert belongings.progress_event({"outcome": "clicked"}) is None
    assert belongings.progress_event(dict(inventory_change=dict(items=[item]))) is None
    assert belongings.progress_event(dict(inventory_change=dict(items=[gold]))) == "gold_spent"
    assert belongings.progress_event(dict(inventory_change=dict(items=[gold, item]))) == "inventory_exchange"
    assert belongings.progress_event(dict(equipment_change=dict(removed=["coat"]))) is None
    assert belongings.progress_event(dict(equipment_change=dict(put_on=["coat"]))) == "equipment_changed"


def _player():
    heal = dict(
        name="Small heal", kind="spell", effects=[dict(effect="Restore Health", range="self", magnitude=8)]
    )
    return SimpleNamespace(
        cur=dict(
            hp=56,
            mp=40,
            possessions=dict(
                items=[dict(id=f"{i:08X}", count=i, equipped=i == 4, ft=20) for i in range(10)],
                spells=[dict(id="136", selected=True)],
                items_complete=False,
                spells_complete=True,
                carry_weight=87,
            ),
        ),
        magic=SimpleNamespace(describe=lambda fid: heal if fid == "00000136" else {}),
        name_of=lambda ref, fid: "Iron " + fid,
    )


@pytest.mark.parametrize("major", [True, False, None])
def test_supply_check_uses_the_saved_build_and_live_stacks(major):
    s = _player()
    s.saved_stats = {}
    if major is not None:
        s.training = SimpleNamespace(
            profile=lambda _: {"class": "Custom", "major_skills": ["Alchemy" if major else "Restoration"]}
        )
    effect = dict(
        effect="Restore Health", magnitude=5, duration=0, range="self", hostile=False, detrimental=False
    )
    effects = {
        "00000010": [effect],
        "00000011": [dict(effect, duration=5)],
        "00000012": [dict(effect, effect="Restore Magicka")],
        "00000013": [effect, dict(effect, detrimental=True)],
    }
    s.magic = SimpleNamespace(describe=lambda fid: dict(kind="potion", effects=effects.get(fid, [])))
    source = s.cur["possessions"]
    source.update(items_complete=True, items=[
        dict(id="0000000F", ft=27, count=202),
        dict(id="00000010", ft=40, count=2),
        dict(id="00000011", ft=40, count=1),
        dict(id="00000012", ft=40, count=3),
        dict(id="00000013", ft=40, count=7),
        dict(id="00000014", ft=40, count=1),
    ])
    request = {"action": {"type": "consult", "topic": "supplies"}, "why": "Plan the trip"}
    action = v3.validate_reply_v3(request, clean=True)["action"]
    result = belongings.query(s, action)
    assert result.get("alchemy_major") is major
    assert result["gold"] == 202
    assert result["known_self_potions"] == {
        "health": {"instant": 2, "over_time": 1}, "magicka": {"instant": 3, "over_time": 0},
    }
    assert result["unresolved_bottles"] == 1
    source.update(items_complete=False, items=source["items"][1:2])
    partial = belongings.query(s, action)
    assert partial["gold"] is None and not partial["complete"]
    assert partial["known_self_potions"]["health"]["instant"] == 2
    s.cur = {}
    assert belongings.query(s, action)["outcome"] == "unavailable"


def test_transfers_report_observed_count_deltas_and_keep_keys_visible():
    def snapshot(*items, complete=True):
        return {"possessions": dict(items=list(items), items_complete=complete)}

    def changes(before, after):
        return belongings.inventory_change(before, after, lambda _, fid: "Key" if fid == "000000FF" else None)

    item = dict(id="000000FF", ft=39, count=1)
    potion = dict(id="00000012", ft=40, count=2)
    transfer = changes(snapshot(potion), snapshot(item, dict(potion, count=1)))
    assert transfer == {"items": [
        dict(id="000000FF", name="Key", count=1, delta=1),
        dict(id="00000012", name="00000012", count=1, delta=-1),
    ], "more": False}
    assert not changes(snapshot(item), snapshot(dict(item, equipped=True)))
    assert not changes(snapshot(), snapshot(item, complete=False))
    assert not changes(snapshot(complete=False), snapshot(item))
    assert not changes(snapshot(potion), snapshot(dict(potion, count=1), dict(potion, count=1)))
    assert not changes(snapshot(), snapshot(dict(item, count=None)))
    bulk = changes(snapshot(), snapshot(item, *(dict(potion, id=f"{i:08X}") for i in range(1, 10))))
    assert bulk["more"] and len(bulk["items"]) == 6 and bulk["items"][0]["name"] == "Key"


def test_magicka_reminder_needs_danger_low_magic_and_a_verified_instant_potion():
    effect = dict(effect="Restore Magicka", code="RESP", magnitude=50, duration=0,
                  range="self", hostile=False, detrimental=False)
    source = dict(max_mp=80, items_complete=True, items=[dict(ft=40, id="00000041", count=2)])
    potion = dict(kind="potion", name="Sorcery", effects=[effect])
    catalog = SimpleNamespace(describe=lambda _: potion)

    def advise(danger=True, **kwargs):
        view = dict(mode="game", hp=52, mp=11, injury=dict(in_danger=danger))
        view.update(kwargs)
        belongings.advise_injury(view, source, catalog, 100)
        return view["injury"]

    assert advise()["magicka_potion"] == dict(name="Sorcery", count=2, magnitude=50)
    # AI-302: an unaffordable heal says to drink the magicka potion first.
    view = dict(mode="game", hp=52, mp=1, injury=dict(in_danger=True))
    belongings.advise_injury(view, source, catalog, 100, heal_cost=16.0)
    assert "costs 16 magicka and you have 1" in view["injury"]["magicka_potion"]["then"]
    view = dict(mode="game", hp=52, mp=20, injury=dict(in_danger=True))
    belongings.advise_injury(view, source, catalog, 100, heal_cost=16.0)
    assert "then" not in view["injury"]["magicka_potion"]
    assert "emergency_potion" not in advise(hp=25)
    for control in (advise(mp=41), advise(mp=None), advise(False), advise(mode="menu"), advise(hp=0)):
        assert "magicka_potion" not in control
    for change in (dict(range="touch"), dict(duration=2), dict(hostile=True), dict(detrimental=True)):
        potion["effects"] = [{**effect, **change}]
        assert "magicka_potion" not in advise()


def test_show_preparation_shortage_before_injury_only_when_known():
    effect = dict(
        effect="Restore Health", code="REHE", magnitude=5, duration=0, range="self",
        hostile=False, detrimental=False,
    )
    potion = dict(kind="potion", name="Remedy", effects=[effect])
    catalog = SimpleNamespace(describe=lambda key: potion)
    gold = dict(id="0x0000000F", ft=27, count=202)
    inventory = dict(items_complete=True, items=[gold, dict(id="00000033", ft=40, count=1)])
    assert not belongings.healing_shortage(inventory, catalog)
    effect["duration"] = 5
    assert belongings.healing_shortage(inventory, catalog) == {"healing_potions": "Gradual only", "gold": 202}
    assert not belongings.healing_shortage(dict(inventory, items_complete=False), catalog)
    potion["effects"] = []
    assert not belongings.healing_shortage(inventory, catalog)
    inventory.update(items=[])
    assert belongings.healing_shortage(inventory, catalog)["gold"] == 0


def test_shortage_lists_free_healing_before_any_shop():
    heal = dict(
        effect="Restore Health", magnitude=8, duration=0, range="self", hostile=False, detrimental=False
    )
    known = {"00000136": dict(kind="spell", name="Heal Minor Wounds", effects=[heal])}
    catalog = SimpleNamespace(describe=lambda fid: known.get(fid, {}), mortars={"000105E3"})
    inventory = dict(
        items_complete=True, items=[dict(id="0000000F", ft=27, count=73)],
        spells_complete=True, spells=[dict(id="136")],
    )
    free = belongings.healing_shortage(inventory, catalog)["free_sources"]
    assert free["heal_spell"] == "Heal Minor Wounds" and "mortar" not in free
    inventory["items"].append(dict(id="000105E3", ft=19, count=1))
    assert belongings.healing_shortage(inventory, catalog)["free_sources"]["mortar"] is True
    # Unknown spell lists stay silent; no free source means no free_sources key.
    inventory.update(spells_complete=False, items=[dict(id="0000000F", ft=27, count=73)])
    assert "free_sources" not in belongings.healing_shortage(inventory, catalog)


def test_inventory_search_matches_words_not_one_literal_phrase():
    s = _player()
    names = {"000105E3": "Novice Mortar & Pestle", "00000021": "Lady's Mantle Leaves"}
    kinds = {"000105E3": "apparatus", "00000021": "ingredient"}
    s.magic = SimpleNamespace(
        describe=lambda fid: dict(name=names[fid], kind=kinds[fid]) if fid in names else {}
    )
    s.cur["possessions"].update(items_complete=True, items=[
        dict(id="000105E3", ft=19, count=1), dict(id="00000021", ft=25, count=2),
    ])

    def ids(query):
        result = belongings.query(s, dict(topic="inventory", query=query))
        return [r["id"] for r in result["rows"]], "partial_match" in result

    assert ids("Mortar Pestle") == (["000105E3"], False)
    assert ids("alchemy") == (["000105E3", "00000021"], False)
    assert ids("mortar pestle ingredients potions") == (["000105E3", "00000021"], True)
    assert ids("pestle OR potion") == (["000105E3"], True)
    assert ids("calcinator") == ([], False)


def test_only_report_no_healing_potions_for_fully_observed_known_stock():
    potion = {"kind": "potion", "effects": [{"code": "RESP", "duration": 0}]}
    catalog = SimpleNamespace(describe=lambda key: potion)
    inventory = {"items_complete": True, "items": [{"ft": 40, "id": "00000024", "count": 1}]}
    assert "healing_potions" in belongings.potion_advice(inventory, catalog)
    assert not belongings.potion_advice(dict(inventory, items_complete=False), catalog)
    assert not belongings.potion_advice(inventory, None)
    for effects in ([], [{"code": "REHE", "duration": 2}]):
        potion["effects"] = effects
        assert not belongings.potion_advice(inventory, catalog)


def test_gradual_only_is_visible_in_and_out_of_inventory_without_promising_emergency_relief():
    effect = dict(
        effect="Restore Health", code="REHE", magnitude=1, duration=5, range="self",
        hostile=False, detrimental=False,
    )
    item = dict(kind="potion", name="Restore Health", effects=[effect])
    catalog = SimpleNamespace(describe=lambda key: item)
    inventory = dict(items_complete=True, items=[dict(ft=40, id="FF000001", count=1)])
    for mode in ("game", "menu"):
        view = dict(hp=17, mode=mode, menu=dict(kind="inventory"), injury=dict(in_danger=True))
        belongings.advise_injury(view, inventory, catalog, 100)
        assert view["injury"] == dict(
            in_danger=True, healing_potions="Gradual only",
            gradual_heal=dict(name="Restore Health", per_second=1, seconds=5, count=1),
        )
    assert not belongings.potion_advice(dict(inventory, items_complete=False), catalog)
    item["effects"].append({"code": "OTHER"})
    assert not belongings.potion_advice(inventory, catalog)


def test_emergency_potion_needs_real_stock_and_instant_self_healing():
    effect = dict(
        effect="Restore Health", magnitude=35, duration=0, range="self", hostile=False, detrimental=False
    )
    inventory = {"items_complete": False, "items": [{"ft": 40, "id": "00098496", "count": 2}]}
    potion = dict(kind="potion", name="Remedy", effects=[effect])
    catalog = SimpleNamespace(describe=lambda key: potion if key == "00098496" else {})
    assert belongings.emergency_potion(inventory, catalog) == dict(name="Remedy", count=2, magnitude=35)
    assert belongings.potion_advice(inventory, catalog)["emergency_potion"]["count"] == 2
    for change in [{"count": 0}, {"ft": 20}, {"id": "00000000"}]:
        assert belongings.emergency_potion({"items": [{**inventory["items"][0], **change}]}, catalog) is None
    for change in [{"effect": "Restore Magicka"}, {"duration": 2}, {"range": "target"}, {"hostile": True}]:
        potion["effects"] = [{**effect, **change}]
        assert belongings.emergency_potion(inventory, catalog) is None
    potion.update(kind="food", effects=[effect])
    assert belongings.emergency_potion(inventory, catalog) is None


def test_live_lookup_is_bounded_searchable_and_distinguishes_unknown():
    s = _player()
    first = belongings.query(s, dict(topic="inventory", query="armor"))
    assert not first["complete"] and first["matches"] == 9 and first["more"] and len(first["rows"]) == 6
    assert len(belongings.query(s, dict(topic="inventory", page=2))["rows"]) == 3
    selected = belongings.query(s, dict(topic="equipment"))
    assert [r["id"] for r in selected["rows"]] == ["00000004", "00000136"]
    heal = belongings.query(s, dict(topic="spells", query="Restore Health"))
    assert heal["complete"] and heal["rows"][0]["effects"][0]["magnitude"] == 8
    assert belongings.query(s, dict(topic="body"))["carry_weight"] == 87
    s.cur = {}
    assert belongings.query(s, dict(topic="inventory"))["outcome"] == "unavailable"


def test_consult_validation_is_scoped_and_pages_are_bounded():
    def validate(**fields):
        return v3.validate_reply_v3({"action": {"type": "consult", **fields}, "why": "read"}, clean=True)

    assert validate(topic="guide", page=2)["action"]["page"] == 2
    assert validate(topic="spells", query="fire", page=2)["action"]["query"] == "fire"
    for invalid in [
        dict(topic="quest"),
        dict(topic="guide", page=0),
        dict(topic="guide", page=True),
        dict(topic="guide", query="  "),
        dict(topic="guide", page=3, query="crypt"),
    ]:
        with pytest.raises(protocol.ActionError):
            validate(**invalid)
    with pytest.raises(protocol.ActionError):
        v3.validate_reply_v3({"action": {"type": "consult", "topic": "guide"}, "why": "read"})


def test_active_effects_have_their_own_lifetime_and_provenance():
    s = _player()
    s.magic.effect_name = lambda code: "Chameleon"
    q = dict(topic="effects", query="chameleon")
    assert belongings.query(s, q)["outcome"] == "unavailable"
    rows = [
        dict(code="CHML", active=True, state="timed", remaining_s=25.45),
        dict(code="CHML", active=False, state="retired", remaining_s=None),
    ]
    s.cur["possessions"].update(effects_valid=True, effects_complete=True, effects=rows)
    result = belongings.query(s, q)
    assert result["matches"] == 1 and result["rows"][0]["remaining_s"] == 25.45 and result["complete"]
    assert belongings.query(s, dict(topic="effects", query="unknown"))["matches"] == 0


def test_unarmed_reminder_requires_positive_counts_and_complete_unequipped_state():
    def carried(rows, complete=True):
        return belongings.unarmed_choices(
            {"items": rows, "items_complete": complete}, lambda _, fid: "Test " + fid
        )

    item = dict(ft=33, count=1, id="00001234", equipped=False)
    assert carried([item]) == ["Test 00001234"]
    assert not carried([item], complete=False)
    assert not carried([{**item, "count": 0}, {**item, "ft": 22}])
    for worn in (None, True):
        assert not carried([item] * 3 + [{**item, "equipped": worn}])


def test_no_weapon_after_sale_requires_complete_gameplay_evidence():
    for complete, mode, expected in ((True, "game", True), (False, "game", False), (True, "menu", False)):
        view = {"mode": mode}
        belongings.annotate_unarmed(view, {"items_complete": complete, "items": []}, lambda *_: None)
        assert bool(view.get("unarmed_no_weapon")) == expected


def test_unarmed_loot_only_highlights_available_container_items_until_transferred():
    menu = {
        "kind": "container", "showing": "container",
        "options": [
            {"i": 0, "category": "Weapons", "stats": {"condition": 100}},
            {"i": 1, "category": "Misc"},
            {"i": 2, "category": "Weapons", "stats": {"condition": 0}},
        ],
    }

    def sample(items, showing="container", complete=True):
        view = {"mode": "menu", "menu": {**menu, "showing": showing}}
        source = {"items": items, "items_complete": complete}
        belongings.annotate_unarmed(view, source, lambda _, fid: fid)
        return {key: value for key, value in view.items() if key.startswith("unarmed")}

    assert sample([]) == {"unarmed_loot_options": [0]}
    assert not sample([], complete=False)
    assert not sample([], showing="inventory")
    assert not sample([], showing=None)
    shop = {"mode": "menu", "menu": {**menu, "barter": {"your_gold": 10}}}
    belongings.annotate_unarmed(shop, dict(items_complete=True, items=[]), lambda *_: None)
    assert "unarmed_loot_options" not in shop
    transfer = dict(ft=33, count=1, id="00001234", equipped=False)
    assert sample([transfer]) == {"unarmed_carrying": ["00001234"]}
    assert not sample([{**transfer, "equipped": True}])


def test_the_open_inventory_points_at_the_potion_to_drink():
    # AI-305: Haiku v17cc closed the inventory eight times; the Sorcery potion was below the rows shown.
    effect = dict(effect="Restore Magicka", code="RESP", magnitude=50, duration=0,
                  range="self", hostile=False, detrimental=False)
    source = dict(max_mp=78, max_hp=134, items_complete=True, items=[dict(ft=40, id="00000041", count=2)])
    catalog = SimpleNamespace(describe=lambda _: dict(kind="potion", name="Weak Potion of Sorcery",
                                                      effects=[effect]))
    menu = dict(kind="inventory", options=[
        dict(i=0, label="Potion of Speed"), dict(i=1, label="All items tab"),
        dict(i=2, label="Scroll down", detail="More below · Weak Potion of Sorcery, Ingredients"),
    ])
    belongings.point_to_remedies(menu, dict(hp=57, mp=4.5), source, catalog)
    assert menu["drink_now"][0]["choose_option"] == 2 and "Scroll down" in menu["drink_now"][0]["how"]
    menu["options"].insert(0, dict(i=3, label="Weak Potion of Sorcery"))
    belongings.point_to_remedies(menu, dict(hp=57, mp=4.5), source, catalog)
    assert menu["drink_now"][0]["choose_option"] == 3
    calm = dict(kind="inventory", options=list(menu["options"]))
    belongings.point_to_remedies(calm, dict(hp=134, mp=70), source, catalog)
    assert "drink_now" not in calm
