"""AI-364. Stash decisions require a real container, both sides of a transfer and a save-local clock."""

import json
import struct
from types import SimpleNamespace

import pytest

from vibqa.play import apparel, stash, v3
from vibqa.play import protocol as P

CELL = "00000849"
ELSEWHERE = "00000850"
REF = "00009E2E"
BASE = "00159825"
GUILD = "00022296"
PROBE = "0003365D"
BLADE = "00000D81"
SELECT = {"type": "menu_select", "option": 0}
CLICK = {"type": "skill_step", "kind": "click"}


def test_index_reads_cont_flag_cell_ownership_and_rank(tmp_path):
    def sub(tag, data):
        return struct.pack("<4sH", tag, len(data)) + data

    def u(value):
        return struct.pack("<I", value)

    def rec(tag, fid, data, flags=0):
        return struct.pack("<4sIII4x", tag, len(data), flags, fid) + data

    def group(label, kind, data):
        return struct.pack("<4sI4sI4x", b"GRUP", 20 + len(data), label, kind) + data

    def placed(i, base, extra=b"", flags=0):
        return rec(b"REFR", i, sub(b"NAME", u(base)) + extra, flags)

    data = group(
        b"CONT",
        0,
        rec(b"CONT", 1, sub(b"DATA", bytes(5))) + rec(b"CONT", 2, sub(b"DATA", b"\x02" + bytes(4))),
    )
    refs = b"".join(
        [
            placed(101, 1),
            placed(102, 2),
            placed(103, 1, sub(b"XOWN", u(0x1234))),
            placed(104, 1, sub(b"XGLB", u(3))),
            placed(105, 1, flags=0x800),
            placed(106, 1, sub(b"XRNK", u(2))),
            placed(107, 1, sub(b"XLOC", bytes(12))),
        ]
    )
    data += group(
        b"CELL",
        0,
        rec(b"CELL", 22, sub(b"XOWN", u(int(GUILD, 16))) + sub(b"XRNK", u(1)))
        + group(u(22), 6, group(u(22), 9, refs)),
    )
    master = tmp_path / "Data" / "Oblivion.esm"
    master.parent.mkdir()
    master.write_bytes(rec(b"TES4", 0, b"") + data)
    session = SimpleNamespace(cfg=SimpleNamespace(game_dir=tmp_path), saved_stats={})
    assert not stash.allowed(session, 101)
    session.saved_stats = {"faction_ranks": {GUILD: 1, "00001234": 9}}
    assert stash.allowed(session, 101)
    assert not any(stash.allowed(session, i) for i in range(102, 108))
    session.saved_stats["faction_ranks"][GUILD] = 2
    assert stash.allowed(session, 106)
    assert not stash.allowed(session, "FF000065")


@pytest.fixture
def s(monkeypatch):
    session = SimpleNamespace(
        goal={"success": {"ready": True}},
        cur=game(),
        magic=None,
        apparel=apparel.Catalog({}),
        _stash_places={REF: stash.Place(BASE, CELL, None, 0, "Sack")},
        name_of=lambda ref, base: {PROBE: "Apple", BLADE: "Iron War Axe"}.get(base),
        world=SimpleNamespace(location_label=lambda cell, pos: "Near North Country Stables"),
    )
    monkeypatch.setattr(stash, "_menu", lambda session, o: o["view"])
    stash.restore(session)
    return session


def game(hour=8, cell=CELL):
    return dict(
        mode=1,
        cell_id=cell,
        game_hour=hour,
        valid={"target": True},
        pos=[1, 2, 3],
        target=dict(form_type=23, ref=REF, base=BASE),
        crime_warning=False,
    )


def menu(side="container", label=None, carried=(), count=1, price=1, control="row", hour=8):
    items = [dict(id=fid, ft=25 if fid == PROBE else 33, count=n, equipped=False) for fid, n in carried]
    tiles = [dict(i=i, n=f"cont_p{i}_tab", v=1, tg=1) for i in range(2, 6)]
    tiles.append(dict(i=9, n=control, v=1, tg=1))
    options = []
    if label:
        row = dict(i=0, label=label, _tile=9, _px=[100, 120])
        if control == "row":
            row["stats"] = dict(value=price, count=count)
            tiles.append(dict(i=10, n="cont_item_name", s=label, v=1))
        options.append(row)
    view = dict(kind="container", showing=side, options=options)
    return dict(
        mode=2,
        top_menu=1008,
        cell_id=CELL,
        game_hour=hour,
        menu_tiles=tiles,
        menu_tiles_ok=True,
        cursor=[90, 120],
        view=view,
        possessions=dict(items=items, items_complete=True),
        delivered=dict(key_down=1, btn_down=1, btn_up=1, mouse_dx=10, mouse_dy=0),
    )


def open_sack(s, inside=None, before=None):
    stash.observe(s, before or game(), inside or menu(), {"type": "activate"})


def apple():
    return menu("inventory", "Apple", [(PROBE, 1)])


def deposit(s):
    start = menu()
    open_sack(s, start)
    pack = apple()
    stash.observe(s, start, pack, CLICK)
    stash.check_action(s, pack, {}, SELECT)
    stash.observe(s, pack, menu("inventory"), CLICK)
    assert stash.checkpoint(s)["containers"][REF]["state"] == "trusted"


def away(s, hours):
    stash.observe(s, game(0), game(0, ELSEWHERE), {})
    for h in range(hours):
        stash.observe(s, game(h % 24, ELSEWHERE), game((h + 1) % 24, ELSEWHERE), {})
    stash.observe(s, game(hours % 24, ELSEWHERE), game((hours + 1) % 24), {})


def entry(s):
    return stash.checkpoint(s)["containers"][REF]


