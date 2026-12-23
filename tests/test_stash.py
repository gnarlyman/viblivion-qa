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
    assert stash.checkpoint(s)["containers"][REF]["state"] == "testing"


def away(s, hours):
    stash.observe(s, game(0), game(0, ELSEWHERE), {})
    for h in range(hours):
        stash.observe(s, game(h % 24, ELSEWHERE), game((h + 1) % 24, ELSEWHERE), {})
    stash.observe(s, game(hours % 24, ELSEWHERE), game((hours + 1) % 24), {})


def entry(s):
    return stash.checkpoint(s)["containers"][REF]


@pytest.mark.parametrize("hours,expected", [(0, "testing"), (72, "testing"), (73, "trusted")])
def test_requires_more_than_three_days_observed_away(s, hours, expected):
    deposit(s)
    away(s, hours)
    open_sack(s, menu(label="Apple"))
    assert entry(s)["state"] == expected


@pytest.mark.parametrize("hours,due", [(71.999, False), (72, False), (72.001, True)])
def test_visit_deadline_matches_reentry_even_when_display_rounds_to_72(s, hours, due):
    deposit(s)
    outside = game(0, ELSEWHERE)
    stash.observe(s, game(0), outside, {})
    s._stash["hours"] += hours
    summary = stash.summary(s, outside)["containers"][REF]
    assert summary["hours_away"] == 72
    assert summary["due"] is due
    assert "due" not in entry(s)  # the model view cannot grant trust
    stash.observe(s, outside, game(0), {})
    assert stash.summary(s, game(0))["containers"][REF]["due"] is due
    assert entry(s)["state"] == "testing"


def test_return_restarts_interval_and_time_spent_here_does_not_count(s):
    deposit(s)
    away(s, 60)
    away(s, 15)
    for h in range(90):
        stash.observe(s, game(h % 24), game((h + 1) % 24), {})
    open_sack(s, menu(label="Apple"))
    assert entry(s)["state"] == "testing"


def test_partial_list_cannot_prove_loss_or_persistence(s):
    deposit(s)
    away(s, 80)
    for label in [None, "Apple"]:
        partial = menu(label=label)
        partial["menu_tiles_ok"] = False
        open_sack(s, partial)
        assert entry(s)["state"] == "testing"
    open_sack(s, menu())
    assert entry(s)["state"] == "lost"
    with pytest.raises(P.ActionError):
        stash.check_action(s, apple(), {}, SELECT)


def test_only_a_confirmed_inventory_change_creates_a_probe(s):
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


@pytest.mark.parametrize(
    "reason", ["price", "stack", "equipped", "existing", "unknown", "weapon", "keyboard"]
)
def test_only_one_identifiable_cheap_test_item(s, reason):
    open_sack(s, menu(label="Apple" if reason == "existing" else None))
    pack = apple()
    if reason == "price":
        pack["view"]["options"][0]["stats"]["value"] = 4
    if reason == "stack":
        pack["possessions"]["items"][0]["count"] = 2
    if reason == "equipped":
        pack["possessions"]["items"][0]["equipped"] = True
    if reason == "unknown":
        pack["possessions"]["items_complete"] = False
    if reason == "weapon":
        pack = menu("inventory", "Iron War Axe", [(BLADE, 1)])
    with pytest.raises(P.ActionError):
        stash.check_action(s, pack, {}, {"type": "activate"} if reason == "keyboard" else SELECT)


@pytest.mark.parametrize("clicked", [0, 1])
def test_trusted_split_condition_rows_use_the_observed_form_delta(s, clicked):
    # nat_01_t t1700 and t1705: the pack grouped two copies by form ID, the menu split them by wear.
    deposit(s)
    away(s, 73)
    open_sack(s, menu(label="Apple"))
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


