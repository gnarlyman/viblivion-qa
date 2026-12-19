"""The persuasion wheel has a single invisible hit target and four graphical wedges."""

from types import SimpleNamespace

from vibqa.play import skills, v3


def _round():
    names = ["persuasion_disposition_text", "Gradient_image", "persuasion_exit_button",
             "Gradient_25", "Gradient_50", "Gradient_75", "Gradient_100",
             "Dimmer_1", "Dimmer_2", "Dimmer_3", "Dimmer_4"]
    tiles = [dict(i=i, n=name, v=1, tg=1, a=255, x=-85, y=90, w=0, h=0)
             for i, name in enumerate(names)]
    tiles[0].update(x=210, y=250, w=52, h=45, s="42", tg=0)
    tiles[2].update(x=227, y=510, w=177, h=44, a=128, tg=0)
    for t in tiles[-4:]:
        t["a"] = 0
    return dict(mode=2, top_menu=1034, menu_tiles=tiles, cursor=[58, 266])


def test_active_wheel_offers_directions_without_enabling_done():
    raw = _round()
    menu = v3.menu_of(raw, clean=True)
    points = {o["label"]: o["_px"] for o in menu["options"]}
    assert set(points) == {"Admire", "Boast", "Joke", "Coerce"}
    assert points["Boast"][0] < points["Admire"][0] < points["Joke"][0]
    assert points["Admire"][1] < points["Joke"][1] < points["Coerce"][1]
    larger = v3.menu_of(raw, width=1280, height=960, clean=True)
    assert larger["options"][0]["_px"] == [210.0, 196.5]
    view = v3.public_menu(menu)
    assert view["wheel"]["disposition"] == 42
    assert "_px" not in str(view)
    assert not v3.menu_of(raw)["options"]
    raw["menu_tiles"][2]["tg"] = 1
    assert "wheel" not in v3.menu_of(raw, clean=True)


def test_menu_click_does_not_repeat_an_unchanged_selection():
    raw = _round()
    sent = []

    def step(turn, reason):
        sent.append(turn)
        return raw

    game = SimpleNamespace(new_game=True, cur=raw, step=step, seq=1,
                           opt=SimpleNamespace(width=640, height=480))
    assert skills.menu_select(game, 0)["outcome"] == "unconfirmed"
    assert len(sent) == 1
    raw["menu_tiles"].pop()
    assert not v3.menu_of(raw, clean=True)["options"]


def _partial():
    raw = _round()
    raw["menu_tiles"][-3]["a"] = 255
    raw["persuasion_wheel"] = {
        "disposition": 42, "round_start": 40,
        "wedges": [
            dict(quadrant=i, action=i - 1, reaction=5 - i, size_pct=i * 25, picked=i == 2)
            for i in (3, 1, 4, 2)
        ],
    }
    return raw


def test_persuasion_explains_the_offer_only_when_start_and_done_are_actionable():
    raw = _round()
    raw["menu_tiles"][2].update(tg=1, id=9, s="Done", a=255)
    raw["menu_tiles"].append(dict(i=50, id=26, n="start", s="Start", v=1, tg=1, a=255,
                                  x=10, y=10, w=40, h=20))
    view = v3.public_menu(v3.menu_of(raw, clean=True))
    assert "wheel" not in view and view["persuasion"]["disposition"] == 42
    assert "free" in view["persuasion"]["choices"]
    raw["menu_tiles"][-1]["tg"] = 0
    assert "persuasion" not in v3.public_menu(v3.menu_of(raw, clean=True))


def test_maxed_free_round_can_still_have_a_separate_live_bribe_quote():
    tiles = [
        dict(n="persuasion_disposition_text", s="54", v=1),
        dict(n="persuasion_exit_button", v=1, tg=1),
        dict(n="persuasion_no_play_text", s="Disposition Maxed", v=1),
        dict(n="persuasion_bribe_amount", v=1, s="17"),
        dict(n="persuasion_bribe_disposition_amount", v=1, s="10"),
        dict(n="persuasion_bribe_button", v=1, tg=1),
    ]

    def offer(*labels):
        result = dict(options=[dict(label=label) for label in labels])
        v3._persuasion_wheel(result, tiles, 1, 1)
        return result["persuasion"]

    terms = {"gold": 17, "disposition_bonus": 10, "disposition_if_paid": 64, "worth_it": v3.BRIBE_WORTH}
    assert offer("Done", "Bribe")["bribe"] == terms
    assert offer("Done", "Bribe")["free_round"] is False
    assert "bribe" not in offer("Done")
    tiles[-1]["tg"] = 0
    assert "bribe" not in offer("Done", "Bribe")
    tiles[2]["a"] = 0
    tiles[-1]["tg"] = 1
    assert offer("Done", "Start", "Bribe")["free_round"] is True
    tiles[-2]["a"] = 0
    assert "bribe" not in offer("Done", "Start", "Bribe")


def test_remaining_wedges_explain_current_reactions_and_size_independent_of_draw_order():
    view = v3.public_menu(v3.menu_of(_partial(), clean=True))
    assert view["wheel"]["change_since_start"] == 2
    assert view["wheel"]["best_next_by_rotation"] == ["Admire"]
    assert {o["label"]: (o["reaction"], o["size_pct"]) for o in view["options"]} == {
        "Boast": ("loves", 100), "Admire": ("hates", 25), "Coerce": ("likes", 75),
    }
    assert "quadrant" not in str(view) and "_tile" not in str(view)


