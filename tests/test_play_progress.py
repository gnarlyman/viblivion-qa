from types import SimpleNamespace

import pytest

from vibqa.play import progress as progress_module
from vibqa.play import skills
from vibqa.play.progress import Progress


def record(i, **changes):
    view = {
        "mode": "game",
        "cell": "aa",
        "pos": [100, 20, 0],
        "hp": 80,
        "stop_reason": "completed",
        **changes,
    }
    return {
        "model_turn": i,
        "action": {"type": "listen" if i % 2 else "activate"},
        "frame": f"frames/t{i:04d}.png",
        "model_obs_after": view,
    }


def test_unchanged_scene_with_alternating_actions_produces_bounded_recovery_evidence():
    progress = Progress()
    for i in range(10):
        progress.observe(record(i, target={"ref": str(i), "dead": False}))
    assert progress.stalled and progress.alert
    failure = progress.failure("stalled", {"step": 3})
    assert len(failure["evidence"]) == 4 and failure["evidence"][-1]["frame"] == "frames/t0009.png"
    assert "note" not in str(failure)
    progress.observe(record(10, cell="bb"))
    assert not progress.stalled and not progress.alert


def test_a_scene_that_holds_the_controls_is_no_stall():
    """rt_life_45 had brought Martin to the Dragonfires, and ended as stalled while he fought (AI-712)."""
    p = Progress()

    def wait(i, held=1):
        return {**record(i), "action": {"type": "wait", "ms": 3000}, "after": {"controls_off": held}}

    for i in range(progress_module.HELD):
        p.observe(wait(i))
        assert not p.stalled and not p.alert
    for i in range(10):  # five minutes: something is wrong with the scene
        p.observe(wait(200 + i))
    assert p.stalled
    p = Progress()
    for i in range(10):
        p.observe(wait(i, held=0))
    assert p.stalled


def test_jumping_in_place_is_acrobatics_practice_with_its_own_limit():
    def jump(i):
        row = record(i, target={"ref": "0003787D", "dead": False})
        row["action"] = {"type": "press", "key": "jump"}
        return row

    p = Progress()
    for i in range(59):
        p.observe(jump(i))
        assert not p.stalled and not p.alert
    p.observe(jump(59))
    assert p.stalled and "practice" in p.alert
    p = Progress()
    for i in range(30):
        p.observe(jump(i))
    p.observe(record(30))
    assert not p.stalled


def test_failed_escapes_with_falling_hp_raise_a_trapped_alert_across_doors():
    # AI-251 v15p/v15q at Gweden Farm: locked exits, heals refused, HP 44 to 22 without a blow.
    def flee(i, typ, outcome, hp, cell):
        row = record(i, hp=hp, cell=cell, last={"result": {"outcome": outcome, "frames": 10}})
        row["action"] = {"type": typ, "ref": "0003AA86"} if typ in ("retreat", "go_to") else {"type": typ}
        return row

    p = Progress()
    plan = [("retreat", "danger", 44), ("heal", "unsafe", 42), ("go_to", "arrived", 40),
            ("activate", "cell_changed", 38), ("retreat", "danger", 35), ("go_to", "arrived", 33)]
    for i, (typ, outcome, hp) in enumerate(plan):
        p.observe(flee(i, typ, outcome, hp, "aa" if i % 2 else "bb"))
    assert p.alert and p.alert.startswith("Trapped") and "guarded" in p.alert and not p.stalled
    attack = flee(6, "attack", "hp_low", 30, "aa")
    p.observe(attack)
    assert not (p.alert or "").startswith("Trapped")
    calm = Progress()
    for i in range(8):
        calm.observe(flee(i, "go_to", "arrived", 100, "aa"))
    assert not (calm.alert or "").startswith("Trapped")