def test_a_first_deposit_needs_no_trial_and_a_running_one_ends(s):
    # Six containers were tested in all recorded games, and the game data was right about each of them.
    deposit(s)
    assert entry(s)["state"] == "trusted" and entry(s)["items"][PROBE]["count"] == 1
    old = stash.checkpoint(s)
    old["containers"][REF].update(state="testing", probe=PROBE, away=3.0, started=1.0)
    old["containers"]["000000CA"] = dict(old["containers"][REF], state="lost", missing="Apple")
    stash.restore(s, {"stash": old})
    assert entry(s)["state"] == "trusted" and not entry(s).keys() & {"probe", "away", "started"}
    assert stash.checkpoint(s)["containers"]["000000CA"]["state"] == "lost"


def test_the_clock_counts_game_hours(s):
    # The campaign clock of this ledger also tells when a place was last looted.
    deposit(s)
    away(s, 73)
    assert stash.checkpoint(s)["hours"] == 74


def test_partial_list_cannot_prove_loss(s):
    deposit(s)
    for label in [None, "Apple"]:
        partial = menu(label=label)
        partial["menu_tiles_ok"] = False
        open_sack(s, partial)
        assert entry(s)["state"] == "trusted"
    open_sack(s, menu())
    assert entry(s)["state"] == "lost"
    with pytest.raises(P.ActionError):
        stash.check_action(s, apple(), {}, SELECT)


def test_only_a_confirmed_inventory_change_is_recorded(s):
    open_sack(s)
    stash.observe(s, apple(), apple(), CLICK)
    assert not stash.checkpoint(s)["containers"]
    for field, value in [("btn_up", 0), ("mouse_dx", 100)]:
        after = menu("inventory")
        after["delivered"][field] = value
        stash.observe(s, apple(), after, CLICK)
    partial = menu("inventory")
    partial["possessions"]["items_complete"] = False
    stash.observe(s, apple(), partial, CLICK)
    assert not stash.checkpoint(s)["containers"]


@pytest.mark.parametrize(
    "case", ["corpse", "stolen", "invalid", "different", "no_key", "reset", "wrong_cell"]
)
def test_disallow_unsafe_openings(s, case):
    before, inside = game(), menu()
    if case == "corpse":
        before["target"]["form_type"] = 35
    if case == "stolen":
        before["crime_warning"] = True
    if case == "invalid":
        before["valid"]["target"] = False
    if case == "different":
        before["target"]["base"] = "00111111"
    if case == "no_key":
        inside["delivered"]["key_down"] = 0
    if case == "reset":
        before["target"]["ref"] = "00025808"
    if case == "wrong_cell":
        inside["cell_id"] = ELSEWHERE
    open_sack(s, inside, before)
    with pytest.raises(P.ActionError):
        stash.check_action(s, apple(), {}, SELECT)


def test_controls_are_not_names_and_barter_is_independent(s):
    item = menu("inventory", "Exit", [(BLADE, 1)], price=350)
    with pytest.raises(P.ActionError):
        stash.check_action(s, item, {}, SELECT)
    exit_menu = menu("inventory", "Exit", control="cont_button_exit")
    stash.check_action(s, exit_menu, {}, SELECT)
    item["view"]["barter"] = {"your_gold": 100}
    stash.check_action(s, item, {}, SELECT)
    stash.check_action(s, apple(), {}, {"action": None})
    stash.check_action(s, menu(label="Iron War Axe"), {}, SELECT)


@pytest.mark.parametrize("clicked", [0, 1])
def test_trusted_split_condition_rows_use_the_observed_form_delta(s, clicked):
    # nat_01_t t1700 and t1705: the pack grouped two copies by form ID, the menu split them by wear.
    deposit(s)
    pack = menu("inventory", "Iron War Axe", [(BLADE, 2)])
    rows = pack["view"]["options"]
    rows.append(dict(rows[0], i=1, _tile=11, _px=[100, 150]))
    one = menu("inventory", "Iron War Axe", [(BLADE, 1)])
    one["delivered"]["mouse_dy"] = 30 * clicked
    stash.observe(s, pack, one, CLICK)
    assert entry(s)["items"][BLADE]["count"] == 1
    stash.observe(s, one, menu("inventory"), CLICK)
    assert entry(s)["items"][BLADE]["count"] == 2

    split = menu(label="Iron War Axe")
    split["view"]["options"].append(dict(rows[1]))
    remaining = menu(label="Iron War Axe", carried=[(BLADE, 1)])
    remaining["menu_tiles_ok"] = False  # partial view, probe below the fold
    stash.observe(s, split, remaining, CLICK)
    assert entry(s)["items"][BLADE]["count"] == 1


@pytest.mark.parametrize("case", ["ambiguous_click", "wrong_label", "two_changes", "incomplete"])
def test_split_rows_still_require_one_matching_click_and_delta(s, case):
    deposit(s)
    pack = menu("inventory", "Iron War Axe", [(BLADE, 2)])
    rows = pack["view"]["options"]
    rows.append(dict(rows[0], i=1, _tile=11, _px=[100, 150]))
    after = menu("inventory", carried=[(BLADE, 1)])
    if case == "ambiguous_click":
        rows[1]["_px"] = rows[0]["_px"]
    elif case == "wrong_label":
        rows[0]["label"] = "Apple"
    elif case == "two_changes":
        after["possessions"]["items"].append(dict(id=PROBE, count=1, ft=25))
    elif case == "incomplete":
        after["possessions"]["items_complete"] = False
    before = stash.checkpoint(s)["containers"]
    stash.observe(s, pack, after, CLICK)
    assert stash.checkpoint(s)["containers"] == before


