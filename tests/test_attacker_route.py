"""AI-362. A refused finish must change both the guide and the executable travel option."""

from types import SimpleNamespace

import pytest

from vibqa.play import attacker_route, attackers, skills, vision
from vibqa.play.session import PlaySession

REF = "FF00205C"
EXIT = "0001D0E3"
PORTAL = "000C6C2F"
STONE = {"target": {"ref": "0001D4E0", "base": "000CA21D"}}


def _door(ref, link, cell, z):
    return SimpleNamespace(ref=ref, link=link, cell=cell, approach=[0, 0, z], kind="DOOR")


@pytest.fixture
def tower(monkeypatch):
    monkeypatch.setenv("VIBQA_DUEL_RETURN_ATTACKER", "1")
    # Two disconnected floors, joined by a reciprocal portal. Two exits to one
    # worldspace. Only the low exterior landing connects to the Scamp.
    doors = [
        _door(0x1D0E3, 0x220A0, 1, 0), _door(0x220A0, 0x1D0E3, 2, 0),
        _door(0x85FA6, 0x33B65, 1, 1000), _door(0x33B65, 0x85FA6, 2, 1000),
        _door(0xC6C2F, 0xC529F, 1, 1000), _door(0xC529F, 0xC6C2F, 1, 0),
    ]
    world = SimpleNamespace(
        _by_ref={d.ref: d for d in doors}, place=lambda _: "Plane of Oblivion",
        _cell_name=lambda _: "Tower", worldspace=lambda c: "000000AB" if int(c, 16) == 2 else None,
    )
    tower_grid = SimpleNamespace(pts=[[0, 0, 0], [0, 0, 1000]], adj=[[], []])
    ground = SimpleNamespace(anchored_route=lambda a, b: [b] if a[2] == b[2] else [])
    nav = SimpleNamespace(for_cell=lambda c: tower_grid if c == 1 else None, for_world=lambda w: ground)
    s = SimpleNamespace(
        opt=SimpleNamespace(goal="kvatch_sigil"), attempt=0, turns=[], world=world, nav=nav,
        goal={"finish_targets": ["Sigil Stone"]}, survey_query="Sigil Stone", survey=[{"i": 0}],
        name_of=lambda ref, base: "Scamp" if ref == REF else "Sigil Stone", new_game=False,
        _attackers={REF: dict(cell="00000002", pos=[4000, 0, 0], base="0002D802", dead=False)},
    )
    for door in (doors[1], doors[3]):
        s.turns.append(dict(
            attempt=0, seq=len(s.turns),
            before=dict(cell_id="00000002", target={"ref": f"{door.ref:08X}"}),
            after=dict(cell_id="00000001", pos=door.approach),
        ))
    return s


def _view(s, turn, z=1000, target=None, cell=1, x=0):
    s.cur = dict(cell_id=f"{cell:08X}", pos=[x, 0, z], rot=[0, 0, 0], target={"ref": target})
    view = dict(mode="game", walkthrough={"instruction": "Go up"}, floor_route={"doors": ["old"]})
    attacker_route.annotate(s, s.cur, view, turn)
    return view


def test_return_to_ground_and_travel_to_the_last_sighting(tower, monkeypatch):
    s = tower
    assert attackers.finish_refusal(s, {"type": "activate"}, STONE)["attackers_alive"] == [REF]
    attacker_route.begin(s, 186)
    view = _view(s, 187)
    assert view["survey"][0]["via_ref"] == PORTAL
    assert [row["ref"] for row in view["floor_route"]["doors"]] == [PORTAL, EXIT]
    assert PORTAL in view["walkthrough"]["instruction"]
    assert "Go up" not in str(view) and s.survey_query is None
    consult = PlaySession._skill_for(s, {"type": "consult", "topic": "guide"})
    assert consult()["passage"] == view["walkthrough"]
    monkeypatch.setattr(skills, "travel", lambda session, pos, door=None: (pos, door))
    assert vision.approach(s, s.survey[0]) == ([0, 0, 1000], PORTAL)
    # Same turn may be compiled for the journal and for the next decision.
    assert _view(s, 187) == view
    activate = _view(s, 196, target=PORTAL)
    assert "Activate" in activate["walkthrough"]["instruction"] and not s.survey
    assert _view(s, 197, z=0)["survey"][0]["via_ref"] == EXIT
    assert "survey" not in _view(s, 198, z=1000, cell=2)  # bridge has no route
    _view(s, 199, z=0, cell=2)
    assert vision.approach(s, s.survey[0]) == ([4000, 0, 0], None)
    s._attackers[REF]["pos"] = [4700, 0, 0]
    assert _view(s, 200, z=0, cell=2)["survey"][0]["pos"] == [4700, 0, 0]
    assert "survey" not in _view(s, 201, z=0, cell=2, x=4700)
    assert attackers.finish_refusal(s, {"type": "activate"}, STONE)
    attackers.observe(s, {"nearby": [dict(ft=36, ref=REF, dead=1)]})
    assert _view(s, 202)["walkthrough"]["instruction"] == "Go up"
    assert not s.survey and not attackers.finish_refusal(s, {"type": "activate"}, STONE)