def test_running_works_once_it_costs_nothing():
    """AI-468: two walks without a scratch had left four goblins behind, and the third was refused."""
    def flee(i, outcome, was, hp, frames):
        row = record(i, hp=hp, last={"result": {"outcome": outcome, "frames": frames}})
        row.update(action={"type": "travel", "option": 0}, before={"hp": was, "world_frame": 1000 * i},
                   after={"hp": hp, "world_frame": 1000 * i + frames})
        return row

    p = Progress()
    for i, hp in enumerate((123, 118, 113, 108, 103, 98)):
        p.observe(flee(i, "hp_drop", hp + 5, hp, 200))
    assert p.trapped() and p.alert.startswith("Trapped")
    p.observe(flee(6, "refused", 98, 98, 0))  # not tried: no news
    p.observe(flee(7, "hostile_near", 98, 98, 20))  # stopped at once: no proof either
    assert p.trapped()
    p.observe(flee(8, "arrived", 98, 98, 227))
    assert not p.trapped() and not p.alert
    p.observe(flee(9, "hp_drop", 98, 90, 200))  # they have caught up
    assert p.trapped()


def test_empty_repair_list_is_remembered_until_the_player_is_hurt():
    p = Progress()
    row = record(0, hp=126, menu={"kind": "item_selection", "options": [], "nothing_to_repair": "x"})
    p.observe(row)
    assert p.gear_full_hp == 126
    p.observe(record(1, hp=126))
    assert p.gear_full_hp == 126
    p.observe(record(2, hp=90))
    assert p.gear_full_hp is None


def test_casting_in_place_with_skill_checks_between_is_practice():
    # AI-251 v15n: Shield casts with a skills or effects check between them ended as "same action".
    def cast(i):
        row = record(i)
        row["action"] = {"type": "press", "key": "cast"}
        return row

    def check(i, topic):
        row = record(i, last={"result": {"frames": 0, "outcome": "read"}})
        row["action"] = {"type": "consult", "topic": topic, "query": "Alteration"}
        return row

    p = Progress()
    for i in range(0, 40, 4):
        p.observe(cast(i))
        p.observe(cast(i + 1))
        p.observe(check(i + 2, "skills"))
        p.observe(check(i + 3, "effects"))
        assert not p.stalled


def test_research_is_not_failed_movement_and_has_its_own_limit():
    def read(i, query):
        row = record(i, last={"result": {"frames": 0, "outcome": "read"}})
        row["action"] = {"type": "consult", "topic": "guide", "query": query}
        return row

    p = Progress()
    for i in range(10):
        p.observe(read(i, str(i)))
        assert not p.alert and not p.stalled
    view = {"cell": "aa"}
    p.annotate_searches(view)
    assert view["consecutive_lookups"] == 10
    p.observe(record(11))
    assert not p.alert and not p.stalled
    view = {"cell": "aa"}
    p.annotate_searches(view)
    assert "consecutive_lookups" not in view
    for i in range(16):
        p.observe(read(i, str(i)))
    assert p.stalled and "lookups" in p.alert

    p = Progress()
    for i in range(10):
        row = read(i, "repeat")
        row["action"]["type"] = "survey"
        p.observe(row)
    assert p.stalled and p.alert

    p = Progress()
    for i in range(10):
        p.observe(record(i))
        if i < 9:
            p.observe(read(i, str(i)))
    assert p.stalled and "movement" in p.alert


def test_scroll_progress_does_not_treat_constant_menu_header_as_a_stuck_list():
    def scroll(p, i, label, result="scrolled"):
        menu = dict(kind="inventory", text=["Books", "52", "5"],
                    options=[dict(label=label), dict(label="Scroll down")])
        data = record(i, mode="menu", menu=menu, last=dict(result=dict(outcome=result)))
        data["action"] = {"type": "menu_select", "option": 10}
        p.observe(data)

    p = Progress()
    for i in range(12):
        scroll(p, i, f"Book {i}")
        assert not p.alert and not p.stalled
    for i in range(12, 24):
        scroll(p, i, f"Repeat {i % 2}")
    assert p.alert and p.stalled
    assert "scroll_page" not in str(p.failure("stalled", None))
    p = Progress()
    for i in range(9):
        scroll(p, i, "Book", "recheck_list")
    assert p.alert and p.stalled