def test_checkpoint_fork_excludes_future_and_does_not_alias(s):
    deposit(s)
    ancestor = json.loads(json.dumps({"stash": stash.checkpoint(s)}))
    away(s, 73)
    open_sack(s, menu(label="Apple"))
    blade = menu("inventory", "Iron War Axe", [(BLADE, 1)], price=100)
    s.cur = blade
    stash.check_action(s, blade, {}, SELECT)
    stash.observe(s, blade, menu("inventory"), CLICK)
    assert entry(s)["items"][BLADE]["count"] == 1
    saved = stash.checkpoint(s)
    stash.restore(s, ancestor)
    assert BLADE not in entry(s)["items"] and PROBE in entry(s)["items"]
    assert not s._stash_open
    stash.restore(s, {"stash": saved})
    contents = menu(label="Iron War Axe")
    contents["menu_tiles_ok"] = False
    open_sack(s, contents)
    stash.observe(s, contents, menu(label="Apple", carried=[(BLADE, 1)]), CLICK)
    assert BLADE not in entry(s)["items"]
    stash.restore(s, {})
    assert not stash.checkpoint(s)["containers"]


def quantity(count, control="quantity_button_okay", **kwargs):
    obs = menu("inventory", "Ok", control=control, **kwargs)
    obs["top_menu"] = 1016
    obs["view"].update(kind="quantity", text=[str(count)])
    return obs


@pytest.mark.parametrize("case", ["weapon", "clipped", "shield", "quantity", "activate", "alias"])
def test_manual_deposits_keep_the_same_gear_as_the_stash_skill(s, case):
    # nat_01_t t1708 and t1712 stored the best light shield and the last practice weapon by hand.
    deposit(s)
    shield = "00047AC8"
    names = {BLADE: "Iron War Axe", shield: "Rough Leather Shield", PROBE: "Apple"}
    s.name_of = lambda ref, fid: names.get(fid)
    s.apparel = apparel.Catalog(
        {shield: apparel.Piece(names[shield], 8192, 3, 2, False)},
        {BLADE: apparel.Weapon(names[BLADE], "Blunt", False, 8, 1, 100, 10, False)},
    )
    bag = [(BLADE, 5), (shield, 1), (PROBE, 2)]
    s.cur = menu("inventory", names[shield if case == "shield" else BLADE], bag)
    if case == "alias":
        names[BLADE] = "Practice axe"  # goal names can override the ESM inventory label
    if case == "clipped":
        s.cur["view"]["options"][0]["_clipped"] = True
    if case == "quantity":
        dialog = quantity(2, carried=bag)
        stash.observe(s, s.cur, dialog, CLICK)
        s.cur = dialog
    with pytest.raises(P.ActionError):
        stash.check_action(s, s.cur, {}, {"type": "activate"} if case == "activate" else SELECT)
    if case in ("weapon", "shield"):  # before Kvatch the gear for training stays there (onward_try_022)
        s._packing = True
        stash.check_action(s, s.cur, {}, SELECT)
        s.cur["possessions"]["items"][case == "shield"]["equipped"] = True
        with pytest.raises(P.ActionError):
            stash.check_action(s, s.cur, {}, SELECT)
        s._packing = False
    if case == "quantity":
        s.cur = quantity(2, "quantity_button_cancel", carried=bag)
        stash.check_action(s, s.cur, {}, SELECT)
    for page in (
        menu("inventory", "Apple", bag),
        menu("inventory", "Exit", bag, control="cont_button_exit"),
        menu("container", names[BLADE], bag),
    ):
        s.cur = page
        stash.check_action(s, page, {}, SELECT)


def test_stack_dialog_requires_safe_origin_and_correct_confirmation(s):
    pack = menu("inventory", "Iron War Axe", [(BLADE, 5)], count=5, price=100)
    qty = quantity(2, carried=[(BLADE, 5)])
    stash.observe(s, pack, qty, CLICK)
    with pytest.raises(P.ActionError):
        stash.check_action(s, qty, {}, SELECT)
    stash.check_action(s, quantity(2, "quantity_button_cancel"), {}, SELECT)
    s._stash_pending = None
    deposit(s)
    for answer in (
        quantity(2, "quantity_button_cancel", carried=[(BLADE, 5)]),
        quantity(3, carried=[(BLADE, 5)]),
        qty,
    ):
        stash.observe(s, pack, answer, CLICK)
        assert BLADE not in entry(s)["items"]
        stash.observe(s, answer, menu("inventory", carried=[(BLADE, 3)]), CLICK)
    assert entry(s)["items"][BLADE]["count"] == 2


def test_summary_tracks_missing_supplies_and_offers_real_action(s):
    deposit(s)
    s.cur = o = game()
    s.apparel.weapons.pop(BLADE, None)
    s.apparel.by_id[BLADE] = apparel.Piece("Spare robe", 12, 0, 5, False)
    s.name_of = lambda ref, base: {PROBE: "Apple", BLADE: "Spare robe"}.get(base)
    o["possessions"] = dict(
        items=[dict(id=BLADE, count=2, equipped=False)],
        items_complete=True, carry_weight=180, carry_capacity=250
    )
    out = stash.summary(s, o)
    assert "Spare robe (10 weight)" in out["visit"]
    assert out["containers"][REF]["missing_from_pack"] == ["Apple"]
    assert out["action"] == {"type": "stash", "direction": "deposit"}
    stash.observe(s, menu(), game(), {})
    o["target"] = None
    assert stash.summary(s, o)["action"] == {"type": "survey", "query": "North Country Stables"}
    o["possessions"]["carry_weight"] = 140
    assert "action" not in stash.summary(s, o)


@pytest.mark.parametrize("case", ["practice", "worn", "light", "incomplete"])
def test_a_trusted_stash_needs_actual_spare_gear_for_a_trip(s, case):
    deposit(s)
    s.cur = game()
    s.apparel.weapons.pop(BLADE, None)
    s.apparel.by_id[BLADE] = apparel.Piece("Spare", 16, 2 if case == "practice" else 0,
                                          9.9 if case == "light" else 11, False)
    s.cur["possessions"] = dict(
        items=[dict(id=BLADE, count=1, equipped=case == "worn")],
        items_complete=case != "incomplete", carry_weight=220.7, carry_capacity=250,
    )
    saved = stash.checkpoint(s)
    out = stash.summary(s, s.cur)
    assert "visit" not in out and "action" not in out
    assert "transfer" in out and out["containers"][REF]["state"] == "trusted"
    assert stash.checkpoint(s) == saved


