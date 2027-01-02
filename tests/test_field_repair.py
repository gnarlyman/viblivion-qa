from types import SimpleNamespace

import pytest

from vibqa.play import field_repair


def _option(index, label, condition=None, **extra):
    row = {"i": index, "label": label, **extra}
    if condition is not None:
        row["stats"] = {"condition": condition}
    return row


def _inventory(*rows):
    return {"kind": "inventory", "options": list(rows)}


def _repair(hammers, *rows):
    return {"kind": "item_selection", "text": ["Repair"], "repair_hammers": hammers,
            "options": [*rows, _option(18, "Exit")]}


class Session:
    def __init__(self, monkeypatch, transitions):
        self.opt = SimpleNamespace(width=640, height=480)
        self.seq = 0
        self.cur = {"mode": 1, "hp": 176, "cell_id": "AA", "possessions": {
            "items_complete": True,
            "items": [
                {"id": "0000000C", "ft": 27, "count": 20, "equipped": False},
                {"id": "00000010", "ft": 33, "count": 1, "equipped": True},
                {"id": "00000011", "ft": 20, "count": 1, "equipped": True},
                {"id": "00000012", "ft": 20, "count": 1, "equipped": True},
                {"id": "00000013", "ft": 33, "count": 1, "equipped": False},
            ],
        }}
        self.training = SimpleNamespace(durability={
            "00000010": ("WEAP", "Steel Longsword", 192, False),
            "00000011": ("ARMO", "Steel Shield", 375, False),
            "00000012": ("ARMO", "Magic Cuirass", 500, True),
            "00000013": ("WEAP", "Spare Sword", 150, False),
        })
        self.transitions = list(transitions)
        monkeypatch.setattr(field_repair.v3, "menu_of", lambda obs, **kwargs: obs.get("menu"))
        monkeypatch.setattr(field_repair.skills, "menu_select", self.select)

    def take(self, action):
        assert self.transitions, f"Unexpected input: {action}"
        expected, menu, outcome = self.transitions.pop(0)
        assert action == expected
        self.cur.update(mode=2 if menu else 1, menu=menu, frames_run=5)
        return outcome

    def step(self, turn, kind):
        self.take(kind)
        return self.cur

    def select(self, session, option):
        assert session is self
        return {"outcome": self.take(option), "frames": 9, "steps": 2}


_HAMMER = _inventory(_option(3, "Repair Hammer", category="Misc"))
_CLOSE = [(18, _HAMMER, "clicked"), ("repair_tab", None, None)]


def test_prioritizes_weapon_and_continues_above_threshold_with_fresh_rows(monkeypatch):
    def menu(hammers, index, weapon, shield):
        return _repair(
            hammers, _option(15, "Steel Shield", shield), _option(index, "Steel Longsword", weapon),
            _option(13, "Magic Cuirass", 1), _option(17, "Spare Sword", 5),
        )

    session = Session(monkeypatch, [
        ("repair_inventory", _inventory(_option(2, "Miscellaneous tab")), None),
        (2, _inventory(_option(4, "Scroll down")), "clicked"),
        (4, _HAMMER, "scrolled"),
        (3, menu(20, 7, 74, 59), "clicked"),
        (7, menu(20, 8, 83, 59), "clicked"),
        (8, menu(19, 10, 83, 59), "clicked"),
        (10, menu(19, 11, 100, 59), "clicked"),
        (15, menu(18, 11, 100, 100), "clicked"),
        *_CLOSE,
    ])
    result = field_repair.maintain(session)
    assert result == {"outcome": "complete", "steps": 18, "frames": 82, "repairs": [
        {"label": "Steel Longsword", "before": 74, "after": 100, "hammers_spent": 1},
        {"label": "Steel Shield", "before": 59, "after": 100, "hammers_spent": 1},
    ]}
    assert not session.transitions


def _pages(count, *last):
    """A long pack, opened at its top: tab, then `count` pages down."""
    steps = [("repair_inventory", _inventory(_option(2, "Miscellaneous tab")), None)]
    for n in range(count):
        up = [_option(5, "Scroll up")] if n else []
        steps.append((4 if n else 2, _inventory(_option(9, f"Book {n}"), *up, _option(4, "Scroll down")),
                      "scrolled" if n else "clicked"))
    return [*steps, (4, _inventory(*last, _option(5, "Scroll up")), "scrolled")]