def test_new_speech_movement_or_damage_is_progress():
    for change in (
        lambda i: {"heard": [f"Line {i}"]},
        lambda i: {"pos": [100 * i, 0, 0]},
        lambda i: {"hp": 70 + i},
    ):
        progress = Progress()
        for i in range(12):
            progress.observe(record(i, **change(i)))
            assert not progress.stalled and not progress.alert


def test_spoken_lines_are_read_and_clicked_away(monkeypatch):
    """The voices took 33 of 176 minutes in seven sessions. A click ends a line, and none may hit a topic."""
    from vibqa.play import v3

    def speech(text, cursor):
        return {"mode": 2, "top_menu": 1009, "cursor": cursor,
                "menu_tiles": [{"n": "dialog_text", "v": 1, "s": text}]}

    # The first line after a load comes with a cursor that is not known yet.
    session = SimpleNamespace(cur=speech("One", [0, 0]), seq=1, new_game=True,
                              opt=SimpleNamespace(width=640, height=480))
    steps, says = [], iter(["Two", "Two", "Two", "Three", "Choose"])

    def step(tf, kind):
        x, y = session.cur["cursor"] if steps else (99, 400)  # where the last topic was
        for line in tf.lines:
            if "mouse_move" in line:
                x, y = x + int(line.split()[2]), y + int(line.split()[3])
        steps.append((tf, (x, y)))
        session.cur = speech(next(says), [x, y])
        return session.cur

    session.step = step
    monkeypatch.setattr(
        v3, "menu_of", lambda raw, **kw: {"options": [{}] if raw["menu_tiles"][0]["s"] == "Choose" else []})
    result = skills.advance_dialogue(session)
    assert result == {"lines": ["One", "Two", "Three", "Choose"], "waits": 5, "outcome": "topics"}
    clicks = [any("mouse_button" in line for line in tf.lines) for tf, _ in steps]
    assert clicks == [False, True, True, False, True]  # after two vain clicks the voice may end it
    assert all(at[1] == 144 for (_, at), c in zip(steps, clicks, strict=True) if c)
    assert sum(tf.frames for tf, _ in steps) < 5 * 120


def test_dialogue_without_choices_waits_then_stops_before_any_click(monkeypatch):
    from vibqa.play import v3

    def speech(text):
        return {"mode": 2, "top_menu": 1009, "menu_tiles": [{"n": "dialog_text", "v": 1, "s": text}]}

    session = SimpleNamespace(
        cur=speech("One"), seq=1, new_game=True, opt=SimpleNamespace(width=640, height=480)
    )
    steps = []

    def step(tf, kind):
        steps.append(tf)
        session.cur = speech("Two" if len(steps) == 1 else "Choose")
        return session.cur

    session.step = step
    monkeypatch.setattr(
        v3, "menu_of", lambda raw, **kw: {"options": [{}] if raw["menu_tiles"][0]["s"] == "Choose" else []}
    )
    assert skills.waiting_for_dialogue(session)
    result = skills.advance_dialogue(session)
    assert result["lines"] == ["One", "Two", "Choose"] and result["outcome"] == "topics"
    assert len(steps) == 2 and all(not tf.lines for tf in steps)
    assert not skills.waiting_for_dialogue(session)


def test_only_observed_container_opens_are_counted_by_live_reference_and_area():
    progress = Progress()
    body = {"ref": "123", "dead": True}
    for i, kind in enumerate(["dialogue", "container", "container"]):
        turn = record(i, menu={"kind": kind})
        turn["action"] = {"type": "activate"}
        turn["model_obs"] = {"cell": "a", "target": body}
        progress.observe(turn)
    view = {
        "cell": "a",
        "target": body.copy(),
        "nearby": [{"ref": "321"}, {**body, "dead": False}],
        "survey": [{**body, "static": True}, body.copy()],
    }
    progress.annotate_searches(view)
    assert view["target"]["opened_before"] == view["survey"][1]["opened_before"] == 2
    assert not any("opened_before" in obj for obj in [*view["nearby"], view["survey"][0]])
    progress.annotate_searches({"cell": "b", "target": body})
    assert "opened_before" not in body