def test_gear_for_sale_is_not_a_reason_to_go_to_the_storage(s):
    # In storage it would need another trip before anybody could buy it.
    from vibqa.play import market

    deposit(s)
    s.cur = o = game()
    s.apparel.weapons.pop(BLADE, None)
    s.apparel.by_id[BLADE] = apparel.Piece("Spare robe", 12, 0, 12, False)
    o["possessions"] = dict(items=[dict(id=BLADE, count=1, equipped=False, ft=22)], items_complete=True,
                            carry_weight=230, carry_capacity=250)
    s.name_of = lambda ref, base: "Spare robe"
    assert "Store spare gear" in stash.summary(s, o)["visit"]
    s.commerce = {BLADE: {"base_value": 9, "weight": 12.0}}
    assert "Spare robe" in market.unused(s) and market.spare(s) and not market.to_store(s)
    assert "visit" not in stash.summary(s, o)


def _stored_robe(s):
    deposit(s)
    robe = "000478A5"
    s.apparel.by_id[robe] = apparel.Piece("Robe of Glib Tongues", 12, 0, 1, True)
    s.bonus_gear = {robe: [dict(effect="Fortify Skill", skill="Mercantile", magnitude=8)]}
    s._stash["containers"][REF]["items"][robe] = dict(name="Stored robe", count=1, hour=75)
    return robe


def test_stored_bonuses_are_advice_only_and_keep_the_observed_receipt(s):
    robe = _stored_robe(s)
    saved = stash.checkpoint(s)
    obs = dict(game(), possessions=dict(items=[], items_complete=True))
    box = stash.summary(s, obs)["containers"][REF]
    assert box["items"][robe] == dict(
        name="Stored robe", count=1, hour=75, gives=["Fortify Mercantile 8"], wear="before you buy or sell"
    )
    assert box["missing_from_pack"] == ["Apple", "Stored robe"]
    assert "gives" not in box["items"][PROBE]
    assert stash.checkpoint(s) == saved


@pytest.mark.parametrize("case", ["lost", "no_permission", "harmful", "unknown"])
def test_no_wear_advice_for_unavailable_or_unsafe_gear(s, case):
    robe = _stored_robe(s)
    if case == "unknown":
        del s.bonus_gear
    if case == "harmful":
        s.bonus_gear[robe][0]["detrimental"] = True
    if case == "lost":
        s._stash["containers"][REF]["state"] = "lost"
    if case == "no_permission":
        s._stash_places.clear()
    item = stash.summary(s, game())["containers"][REF]["items"][robe]
    assert item == entry(s)["items"][robe]
    assert "wear" not in item


def test_take_all_directly_to_game_credits_only_received_stacks(s):
    deposit(s)
    inside = menu(label="Apple")
    open_sack(s, inside)
    inside["view"]["options"].append(dict(i=1, label="Take All", _tile=15, _px=[220, 120]))
    inside["menu_tiles"].append(dict(i=15, n="cont_button_take_all", v=1, tg=1))
    received = game()
    received.update(delivered=dict(btn_down=1, btn_up=1, mouse_dx=130, mouse_dy=0))
    received["possessions"] = dict(items=[dict(id=PROBE, count=1)], items_complete=True)
    # A closing menu alone and an incomplete inventory both fail to prove a withdrawal.
    for field in ("delivered", "possessions"):
        open_sack(s, inside)
        stash.observe(s, inside, {**received, field: {}}, CLICK)
        assert entry(s)["items"][PROBE]["count"] == 1
    open_sack(s, inside)
    stash.observe(s, inside, received, CLICK)
    assert entry(s)["items"] == {}
    assert entry(s)["state"] == "trusted"


def test_a_first_storage_is_a_disclosed_matching_sack_nearby(s):
    view = {"nearby": [{"ref": REF}]}
    o = game()
    o["target"] = None
    s.apparel.weapons.pop(BLADE, None)
    s.apparel.by_id[BLADE] = apparel.Piece("Spare robe", 12, 0, 12, False)
    o["possessions"] = dict(items=[dict(id=BLADE, count=1, equipped=False)], items_complete=True,
                            carry_weight=170, carry_capacity=250)
    o["nearby"] = [dict(ref=REF, ft=23, pos=[35, 20, 30], base=BASE)]
    s.cur = o
    assert not stash.summary(s, o, {"nearby": []})
    assert stash.summary(s, o, view)["action"] == {"type": "go_to", "ref": REF}
    assert not stash.checkpoint(s)["containers"]
    for change in [dict(destroyed=1), dict(base="00000003")]:
        assert not stash.summary(s, {**o, "nearby": [{**o["nearby"][0], **change}]}, view)
    assert not stash.summary(s, {**o, "cell_id": ELSEWHERE}, view)
    assert not stash.summary(s, {**o, "target": game()["target"], "crime_warning": True}, view)


def simulate(s, monkeypatch, screens):
    """Replay the physical menu and inventory observations that a transfer would produce."""
    from vibqa.play import skills

    s.cur = game()
    s.seq = 0
    pending = iter(screens)

    def step(tf, kind):
        before = s.cur
        expected, after = next(pending)
        assert kind == expected
        stash.observe(s, before, after, dict(type="skill_step", kind=kind))
        s.cur = after
        s.seq += 1
        return after

    def click(session, index):
        assert index == 0
        step(None, "click")
        return dict(steps=1, frames=6, outcome="clicked")

    s.step = step
    monkeypatch.setattr(skills, "menu_select", click)


def inv_button():
    return menu("container", "Show your inventory", control="cont_icon_inv_off")