def test_scrolls_to_the_end_of_a_long_pack_for_its_hammers(monkeypatch):
    # shara_after_025 closed the pack at the moment her sixteen hammers came into view.
    session = Session(monkeypatch, [
        *_pages(14, _option(3, "Repair Hammer", category="Misc")),
        (3, _repair(20, _option(7, "Steel Longsword", 100), _option(8, "Steel Shield", 100)), "clicked"),
        *_CLOSE])
    assert field_repair.maintain(session)["outcome"] == "no_eligible_gear"
    assert not session.transitions
    session = Session(monkeypatch, [*_pages(14, _option(9, "Torch")), ("repair_tab", None, None)])
    assert field_repair.maintain(session)["outcome"] == "hammer_unavailable"
    assert not session.transitions  # the end of the list, and no second look at it on the way back up


@pytest.mark.parametrize("menu", [
    {"kind": "message", "text": ["Unexpected question"], "options": [_option(0, "OK")]},
    {"kind": "item_selection", "text": ["Repair"], "repair_service": {"gold": 20},
     "repair_hammers": 20, "options": [_option(18, "Exit")]},
])
def test_leaves_unexpected_menus_alone(monkeypatch, menu):
    session = Session(monkeypatch, [("repair_inventory", _HAMMER, None), (3, menu, "clicked")])
    result = field_repair.maintain(session)
    assert result["outcome"] == "interrupted"
    assert result["menu_kind"] == menu["kind"]
    assert result["repairs"] == []


def test_does_not_claim_condition_when_row_disappears(monkeypatch):
    start = _repair(1, _option(3, "Steel Longsword", 61))
    session = Session(monkeypatch, [
        ("repair_inventory", _HAMMER, None), (3, start, "clicked"),
        (3, _repair(0), "clicked"), *_CLOSE,
    ])
    result = field_repair.maintain(session)
    assert result["outcome"] == "condition_unconfirmed"
    assert result["repairs"] == [
        {"label": "Steel Longsword", "before": 61, "after": None, "hammers_spent": 1},
    ]
    assert not session.transitions


def test_stops_at_bound_even_when_each_click_uses_a_hammer(monkeypatch):
    def menu(count):
        return _repair(count, _option(5, "Steel Longsword", 47))

    clicks = [(5, menu(19 - i), "clicked") for i in range(field_repair._REPAIR_LIMIT)]
    session = Session(monkeypatch, [
        ("repair_inventory", _HAMMER, None), (3, menu(20), "clicked"), *clicks, *_CLOSE,
    ])
    result = field_repair.maintain(session)
    assert result["outcome"] == "action_limit"
    assert result["repairs"][0]["hammers_spent"] == field_repair._REPAIR_LIMIT
    assert not session.transitions


def test_full_threshold_and_ambiguous_rows_are_never_clicked(monkeypatch):
    menu = _repair(20, _option(8, "Steel Longsword", 60), _option(7, "Steel Longsword", 67),
                   _option(5, "Steel Shield", field_repair.WORN_DOWN))
    session = Session(monkeypatch, [("repair_inventory", _HAMMER, None), (3, menu, "clicked"), *_CLOSE])
    result = field_repair.maintain(session)
    assert result["outcome"] == "no_eligible_gear"
    assert result["repairs"] == []
    assert not session.transitions


def test_does_not_repair_during_unexpected_message(monkeypatch):
    menu = _repair(20, _option(5, "Steel Longsword", 63))
    message = {"kind": "message", "text": ["Unexpected interruption"]}
    session = Session(monkeypatch, [
        ("repair_inventory", _HAMMER, None), (3, menu, "clicked"), (5, message, "clicked"),
    ])
    result = field_repair.maintain(session)
    assert result["outcome"] == "interrupted"
    assert result["menu_kind"] == "message"
    assert result["repairs"] == []