@pytest.mark.parametrize("case", ["ambiguous_click", "wrong_label", "two_changes", "incomplete", "trial"])
def test_split_rows_still_require_trust_and_one_matching_click_and_delta(s, case):
    if case == "trial":
        open_sack(s)
        pack = apple()
    else:
        deposit(s)
        away(s, 73)
        open_sack(s, menu(label="Apple"))
        pack = menu("inventory", "Iron War Axe", [(BLADE, 2)])
    rows = pack["view"]["options"]
    rows.append(dict(rows[0], i=1, _tile=11, _px=[100, 150]))
    after = menu("inventory", carried=[] if case == "trial" else [(BLADE, 1)])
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
    assert BLADE not in entry(s)["items"] and entry(s)["state"] == "testing"
    assert not s._stash_open
    away(s, 75)
    open_sack(s, menu(label="Apple"))
    assert ancestor["stash"]["containers"][REF]["state"] == "testing"
    assert entry(s)["state"] == "trusted"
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
    away(s, 73)
    open_sack(s, menu(label="Apple"))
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
    deposit(s)
    away(s, 73)
    open_sack(s, menu(label="Apple"))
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
    away(s, 73)
    open_sack(s, menu(label="Apple"))
    s.cur = o = game()
    s.apparel.by_id[BLADE] = apparel.Piece("Spare robe", 12, 0, 5, False)
    o["possessions"] = dict(
        items=[dict(id=BLADE, count=2, equipped=False)],
        items_complete=True, carry_weight=180, carry_capacity=250
    )
    out = stash.summary(s, o)
    assert "Spare robe (10 weight)" in out["visit"]
    assert out["containers"][REF]["missing_from_pack"] == ["Apple"]
    assert out["action"] == {"type": "activate"}
    stash.observe(s, menu(), game(), {})
    o["target"] = None
    assert stash.summary(s, o)["action"] == {"type": "survey", "query": "North Country Stables"}
    o["possessions"]["carry_weight"] = 140
    assert "action" not in stash.summary(s, o)


@pytest.mark.parametrize("case", ["practice", "worn", "light", "incomplete"])
def test_a_trusted_stash_needs_actual_spare_gear_for_a_trip(s, case):
    deposit(s)
    away(s, 73)
    open_sack(s, menu(label="Apple"))
    s.cur = game()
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


def test_a_trusted_stash_without_spares_does_not_hide_a_due_trial(s):
    deposit(s)
    away(s, 73)
    open_sack(s, menu(label="Apple"))
    other = "000000CA"
    s._stash_places[other] = stash.Place(BASE, ELSEWHERE, None, 0, "Barrel")
    s._stash["containers"][other] = dict(
        state="testing", cell=ELSEWHERE, base=BASE, place="Crumbling Mine", items={}, away=0
    )
    s.cur = game()
    s.cur["possessions"] = dict(items=[], items_complete=True, carry_weight=220, carry_capacity=250)
    assert "action" not in stash.summary(s, s.cur)
    s.cur["cell_id"] = ELSEWHERE
    s.cur["nearby"] = [dict(ref=other, ft=23, pos=[35, 20, 30], base=BASE)]
    view = {"nearby": [{"ref": other}]}
    assert "action" not in stash.summary(s, s.cur)
    out = stash.summary(s, s.cur, view)
    assert out["action"] == dict(type="go_to", ref=other) and other in out["visit"]
    s.cur["nearby"][0]["pos"] = [2500, 0, 0]
    assert "action" not in stash.summary(s, s.cur, view)
    del s._stash["containers"][REF]
    assert stash.summary(s, s.cur)["action"] == dict(type="survey", query="Crumbling Mine")


def _stored_robe(s):
    deposit(s)
    away(s, 73)
    open_sack(s, menu(label="Apple"))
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


@pytest.mark.parametrize("trusted", [True, False])
def test_take_all_directly_to_game_credits_only_received_stacks(s, trusted):
    deposit(s)
    if trusted:
        away(s, 73)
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
    assert entry(s)["state"] == ("trusted" if trusted else "untested")


def test_nearby_trial_uses_disclosed_matching_sack_only(s):
    view = {"nearby": [{"ref": REF}]}
    o = game()
    o["target"] = None
    o["possessions"] = dict(items=[], items_complete=True, carry_weight=170, carry_capacity=250)
    o["nearby"] = [dict(ref=REF, ft=23, pos=[35, 20, 30], base=BASE)]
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