def test_one_action_stores_all_spare_gear(s, monkeypatch):
    # nat_01_f m26 validated a stash action but fell through to the physical input compiler. life_01_016
    # m25-m29 took five decisions to put one pair of gauntlets into a sack.
    from vibqa.play.session import PlaySession

    robe = "000478A5"
    names = {BLADE: "Iron War Axe", robe: "Heavy robe", PROBE: "Apple"}
    s.name_of = lambda ref, fid: names.get(fid)
    s.apparel = apparel.Catalog({robe: apparel.Piece("Heavy robe", 12, 0, 12, False)},
                                {BLADE: apparel.Weapon("Iron War Axe", "Blunt", False, 8, 1, 100, 10, False)})
    player = PlaySession.__new__(PlaySession)
    vars(player).update(vars(s))
    player.new_game, player._progress_event = True, None
    bag = [(robe, 1), (BLADE, 1), (PROBE, 4)]
    pack = menu("inventory", "Heavy robe", bag)
    simulate(player, monkeypatch, [
        ("stash_open", {**inv_button(), "possessions": pack["possessions"]}),
        ("click", pack),
        ("click", menu("inventory", "Apple", bag[1:])),
        ("loot_close", game()),
    ])
    reply = {"action": {"type": "stash", "direction": "deposit"}, "note": "Store what is spare"}
    done = player._skill_for(v3.validate_reply_v3(reply, clean=True)["action"])()
    # The only weapon is for practice, and food is no gear.
    assert done["outcome"] == "deposited" and done["stored"] == {"Heavy robe": 1}
    assert done["steps"] == 4 and player.cur["mode"] == 1 and player._progress_event
    assert stash.checkpoint(player)["containers"][REF]["items"][robe]["count"] == 1
    part = {**inv_button(), "menu_tiles_ok": False}
    simulate(player, monkeypatch, [("stash_open", part), ("loot_close", game())])
    again = player._skill_for(reply["action"])()
    assert again["outcome"] == "nothing_to_store" and "merchant" in again["hint"]
    monkeypatch.setattr("vibqa.play.market.advice", lambda session: "To sell: 2 Chainmail Cuirass.")
    simulate(player, monkeypatch, [("stash_open", part), ("loot_close", game())])
    assert "Nothing that belongs here is left in your pack. To sell: 2 Chainmail" in (
        player._skill_for(reply["action"])()["hint"])


def test_stash_refuses_before_opening_without_preparation_observation(s, monkeypatch):
    simulate(s, monkeypatch, [])
    s.goal = {}
    assert stash.transfer(s, dict(type="stash", direction="deposit"))["outcome"] == "refused"
    assert not stash.checkpoint(s)["containers"]


def test_single_action_never_opens_unsafe_or_locked_container(s, monkeypatch):
    simulate(s, monkeypatch, [])
    for edits in [
        dict(crime_warning=True),
        dict(crime_warning=None),
        dict(mode=2),
        dict(hud=["Very Easy"]),
        dict(target=None),
        dict(cell_id=ELSEWHERE),
        dict(fade_lock=True),
    ]:
        s.cur = {**game(), **edits}
        assert stash.transfer(s, dict(direction="deposit"))["outcome"] == "refused"
    assert s.seq == 0


def test_trusted_stack_round_trip_and_slider(s, monkeypatch):
    from vibqa.play import skills

    deposit(s)
    pack = menu("inventory", "Iron War Axe", [(BLADE, 5)], count=5, price=100)
    answer = quantity(2, carried=[(BLADE, 5)])
    after = menu("inventory", "Iron War Axe", [(BLADE, 3)], count=3, price=100)
    inside = inv_button()
    inside["menu_tiles_ok"] = False
    simulate(
        s,
        monkeypatch,
        [
            ("stash_open", inside),
            ("click", pack),
            ("click", answer),
            ("click", after),
            ("loot_close", game()),
        ],
    )
    monkeypatch.setattr(skills, "set_quantity", lambda session, count: dict(outcome="set", frames=0, steps=0))
    done = stash.transfer(s, dict(direction="deposit", item=BLADE, count=2))
    assert done["outcome"] == "deposited" and done["count"] == 2
    assert entry(s)["items"][BLADE]["count"] == 2
    both = menu(label="Iron War Axe", count=2)
    both["menu_tiles_ok"] = False
    one = menu(label="Iron War Axe", count=1, carried=[(BLADE, 1)])
    one["menu_tiles_ok"] = False
    simulate(
        s,
        monkeypatch,
        [
            ("stash_open", both),
            ("click", one),
            ("click", menu(label="Apple", carried=[(BLADE, 2)])),
            ("loot_close", game()),
        ],
    )
    done = stash.transfer(s, dict(direction="withdraw", item=BLADE, count=2))
    assert done["outcome"] == "withdrawn" and done["count"] == 2
    assert BLADE not in entry(s)["items"]


def test_nothing_is_stored_where_things_got_lost(s, monkeypatch):
    deposit(s)
    open_sack(s, menu())  # the whole list, and no apple in it
    simulate(s, monkeypatch, [("stash_open", inv_button()), ("loot_close", game())])
    done = stash.transfer(s, dict(direction="deposit", item=BLADE))
    assert done["outcome"] == "refused" and "Apple is gone" in done["hint"]