def test_container_memory_needs_the_open_menu_after_a_lock_and_keeps_live_warnings():
    p = Progress()

    def step(action, prior, after, target=None, cell="a"):
        p.remember_visit(dict(
            action={"type": action}, model_obs=dict(cell=cell, target=target, menu={"kind": prior}),
            model_obs_after=dict(cell=cell, menu={"kind": after}),
        ))

    chest = {"ref": "123", "type": "CONT", "crime_warning": True}
    step("look", None, None, chest)
    assert p.access_warnings == {"123": "CONT"}
    step("activate", None, "lockpick", dict(chest, crime_warning=False))
    assert not p.access_warnings and not p.opened
    step("menu_select", "lockpick", "lockpick")
    assert not p.opened
    step("menu_select", "lockpick", "container")
    assert list(p.opened) == [("a", "123")]
    step("activate", None, "lockpick", chest)
    step("menu_select", "lockpick", None)
    step("menu_select", "lockpick", "container")
    step("activate", None, "lockpick", chest)
    step("menu_select", "lockpick", "container", cell="b")
    assert list(p.opened) == [("a", "123")]


def test_reopening_a_lock_shows_picks_already_spent_on_this_container():
    p = Progress()
    target = dict(type="CONT", ref="c")
    p.remember_visit(dict(
        model_obs=dict(cell="a", target=target), action={"type": "activate"},
        model_obs_after=dict(cell="a", menu={"kind": "lockpick"}),
    ))
    attempt = dict(
        model_obs=dict(cell="a", menu={"kind": "lockpick"}), action={"type": "menu_select"},
        result=dict(go_to=dict(inventory_change={"items": [{"id": "0000000A", "delta": -1}]})),
        model_obs_after=dict(cell="a", menu={"kind": "lockpick"}),
    )
    p.remember_visit(attempt)
    p.remember_visit(attempt)
    p.remember_visit(dict(attempt, result={}, model_obs_after=dict(cell="a")))
    view = dict(cell="a", target=target.copy(), nearby=[dict(type="CONT", ref="d")])
    p.annotate_searches(view)
    assert view["target"]["lockpicks_spent"] == 2
    assert "lockpicks_spent" not in view["nearby"][0]
    assert not p.opened


def test_remember_answer_tracks_label_through_reordering_and_queries_only_in_same_dialogue():
    p = Progress()
    action = dict(type="menu_select", option=1)
    menu = dict(kind="dialogue", text=["Speaker"], options=[dict(i=1, label="Job")])
    result = dict(outcome="clicked")
    for _ in range(2):
        p.remember_answer(menu, menu, action, result, ["Find a book."])
    p.remember_answer(menu, menu, {"type": "consult"}, {}, [])
    p.remember_answer(menu, menu, action, dict(outcome="missed"), ["Unrelated."])
    changed = dict(menu, options=[dict(i=1, label="More"), dict(i=0, label="Job")])
    p.annotate_answers(changed)
    assert "answered" not in changed["options"][0]
    assert changed["options"][1] == dict(
        i=0, label="Job", answered=2, last_reply="Find a book.", repeated_reply=True,
    )
    p.remember_answer(menu, menu, action, result, ["Here is another job.", "Find a book."])
    fresh = dict(menu, options=[dict(i=1, label="Job")])
    p.annotate_answers(fresh)
    assert "repeated_reply" not in fresh["options"][0]
    duplicate = dict(menu, options=[dict(i=1, label="Job"), dict(i=2, label="Job")])
    p.annotate_answers(duplicate)
    assert all("answered" not in row for row in duplicate["options"])
    p.remember_answer(menu, {"kind": "container"}, action, result, [])
    p.annotate_answers(menu)
    assert "answered" not in menu["options"][0]