def test_single_action_starts_probe_and_checks_it_on_return(s, monkeypatch):
    # nat_01_f m26 validated the test action but fell through to the physical input compiler.
    from vibqa.play.session import PlaySession

    player = PlaySession.__new__(PlaySession)
    vars(player).update(vars(s))
    player.new_game, player._progress_event = True, None
    simulate(
        player,
        monkeypatch,
        [
            ("stash_open", inv_button()),
            ("click", apple()),
            ("click", menu("inventory")),
            ("loot_close", game()),
        ],
    )
    reply = {"action": {"type": "stash", "direction": "test"}, "note": "Test the sack"}
    action = v3.validate_reply_v3(reply, clean=True)["action"]
    done = player._skill_for(action)()
    assert done["outcome"] == "deposited" and done["item"] == PROBE and done["state"] == "testing"
    assert done["steps"] == 4 and player.cur["mode"] == 1
    assert player._progress_event and stash.checkpoint(player)["containers"][REF]["state"] == "testing"
    away(player, 73)
    simulate(player, monkeypatch, [("stash_open", menu(label="Apple")), ("loot_close", game())])
    assert player._skill_for(action)()["outcome"] == "trusted"


def test_stash_refuses_before_opening_without_preparation_observation(s, monkeypatch):
    simulate(s, monkeypatch, [])
    s.goal = {}
    assert stash.transfer(s, dict(type="stash", direction="test"))["outcome"] == "refused"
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
        assert stash.transfer(s, dict(direction="test"))["outcome"] == "refused"
    assert s.seq == 0


def test_trusted_stack_round_trip_and_slider(s, monkeypatch):
    from vibqa.play import skills

    deposit(s)
    away(s, 73)
    open_sack(s, menu(label="Apple"))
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


def test_transfer_no_click_to_store_gear_in_untested_place(s, monkeypatch):
    simulate(s, monkeypatch, [("stash_open", inv_button()), ("loot_close", game())])
    assert stash.transfer(s, dict(direction="deposit", item=BLADE))["outcome"] == "refused"
    assert not stash.checkpoint(s)["containers"]


@pytest.mark.parametrize("case", [
    "exact", "reversed", "both", "legacy", "mismatch", "missing", "another_id",
    "last_mismatch", "last_missing",
])
def test_withdraw_split_gear_requires_matching_receipts(s, monkeypatch, case):
    # nat_01_y m47. Two Club rows, condition 100 and 25. Older saves only recorded one deposit.
    deposit(s)
    away(s, 73)
    open_sack(s, menu(label="Apple"))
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
    away(s, 73)
    open_sack(s, menu(label="Apple"))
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
    away(s, 73)
    open_sack(s, menu(label="Apple"))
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
    away(s, 73)
    open_sack(s, menu(label="Apple"))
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
    assert entry(s)["state"] == "testing"


def test_stash_action_round_trip_and_recheck(s):
    obs = game()
    obs["possessions"] = dict(items_complete=True, items=[], carry_capacity=200, carry_weight=155)
    action = stash.summary(s, obs)["action"]
    assert action == dict(type="stash", direction="test")
    props = v3.reply_schema_v3(clean=True)["properties"]["action"]["properties"]
    assert "stash" in props["type"]["enum"]
    assert "stash" not in v3.ACTION_TYPES_V3
    assert v3.validate_reply_v3(dict(action=action, note="Try"), clean=True)["action"] == action
    deposit(s)
    assert "action" not in stash.summary(s, obs)
    away(s, 73)
    assert stash.summary(s, obs)["action"] == action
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
        dict(direction="test", count=2),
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
    away(s, 73)
    open_sack(s, menu(label="Apple"))

    def loaded(screen, load):
        screen["possessions"].update(carry_weight=load, carry_capacity=270.0)
        return screen

    inside = loaded(inv_button(), 176.0)
    inside["menu_tiles_ok"] = False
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
    assert stash.transfer(s, action)["outcome"] == "refused"
