"""Swing doors: the game reports no open/shut state, and a door's starting state is unknown (saves keep
doors as left; people open and shut them). The harness claims a state only from proof: a forward walk
stopped at the door shows it shut, and each activation since flips that (AI-259)."""

from types import SimpleNamespace

from vibqa.play import protocol as P
from vibqa.play import skills, vision

GATE, LOAD, CHANEL = "00035666", "000272C7", "0002BA87"


def _session():
    return SimpleNamespace(
        names_index=SimpleNamespace(load_doors={LOAD}),
        gate_toggles={}, gate_known={}, stuck_targets={CHANEL: 4, "00000999": 4},
    )


def _obs(target=GATE, *, form_type=24, cell="00028993", mode=1, hud=(), key_down=1, pos=(0.0, 0.0, 0.0),
         frames=180):
    return {
        "mode": mode, "cell_id": cell, "hud": list(hud), "delivered": {"key_down": key_down},
        "pos": list(pos), "rot": [0.0, 0.0, 0.0], "frames_run": frames,
        "target": {"ref": f"0x{target}", "form_type": form_type} if target else None,
        "nearby": [
            {"ref": f"0x{GATE}", "ft": 24, "pos": [0.0, 37.0, 76.0]},  # just ahead, up the stairs
            {"ref": f"0x{CHANEL}", "ft": 35, "pos": [224.0, 0.0, 0.0]},
            {"ref": "0x00000999", "ft": 35, "pos": [4000.0, 0.0, 0.0]},  # far across the cell
        ],
    }


def _activate():
    return P.compile_action({"type": "activate"}, 7).text()


def _forward():
    move = {"type": "move", "dir": "forward", "ms": 1500.0, "stop_on_target": False}
    return P.compile_action(move, 7).text()


def test_an_untouched_door_has_no_claimed_state():
    s = _session()
    assert skills.gate_state(s, GATE) is None and skills.swing_note(s, GATE) is None


def test_an_activation_alone_says_only_that_it_flips():
    # v17f: the save had the door open; Haiku's one activation shut it while the harness said "open".
    s = _session()
    skills.note_gate_toggle(s, _obs(), _obs(), _activate())
    assert skills.gate_state(s, GATE) is None
    assert "may have started either way" in skills.swing_note(s, GATE)
    assert s.stuck_targets == {"00000999": 4}  # a possible opening near Chanel clears her give-up


def test_walking_into_the_door_proves_it_shut_and_activations_flip_from_there():
    s = _session()
    stopped = _obs(pos=(0.05, 0.03, 0.0))
    skills.note_gate_toggle(s, _obs(), stopped, _forward())
    assert skills.gate_state(s, GATE) == "shut"
    assert skills.swing_note(s, GATE).startswith("shut: walking into it did not move you")
    skills.note_gate_toggle(s, _obs(), _obs(), _activate())
    assert skills.gate_state(s, GATE) == "open"
    assert skills.swing_note(s, GATE).startswith("open: it stopped you while shut")
    skills.note_gate_toggle(s, _obs(), _obs(), _activate())
    assert skills.gate_state(s, GATE) == "shut"


def test_only_a_stopped_forward_walk_facing_a_near_swing_door_is_proof():
    s = _session()
    cases = [
        (_obs(), _obs(pos=(0.0, 20.0, 0.0)), _forward()),  # moved: the way is open
        (_obs(), _obs(pos=(0.05, 0.0, 0.0)), P.compile_action({"type": "wait", "ms": 1000.0}, 7).text()),
        (_obs(), _obs(pos=(0.05, 0.0, 0.0), frames=5), _forward()),  # too short to tell
        (dict(_obs(), rot=[0.0, 3.1416, 0.0]), _obs(pos=(0.05, 0.0, 0.0)), _forward()),  # facing away
    ]
    for before, after, compiled in cases:
        skills.note_gate_toggle(s, before, after, compiled)
    assert s.gate_known == {}


def test_the_model_sees_the_swing_note_on_local_gates_only():
    # The note is added where `passage` is (vision.orient). bb60 v15x: a check before orient never matched.
    s = _session()
    s.gate_known[GATE] = "shut"
    s.area_history = ["00028993"]
    s.new_game = False
    s.cur = _obs()
    s.world = SimpleNamespace(
        door_destination=lambda ref: "" if ref == GATE else "00000844", place=lambda c: c,
    )
    visible = {"target": {"ref": GATE, "type": "DOOR"}, "nearby": [{"ref": LOAD, "type": "DOOR"}]}
    vision.orient(s, visible)
    assert visible["target"]["passage"] == "local gate"
    assert visible["target"]["swing"].startswith("shut:")
    assert "swing" not in visible["nearby"][0]


def test_a_shut_gate_too_close_to_aim_at_says_to_step_back():
    # v15an t25-29: 38 units from Anvil's Wooden Gate, its centre 48 above, nothing under the crosshair.
    s = _session()
    s.gate_known[GATE] = "shut"
    s.area_history = ["00028993"]
    s.new_game = False
    s.cur = _obs()
    s.world = SimpleNamespace(door_destination=lambda ref: "", place=lambda c: c)
    visible = {"target": None, "nearby": [{"ref": GATE, "type": "DOOR", "dist": 38}]}
    vision.orient(s, visible)
    assert "move back about one step" in visible["nearby"][0]["swing"]
    visible = {"target": None, "nearby": [{"ref": GATE, "type": "DOOR", "dist": 90}]}
    vision.orient(s, visible)
    assert "move back" not in visible["nearby"][0]["swing"]