def test_service_history_tracks_live_contacts_and_real_barter_openings():
    p = Progress()
    target = dict(ref="abc", type="NPC_", dead=False)
    for i in (2, 4):
        before = dict(cell="aa", target=target)
        enter = record(i, mode="menu", menu={"kind": "dialogue"})
        p.observe(dict(enter, model_obs=before))
        if i == 2:
            trade = record(i + 1, mode="menu", menu={"kind": "container", "barter": {"your_gold": 100}})
            p.observe(dict(trade, model_obs=enter["model_obs_after"]))
        p.observe(record(i + 1))
    others = [dict(target, ref="def"), dict(target, dead=True), dict(target, static=True)]
    view = dict(cell="aa", target=target, survey=others)
    p.annotate_searches(view)
    assert target["recent_visits"] == {"dialogues": 2, "barter_opened": 1}
    assert not any("recent_visits" in other for other in others)
    other = dict(others[0], ref="abc")
    p.annotate_searches(dict(cell="bb", target=other))
    assert "recent_visits" not in other


def test_route_cycle_uses_selected_ref_from_before_movement_and_allows_real_detours():
    def walk(i, x, ref="AA"):
        turn = record(i, pos=[x, 10, 0], last={"result": {"outcome": "timeout"}})
        turn["action"] = {"type": "go_to", "ref": ref} if i % 2 else {"type": "travel", "option": 0}
        turn["model_obs"] = {"survey": [{"i": 0, "ref": ref, "static": False}]}
        turn["model_obs_after"]["survey"] = [{"i": 0, "ref": "CC"}]
        return turn

    progress = Progress()
    progress.observe(walk(-1, -1000))
    for i in range(8):
        progress.observe(walk(i, (i % 2) * 600 + i * 4))
        if i == 3:
            assert "AA" in progress.alert and not progress.stalled
    assert progress.stalled and "Survey exit" in progress.failure("stalled", None)["next_attempt"]
    for mode in ("different", "progress", "detour"):
        progress = Progress()
        for i in range(10):
            x = (i % 2) * 600 if mode == "different" or (mode == "detour" and i < 3) else i * 500
            progress.observe(walk(i, x, "BB" if mode == "different" and i % 2 else "AA"))
            assert not progress.alert and not progress.stalled


def test_repeated_speech_and_tiny_shifts_do_not_mask_a_stall():
    def repeated(i, **changes):
        view = dict(
            pos=[i % 5, 0, 0],
            nearby=[{"ref": "a", "dist": 210 + i % 5, "dead": False, "health_pct": 100}],
            heard=["Please make room"] if i % 3 == 0 else [],
        )
        turn = record(i, **{**view, **changes})
        turn["action"] = {
            "type": ["look", "retreat", "wait", "move", "inspect", "listen", "survey"][i % 7],
            "dir": str(i),
        }
        return turn

    p = Progress()
    for i in range(24):
        p.observe(repeated(i))
        if i == 11:
            assert p.alert and "sidestep" in p.alert and not p.stalled
    assert p.stalled
    for change in [
        {"pos": [150, 0, 0]},
        {"menu": {"kind": "dialogue"}},
        {"hp": 65},
        {"cell": "bb"},
        {"heard": ["A new line", "Please make room"]},
        {"nearby": [{"ref": "a", "dead": False, "dist": 80, "health_pct": 100}]},
        {"nearby": [{"ref": "a", "dead": False, "dist": 210, "health_pct": 50}]},
        {"nearby": [{"ref": "b", "dead": False, "dist": 210, "health_pct": 100}]},
    ]:
        p = Progress()
        for i in range(24):
            p.observe(repeated(i, **(change if i == 15 else {})))
        assert not p.stalled and not p.alert


@pytest.mark.parametrize("source, stalled", [("idle", False), ("here", True)])
def test_waiting_for_a_plan_is_not_a_stall(source, stalled):
    """rt_shara_04 ended as stalled after five seconds of standing by for Sonnet's plan (AI-537)."""
    p = Progress()
    for i in range(12):
        p.observe({**record(i), "action": {"type": "wait", "ms": 1000}, "decision": {"from": source}})
    assert p.stalled is stalled