def test_deadline_and_disappearance_do_not_clear_the_ledger(tower):
    attacker_route.begin(tower, 2)
    deadline = tower._attacker_search.deadline
    assert _view(tower, deadline - 1)["attacker_search"]["turns_left"] == 1
    attackers.observe(tower, {"nearby": []})
    attacker_route.begin(tower, deadline - 1)
    assert _view(tower, deadline)["search_expired"]["ref"] == REF
    assert not tower.survey and attackers.finish_refusal(tower, {"type": "activate"}, STONE)


@pytest.mark.parametrize("bad", ["previous_attempt", "unpaired", "unconfirmed_landing"])
def test_no_unverified_shortcut_from_the_tower(tower, bad):
    if bad == "previous_attempt":
        tower.turns[0]["attempt"] = 1
    elif bad == "unpaired":
        tower.world._by_ref[0x1D0E3].link = None
    else:
        tower.turns[0]["after"]["pos"] = [0, 0, 1000]
    attacker_route.begin(tower, 1)
    view = _view(tower, 2)
    assert "No connected route" in view["walkthrough"]["instruction"]
    assert not tower.survey and "floor_route" not in view


def test_disabled_or_other_goal_keeps_the_guide_and_survey(tower, monkeypatch):
    tower.opt.goal = "other"
    attacker_route.begin(tower, 1)
    assert "attacker_search" not in _view(tower, 2)
    tower.opt.goal = "kvatch_sigil"
    monkeypatch.delenv("VIBQA_DUEL_RETURN_ATTACKER")
    attacker_route.begin(tower, 1)
    assert _view(tower, 2)["walkthrough"]["instruction"] == "Go up"
    assert tower.survey == [{"i": 0}]


def test_active_travel_is_replanned_in_situation_mode(tower, tmp_path):
    from vibqa.play.situation_v1.runner import SituationController

    s = tower
    s.dir, s.build, s.rules, s.opt.from_node = tmp_path, {}, "", None
    calls = []

    def decide(mobs, *args, **kwargs):
        calls.append(mobs)
        return {"action": {"type": "travel", "option": 0}}, {"source": "model"}

    s._decide_classic = decide
    ctrl = SituationController(s)
    s._attackers[REF].update(hp=70.0, world_frame=180 * 60)
    attacker_route.begin(s, 186)
    for i, z in enumerate((1000, 0), 187):
        view = _view(s, i, z=z)
        s.cur.update(mode=1, cflags=1, hp=176, world_frame=i * 60, nearby=[])
        view.update(v=3, cell="Tower", hp=176, max_hp=176, nearby=[])
        ctrl.decide(view, i, "")
        assert ctrl.tracker.state.active_commitment is None
    assert [c["survey"][0]["via_ref"] for c in calls] == [PORTAL, EXIT]
    assert all(c["unresolved_attackers"]["count"] == 1 for c in calls)
    for age, call in enumerate(calls, 7):
        pending = call["unresolved_attackers"]
        assert pending["objective"] == call["attacker_search"]["ref"] == REF
        assert pending["foes"][0]["last_seen"] == {
            "cell": "00000002", "pos": [4000, 0, 0], "hp": 70.0, "seconds_ago": age,
        }


def test_target_changes_only_after_death_and_old_attempt_does_not_leak(tower):
    s = tower
    s._attackers["FF000002"] = dict(s._attackers[REF])
    attacker_route.begin(s, 1)
    assert _view(s, 2)["attacker_search"]["ref"] == REF
    attackers.observe(s, {"nearby": [dict(ft=36, ref=REF, dead=1)]})
    assert _view(s, 3)["attacker_search"]["ref"] == "FF000002"
    s.attempt += 1
    assert "attacker_search" not in _view(s, 4)
    assert not s.survey


def test_search_leg_is_never_offered_as_an_escape(tower):
    from vibqa.play.situation_v1.dynamics import PriorRegistry
    from vibqa.play.situation_v1.options import generate_options
    from vibqa.play.situation_v1.tracking import SituationTracker

    attacker_route.begin(tower, 186)
    obs = _view(tower, 187, cell=2, z=0)
    foe = dict(ref=REF, ft=36, pos=[0, 200, 0], hostile=1, dead=0, hp=70, los=1)
    tower.cur.update(mode=1, cflags=0, hp=25, world_frame=60, nearby=[foe])
    obs.update(hp=25, max_hp=176, nearby=[dict(ref=REF, type="CREA", name="Scamp", dist=200,
                                               hostile=True, dead=False, bearing_deg=0, dz=0)])
    state = SituationTracker(PriorRegistry().lookup).update(tower.cur, obs)
    options, _ = generate_options(state, obs)
    assert not any(o.option_id == "escape_via_travel" for o in options)
    del obs["attacker_search"]
    control, _ = generate_options(state, obs)
    assert any(o.option_id == "escape_via_travel" for o in control)