def test_allows_the_inventory_close_fade_to_settle(monkeypatch):
    session = Session(monkeypatch, [
        ("repair_inventory", _HAMMER, None), (3, _repair(20), "clicked"), *_CLOSE,
        ("repair_menu_fade", None, None),
    ])
    step = session.step

    def step_with_fade(turn, kind):
        if kind == "repair_menu_fade":
            assert not turn.lines
        obs = step(turn, kind)
        obs["fade_lock"] = kind == "repair_tab"
        return obs

    session.step = step_with_fade
    assert field_repair.maintain(session)["outcome"] == "no_eligible_gear"
    assert not session.transitions


def test_a_whole_round_goes_on_when_a_repaired_item_leaves_the_list(monkeypatch):
    shield = _option(5, "Steel Shield", 59)
    session = Session(monkeypatch, [
        ("repair_inventory", _HAMMER, None),
        (3, _repair(20, _option(4, "Steel Longsword", 95), shield), "clicked"),
        (4, _repair(20, shield), "clicked"), (5, _repair(19), "clicked"), *_CLOSE,
    ])
    result = field_repair.maintain(session, {"WEAP": 100, "ARMO": 100}, limit=60, whole_round=True)
    assert result["outcome"] == "complete" and not session.transitions
    assert result["repairs"] == [  # the new condition is not claimed: it was never shown
        {"label": "Steel Longsword", "before": 95, "after": None, "hammers_spent": 0, "left_list": True},
        {"label": "Steel Shield", "before": 59, "after": None, "hammers_spent": 1, "left_list": True}]


def test_a_whole_round_also_mends_what_broke_and_was_taken_off(monkeypatch):
    session = Session(monkeypatch, [
        ("repair_inventory", _HAMMER, None), (3, _repair(20, _option(5, "Steel Shield", 0)), "clicked"),
        (5, _repair(19), "clicked"), *_CLOSE,
    ])
    session.cur["possessions"]["items"][2]["equipped"] = False
    session.broken_items = {"00000011"}
    result = field_repair.maintain(session, {"WEAP": 100, "ARMO": 100}, limit=60, whole_round=True)
    assert [r["label"] for r in result["repairs"]] == ["Steel Shield"] and not session.transitions


@pytest.mark.parametrize("case", ["rank", "quest", "other_skill", "field", "wrong_return"])
def test_only_an_armorer_perk_resumes_personal_batch_repairs(monkeypatch, case):
    # nat_01_zg, t4083. Parse the real tile layout, including the single Ok on a generic menu.
    read = field_repair.v3.menu_of
    tiles = [
        dict(i=0, p=-1, n="skillperk_ok_button", id=1, x=731.5, y=651, w=109, h=44, v=1, tg=1),
        dict(i=1, p=0, n="button_short_text", id=-1, x=782, y=651, w=40, h=38, v=1, tg=0, s="Ok"),
        dict(i=2, p=-1, n="skillperk_description", id=-1, x=576, y=265, w=420, h=234, v=1, tg=0,
             s="You are now an Apprentice Armorer."),
    ]
    if case == "quest":
        tiles[2]["n"] = "quest_update"
    if case == "other_skill":
        tiles[2]["s"] = "You are now an Apprentice of Restoration."
    start = _repair(2, _option(3, "Steel Shield", 7))
    transitions = [("repair_inventory", _HAMMER, None), (3, start, "clicked"), (3, "notice", "clicked")]
    if case == "rank":
        transitions += [(0, _repair(2, _option(3, "Steel Shield", 45)), "clicked"),
                        (3, _repair(1), "clicked"), *_CLOSE]
    elif case == "wrong_return":
        transitions.append((0, {"kind": "dialogue"}, "clicked"))
    session = Session(monkeypatch, transitions)
    session.cur.update(top_menu=1011, menu_class=1011, menu_tiles_ok=1, menu_tiles=tiles, cursor=[306, 265])

    def menu_of(obs, **kwargs):
        return read(obs, **kwargs) if obs.get("menu") == "notice" else obs.get("menu")

    monkeypatch.setattr(field_repair.v3, "menu_of", menu_of)
    result = field_repair.maintain(session, whole_round=case != "field")
    assert result["outcome"] == ("complete" if case == "rank" else "interrupted")
    assert not session.transitions
    if case == "rank":
        assert result["repairs"] == [dict(label="Steel Shield", before=7, after=None, hammers_spent=1,
                                          left_list=True)]