@pytest.mark.parametrize("case", [
    "exact", "reversed", "both", "legacy", "mismatch", "missing", "another_id",
    "last_mismatch", "last_missing",
])
def test_withdraw_split_gear_requires_matching_receipts(s, monkeypatch, case):
    # nat_01_y m47. Two Club rows, condition 100 and 25. Older saves only recorded one deposit.
    deposit(s)
    for n, condition in [(2, 25), (1, 100)]:
        before = menu("inventory", "Iron War Axe", [(BLADE, n)])
        before["view"]["options"][0]["stats"]["condition"] = condition
        stash.observe(s, before, menu("inventory", carried=[(BLADE, n - 1)] if n > 1 else []), CLICK)
    node = json.loads(json.dumps({"stash": stash.checkpoint(s)}))
    items = node["stash"]["containers"][REF]["items"]
    if case == "legacy":
        items[BLADE] = dict(name="Iron War Axe", count=1)
    if case == "another_id":
        items["00001234"] = dict(name="Iron War Axe", count=1)
    stash.restore(s, node)
    inside = menu(label="Iron War Axe")
    inside["menu_tiles_ok"] = False
    rows = inside["view"]["options"]
    rows[0]["stats"]["condition"] = 100
    rows.append(dict(rows[0], i=1, _tile=11, _px=[100, 150], stats={"condition": 25}))
    if case == "reversed":
        rows.reverse()  # the click must still target option 0
    if case == "mismatch":
        rows[1]["stats"]["condition"] = 50
    if case == "missing":
        rows[1]["stats"].pop("condition")
        rows[1]["stats"]["weight"] = 10
    screens = [("stash_open", inside)]
    take_two = case in ("both", "last_mismatch", "last_missing")
    if case in ("exact", "reversed") or take_two:
        one = menu(label="Iron War Axe", carried=[(BLADE, 1)])
        one["menu_tiles_ok"] = False
        stats = one["view"]["options"][0]["stats"]
        if case == "last_missing":
            stats["weight"] = 10
        else:
            stats["condition"] = 50 if case == "last_mismatch" else 25
        screens.append(("click", one))
        if case == "both":
            screens.append(("click", menu(label="Apple", carried=[(BLADE, 2)])))
        if not case.startswith("last_"):
            screens.append(("loot_close", game()))
    simulate(s, monkeypatch, screens)
    done = stash.transfer(s, dict(direction="withdraw", item=BLADE, count=2 if take_two else 1))
    if case.startswith("last_"):
        assert done["outcome"] == "ambiguous" and done["menu_open"] and done["count"] == 1
        assert done["steps"] == 2 and entry(s)["items"][BLADE]["conditions"] == {"25": 1}
    elif case == "both":
        assert done["outcome"] == "withdrawn" and done["count"] == 2
        assert BLADE not in entry(s)["items"]
    elif case in ("exact", "reversed"):
        assert done["outcome"] == "withdrawn" and done["count"] == 1
        assert entry(s)["items"][BLADE]["count"] == 1
        assert entry(s)["items"][BLADE]["conditions"] == {"25": 1}
    else:
        assert done["outcome"] == "ambiguous" and done["menu_open"] and done["count"] == 0
        assert done["steps"] == 1 and "Exit" in done["hint"]
        assert entry(s)["items"] == items


@pytest.mark.parametrize("condition", [25, 50, None])
def test_withdraw_resumed_last_copy_checks_the_saved_condition(s, monkeypatch, condition):
    deposit(s)
    # A new action after taking the better copy still has the remaining receipt.
    saved = stash.checkpoint(s)
    saved["containers"][REF]["items"][BLADE] = dict(name="Iron War Axe", count=1, conditions={"25": 1})
    stash.restore(s, {"stash": saved})
    inside = menu(label="Iron War Axe")
    inside["menu_tiles_ok"] = False
    stats = inside["view"]["options"][0]["stats"]
    stats["weight"] = 10
    if condition is not None:
        stats["condition"] = condition
    screens = [("stash_open", inside)]
    if condition == 25:
        screens.extend([("click", menu(label="Apple", carried=[(BLADE, 1)])), ("loot_close", game())])
    simulate(s, monkeypatch, screens)
    done = stash.transfer(s, dict(direction="withdraw", item=BLADE))
    if condition == 25:
        assert done["outcome"] == "withdrawn" and BLADE not in entry(s)["items"]
    else:
        assert done["outcome"] == "ambiguous" and done["steps"] == 1 and done["menu_open"]
        assert entry(s)["items"][BLADE]["conditions"] == {"25": 1}


def test_trusted_deposit_does_not_mix_with_unrecorded_stock(s, monkeypatch):
    deposit(s)
    inside = inv_button()
    inside["view"]["options"].extend(
        [
            dict(i=1, label="Apple", stats={"count": 1}),
            dict(i=2, label="Iron War Axe", stats={"count": 1}),
        ]
    )
    inside["menu_tiles_ok"] = False
    simulate(s, monkeypatch, [("stash_open", inside), ("loot_close", game())])
    assert "transfer" in stash.summary(s, s.cur)
    result = stash.transfer(s, dict(direction="deposit", item=BLADE))
    assert result["outcome"] == "refused" and BLADE not in entry(s)["items"]


def test_wrong_quantity_is_never_confirmed(s, monkeypatch):
    from vibqa.play import skills

    deposit(s)
    inside = inv_button()
    inside["menu_tiles_ok"] = False
    pack = menu("inventory", "Iron War Axe", [(BLADE, 5)], count=5, price=100)
    simulate(
        s,
        monkeypatch,
        [
            ("stash_open", inside),
            ("click", pack),
            ("click", quantity(4, carried=[(BLADE, 5)])),
            ("loot_close", game()),
        ],
    )
    monkeypatch.setattr(skills, "set_quantity", lambda session, count: dict(outcome="set", frames=0, steps=0))
    result = stash.transfer(s, dict(direction="deposit", item=BLADE, count=2))
    assert result["outcome"] == "unconfirmed" and result["count"] == 0
    assert BLADE not in entry(s)["items"]


def test_authored_activation_and_same_position_second_click(s):
    pack = apple()
    pack["cursor"] = [101, 120]
    after = menu("inventory")
    after["delivered"]["mouse_dx"] = 2
    stash.observe(s, game(), menu(), dict(type="skill_step", kind="attack"))
    assert not s._stash_open
    stash.observe(s, game(), menu(), dict(type="skill_step", kind="loot_open"))
    stash.observe(s, pack, after, CLICK)
    assert entry(s)["items"][PROBE]["count"] == 1