def test_failures_against_a_person_count_only_where_they_failed():
    # bb60 v15y: Chanel was refused with a mapped 2,037 route on four failures from earlier sessions.
    s = _session()
    s.stuck_targets = {CHANEL: 4, "00000777": 4}
    s.stuck_where = {CHANEL: [[0.0, 0.0, 0.0]] * 4}
    assert skills.given_up(s, CHANEL, "NPC_", [100.0, 0.0, 0.0]) == 4  # still standing there
    assert skills.given_up(s, CHANEL, "NPC_", [3183.0, -251.0, 0.0]) == 0  # moved since
    assert skills.given_up(s, "00000777", "NPC_", [0.0, 0.0, 0.0]) == 0  # replayed: no position kept
    assert skills.given_up(s, "00000777", "BOOK", None) == 4  # an object stays put


def test_walks_that_failed_farther_away_prove_nothing_for_who_stands_before_it():
    # vanilla_new_evil_071: four walks ended on the deck of Old Bridge, 290 above the Rotten Box. Then she was
    # below the bridge, 57 units from it.
    box, at = "000191F4", [17101.0, 27019.0, 29.0]
    s = _session()
    s.stuck_targets = {box: 4}
    s.stuck_where = {box: [[*at, None, [17146.0, 27010.0, 324.0]]] * 4}
    there = {"ref": "0x" + box, "base": "0x000191F5", "ft": 23, "pos": at}
    for pos, counted in (([17061.0, 26978.0, 27.0], 0), ([17244.0, 26988.0, 301.0], 4)):
        s.cur = {**_obs(), "pos": pos, "nearby": [there]}
        assert skills.given_up(s, box, "CONT", at) == counted
    s.cur = {**_obs(), "pos": [17061.0, 26978.0, 27.0], "nearby": []}  # in another place: no distance
    assert skills.given_up(s, box, "CONT", at) == 4


def test_failures_at_a_locked_door_count_while_it_bars_the_way(monkeypatch):
    # shara_after_014: Orok gro-Ghoth unlocked his door and walked past her, and could "not be reached".
    s = _session()
    s.cur = _obs()
    s.stuck_targets = {CHANEL: 4, "00000777": 4}
    s.stuck_where = {ref: [[0.0, 0.0, 0.0, GATE]] * 3 + [[0.0, 0.0, 0.0]] for ref in s.stuck_targets}
    way = {"through": True, "seen": "shut"}
    monkeypatch.setattr(skills, "_through", lambda *a: way["through"])
    monkeypatch.setattr(skills, "gate_seen", lambda *a: way["seen"])
    monkeypatch.setattr(skills, "_find", lambda obs, ref: {"pos": [0.0, 0.0, 0.0]})
    monkeypatch.setattr(skills, "nav_for", lambda *a: None)
    s.cur["pos"] = [0.0, -100.0, 0.0]
    for ref, kind in ((CHANEL, "NPC_"), ("00000777", "BOOK")):
        way.update(through=True, seen="shut")
        assert skills.given_up(s, ref, kind, [100.0, 0.0, 0.0]) == 4
        way.update(seen="open")
        assert skills.given_up(s, ref, kind, [100.0, 0.0, 0.0]) == 1
        way.update(through=False, seen="shut")  # he has come out, and it has fallen shut behind him
        assert skills.given_up(s, ref, kind, [100.0, 0.0, 0.0]) == 1


def test_activations_that_swing_nothing_are_not_counted():
    s = _session()
    cases = [
        (_obs(LOAD), _obs(LOAD), _activate()),  # a load door changes place, it does not swing
        (_obs(hud=["Average"]), _obs(hud=["Average"]), _activate()),  # locked: the lock prompt stays
        (_obs(), _obs(mode=0), _activate()),  # lock-pick menu
        (_obs(), _obs(cell="00000844"), _activate()),
        (_obs(), _obs(key_down=0), _activate()),
        (_obs(form_type=23), _obs(), _activate()),  # a container
        (_obs(), _obs(), P.compile_action({"type": "wait", "ms": 100.0}, 7).text()),
    ]
    for before, after, compiled in cases:
        skills.note_gate_toggle(s, before, after, compiled)
    assert s.gate_toggles == {} and s.stuck_targets[CHANEL] == 4
    assert skills.gate_state(s, LOAD) is None


def test_a_gate_that_stops_you_after_you_opened_it_is_called_not_passable():
    # v15at: a raised Iron Gate outside Skingrad stopped DeepSeek shut, then again once opened.
    s = _session()
    stopped = _obs(pos=(0.05, 0.03, 0.0))
    skills.note_gate_toggle(s, _obs(), stopped, _forward())
    skills.note_gate_toggle(s, _obs(), _obs(), _activate())
    assert skills.gate_state(s, GATE) == "open"
    skills.note_gate_toggle(s, _obs(), stopped, _forward())
    note = skills.swing_note(s, GATE)
    assert note.startswith("not passable from here") and "Do not activate it again" in note