def test_a_broken_piece_is_mended_to_the_end_though_it_is_no_longer_broken_after_one_click(monkeypatch):
    """The game tells its condition after every click. `vanilla_new_evil_132` brought her greaves from 0 to 8
    percent, over and over: with the first click they were neither broken nor worn, and the round ended."""
    def menu(hammers, *rows):
        return _repair(hammers, *(_option(15 + n, label, now) for n, (label, now) in enumerate(rows)))

    class Told(Session):
        def take(self, action):
            outcome = super().take(action)
            self.broken_items = {"00000011"} if "Steel Shield" in str(self.cur["menu"]) and any(
                r["label"] == "Steel Shield" and r["stats"]["condition"] == 0
                for r in self.cur["menu"]["options"]) else set()
            return outcome

    session = Told(monkeypatch, [
        ("repair_inventory", _HAMMER, None),
        (3, menu(20, ("Steel Shield", 0), ("Steel Longsword", 60)), "clicked"),
        (16, menu(20, ("Steel Shield", 0)), "clicked"),
        (15, menu(20, ("Steel Shield", 8)), "clicked"),
        (15, menu(19, ("Steel Shield", 60)), "clicked"),
        (15, menu(19), "clicked"),
        *_CLOSE])
    session.broken_items = {"00000011"}
    session.cur["possessions"]["items"][2]["equipped"] = False
    result = field_repair.maintain(session, whole_round=True)
    assert result["outcome"] == "complete" and not session.transitions
    assert [r["label"] for r in result["repairs"]] == ["Steel Longsword", "Steel Shield"]


def test_the_check_after_a_fight_mends_every_piece_below_ninety(monkeypatch):
    """shara_kv_full3 t5563: sword 80, armor 64 to 77. The screen opened and shut, nothing was mended."""
    from vibqa.play import chores

    def menu(*rows):
        return _repair(8, *rows)

    sword, shield = _option(5, "Steel Longsword", 80), _option(6, "Steel Shield", 77)
    session = Session(monkeypatch, [
        ("repair_inventory", _HAMMER, None), (3, menu(sword, shield), "clicked"),
        (5, menu(shield), "clicked"), (6, menu(), "clicked"), *_CLOSE,
    ])
    result = chores.mend_worn(session)
    assert result["outcome"] == "complete"
    mended = [(r["label"], r["before"]) for r in result["repairs"]]
    assert mended == [("Steel Longsword", 80), ("Steel Shield", 77)]
    assert not session.transitions


def test_of_two_practice_daggers_one_is_mended(monkeypatch):
    # onward_try_015 carried two. It was told twice to mend one, and heard "no eligible gear".
    from vibqa.play import chores

    def menu(hammers, *conditions):
        return _repair(hammers, *(_option(4 + n, "Dagger", c) for n, c in enumerate(conditions)))

    session = Session(monkeypatch, [
        ("repair_inventory", _HAMMER, None), (3, menu(8, 0, 8), "clicked"), (5, menu(8, 0, 60), "clicked"),
        (5, menu(7, 0), "clicked"), *_CLOSE,
    ])
    items = session.cur["possessions"]["items"]
    items[1:] = [{"id": "00000014", "ft": 33, "count": 2, "equipped": False}]
    session.training.durability["00000014"] = ("WEAP", "Dagger", 90, False)
    monkeypatch.setattr(chores, "blade_to_mend", lambda s: ("00000014", "Dagger"))
    result = chores.mend_worn(session)
    assert result["outcome"] == "complete" and not session.transitions
    assert result["repairs"] == [dict(label="Dagger", before=8, after=None, hammers_spent=1, left_list=True)]


def _expert(session, armorer=100, **saved):
    session.saved_stats = {"skills": {"Armorer": armorer}}
    session.name_of = lambda ref, base: base
    session.saved_wear, session.saved_whole, session.saved_spare = {}, set(), {}
    vars(session).update(saved)
    return session