def test_stash_action_is_offered_and_accepted(s):
    s.apparel.weapons.pop(BLADE, None)
    s.apparel.by_id[BLADE] = apparel.Piece("Spare robe", 12, 0, 12, False)
    obs = s.cur = game()
    obs["possessions"] = dict(items_complete=True, items=[dict(id=BLADE, count=1, equipped=False)],
                              carry_capacity=200, carry_weight=155)
    action = stash.summary(s, obs)["action"]
    assert action == dict(type="stash", direction="deposit")
    props = v3.reply_schema_v3(clean=True)["properties"]["action"]["properties"]
    assert "stash" in props["type"]["enum"]
    assert "stash" not in v3.ACTION_TYPES_V3
    assert v3.validate_reply_v3(dict(action=action, note="Try"), clean=True)["action"] == action
    for direction in ("deposit", "withdraw"):
        move = dict(type="stash", direction=direction, item=BLADE.lower(), count=2)
        result = v3.validate_reply_v3(dict(action=move, note="Transfer"), clean=True)
        assert result["action"] == {**move, "item": BLADE}
        with pytest.raises(P.ActionError):
            v3.validate_reply_v3(dict(action=move, note="Transfer"), clean=True, menu_kind="container")


@pytest.mark.parametrize(
    "fields",
    [
        {},
        dict(direction="test"),
        dict(direction="put"),
        dict(direction="withdraw"),
        dict(direction="deposit", item="00000000"),
        dict(direction="deposit", item="axe"),
        dict(direction="withdraw", item=PROBE, count=False),
        dict(direction="deposit", item=BLADE, count=-1),
    ],
)
def test_stash_reply_rejects_bad_transfers(fields):
    with pytest.raises(P.ActionError):
        v3.validate_reply_v3(dict(action=dict(type="stash", **fields), note="Try"), clean=True)


def test_the_last_step_packs_ingredients_until_there_is_room(s, monkeypatch):
    # nat_01_zzx: 44 weight of herbs and 16 of alchemy tools stood between her and Kvatch, one action each.
    from vibqa.play import market, skills

    deposit(s)

    def loaded(screen, load):
        screen["possessions"].update(carry_weight=load, carry_capacity=270.0)
        return screen

    inside = loaded(inv_button(), 176.0)
    inside["menu_tiles_ok"] = False
    inside["possessions"]["items"] = menu("inventory", "Apple", [(PROBE, 90)])["possessions"]["items"]
    s.cur = loaded(menu("inventory", "Apple", [(PROBE, 90)], count=90), 176.0)
    assert market.to_pack(s) == {}  # not before everything else is ready
    s._packing = True
    assert market.to_pack(s) == {"Apple": (PROBE, 90)}
    simulate(s, monkeypatch, [
        ("stash_open", inside),
        ("click", loaded(menu("inventory", "Apple", [(PROBE, 90)], count=90), 176.0)),
        ("click", loaded(quantity(90, carried=[(PROBE, 90)]), 176.0)),
        ("click", loaded(menu("inventory"), 165.0)),
        ("loot_close", game()),
    ])
    monkeypatch.setattr(skills, "set_quantity", lambda session, count: dict(outcome="set", frames=0, steps=0))
    action = v3.validate_reply_v3({"action": {"type": "stash", "direction": "deposit"}, "note": "Pack"},
                                  clean=True)["action"]
    done = stash.transfer(s, action)
    assert done["outcome"] == "deposited" and done["stored"] == {"Apple": 90} and done["spare_weight"] == 105
    assert entry(s)["items"][PROBE]["count"] >= 90
    s._packing = False
    simulate(s, monkeypatch, [("stash_open", inv_button()), ("loot_close", game())])
    assert stash.transfer(s, action)["outcome"] == "refused"  # what was put in is gone


def test_copies_in_another_condition_are_stored_one_row_at_a_time(s, monkeypatch):
    # onward_try_024 d36: "unconfirmed, count 0" for one of two clubs, and it went on with 19 weight too much.
    deposit(s)

    def pack(*conditions):
        screen = menu("inventory", "Iron War Axe" if conditions else None,
                      [(BLADE, len(conditions))] if conditions else [])
        screen["menu_tiles_ok"] = False
        rows = screen["view"]["options"]
        for n, condition in enumerate(conditions):
            row = dict(rows[0], i=n, _px=[100, 120 + 30 * n], stats=dict(count=1, condition=condition))
            rows[n:n + 1] = [row]
        return screen

    inside = inv_button()
    inside["menu_tiles_ok"] = False
    inside["possessions"]["items"] = pack(25, 100)["possessions"]["items"]
    simulate(s, monkeypatch, [("stash_open", inside), ("click", pack(25, 100)), ("click", pack(100)),
                              ("click", pack()), ("loot_close", game())])
    done = stash.transfer(s, dict(direction="deposit", item=BLADE, count=2))
    assert (done["outcome"], done["count"]) == ("deposited", 2)
    assert entry(s)["items"][BLADE]["conditions"] == {"25": 1, "100": 1}


def test_her_storage_is_hers_in_the_quest_parts_too(s):
    # AI-417: at Kvatch's part of the career nothing was known of the sack, and the walk past it emptied it.
    from vibqa.play import loot

    deposit(s)
    node = {"stash": stash.checkpoint(s)}
    quest = SimpleNamespace(goal={"success": {"all": []}}, new_game=True, cur=game())
    assert stash.keeps(quest) and stash.keeps(s)
    stash.restore(quest, node)
    assert REF in loot._stores(quest)
    assert not stash.keeps(SimpleNamespace(goal={}, new_game=False))