def test_hovered_persuasion_buttons_need_enabled_target_visible_child_and_actual_option():
    tiles = [
        dict(i=0, n="persuasion_disposition_text", s="64", v=1),
        dict(i=1, n="persuasion_exit_button", v=1, tg=1, a=0),
        dict(i=2, p=1, n="exit_text", s="Done", v=1, a=255),
        dict(i=3, n="persuasion_bribe_button", v=1, tg=1, a=0),
        dict(i=4, p=3, n="bribe_text", s="Bribe", v=1, a=255),
        dict(i=5, n="persuasion_no_play_text", s="Disposition Maxed", v=1),
        dict(i=6, n="persuasion_bribe_amount", s="17", v=1),
        dict(i=7, n="persuasion_bribe_disposition_amount", s="7", v=1),
    ]

    def offer():
        out = dict(options=[dict(label="Done", _tile=1), dict(label="Bribe", _tile=3)])
        v3._persuasion_wheel(out, tiles, 1, 1)
        return out.get("persuasion", {})

    assert offer()["bribe"] == {
        "gold": 17, "disposition_bonus": 7, "disposition_if_paid": 71, "worth_it": v3.BRIBE_WORTH,
    }
    for field, value in (("tg", 0), ("v", 0)):
        tiles[3][field] = value
        assert "bribe" not in offer()
        tiles[3][field] = 1
    tiles[4]["a"] = 0
    assert "bribe" not in offer()
    tiles[4]["a"] = 255
    tiles[4]["p"] = 10
    assert "bribe" not in offer()
    tiles[1]["tg"] = 0
    assert not offer()


def test_wheel_gives_parsed_bribe_terms_instead_of_loose_text_fragments():
    # AI-256: mid-round, the text showed "4", "gp for", "21" and DeepSeek paid 21 gold thinking it was 4.
    raw = _round()
    raw["menu_tiles"] += [
        dict(i=40, n="persuasion_bribe_amount", s="21", v=1),
        dict(i=41, n="persuasion_bribe_disposition_amount", s="4", v=1),
        dict(i=42, id=30, n="persuasion_bribe_button", s="Bribe", v=1, tg=1, a=255, x=10, y=10, w=40, h=20),
    ]
    view = v3.public_menu(v3.menu_of(raw, clean=True))
    assert "Bribe" in [o["label"] for o in view["options"]]
    assert view["wheel"]["bribe"] == {
        "gold": 21, "disposition_bonus": 4, "disposition_if_paid": 46, "worth_it": v3.BRIBE_WORTH,
    }
    raw["menu_tiles"][-3]["s"] = "?"
    assert "bribe" not in v3.public_menu(v3.menu_of(raw, clean=True))["wheel"]


def test_compare_rotated_sizes_over_whole_round_without_committing_to_a_click():
    # A loved response starts at 25%. Saving it for the next rotation can be better.
    details = {
        i: {"reaction": r, "size_pct": pct}
        for i, (r, pct) in enumerate([("hates", 100), ("loves", 25), ("dislikes", 75), ("likes", 50)], 1)
    }
    assert v3._wheel_openings(details, [False] * 4) == [3, 4]
    assert not v3._wheel_openings(details, [False, True, True, True])
    assert not v3._wheel_openings({}, [False] * 4)
    turned = {i: dict(d, size_pct=details[(i - 2) % 4 + 1]["size_pct"]) for i, d in details.items()}
    assert v3._wheel_openings(turned, [False, False, False, True]) == [2]


def test_stale_score_wrong_quadrant_or_inconsistent_wheel_retains_only_manual_clicks():
    for change in ({"action": 0}, {"picked": True}, {"size_pct": 25}, {"reaction": 1},
                   {"quadrant": "3"}, {"disposition": 40}):
        raw = _partial()
        data = raw["persuasion_wheel"]
        (data if "disposition" in change else data["wedges"][0]).update(change)
        view = v3.public_menu(v3.menu_of(raw, clean=True))
        assert len(view["options"]) == 3 and "reaction" not in str(view)
        assert "change_since_start" not in view["wheel"]
        assert "best_next_by_rotation" not in view["wheel"]


def test_completed_round_uses_whole_round_delta_and_requires_same_contact_and_last_wedge():
    raw = _partial()
    for tile in raw["menu_tiles"][-3:]:
        tile["a"] = 255
    raw["menu_tiles"].append(dict(i=50, n="persuasion_NPC_name", v=1, a=255, s="Customer"))
    for row in raw["persuasion_wheel"]["wedges"]:
        row["picked"] = row["quadrant"] != 1
    before = v3.public_menu(v3.menu_of(raw, clean=True))
    after = {"kind": "persuasion", "text": ["Customer"], "options": [{"label": "Done"}]}
    raw["menu_tiles"][0]["s"] = "39"
    change = v3.persuasion_result(before, 0, after, raw)
    assert change["net"] == -1 and "Done" in change["check"]
    raw["menu_tiles"][0]["s"] = "47"
    assert v3.persuasion_result(before, 0, after, raw) == {"start": 40, "end": 47, "net": 7}
    assert not v3.persuasion_result(before, 1, after, raw)
    assert not v3.persuasion_result(before, 0, before, raw)
    assert not v3.persuasion_result(before, 0, dict(after, options=[]), raw)
    raw["menu_tiles"][-1]["s"] = "Other"
    assert not v3.persuasion_result(before, 0, after, raw)