def test_an_expert_mends_up_to_125_percent(monkeypatch):
    # batch1_neutral_102: boots 80, 88, 96, 104, and on to the next piece. The Escutcheon stayed at 102.
    from vibqa.play import chores

    def menu(sword, shield):
        rows = [_option(5, "Steel Longsword", sword), _option(6, "Steel Shield", shield)]
        return _repair(8, *(r for r in rows if r["stats"]["condition"] < 125))

    session = _expert(Session(monkeypatch, [
        ("repair_inventory", _HAMMER, None), (3, menu(96, 102), "clicked"), (5, menu(104, 102), "clicked"),
        (5, menu(116, 102), "clicked"), (5, menu(125, 102), "clicked"), (6, menu(125, 119), "clicked"),
        (6, menu(125, 125), "clicked"), *_CLOSE,
    ]), saved_wear={"00000010": 184, "00000011": 383})
    monkeypatch.setattr(chores, "better_carried", lambda s: [])
    assert field_repair.worst(session) == 95 < field_repair.worn_down(session) == 115
    result = chores.repair(session)
    assert not session.transitions and result["outcome"] == "complete"
    assert [(r["label"], r["before"], r["left_list"]) for r in result["repairs"]] == [
        ("Steel Longsword", 96, True), ("Steel Shield", 102, True)]
    assert session.saved_wear == {"00000010": 240, "00000011": 468.75}  # known until the next save
    assert field_repair.worst(session) == 125


def test_a_whole_piece_is_worth_a_hammer_for_an_expert_only(monkeypatch):
    # Not one at 118: nobody opens the pack after each fight for the last points.
    from vibqa.play import chores

    for armorer, clicks in ((74, []), (75, [(6, _repair(8, _option(5, "Steel Longsword", 118)), "clicked")])):
        start = _repair(8, _option(5, "Steel Longsword", 118), _option(6, "Steel Shield", 100))
        session = _expert(Session(monkeypatch, [
            ("repair_inventory", _HAMMER, None), (3, start, "clicked"), *clicks, *_CLOSE,
        ]), armorer, saved_wear={"00000010": 228}, saved_whole={"00000011"})
        assert field_repair.worst(session) == 100
        assert chores.mend_worn(session)["outcome"] == ("complete" if clicks else "no_eligible_gear")
        assert not session.transitions


def test_the_sound_spare_of_an_expert_is_not_mended_in_place_of_the_worn_one(monkeypatch):
    from vibqa.play import chores

    def menu(*conditions):
        return _repair(8, *(_option(4 + n, "Steel Shield", c) for n, c in enumerate(conditions)))

    session = _expert(Session(monkeypatch, [
        ("repair_inventory", _HAMMER, None), (3, menu(100, 97), "clicked"), (5, menu(100, 111), "clicked"),
        (5, menu(100), "clicked"), *_CLOSE,
    ]), saved_wear={"00000011": 368}, saved_spare={"00000011": None})
    session.cur["possessions"]["items"][2]["count"] = 2
    result = chores.mend_worn(session)
    assert not session.transitions and result["outcome"] == "complete"
    # Small enough for one strike: 97 to 125, and the spare at 100 is no sign that it stands at 100 now.
    session.transitions = [("repair_inventory", _HAMMER, None), (3, menu(100, 97), "clicked"),
                           (5, menu(100), "clicked"), *_CLOSE]
    assert chores.mend_worn(session)["repairs"][0]["left_list"] and not session.transitions


def test_a_staff_and_a_shared_name_are_no_reason_to_open_the_list(monkeypatch):
    session = _expert(Session(monkeypatch, []), saved_whole={"00000010", "00000011"})
    session.apparel = SimpleNamespace(weapons={"00000010": SimpleNamespace(skill="Staff")})
    assert field_repair._worn_gear(session) == {"Steel Shield": "ARMO", "Magic Cuirass": "ARMO"}
    assert field_repair.worst(session) == 100
    session.training.durability["00000013"] = ("ARMO", "Steel Shield", 150, True)
    assert "Steel Shield" not in field_repair._worn_gear(session) and field_repair.worst(session) == 125
    session.saved_wear["00000011"] = 75  # but at 20 percent it is told, as before
    assert field_repair.worst(session) == 20


def test_a_copy_above_full_health_stays_known_when_it_goes_on(monkeypatch):
    session = _expert(Session(monkeypatch, []), saved_wear={"00000011": 30}, saved_spare={"00000011": 450})
    session.cur["possessions"]["items"][2]["count"] = 2
    field_repair.swapped(session, "Steel Shield")
    assert field_repair.worst(session) == 120 and session.saved_spare == {"00000011": 30}