def _with_spare_robe(s, **now):
    s.cur = {**game(), **now}
    s.apparel.weapons.pop(BLADE, None)
    s.apparel.by_id[BLADE] = apparel.Piece("Spare robe", 12, 0, 12, False)
    s.cur["possessions"] = dict(items=[dict(id=BLADE, count=1, equipped=False, ft=22)], items_complete=True,
                                carry_weight=100, carry_capacity=250)
    s.name_of = lambda ref, base: "Spare robe"
    return s.cur


def test_storing_is_a_way_there_and_then_the_deposit(s):
    """rt_shara_15 walked to her guild tower to store four things, and left with all of them (AI-593)."""
    deposit(s)
    stash._state(s)["containers"][REF]["place"] = "Chorrol Fighters Guild Tower"
    far = _with_spare_robe(s, cell_id=ELSEWHERE, target={})
    assert stash.next_step(s, far, {"nearby": []}) == {
        "type": "travel", "query": "Chorrol Fighters Guild Tower"}
    inside = _with_spare_robe(s, target={})
    assert stash.next_step(s, inside, {"nearby": []}) == {"type": "travel", "query": "Sack"}
    assert stash.next_step(s, inside, {"nearby": [{"ref": REF}]}) == {"type": "go_to", "ref": REF}
    assert stash.next_step(s, _with_spare_robe(s), {}) == {"type": "stash", "direction": "deposit"}


def test_storing_comes_to_nothing_without_storage_or_spare_gear(s):
    assert stash.brief(s) is None
    deposit(s)
    assert stash.next_step(s, s.cur, {}) is None
    stash._state(s)["containers"].clear()
    assert stash.next_step(s, _with_spare_robe(s), {}) is None


def test_the_planner_is_told_what_is_in_storage_and_what_would_go_in(s):
    deposit(s)
    _with_spare_robe(s)
    told = stash.brief(s)
    assert told["holds"] == ["Apple"] and told["would_go_in"] == ["Spare robe (12)"]


def test_a_staff_that_stays_is_kept_and_the_rest_may_go(s, monkeypatch):
    """batch1_neutral_112 ended here: a staff is neither in the list of weapons nor of armor (AI-902)."""
    from vibqa.play import market

    names, staff = s.name_of, "00091326"
    monkeypatch.setattr(market, "stays", lambda session: {staff})
    monkeypatch.setattr(s, "name_of", lambda ref, base: (
        "Greater Staff of Fire" if base == staff else names(ref, base)))
    open_sack(s, menu(label="Apple"))
    row = menu("inventory", "Iron War Axe", [(BLADE, 1)], price=100)
    stash.check_action(s, row, {}, SELECT)
    with pytest.raises(P.ActionError, match="Keep Greater Staff of Fire"):
        stash.check_action(s, menu("inventory", "Greater Staff of Fire", [(staff, 1)], price=100), {}, SELECT)


@pytest.fixture
def awaited(s):
    """A chest of a quest waits for the apple. It is no storage: its script empties it."""
    from vibqa.play import quest_uses

    s._stash_places = {}
    s.quest_uses = quest_uses.Uses({}, frozenset(), takers=(
        quest_uses.Taker(REF, BASE, CELL, "Chest", ((PROBE, "Apple"),)),))
    s.cur["possessions"] = apple()["possessions"]
    return s


def test_a_thing_goes_into_the_chest_that_waits_for_it(awaited, monkeypatch):
    s, step = awaited, {"type": "stash", "direction": "deposit", "item": PROBE}
    away = {**s.cur, "target": {}}
    assert stash.next_step(s, away, {"nearby": [{"ref": REF}]}) == {"type": "go_to", "ref": REF}
    assert stash.next_step(s, away, {}) == {"type": "travel", "query": REF}  # out of sight: not home with it
    assert stash.next_step(s, s.cur, {}) == step
    assert stash.brief(s) == {"first": [f"Apple goes into the Chest {REF} here, which waits for it"]}
    pack = apple()
    simulate(s, monkeypatch, [("stash_open", {**inv_button(), "possessions": pack["possessions"]}),
                              ("click", pack), ("click", menu("inventory")), ("loot_close", game())])
    s.cur["possessions"] = pack["possessions"]
    shield, elsewhere = "01001D08", "00000AAA"
    s.stuck_targets, s.stuck_where = {shield: 3, elsewhere: 2}, {shield: [[0.0, 0.0, 0.0]]}
    game_row = {"ref": f"0x{shield}", "ft": 18, "pos": [0, 4000, 0]}
    s.cur["nearby"] = [game_row]
    out = stash.transfer(s, step)
    assert out["outcome"] == "deposited" and out["chests_served"] == "1 of 1" and "open now" in out["hint"]
    assert stash.checkpoint(s)["containers"] == {} and stash.next_step(s, s.cur, {}) is None
    assert stash.checkpoint(s)["given"] == [REF]


def test_nothing_else_goes_into_a_chest_that_waits(awaited):
    s = awaited
    open_sack(s, before={**game(), "possessions": s.cur["possessions"]})
    stash.check_action(s, apple(), {}, SELECT)
    with pytest.raises(P.ActionError, match="Only Apple belongs"):
        stash.check_action(s, menu("inventory", "Iron War Axe", [(BLADE, 1)]), {}, SELECT)


def test_wrong_container_without_item_names_expected_quest_chest(awaited, monkeypatch):
    s = awaited
    other = "0000AAAA"
    s._stash_places[other] = stash.Place(BASE, CELL, None, 0, "Crate")
    pack = apple()["possessions"]
    opened = {**menu(), "possessions": pack}
    simulate(s, monkeypatch, [("stash_open", opened), ("loot_close", game())])
    s.cur["target"] = dict(form_type=23, ref=other, base=BASE)
    s.cur["possessions"] = pack
    out = stash.transfer(s, {"type": "stash", "direction": "deposit"})
    assert out["outcome"] == "wrong_container"
    assert out["expected_ref"] == REF
    assert REF in out["hint"] and "Apple" in out["hint"]
