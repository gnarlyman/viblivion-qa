"""Unit, isolation, and shadow-replay tests for experimental Situation Model v1."""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path

import pytest

from vibqa.play.cli import add_play_parser
from vibqa.play.session import PlayOptions, driver_rules
from vibqa.play.situation_v1.anomaly import AnomalyOracle
from vibqa.play.situation_v1.dynamics import (
    PriorRegistry,
    predict_exchange,
    smith_focus_order,
    update_priors_from_step,
)
from vibqa.play.situation_v1.learn import learn_from_sessions
from vibqa.play.situation_v1.memory import SituationMemory
from vibqa.play.situation_v1.options import generate_options
from vibqa.play.situation_v1.reflex import (
    ATTACK_SLICE_NORMAL_FRAMES,
    ATTACK_SLICE_URGENT_FRAMES,
    arm_commitment,
    attack_slice_frames,
    evaluate_reflex,
)
from vibqa.play.situation_v1.runner import SituationController, run_shadow
from vibqa.play.situation_v1.tactics import TacticalField
from vibqa.play.situation_v1.tracking import SituationTracker
from vibqa.web.ai_start import StartRun


def _raw_obs(
    *,
    world_frame: int = 60,
    cell_id: str = "0x00001000",
    pos: list[float] | None = None,
    hp: float = 100.0,
    mp: float = 50.0,
    nearby: list[dict] | None = None,
    mode: int = 1,
) -> dict:
    return {
        "v": 1,
        "world_frame": world_frame,
        "cell_id": cell_id,
        "cflags": 1,
        "mode": mode,
        "pos": pos or [0.0, 0.0, 0.0],
        "rot": [0.0, 0.0],
        "hp": hp,
        "mp": mp,
        "fatigue": 100.0,
        "nearby": nearby or [],
        "possessions": {"max_hp": 100.0, "max_mp": 50.0},
    }


def _model_obs(
    *,
    mode: str = "game",
    hp: float = 100.0,
    nearby: list[dict] | None = None,
    pathgrid: dict | None = None,
    cover_candidates: list[dict] | None = None,
    injury: dict | None = None,
) -> dict:
    out: dict = {
        "v": 3,
        "mode": mode,
        "cell": "TestCell",
        "hp": hp,
        "max_hp": 100.0,
        "mp": 50.0,
        "max_mp": 50.0,
        "yaw_deg": 0.0,
        "pitch_deg": 0.0,
        "nearby": nearby or [],
    }
    if pathgrid is not None:
        out["pathgrid"] = pathgrid
    if cover_candidates is not None:
        out["cover_candidates"] = cover_candidates
    if injury is not None:
        out["injury"] = injury
    return out


def test_one_way_import_isolation() -> None:
    """Nothing in src/vibqa/play/*.py may have a top-level import of situation_v1."""
    play_dir = Path(__file__).resolve().parents[1] / "src" / "vibqa" / "play"
    for py_file in play_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "situation_v1" not in alias.name, f"Top-level import in {py_file.name}"
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                assert "situation_v1" not in mod, f"Top-level from-import in {py_file.name}"


def test_classic_defaults_unchanged() -> None:
    """Classic remains the default across PlayOptions, CLI parser, and WebUI StartRun."""
    assert PlayOptions().decision_mode == "classic"
    parser = argparse.ArgumentParser()
    add_play_parser(parser.add_subparsers(dest="cmd", required=True))
    args = parser.parse_args(["play", "start", "--build-id", "1"])
    assert args.decision_mode == "classic"
    args_sit = parser.parse_args(["play", "start", "--build-id", "1", "--decision-mode", "situation-v1"])
    assert args_sit.decision_mode == "situation-v1"

    req = StartRun(build_id=1, goal="new_game", driver="mock", model="noop")
    assert req.decision_mode == "classic"
    req_sit = StartRun(build_id=1, goal="new_game", driver="mock", model="noop", decision_mode="situation-v1")
    assert req_sit.decision_mode == "situation-v1"

    classic_rules = driver_rules(PlayOptions(goal="new_game", senses=3, decision_mode="classic"))
    sit_rules = driver_rules(PlayOptions(goal="new_game", senses=3, decision_mode="situation-v1"))
    assert len(classic_rules) > 20_000
    assert len(sit_rules) < 4_000
    assert "Situation Model v1" in sit_rules


def test_nearby_hostiles_only_wind_up_during_observed_attack() -> None:
    # The shim uses a hex prefix, while the visible row has the normalized ID.
    actor = dict(ref="0xFF000D78", ft=35, pos=[0.0, 33.0, 0.0], hostile=1, dead=0)
    model = _model_obs(nearby=[
        dict(ref="FF000D78", type="NPC_", name="Bandit", dist=33.0, hostile=True, dead=False)
    ])
    tracker = SituationTracker(PriorRegistry().lookup, save_lineage_id="mine")
    for frame, act in enumerate((None, -1, 2, 3, 6, 7, 8, None), start=1):
        raw = _raw_obs(world_frame=frame * 10, nearby=[{**actor, **({} if act is None else {"act": act})}])
        track = tracker.update(raw, model).tracks["FF000D78"]
        assert track.hostile and track.time_to_contact_s == 0
        assert track.intent.value == ("windup" if act == 2 else "in_reach")
        assert track.intent.source == ("engine" if act == 2 else "inferred")


def test_tracker_world_frame_kinematics_and_lineage_rollback() -> None:
    tracker = SituationTracker(PriorRegistry().lookup, save_lineage_id="node_A")
    # Frame 60: wolf 400u away
    r1 = _raw_obs(
        world_frame=60,
        nearby=[
            {
                "ref": "0x000000AA",
                "ft": 36,
                "pos": [0.0, 400.0, 0.0],
                "dist": 400.0,
                "hostile": 1,
                "dead": 0,
                "hp": 60.0,
            }
        ],
    )
    m1 = _model_obs(
        nearby=[
            {
                "ref": "0x000000AA",
                "type": "CREA",
                "name": "Timber Wolf",
                "dist": 400.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            }
        ]
    )
    s1 = tracker.update(r1, m1)
    assert s1.discontinuity == "first_obs"

    # Frame 120 (1.0s later): wolf closed to 200u -> closing speed = 200 u/s
    r2 = _raw_obs(
        world_frame=120,
        nearby=[
            {
                "ref": "0x000000AA",
                "ft": 36,
                "pos": [0.0, 200.0, 0.0],
                "dist": 200.0,
                "hostile": 1,
                "dead": 0,
                "hp": 60.0,
            }
        ],
    )
    m2 = _model_obs(
        nearby=[
            {
                "ref": "0x000000AA",
                "type": "CREA",
                "name": "Timber Wolf",
                "dist": 200.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            }
        ]
    )
    s2 = tracker.update(r2, m2)
    assert s2.discontinuity is None
    wolf = s2.tracks["0x000000AA"]
    assert abs(wolf.radial_closing_speed - 200.0) < 1.0
    assert wolf.intent.value == "approach"
    assert wolf.time_to_contact_s is not None and wolf.time_to_contact_s < 1.0

    # Rollback to earlier save lineage clears world-local tracks
    tracker.rollback_to_lineage("node_earlier")
    assert tracker.state.tracks == {}
    assert tracker.state.discontinuity == "reload"


def test_combat_dynamics_smith_rule_and_online_prior_update() -> None:
    tracker = SituationTracker(PriorRegistry().lookup)
    # Two hostiles: a nearly-dead high-DPS Scamp vs a full-HP Bandit
    raw = _raw_obs(
        world_frame=120,
        nearby=[
            {
                "ref": "0x00000001",
                "ft": 35,
                "pos": [0.0, 120.0, 0.0],
                "dist": 120.0,
                "hostile": 1,
                "dead": 0,
                "hp": 120.0,
            },
            {
                "ref": "0x00000002",
                "ft": 36,
                "pos": [30.0, 130.0, 0.0],
                "dist": 133.0,
                "hostile": 1,
                "dead": 0,
                "hp": 15.0,
            },
        ],
    )
    mod = _model_obs(
        nearby=[
            {
                "ref": "0x00000001",
                "type": "NPC_",
                "name": "Bandit",
                "dist": 120.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            },
            {
                "ref": "0x00000002",
                "type": "CREA",
                "name": "Stunted Scamp",
                "dist": 133.0,
                "bearing_deg": 12.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            },
        ]
    )
    state = tracker.update(raw, mod)
    ordered = smith_focus_order(state.live_hostiles())
    # Smith's rule prioritizes finishing the low-HP Scamp first to eliminate its DPS!
    assert ordered[0].ref_id == "0x00000002"

    forecast = predict_exchange(state, style="guarded")
    assert forecast.focus_order[0] == "0x00000002"
    assert forecast.ttk_p50_s > 0.0

    # Online Bayesian update reacts when enemy deals a heavy hit
    scamp = state.tracks["0x00000002"]
    before_dps = scamp.threat.expected_dps
    scamp.threat.update_observed_hit(65.0)
    assert scamp.threat.expected_dps > before_dps


def test_tactical_field_revises_blocked_edge_and_cards_mask_ledge_backpedal() -> None:
    tracker = SituationTracker(PriorRegistry().lookup)
    raw = _raw_obs(
        world_frame=60,
        nearby=[
            {
                "ref": "0x000000B1",
                "ft": 36,
                "pos": [0.0, 130.0, 0.0],
                "dist": 130.0,
                "hostile": 1,
                "dead": 0,
                "hp": 50.0,
            },
            {"ref": "0x000000D1", "ft": 24, "pos": [200.0, 0.0, 0.0], "dist": 200.0, "hostile": 0, "dead": 0},
        ],
    )
    mod = _model_obs(
        nearby=[
            {
                "ref": "0x000000B1",
                "type": "CREA",
                "name": "Timber Wolf",
                "dist": 130.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            },
            {
                "ref": "0x000000D1",
                "type": "DOOR",
                "name": "Door to Corridor",
                "dist": 200.0,
                "bearing_deg": 90.0,
                "dz": 0.0,
            },
        ],
        pathgrid={"on_pathgrid": False, "distance_to_path": 90.0, "dz_to_path": 240.0},
    )
    state = tracker.update(raw, mod)
    field = TacticalField()
    spots = field.build_spots(state, mod)
    assert len(spots) == 1
    initial_conf = spots[0].traversable.confidence

    # Observed blocked motion downgrades traversability confidence
    field.record_failed_motion("door:0x000000D1")
    spots_after = field.build_spots(state, mod)
    assert spots_after[0].traversable.confidence < initial_conf

    # Two-stage card retrieval: ledge card fires and masks backpedal; potion card does NOT fire (0 potions)
    mem = SituationMemory.load_default()
    cards, masked = mem.retrieve(state)
    card_ids = {c.card_id for c in cards}
    assert "combat.ledge.no_backpedal" in card_ids
    assert "backpedal" in masked
    assert "survival.low_hp.instant_potion" not in card_ids

    options, _ = generate_options(state, mod, masked_kinds=masked)
    assert all(o.kind != "backpedal" for o in options)


def test_anomaly_oracle_flags_teleport_and_quarantines_priors() -> None:
    tracker = SituationTracker(PriorRegistry().lookup)
    oracle = AnomalyOracle()
    s1 = tracker.update(_raw_obs(world_frame=60, pos=[0.0, 0.0, 0.0], hp=100.0), _model_obs(hp=100.0))
    # 10 frames (0.167s) later: jumped 1000 units horizontally + lost 40 HP with no hostiles
    s2 = tracker.update(_raw_obs(world_frame=70, pos=[1000.0, 0.0, 0.0], hp=60.0), _model_obs(hp=60.0))
    anoms = oracle.check(s1, s2, {"type": "move", "dir": "forward", "ms": 200})
    kinds = {a.kind for a in anoms}
    assert "teleport_or_clip" in kinds
    assert "impossible_damage" in kinds
    # Quarantined prior update is a safe no-op
    update_priors_from_step(s1, s2, anomalous=True)

    # Slow downhill walk (-411u over 10.35s = 40 u/s) is NOT a fall_through anomaly
    s3 = tracker.update(_raw_obs(world_frame=691, pos=[1000.0, 0.0, -411.0], hp=60.0), _model_obs(hp=60.0))
    assert all(a.kind != "fall_through" for a in oracle.check(s2, s3))

    # True high-speed drop (-400u in 0.5s = 800 u/s) IS flagged as fall_through
    s4 = tracker.update(_raw_obs(world_frame=721, pos=[1000.0, 0.0, -811.0], hp=60.0), _model_obs(hp=60.0))
    assert any(a.kind == "fall_through" for a in oracle.check(s3, s4))


def test_shadow_mode_replays_classic_turns(tmp_path: Path) -> None:
    sdir = tmp_path / "classic_run_001"
    sdir.mkdir()
    turns = [
        {
            "turn": 0,
            "action": {"type": "go_to", "ref": "0x000000D1"},
            "before": _raw_obs(world_frame=60, pos=[0.0, 0.0, 0.0], hp=100.0),
            "model_obs": _model_obs(hp=100.0),
        },
        {
            "turn": 1,
            "action": {"type": "attack", "ref": "0x000000B1"},
            "before": _raw_obs(
                world_frame=120,
                pos=[10.0, 0.0, 0.0],
                hp=95.0,
                nearby=[
                    {
                        "ref": "0x000000B1",
                        "ft": 36,
                        "pos": [10.0, 120.0, 0.0],
                        "dist": 120.0,
                        "hostile": 1,
                        "dead": 0,
                        "hp": 50.0,
                    }
                ],
            ),
            "model_obs": _model_obs(
                hp=95.0,
                nearby=[
                    {
                        "ref": "0x000000B1",
                        "type": "CREA",
                        "name": "Timber Wolf",
                        "dist": 120.0,
                        "bearing_deg": 0.0,
                        "dz": 0.0,
                        "hostile": True,
                        "dead": False,
                    }
                ],
            ),
        },
    ]
    (sdir / "turns.jsonl").write_text("\n".join(json.dumps(t) for t in turns) + "\n", encoding="utf-8")

    summary = run_shadow(sdir)
    assert summary["turns_processed"] == 2
    assert summary["combat_turns"] == 1
    out_dir = Path(summary["out_dir"])
    assert (out_dir / "beliefs.jsonl").is_file()
    assert (out_dir / "forecasts.jsonl").is_file()
    assert (out_dir / "anomalies.jsonl").is_file()
    assert (out_dir / "summary.json").is_file()


def test_live_run_calibration_refinements() -> None:
    """Verify the 4 refinements from live run 20261219_234848_e93e."""
    mem = SituationMemory.load_default()
    tracker = SituationTracker(PriorRegistry().lookup)

    # 1. navigation.off_pathgrid.rejoin suppressed on cell_change and small doorway offsets
    s_cell1 = tracker.update(
        _raw_obs(world_frame=60, cell_id="0x00001000"),
        _model_obs(pathgrid={"on_pathgrid": False, "distance_to_path": 30.0, "dz_to_path": 5.0}),
    )
    cards1, _ = mem.retrieve(s_cell1)
    assert "navigation.off_pathgrid.rejoin" not in {c.card_id for c in cards1}

    s_cell2 = tracker.update(
        _raw_obs(world_frame=120, cell_id="0x00002000"),
        _model_obs(pathgrid={"on_pathgrid": False, "distance_to_path": 120.0, "dz_to_path": 10.0}),
    )
    assert s_cell2.discontinuity == "cell_change"
    cards2, _ = mem.retrieve(s_cell2)
    assert "navigation.off_pathgrid.rejoin" not in {c.card_id for c in cards2}

    # Fires once settled in the same cell well off-grid
    s_off = tracker.update(
        _raw_obs(world_frame=180, cell_id="0x00002000"),
        _model_obs(pathgrid={"on_pathgrid": False, "distance_to_path": 120.0, "dz_to_path": 10.0}),
    )
    cards3, _ = mem.retrieve(s_off)
    assert "navigation.off_pathgrid.rejoin" in {c.card_id for c in cards3}

    # 2 & 3. Wounded vs Imp (46.8% HP) does not blindly recommend "commit", and retains fallback options
    r_imp = _raw_obs(
        world_frame=240,
        cell_id="0x00002000",
        hp=46.8,
        nearby=[
            {
                "ref": "0xFF001E67",
                "ft": 36,
                "pos": [0.0, 200.0, 0.0],
                "dist": 200.0,
                "hostile": 1,
                "dead": 0,
                "hp": 60.0,
            }
        ],
    )
    m_imp = _model_obs(
        hp=46.8,
        nearby=[
            {
                "ref": "0xFF001E67",
                "type": "CREA",
                "name": "Imp",
                "dist": 200.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            }
        ],
    )
    s_imp = tracker.update(r_imp, m_imp)
    opts, ex = generate_options(s_imp, m_imp, masked_kinds={"melee"})
    assert ex.recommendation != "commit"
    opt_ids = {o.option_id for o in opts}
    assert "engage_guarded" in opt_ids
    assert "retreat_from_hostile" in opt_ids

    # 4. safe_heal must NOT fire while live hostiles are present (max_hostiles: 0)
    cards_combat, _ = mem.retrieve(s_imp)
    assert "survival.between_fights.safe_heal" not in {c.card_id for c in cards_combat}

    # 5. Exterior wounded ambush offers survey_road_escape and penalizes back_to_previous doors
    r_ext = {**_raw_obs(world_frame=300, cell_id="0x00003000", hp=46.8, nearby=r_imp["nearby"]), "cflags": 0}
    m_ext = _model_obs(
        hp=46.8,
        nearby=[
            *m_imp["nearby"],
            {
                "ref": "0x000000D9",
                "type": "DOOR",
                "name": "Wood Door to Grayrock Cave",
                "dist": 80.0,
                "bearing_deg": -120.0,
                "dz": 0.0,
                "back_to_previous": True,
            },
        ],
    )
    s_ext = tracker.update(r_ext, m_ext)
    spots_ext = TacticalField().build_spots(s_ext, m_ext)
    assert spots_ext[0].outside_heal_range is False
    assert "back to previous" in spots_ext[0].label
    opts_ext, _ = generate_options(s_ext, m_ext)
    assert "survey_road_escape" in {o.option_id for o in opts_ext}
    near, _ = generate_options(s_ext, m_ext, town="Leyawiin")
    assert next(o for o in near if o.option_id == "survey_road_escape").action["query"] == "path to Leyawiin"
    # c61 crossed into the Plane of Oblivion. Local surveys still work there.
    plane = dict(m_ext, current_area="separate exterior")
    opts_plane, _ = generate_options(s_ext, plane)
    assert "survey_road_escape" not in {o.option_id for o in opts_plane}
    opts_local, _ = generate_options(s_ext, dict(plane, survey=[dict(i=2, name="Portal")]))
    assert next(o for o in opts_local if o.option_id == "escape_via_travel").action == {
        "type": "travel", "option": 2, "past_enemies": True}  # and does not stop for whom she runs from
    # The way to a quest inside a mine is no way out of a fight before it (AI-848).
    mine = dict(i=0, name="Revenge Served Cold", destination_area="interior")
    into, _ = generate_options(s_ext, dict(m_ext, survey=[mine]))
    assert "escape_via_travel" not in {o.option_id for o in into}
    assert "survey_road_escape" in {o.option_id for o in into}
    other, _ = generate_options(s_ext, dict(m_ext, survey=[mine, dict(i=1, name="Anvil")]))
    assert next(o for o in other if o.option_id == "escape_via_travel").action["option"] == 1
    # The last survey was for herbs, and the first one stood beside the enemies (AI-851).
    herbs = [dict(i=0, name="Lady's Mantle", type="FLOR", dist=292.0)]
    beside, _ = generate_options(s_ext, dict(m_ext, survey=herbs))
    assert "escape_via_travel" not in {o.option_id for o in beside}
    assert "survey_road_escape" in {o.option_id for o in beside}
    herbs.append(dict(i=1, name="Lady's Mantle", type="FLOR", dist=8244.0))
    herbs.append(dict(i=2, name="Door to Anvil", type="DOOR", dist=300.0))
    for rows, option in ((herbs, 1), (herbs[2:], 2)):
        away, _ = generate_options(s_ext, dict(m_ext, survey=rows))
        assert next(o for o in away if o.option_id == "escape_via_travel").action["option"] == option
    # The last survey was for the enemy: vanilla_new_evil_017 "broke contact" along the way to him, twice.
    foe = s_ext.live_hostiles()[0]
    for hit in (dict(name=foe.name, type="SPAWN"), dict(name="Rat", ref=foe.ref_id),
                dict(name="x", type="CREA")):
        after, _ = generate_options(s_ext, dict(m_ext, survey=[dict(i=0, dist=6155.0, **hit)]))
        assert "escape_via_travel" not in {o.option_id for o in after}
    s_ext.player.target_ref, s_ext.player.target_type = "0x000E0842", "FLOR"
    assert "activate_target" not in {o.option_id for o in generate_options(s_ext, m_ext)[0]}
    s_ext.player.target_type = "CONT"
    assert "activate_target" in {o.option_id for o in generate_options(s_ext, m_ext)[0]}


def test_the_way_out_comes_before_a_dead_end_and_no_blow_ends_the_run_for_it() -> None:
    """emma_lab_6 had one behind her whom she could not kill, and three doors of which it told the names.
    She took the ladder to the captain's cabin and died there (AI-785)."""
    gable = {"ref": "0x000000B1", "type": "CREA", "name": "Gable the Traitor", "dist": 107.0, "dz": 0.0,
             "bearing_deg": 105.0, "hostile": True, "dead": False, "outlook": "healed as fast as you hurt it"}
    doors = [("D1", "Wooden Door", 609.0, {"passage": "local gate"}),
             ("D2", "Broken Hull to Blackwood", 787.0, {"destination_area": "open world"}),
             ("D3", "Wooden Ladder to Emma May Captain's Cabin", 1017.0,
              {"destination_area": "interior", "dead_end": True})]
    rows = [gable, *({"ref": f"0x000000{ref}", "type": "DOOR", "name": name, "dist": dist, "dz": 0.0,
                      "bearing_deg": -110.0, **leads} for ref, name, dist, leads in doors)]
    seen = {**_model_obs(hp=97.0, nearby=rows), "current_area": "interior"}
    raw = _raw_obs(hp=97.0, nearby=[{"ref": "0x000000B1", "base": "0x00000001", "ft": 36, "dist": 107.0,
                                     "pos": [107.0, 0.0, 0.0], "hostile": 1, "hp": 128.0, "max_hp": 137.0}])
    state = SituationTracker(PriorRegistry().lookup).update(raw, seen)
    state.tactical_spots = TacticalField().build_spots(state, seen)
    assert "Broken Hull to Blackwood [leads outside]" in state.tactical_spots[0].label
    assert "[dead end: no other way out of there]" in state.tactical_spots[-1].label
    ways = [o for o in generate_options(state, seen)[0] if o.option_id.startswith("withdraw_via_")]
    assert ways[0].action == {"type": "go_to", "ref": "0x000000D2", "past_enemies": True}
    assert ways[0].progress_score == max(o.progress_score for o in ways) > ways[-1].progress_score
    # Before the door already: use it, do not walk to it (AI-855).
    state.player.target_ref, state.player.target_type = "000000D2", "DOOR"
    for shut, action in ((None, "activate"), ("closed", "activate"), ("open", "go_to"), ("locked", "go_to")):
        state.player.target_door_state = shut
        way = next(o for o in generate_options(state, seen)[0] if o.option_id == ways[0].option_id)
        assert way.action["type"] == action and ("under the crosshair" in way.summary) is (action != "go_to")
    state.player.target_ref = state.player.target_door_state = None
    outdoors = TacticalField().build_spots(state, {**seen, "current_area": "open world"})
    assert not any(s.leads for s in outdoors)
    rows[2]["into_oblivion"] = True  # a gate to more of them is no way out of a fight (AI-800)
    assert not any(s.ref_id == "0x000000D2" for s in TacticalField().build_spots(state, seen))
    rows[1]["locked"] = True  # nor is one that she found locked (AI-873)
    assert [s.ref_id for s in TacticalField().build_spots(state, seen)] == ["0x000000D3"]


def test_reflex_continues_on_steady_progress_and_aborts_on_interrupts() -> None:
    """Phase 1.5: Reflex continues when assumptions hold and aborts on flanker/HP/mask/blocked."""
    tracker = SituationTracker(PriorRegistry().lookup)

    # Frame 60: Wolf at 120u, HP 60
    r1 = _raw_obs(
        world_frame=60,
        hp=100.0,
        nearby=[
            {
                "ref": "0x000000AA",
                "ft": 36,
                "pos": [0.0, 120.0, 0.0],
                "dist": 120.0,
                "hostile": 1,
                "dead": 0,
                "hp": 60.0,
            }
        ],
    )
    m1 = _model_obs(
        hp=100.0,
        nearby=[
            {
                "ref": "0x000000AA",
                "type": "CREA",
                "name": "Timber Wolf",
                "dist": 120.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            }
        ],
    )
    s1 = tracker.update(r1, m1)
    comm = arm_commitment(s1, {"type": "attack", "ref": "0x000000AA", "style": "backpedal"})
    assert comm is not None
    tracker.state.active_commitment = comm

    # Frame 120: Wolf took damage (60 -> 35), player still healthy (92 HP) -> Reflex CONTINUES
    r2 = _raw_obs(
        world_frame=120,
        hp=92.0,
        nearby=[
            {
                "ref": "0x000000AA",
                "ft": 36,
                "pos": [0.0, 115.0, 0.0],
                "dist": 115.0,
                "hostile": 1,
                "dead": 0,
                "hp": 35.0,
            }
        ],
    )
    m2 = _model_obs(
        hp=92.0,
        nearby=[
            {
                "ref": "0x000000AA",
                "type": "CREA",
                "name": "Timber Wolf",
                "dist": 115.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            }
        ],
    )
    s2 = tracker.update(r2, m2)
    v_cont = evaluate_reflex(s1, s2, last_outcome="timeout", nearby_refs={"0x000000AA"})
    assert v_cont.continue_reflex is True
    assert v_cont.action == {"type": "attack", "ref": "0x000000AA", "style": "backpedal"}

    # Newly masked style (e.g. ledge card masks backpedal) -> Reflex ABORTS immediately
    v_masked = evaluate_reflex(
        s1, s2, last_outcome="timeout", masked_kinds={"backpedal"}, nearby_refs={"0x000000AA"}
    )
    assert v_masked.continue_reflex is False
    assert v_masked.reason == "style_masked:backpedal"

    # Frame 150: Second hostile flanks from behind -> Reflex ABORTS with new_flanker
    r3 = _raw_obs(
        world_frame=150,
        hp=90.0,
        nearby=[
            {
                "ref": "0x000000AA",
                "ft": 36,
                "pos": [0.0, 115.0, 0.0],
                "dist": 115.0,
                "hostile": 1,
                "dead": 0,
                "hp": 20.0,
            },
            {
                "ref": "0x000000BB",
                "ft": 35,
                "pos": [0.0, -140.0, 0.0],
                "dist": 140.0,
                "hostile": 1,
                "dead": 0,
                "hp": 80.0,
            },
        ],
    )
    m3 = _model_obs(
        hp=90.0,
        nearby=[
            {
                "ref": "0x000000AA",
                "type": "CREA",
                "name": "Timber Wolf",
                "dist": 115.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            },
            {
                "ref": "0x000000BB",
                "type": "NPC_",
                "name": "Bandit",
                "dist": 140.0,
                "bearing_deg": 180.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            },
        ],
    )
    s3 = tracker.update(r3, m3)
    v_flank = evaluate_reflex(s2, s3, last_outcome="timeout", nearby_refs={"0x000000AA", "0x000000BB"})
    assert v_flank.continue_reflex is False
    assert v_flank.reason == "new_flanker"

    # Escape travel continues through hostile_near pause when moving cleanly with unchanged HP
    t_esc = SituationTracker(PriorRegistry().lookup)
    es1 = t_esc.update(_raw_obs(world_frame=60, pos=[0.0, 0.0, 0.0], hp=40.0), _model_obs(hp=40.0))
    esc_comm = arm_commitment(es1, {"type": "travel", "option": 0})
    assert esc_comm is not None
    esc_comm.option_id = "escape_via_travel"
    t_esc.state.active_commitment = esc_comm
    es2 = t_esc.update(_raw_obs(world_frame=120, pos=[180.0, 0.0, 0.0], hp=40.0), _model_obs(hp=40.0))
    v_esc = evaluate_reflex(es1, es2, last_outcome="hostile_near")
    assert v_esc.continue_reflex is True
    assert v_esc.reason == "reflex_continue_escape_travel"
    paused = evaluate_reflex(es1, es2, last_outcome="escape_reassess")
    assert not paused.continue_reflex and paused.reason == "terminal_outcome:escape_reassess"


def test_first_contact_wakes_the_planner_before_a_second_step_toward_the_pack(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    calls = []

    def choose(mobs, *args, **kwargs):
        calls.append(mobs)
        return {"action": {"type": "go_to", "ref": "0001D119"}}, {"source": "model"}

    session = SimpleNamespace(
        dir=tmp_path, opt=PlayOptions(decision_mode="situation-v1"), build={"id": 323}, rules="classic",
        goal={"finish_targets": ["Sigil Stone"]}, cur=_raw_obs(), _decide_classic=choose,
    )
    ctrl = SituationController(session)
    ctrl.decide(_model_obs(), 1, "")
    # c27 t2901. A successful sprint with full HP would normally keep running.
    session.cur = _raw_obs(world_frame=160, pos=[0, 175, 0])
    last = {"action": "go_to", "result": {"outcome": "hostile_near", "hostile": "FF00208C"}}
    ctrl.decide({**_model_obs(), "last": last}, 2, "")
    assert len(calls) == 2
    assert calls[1]["pull_contact"]["ref"] == "FF00208C"
    assert calls[1]["situation"]["last_commitment_outcome"]["reason"] == "pull_contact"


def test_situation_controller_executes_reflex_without_llm_call(tmp_path: Path) -> None:
    """Verify SituationController skips _decide_classic when Reflex continues a valid commitment."""
    calls: list[dict] = []

    class _FakeSession:
        def __init__(self) -> None:
            self.dir = tmp_path / "sess_reflex"
            self.dir.mkdir()
            self.opt = PlayOptions(decision_mode="situation-v1")
            self.build = {"id": 323}
            self.rules = "classic"
            self.cur = _raw_obs(
                world_frame=60,
                hp=100.0,
                nearby=[
                    {
                        "ref": "0x000000AA",
                        "ft": 36,
                        "pos": [0.0, 120.0, 0.0],
                        "dist": 120.0,
                        "hostile": 1,
                        "dead": 0,
                        "hp": 60.0,
                    }
                ],
            )

        def _decide_classic(self, mobs: dict, model_turn: int, note: str, **kwargs: object) -> tuple:
            calls.append(mobs)
            return (
                {"action": {"type": "attack", "ref": "0x000000AA", "style": "guarded"}, "why": "tactician"},
                {"source": "model", "latency_s": 4.0},
            )

    sess = _FakeSession()
    sess.goal = {"finish_targets": ["Sigil Stone"]}
    sess._attackers = {"000000AA": {"reason": "attack_in_sight", "pos": [0, 120, 0]}}
    ctrl = SituationController(sess)
    mobs1 = _model_obs(
        hp=100.0,
        nearby=[
            {
                "ref": "0x000000AA",
                "type": "CREA",
                "name": "Bandit",
                "dist": 120.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            }
        ],
    )
    # Turn 0: Tactician LLM called, arms commitment and sets bounded attack slice
    r0, d0 = ctrl.decide(mobs1, 0, "", nearby_refs={"0x000000AA"})
    assert len(calls) == 1
    assert "unresolved_attackers" not in calls[0]
    assert d0["source"] == "model"
    assert sess._attack_max_frames == ATTACK_SLICE_NORMAL_FRAMES

    # Wounded state shrinks attack slice to urgent micro-slice (90 frames = 1.5s)
    assert attack_slice_frames(ctrl.prev_state) == ATTACK_SLICE_NORMAL_FRAMES
    ctrl.prev_state.player.hp = 40.0
    assert attack_slice_frames(ctrl.prev_state) == ATTACK_SLICE_URGENT_FRAMES
    ctrl.prev_state.player.hp = 100.0

    # Turn 1: Target HP dropped (60 -> 35), timeout -> Reflex continues with 0 LLM calls!
    sess.cur = _raw_obs(
        world_frame=120,
        hp=95.0,
        nearby=[
            {
                "ref": "0x000000AA",
                "ft": 36,
                "pos": [0.0, 115.0, 0.0],
                "dist": 115.0,
                "hostile": 1,
                "dead": 0,
                "hp": 35.0,
            }
        ],
    )
    mobs2 = {
        **_model_obs(
            hp=95.0,
            nearby=[
                {
                    "ref": "0x000000AA",
                    "type": "CREA",
                    "name": "Bandit",
                    "dist": 115.0,
                    "bearing_deg": 0.0,
                    "dz": 0.0,
                    "hostile": True,
                    "dead": False,
                }
            ],
        ),
        "last": {"action": "attack", "result": {"outcome": "timeout"}},
    }
    r1, d1 = ctrl.decide(mobs2, 1, "", nearby_refs={"0x000000AA"})
    assert len(calls) == 1  # NO second LLM call!
    assert d1["source"] == "reflex"
    assert d1["latency_s"] == 0.0
    assert r1["action"] == {"type": "attack", "ref": "0x000000AA", "style": "guarded"}
    assert (sess.dir / "situation" / "reflex.jsonl").is_file()


def test_situation_learn_updates_priors_and_cards(tmp_path: Path) -> None:
    """Offline learning loop scores attacks, updates Beta/Gamma params, and skips anomalous frames."""
    kdir = tmp_path / "k"
    kdir.mkdir()
    (kdir / "priors.json").write_text(
        json.dumps(
            {
                "version": 2,
                "priors": {"fast_charger": {"dmg_shape": 4.0, "dmg_rate": 0.25, "attack_cadence_s": 1.35}},
            }
        ),
        encoding="utf-8",
    )
    (kdir / "cards.json").write_text(
        json.dumps(
            {"version": 2, "cards": [{"id": "combat.fast_charger.backpedal", "alpha": 5.0, "beta": 2.0}]}
        ),
        encoding="utf-8",
    )

    sdir = tmp_path / "sess_learn"
    (sdir / "situation").mkdir(parents=True)
    (sdir / "result.json").write_text(
        json.dumps({"stop_reason": "max_turns", "model_turns": 2}), encoding="utf-8"
    )
    (sdir / "situation" / "anomalies.jsonl").write_text("", encoding="utf-8")
    (sdir / "situation" / "forecasts.jsonl").write_text(
        json.dumps({"sim_frame": 60, "cards": ["combat.fast_charger.backpedal"]}) + "\n",
        encoding="utf-8",
    )
    t1 = {
        "turn": 0,
        "action": {"type": "attack", "ref": "0x000000AA", "style": "tactical"},
        "result": {"outcome": "killed"},
        "before": _raw_obs(world_frame=60, hp=100.0),
        "after": _raw_obs(world_frame=180, hp=85.0),
        "model_obs": _model_obs(
            nearby=[
                {
                    "ref": "0x000000AA",
                    "type": "CREA",
                    "name": "Boar",
                    "dist": 120.0,
                    "hostile": True,
                    "dead": False,
                }
            ]
        ),
    }
    t2 = {
        "turn": 1,
        "action": {"type": "attack", "ref": "0x000000AA", "style": "tactical"},
        "result": {"outcome": "killed"},
        "before": _raw_obs(world_frame=240, hp=100.0),
        "after": _raw_obs(world_frame=360, hp=82.0),
        "model_obs": _model_obs(
            nearby=[
                {
                    "ref": "0x000000AA",
                    "type": "CREA",
                    "name": "Boar",
                    "dist": 120.0,
                    "hostile": True,
                    "dead": False,
                }
            ]
        ),
    }
    (sdir / "turns.jsonl").write_text(json.dumps(t1) + "\n" + json.dumps(t2) + "\n", encoding="utf-8")

    rep = learn_from_sessions([sdir], write=True, knowledge_dir=kdir)
    assert rep["sessions_analyzed"] == 1
    assert rep["style_stats"]["tactical"]["kills"] == 2
    assert "fast_charger" in rep["prior_updates"]
    assert "combat.fast_charger.backpedal" in rep["card_updates"]
    updated_cards = json.loads((kdir / "cards.json").read_text(encoding="utf-8"))
    assert updated_cards["cards"][0]["alpha"] == 6.0


def test_door_open_state_suppresses_activate_and_offers_pass_through() -> None:
    """Engine GetOpenState (VIBQA_OBS_EXT=1) prevents toggling an already-open local door shut."""
    tracker = SituationTracker(PriorRegistry().lookup)
    raw = _raw_obs(
        world_frame=60,
        nearby=[
            {
                "ref": "0x0005895F",
                "ft": 24,
                "pos": [0.0, 80.0, 0.0],
                "dist": 80.0,
                "open_state": 1,  # open
            }
        ],
    )
    mod = {
        **_model_obs(
            nearby=[
                {
                    "ref": "0x0005895F",
                    "type": "DOOR",
                    "name": "Wooden Door",
                    "dist": 80.0,
                    "bearing_deg": 0.0,
                    "dz": 0.0,
                }
            ]
        ),
        "target": {"ref": "0x0005895F", "type": "DOOR", "name": "Wooden Door"},
    }
    state = tracker.update(raw, mod)
    assert state.player.target_door_state == "open"
    opts, _ = generate_options(state, mod)
    opt_ids = {o.option_id for o in opts}
    assert "pass_through_open_door" in opt_ids
    assert "activate_target" not in opt_ids

    # Closed door (open_state=3) offers activate_target
    raw_closed = _raw_obs(
        world_frame=120,
        nearby=[
            {
                "ref": "0x0005895F",
                "ft": 24,
                "pos": [0.0, 80.0, 0.0],
                "dist": 80.0,
                "open_state": 3,  # closed
            }
        ],
    )
    state_c = tracker.update(raw_closed, mod)
    assert state_c.player.target_door_state == "closed"
    opts_c, _ = generate_options(state_c, mod)
    assert "activate_target" in {o.option_id for o in opts_c}


def test_unreachable_high_dz_ref_tracked_and_cleared_on_cell_change() -> None:
    """Timed-out go_to on a high-dz object marks it unreachable in the cell and clears on cell_change."""
    tracker = SituationTracker()
    chest_raw = _raw_obs(
        world_frame=60,
        cell_id="0x0001663A",
        nearby=[
            {
                "ref": "0x0004BB8B",
                "ft": 23,
                "pos": [0.0, 200.0, 551.0],
                "dist": 586.0,
            }
        ],
    )
    chest_mod = {
        **_model_obs(
            nearby=[
                {
                    "ref": "0004BB8B",
                    "type": "CONT",
                    "name": "Ayleid Chest",
                    "dist": 586.0,
                    "bearing_deg": 0.0,
                    "dz": 551.0,
                }
            ]
        ),
        "last": {"action": "go_to", "result": {"outcome": "timeout"}},
    }
    s1 = tracker.update(chest_raw, chest_mod, last_action={"type": "go_to", "ref": "0004BB8B"})
    assert "0004BB8B" in s1.unreachable_refs
    assert "+551" in s1.unreachable_refs["0004BB8B"]

    from vibqa.play.situation_v1.context import compile_situation_observation

    opts, ex = generate_options(s1, chest_mod)
    compiled = compile_situation_observation(chest_mod, s1, ex, opts, [], [])
    assert compiled["nearby"][0]["unreachable"] == s1.unreachable_refs["0004BB8B"]
    assert "0004BB8B" in compiled["situation"]["unreachable_refs"]

    # Cell change clears per-cell unreachable refs
    s2 = tracker.update(_raw_obs(world_frame=120, cell_id="0x00006043"), _model_obs())
    assert s2.discontinuity == "cell_change"
    assert s2.unreachable_refs == {}


def test_one_she_cannot_kill_is_no_fight_to_commit_to() -> None:
    """Gable healed as fast as she hurt him, and the forecast was 89% and "commit" (AI-781)."""
    seen = {"ref": "000366BB", "type": "CREA", "name": "Gable the Traitor", "dist": 300.0, "bearing_deg": 0.0,
            "dz": 0.0, "hostile": True, "dead": False}
    state = SituationTracker(PriorRegistry().lookup).update(_raw_obs(world_frame=60, nearby=[
        {"ref": "0x000366BB", "ft": 36, "pos": [0.0, 300.0, 0.0], "dist": 300.0, "hostile": 1, "dead": 0,
         "hp": 30.0}]), _model_obs(nearby=[seen]))
    _, before = generate_options(state, _model_obs(nearby=[seen]))
    _, after = generate_options(state, _model_obs(nearby=[{**seen, "outlook": "you cannot kill it"}]))
    assert before.p_win_before_reserve > 0.5 and before.recommendation != "disengage"
    assert after.p_win_before_reserve == 0.0 and after.recommendation == "disengage"


def test_pull_and_isolate_on_multi_hostile_and_isolated_pursuer_boost() -> None:
    """3v1 offers pull_and_isolate; a lone pursuer after cell_change boosts engage_tactical."""
    tracker = SituationTracker(PriorRegistry().lookup)
    raw_3v1 = _raw_obs(
        world_frame=60,
        cell_id="0x0001D0C8",
        nearby=[
            {
                "ref": "0xFF002073",
                "ft": 36,
                "pos": [0.0, 150.0, 0.0],
                "dist": 150.0,
                "hostile": 1,
                "dead": 0,
                "hp": 80.0,
            },
            {
                "ref": "0xFF002074",
                "ft": 36,
                "pos": [80.0, 260.0, 0.0],
                "dist": 272.0,
                "hostile": 1,
                "dead": 0,
                "hp": 80.0,
            },
            {
                "ref": "0xFF002075",
                "ft": 35,
                "pos": [-90.0, 320.0, 0.0],
                "dist": 332.0,
                "hostile": 1,
                "dead": 0,
                "hp": 84.0,
            },
        ],
    )
    mod_3v1 = _model_obs(
        nearby=[
            {
                "ref": "FF002073",
                "type": "CREA",
                "name": "Scamp",
                "dist": 150.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            },
            {
                "ref": "FF002074",
                "type": "CREA",
                "name": "Scamp",
                "dist": 272.0,
                "bearing_deg": 17.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            },
            {
                "ref": "FF002075",
                "type": "NPC_",
                "name": "Dremora Caitiff",
                "dist": 332.0,
                "bearing_deg": -15.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            },
        ],
    )
    s_3v1 = tracker.update(raw_3v1, mod_3v1)
    opts_3v1, _ = generate_options(s_3v1, mod_3v1)
    assert "pull_and_isolate" in {o.option_id for o in opts_3v1}

    # Cross door to new cell with 1 lone pursuer -> engage_tactical gets ISOLATED 1v1 boost
    raw_1v1 = _raw_obs(
        world_frame=120,
        cell_id="0x0001D0C7",
        nearby=[
            {
                "ref": "0xFF002073",
                "ft": 36,
                "pos": [0.0, 140.0, 0.0],
                "dist": 140.0,
                "hostile": 1,
                "dead": 0,
                "hp": 80.0,
            },
        ],
    )
    mod_1v1 = _model_obs(
        nearby=[
            {
                "ref": "FF002073",
                "type": "CREA",
                "name": "Scamp",
                "dist": 140.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            },
        ],
    )
    s_1v1 = tracker.update(raw_1v1, mod_1v1)
    assert s_1v1.discontinuity == "cell_change"
    opts_1v1, _ = generate_options(s_1v1, mod_1v1)
    tac = next(o for o in opts_1v1 if o.option_id == "engage_tactical")
    assert "ISOLATED 1v1 PURSUER" in tac.summary
    assert tac.progress_score == 0.95


def test_reflex_continues_objective_goto_through_hostile_near() -> None:
    """Objective go_to (e.g. Sigil Stone) continues past hostile_near when healthy and moving."""
    tracker = SituationTracker(PriorRegistry().lookup)
    raw1 = _raw_obs(
        world_frame=60,
        cell_id="0x0001D4D5",
        pos=[0.0, 0.0, 0.0],
        hp=100.0,
        nearby=[
            {"ref": "0x00032D44", "ft": 21, "pos": [0.0, 1000.0, 600.0], "dist": 1166.0},
        ],
    )
    mod1 = _model_obs(
        hp=100.0,
        nearby=[
            {
                "ref": "00032D44",
                "type": "ACTI",
                "name": "Sigil Stone",
                "dist": 1166.0,
                "bearing_deg": 0.0,
                "dz": 600.0,
            },
        ],
    )
    s1 = tracker.update(raw1, mod1)
    comm = arm_commitment(s1, {"type": "go_to", "ref": "00032D44"})
    assert comm is not None
    tracker.state.active_commitment = comm

    # Sprint 200u up the ramp; a Scamp enters range and triggers hostile_near, 0 HP lost -> continue!
    raw2 = _raw_obs(
        world_frame=180,
        cell_id="0x0001D4D5",
        pos=[0.0, 180.0, 90.0],
        hp=100.0,
        nearby=[
            {"ref": "0x00032D44", "ft": 21, "pos": [0.0, 1000.0, 600.0], "dist": 965.0},
            {
                "ref": "0xFF002073",
                "ft": 36,
                "pos": [40.0, 240.0, 90.0],
                "dist": 72.0,
                "hostile": 1,
                "dead": 0,
                "hp": 80.0,
            },
        ],
    )
    mod2 = _model_obs(
        hp=100.0,
        nearby=[
            {
                "ref": "00032D44",
                "type": "ACTI",
                "name": "Sigil Stone",
                "dist": 965.0,
                "bearing_deg": 0.0,
                "dz": 510.0,
            },
            {
                "ref": "FF002073",
                "type": "CREA",
                "name": "Scamp",
                "dist": 72.0,
                "bearing_deg": 20.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            },
        ],
    )
    s2 = tracker.update(raw2, mod2)
    verdict = evaluate_reflex(s1, s2, last_outcome="hostile_near", nearby_refs={"00032D44", "FF002073"})
    assert verdict.continue_reflex is True
    assert verdict.reason == "reflex_continue_go_to"
    chest = evaluate_reflex(s1, s2, last_outcome="hostile_near", nearby_refs={"00032D44", "FF002073"},
                            supplies={"00032D44"})
    assert chest.continue_reflex is False  # nobody opens a chest under blows

    # The engagement planner explicitly identified the guard to pull.
    verdict = evaluate_reflex(s1, s2, last_outcome="hostile_near", pull_contact="FF002073")
    assert not verdict.continue_reflex and verdict.reason == "pull_contact"
    assert verdict.details == {"ref": "FF002073"}

    # If blocked (< 80u moved) on hostile_near, abort and wake LLM!
    raw3 = _raw_obs(
        world_frame=240,
        cell_id="0x0001D4D5",
        pos=[0.0, 200.0, 90.0],
        hp=95.0,
        nearby=[
            {"ref": "0x00032D44", "ft": 21, "pos": [0.0, 1000.0, 600.0], "dist": 945.0},
            {
                "ref": "0xFF002073",
                "ft": 36,
                "pos": [10.0, 220.0, 90.0],
                "dist": 22.0,
                "hostile": 1,
                "dead": 0,
                "hp": 80.0,
            },
        ],
    )
    s3 = tracker.update(raw3, mod2)
    verdict_blocked = evaluate_reflex(
        s2, s3, last_outcome="hostile_near", nearby_refs={"00032D44", "FF002073"}
    )
    assert verdict_blocked.continue_reflex is False


def test_wrong_kind_armor_unknown_for_mixed_loadout() -> None:
    """Mixed Heavy+Light armor on a Heavy Armor character emits armor_skill_mismatch with replacements."""
    from vibqa.play.apparel import Catalog, Piece, gaps

    cat = Catalog(
        by_id={
            "0001": Piece("Iron Cuirass", 1 << 2, 10.0, 30.0, False, heavy=True),
            "0002": Piece("Iron Boots", 1 << 5, 5.0, 12.0, False, heavy=True),
            "0003": Piece("Steel Shield", 1 << 13, 8.0, 14.0, False, heavy=True),
            "0004": Piece("Fur Helmet", 1 << 0, 2.0, 2.0, False, heavy=False),
            "0005": Piece("Iron Helmet", 1 << 0, 5.0, 8.0, False, heavy=True),
        },
        weapons={},
    )
    source = {
        "items_complete": True,
        "items": [
            {"id": "0001", "ft": 20, "equipped": True},
            {"id": "0002", "ft": 20, "equipped": True},
            {"id": "0003", "ft": 20, "equipped": True},
            {"id": "0004", "ft": 20, "equipped": True},
            {"id": "0005", "ft": 20, "equipped": False},
        ],
    }
    g = gaps(cat, source, {"Heavy Armor": 45, "Light Armor": 10})
    assert "armor_skill_unused" not in g  # 3/4 heavy, so legacy threshold did not fire
    assert g["wrong_kind_armor"]["wrong_pieces"] == ["Fur Helmet"]
    assert g["wrong_kind_armor"]["carried_replacements"] == ["Iron Helmet"]

    tracker = SituationTracker()
    mod = {**_model_obs(), "gear_priorities": {"3_armor": g}}
    st = tracker.update(_raw_obs(), mod)
    mismatches = [u for u in st.unknowns if u.key == "armor_skill_mismatch"]
    assert len(mismatches) == 1
    assert "Fur Helmet" in mismatches[0].question
    assert "Iron Helmet" in mismatches[0].question


def test_pull_and_isolate_uses_doorway_and_suppresses_indoor_escape_travel() -> None:
    """Indoors 2v1 uses doorway spot for pull_and_isolate, suppresses travel escape, and detects 1v1 split."""
    tracker = SituationTracker(PriorRegistry().lookup)
    raw_2v1 = _raw_obs(
        world_frame=60,
        cell_id="0x0001D0C8",
        nearby=[
            {
                "ref": "0xFF002073",
                "ft": 36,
                "pos": [0.0, 200.0, 0.0],
                "dist": 200.0,
                "hostile": 1,
                "dead": 0,
                "hp": 80.0,
            },
            {
                "ref": "0xFF002074",
                "ft": 35,
                "pos": [40.0, 260.0, 0.0],
                "dist": 263.0,
                "hostile": 1,
                "dead": 0,
                "hp": 100.0,
            },
            {"ref": "0x0001D126", "ft": 24, "pos": [0.0, -300.0, 0.0], "dist": 300.0},
        ],
    )
    mod_2v1 = {
        **_model_obs(
            hp=60.0,
            nearby=[
                {
                    "ref": "FF002073",
                    "type": "CREA",
                    "name": "Scamp",
                    "dist": 200.0,
                    "bearing_deg": 0.0,
                    "dz": 0.0,
                    "hostile": True,
                    "dead": False,
                },
                {
                    "ref": "FF002074",
                    "type": "NPC_",
                    "name": "Dremora Caitiff",
                    "dist": 263.0,
                    "bearing_deg": 9.0,
                    "dz": 0.0,
                    "hostile": True,
                    "dead": False,
                },
                {
                    "ref": "0001D126",
                    "type": "DOOR",
                    "name": "Door to Corridors",
                    "dist": 300.0,
                    "bearing_deg": 180.0,
                    "dz": 0.0,
                },
            ],
        ),
        "survey": [{"i": 0, "name": "Sigillum Sanguis"}],
    }
    s_2v1 = tracker.update(raw_2v1, mod_2v1)
    s_2v1.tactical_spots = TacticalField().build_spots(s_2v1, mod_2v1)
    opts_2v1, _ = generate_options(s_2v1, mod_2v1)
    opt_map = {o.option_id: o for o in opts_2v1}
    assert "escape_via_travel" not in opt_map
    assert opt_map["pull_and_isolate"].action == {"type": "go_to", "ref": "0001D126"}
    assert opt_map["pull_and_isolate"].progress_score >= 0.94

    # AI-364 nat_01_x. Both enemies are still here after crossing out and back.
    def crossing(cell, destination, door, rows):
        return dict(action={"type": "activate"}, before=dict(cell_id="0x" + cell, world_frame=40),
                    after=dict(cell_id="0x" + destination),
                    model_obs=dict(cell=cell, target=dict(ref=door, type="DOOR"), nearby=rows))

    foes = mod_2v1["nearby"][:2]
    out = crossing("0001D0C8", "000180B3", "0001D126", foes)
    back = crossing("000180B3", "0001D0C8", "0001C59B", foes)
    s_2v1.player.target_ref = "0001D126"
    mod = {**mod_2v1, "readiness": {}}

    def choices(turns, obs=mod):
        opts, _ = generate_options(s_2v1, obs, turns=turns)
        return {o.option_id: o for o in opts}

    filtered = choices([out, back])
    assert not any(o.action.get("ref") == "0001D126" for o in filtered.values())
    assert "activate_target" not in filtered
    assert "followed both ways" in filtered["engage_tactical"].summary
    assert filtered["pull_and_isolate"].action["type"] == "retreat"
    assert not filtered["pull_and_isolate"].action["heal"]
    other = crossing("000180B3", "0001D0C8", "0001C59B", [foes[0], dict(foes[1], ref="00000099")])
    old = {**out, "before": dict(cell_id="0x0001D0C8", world_frame=-3000)}
    for control in (choices([back]), choices([out, other]), choices([old, back]),
                    choices([out, back], mod_2v1)):
        assert control["pull_and_isolate"].action == {"type": "go_to", "ref": "0001D126"}
    s_2v1.player.target_ref = None

    # One foe is close (140u) and the other 700u off: a second and a half away, so she is not alone (AI-816)
    raw_split = _raw_obs(
        world_frame=120,
        cell_id="0x0001D0C8",
        nearby=[
            {
                "ref": "0xFF002073",
                "ft": 36,
                "pos": [0.0, 140.0, 0.0],
                "dist": 140.0,
                "hostile": 1,
                "dead": 0,
                "hp": 80.0,
            },
            {
                "ref": "0xFF002074",
                "ft": 35,
                "pos": [0.0, 700.0, 0.0],
                "dist": 700.0,
                "hostile": 1,
                "dead": 0,
                "hp": 100.0,
            },
        ],
    )
    mod_split = _model_obs(
        hp=95.0,
        nearby=[
            {
                "ref": "FF002073",
                "type": "CREA",
                "name": "Scamp",
                "dist": 140.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            },
            {
                "ref": "FF002074",
                "type": "NPC_",
                "name": "Dremora Caitiff",
                "dist": 700.0,
                "bearing_deg": 0.0,
                "dz": 0.0,
                "hostile": True,
                "dead": False,
            },
        ],
    )
    s_split = tracker.update(raw_split, mod_split)
    opts_split, _ = generate_options(s_split, mod_split)
    opt_split_map = {o.option_id: o for o in opts_split}
    said = opt_split_map["engage_tactical"].summary
    assert "ISOLATED" not in said and "NOT ALONE: Dremora Caitiff 700u; the first can be here in 1 s" in said
    assert "OVER BUDGET: 2 foes" in said
    assert {"engage_guarded", "pull_and_isolate"} <= set(opt_split_map)

    # Who can pay for both takes the near one first, and is still told of the other
    rich = {**raw_split, "world_frame": 150, "hp": 400.0,
            "possessions": {**(raw_split.get("possessions") or {}), "max_hp": 400.0}}
    able, _ = generate_options(tracker.update(rich, {**mod_split, "hp": 400.0}), {**mod_split, "hp": 400.0})
    said = {o.option_id: o for o in able}
    assert "NOT ALONE" in said["engage_tactical"].summary and "OVER" not in said["engage_tactical"].summary
    assert said["engage_tactical"].progress_score > said["pull_and_isolate"].progress_score

    # With the near one all but dead she finishes it first
    raw_split["nearby"][0]["hp"] = 2.0
    dying, _ = generate_options(tracker.update({**raw_split, "world_frame": 180}, mod_split), mod_split)
    said = {o.option_id: o for o in dying}
    assert "ISOLATED 1v1" in said["engage_tactical"].summary and "pull_and_isolate" not in said


@pytest.mark.parametrize("behind, tag", [
    ([], "ISOLATED 1v1 PURSUER"),
    ([{"ref": "FF003343", "name": "Minotaur", "dist": 69, "hp": 280.0}], "at the door: Minotaur 69u"),
    ([{"ref": "FF003343", "name": "Minotaur", "dist": 900, "hp": 280.0}], "ISOLATED 1v1 PURSUER"),
    ([{"ref": "FF003354", "name": "Black Bear", "dist": 60, "hp": 170.0}], "ISOLATED 1v1 PURSUER")])
def test_who_was_right_behind_her_at_the_door_counts(behind, tag):
    """batch1_knight_046 fought a bear "isolated", the Minotaur came after it, and she died (AI-816)."""
    tracker = SituationTracker()
    tracker.update(_raw_obs(), _model_obs())
    raw = _raw_obs(world_frame=120, cell_id="0x0001D0C7", nearby=[{
        "ref": "0xFF003354", "ft": 36, "pos": [0.0, 45.0, 0.0], "dist": 45.0, "hostile": 1, "dead": 0,
        "hp": 110.0}])
    seen = {**_model_obs(nearby=[{
        "ref": "FF003354", "type": "CREA", "name": "Black Bear", "dist": 45.0, "bearing_deg": 0.0, "dz": 0.0,
        "hostile": True, "dead": False}]), "behind_the_door": behind}
    state = tracker.update(raw, seen)
    assert state.discontinuity == "cell_change"
    said = next(o.summary for o in generate_options(state, seen)[0] if o.option_id == "engage_tactical")
    assert tag in said and ("ISOLATED" in said) == ("ISOLATED" in tag)
    assert ("OVER BUDGET: 2 foes" in said) == ("at the door" in tag)


def test_wall_stuck_detected_on_low_displacement_move() -> None:
    """SituationTracker flags wall_stuck when a movement action makes < 25u progress over >= 1s."""
    tracker = SituationTracker()
    tracker.update(_raw_obs(world_frame=60, pos=[100.0, 100.0, 0.0]), _model_obs())
    s2 = tracker.update(
        _raw_obs(world_frame=180, pos=[104.0, 102.0, 0.0]),
        _model_obs(),
        last_action={"type": "rejoin_path"},
    )
    stuck = [u for u in s2.unknowns if u.key == "wall_stuck"]
    assert len(stuck) == 1
    assert "rejoin_path" in stuck[0].question
    assert stuck[0].impact == "high"
    assert len(s2.blocked_obstacles) == 1
    assert s2.to_summary_dict()["blocked_obstacles"][0]["blocked_yaw_deg"] == 0.0

    opts, _ = generate_options(s2, _model_obs())
    by_id = {o.option_id: o for o in opts}
    assert "steer_around_wall" in by_id
    assert by_id["steer_around_wall"].progress_score >= 0.90

    # Cell change clears local blocked obstacles
    s3 = tracker.update(_raw_obs(world_frame=240, cell_id="0x00009999"), _model_obs())
    assert s3.blocked_obstacles == []


def test_a_side_that_was_tried_is_not_offered_again() -> None:
    """Brienne stood at the door she had walked to, was told of a wall ahead, and stepped to the right
    against the same post five times (vanilla_new_good_007). Of 36 such steps 27 led nowhere."""
    def after(action, outcome):
        tracker.frame = getattr(tracker, "frame", 0) + 120
        seen = {**_model_obs(), "last": {"result": {"outcome": outcome}}}
        raw = _raw_obs(world_frame=tracker.frame, pos=[0.0, 0.0, 0.0])
        state = tracker.update(raw, seen, last_action=action)
        options = generate_options(state, seen)[0]
        return next((o.action for o in options if o.option_id == "steer_around_wall"), None)

    tracker = SituationTracker()
    after(None, "")
    assert after({"type": "go_to", "ref": "000308D7"}, "arrived") is None  # she got there: no wall
    assert after({"type": "travel", "option": 0}, "no_route") is None  # she never set out
    aside = {"type": "move", "dir": "right", "ms": 950, "stop_on_target": False}
    assert after({"type": "go_to", "ref": "000308D7"}, "stuck") == aside
    assert after(aside, "completed") == {**aside, "dir": "left"}
    assert after({**aside, "dir": "left"}, "completed") is None


def test_wait_hour_recharge_offered_when_magicka_low_between_fights() -> None:
    """When no hostiles are nearby and Magicka < 75%, wait_hour_recharge is prioritized."""
    tracker = SituationTracker()
    st = tracker.update(
        _raw_obs(world_frame=60, hp=100.0, mp=15.0),
        _model_obs(hp=100.0),
    )
    opts, _ = generate_options(st, _model_obs(hp=100.0))
    by_id = {o.option_id: o for o in opts}
    assert "wait_hour_recharge" in by_id
    assert by_id["wait_hour_recharge"].action == {"type": "wait_hour"}
    assert by_id["wait_hour_recharge"].progress_score >= 0.90
    # Astral Vapors: 20 of 200 magicka, and "Wait 1 hour to refill" a dozen times for nothing (AI-950)
    seen = {**_model_obs(hp=100.0), "conditions": {"magicka": "It is stunted."}}
    assert not any(o.option_id == "wait_hour_recharge" for o in generate_options(st, seen)[0])


def test_self_heal_available_during_pursuit_before_contact() -> None:
    obs = dict(_model_obs(hp=18.0, injury={"heal_spell": "Known self-heal"}), pursuit="Check for pursuit.")
    st = SituationTracker().update(_raw_obs(hp=18.0), obs)
    opts, _ = generate_options(st, obs)
    heal = next(o for o in opts if o.option_id == "safe_heal")
    assert "pursuer" in heal.summary and heal.action == {"type": "heal"}
    assert not any(o.option_id == "wait_hour_recharge" for o in opts)


def test_healing_on_the_run_is_not_repeated_at_a_loss_nor_before_a_remedy() -> None:
    """vanilla_new_knight_047 died beside Mehrunes Dagon with six healing potions, casting for 23 health at a
    time while each of his blows cost 91 (AI-1167)."""
    def foe(ref, name, dist):
        return ({"ref": f"0x{ref}", "ft": 36, "pos": [0.0, dist, 0.0], "dist": dist, "hostile": 1, "dead": 0,
                 "hp": 500.0},
                {"ref": ref, "type": "CREA", "name": name, "dist": dist, "bearing_deg": 0.0, "dz": 0.0,
                 "hostile": True, "dead": False})

    rows = [foe("0004A91D", "Mehrunes Dagon", 560.0), foe("FF008400", "Spider Daedra", 960.0)]
    injury = {"moving_heal": True}

    def offers(hp, last=None, **more):
        obs = _model_obs(hp=hp, nearby=[seen for _, seen in rows], injury={**injury, **more})
        if last:
            obs["last"] = {"action": "retreat", "result": last}
        st = SituationTracker().update(_raw_obs(hp=hp, nearby=[raw for raw, _ in rows]), obs)
        return {o.option_id: o for o in generate_options(st, obs)[0]}

    back = offers(40.0)["retreat_and_heal"]
    assert back.action == {"type": "retreat", "ref": "0004A91D", "heal": True}
    assert "Mehrunes Dagon (560u" in back.summary and "Safely" not in back.summary
    assert "retreat_and_heal" in offers(40.0, {"healing_attempt": {"hp": [30.0, 40.0]}})
    assert "retreat_and_heal" not in offers(40.0, {"healing_attempt": {"hp": [60.0, 40.0]}})
    assert "retreat_and_heal" not in offers(40.0, {"outcome": "unsafe", "hp_before": 60.0, "hp_after": 40.0})
    remedy = offers(4.0, emergency_potion={"name": "Strong Potion of Healing", "count": 6})
    assert "retreat_and_heal" not in remedy and remedy["drink_instant_heal"].action == {"type": "heal"}
    assert "at once" in remedy["drink_instant_heal"].summary


def test_rest_is_not_offered_during_door_pursuit_or_right_after_refusal() -> None:
    # sig_c06 t8650. A rejected rest advances no frames, so pursuit never clears on retries.
    obs = _model_obs(hp=23.0, injury={"moving_heal": True})
    st = SituationTracker().update(_raw_obs(hp=23.0), obs)

    def choices(**updates):
        opts, _ = generate_options(st, {**obs, **updates})
        return {o.option_id for o in opts}

    assert "safe_heal" in choices(pursuit="Check for pursuit.")
    assert "wait_hour_recharge" not in choices(pursuit="Check for pursuit.")
    for reason in ("unsafe", "wait_blocked"):
        last = {"action": "wait_hour", "result": {"outcome": reason}}
        assert "wait_hour_recharge" not in choices(last=last)
    assert "wait_hour_recharge" in choices(last={"action": "heal", "result": {"outcome": "partial"}})


def test_broken_weapon_prioritizes_inventory_repair_over_barehanded_attack() -> None:
    """When weapon breaks (wielding nothing), equip_or_repair_gear (0.99) outranks bare-handed attack."""
    tracker = SituationTracker(PriorRegistry().lookup)
    raw = _raw_obs(
        world_frame=60,
        nearby=[
            {
                "ref": "0xFF00207B",
                "ft": 35,
                "pos": [0.0, 120.0, 0.0],
                "dist": 120.0,
                "hostile": 1,
                "dead": 0,
                "hp": 84.0,
            }
        ],
    )
    mod = {
        **_model_obs(
            nearby=[
                {
                    "ref": "FF00207B",
                    "type": "NPC_",
                    "name": "Dremora Caitiff",
                    "dist": 120.0,
                    "bearing_deg": 0.0,
                    "dz": 0.0,
                    "hostile": True,
                    "dead": False,
                }
            ]
        ),
        "gear_priorities": {"1_weapon": {"wielding": "nothing: you fight bare-handed"}},
    }
    st = tracker.update(raw, mod)
    opts, _ = generate_options(st, mod)
    by_id = {o.option_id: o for o in opts}
    assert "equip_or_repair_gear" in by_id
    assert by_id["equip_or_repair_gear"].progress_score == 0.99
    assert by_id["engage_tactical"].progress_score < 0.20


def test_a_foe_that_fought_us_stays_a_target_until_it_dies() -> None:
    """AI-352 sig_p30: Scamp FF002058 turned non-hostile at 75 HP after a timed-out duel."""
    tracker = SituationTracker(PriorRegistry().lookup)

    def step(frame: int, ref: str, dist: float, hostile: int, dead: int = 0):
        raw = _raw_obs(world_frame=frame, nearby=[
            {"ref": ref, "ft": 35, "pos": [0.0, dist, 0.0], "dist": dist, "hostile": hostile, "dead": dead}
        ])
        mod = _model_obs(nearby=[
            {"ref": ref, "type": "CREA", "name": "Scamp", "dist": dist, "bearing_deg": 0.0, "dz": 0.0,
             "hostile": bool(hostile), "dead": bool(dead)}
        ])
        return tracker.update(raw, mod)

    assert step(60, "0x00002058", 300.0, 1).tracks["0x00002058"].hostile
    calm = step(120, "0x00002058", 400.0, 0)
    assert calm.tracks["0x00002058"].hostile and calm.live_hostiles()
    assert not step(180, "0x00002058", 400.0, 0, dead=1).live_hostiles()
    # A foe seen hostile only far away (never came into range) is not held as a target.
    step(240, "0x00003478", 1000.0, 1)
    assert not step(300, "0x00003478", 1000.0, 0).tracks["0x00003478"].hostile


def test_an_old_enemy_is_left_alone_while_it_may_not_be_attacked():
    """rt_life_47: a bandit fought somebody else, was offered four times and refused four times (AI-718)."""
    tracker = SituationTracker(PriorRegistry().lookup)

    def seen(frame, **more):
        raw = {"ref": "0xFF0030EA", "base": "0x0003DC46", "ft": 35, "pos": [0.0, 560.0, 0.0], "dead": 0,
               "hostile": 1, "hp": 57.0, "hp_base": 69.0, **more}
        row = {"ref": "FF0030EA", "type": "NPC_", "name": "Bandit", "dist": 560, "bearing_deg": 0.0, "dz": 0,
               "hostile": bool(raw["hostile"])}
        state = tracker.update(_raw_obs(world_frame=frame, nearby=[raw]), _model_obs(nearby=[row]))
        return state.live_hostiles()

    assert seen(60)
    assert seen(90, hostile=0)  # the game forgot the fight: still an enemy, as before
    assert not seen(120, hostile=0, hostile_game=1, away="after_someone_else")
    assert seen(150, hostile=0, hostile_game=1, away="after_a_friend")  # she may help


def test_a_door_between_two_decisions_is_no_fall_through_the_floor(tmp_path: Path) -> None:
    """batch1_good_009 went into a house. No decision came of the first look there, and the next one took the
    way from the town to the hall for a drop of 13,900 units (AI-776)."""
    session = type("S", (), {"dir": tmp_path, "opt": PlayOptions(decision_mode="situation-v1"), "goal": {}})()
    ctrl = SituationController(session)
    _, ctrl.prev_state = ctrl.prepare_observation(
        _raw_obs(world_frame=600, cell_id="0x000008FE", pos=[-60278.7, 91908.0, 14277.9]), _model_obs())
    inside = {"cell_id": "0x00015C2D", "pos": [-1549.4, -310.0, 377.7]}
    ctrl.prepare_observation(_raw_obs(world_frame=647, **inside), _model_obs())  # `prev_state` stays
    ctrl.prepare_observation(_raw_obs(world_frame=1227, **inside), _model_obs())
    assert ctrl.recent_anomalies == []
    ctrl.prepare_observation(_raw_obs(world_frame=1257, cell_id="0x00015C2D", pos=[-1549.4, -310.0, -900.0]),
                             _model_obs())
    assert [a["kind"] for a in ctrl.recent_anomalies] == ["fall_through"]


def test_generate_options_skips_retreat_from_nearly_dead_close_foe() -> None:
    from vibqa.play.situation_v1.options import generate_options

    raw = _raw_obs(
        world_frame=120,
        hp=246.0,
        nearby=[
            {"ref": "0x02013423", "form_type": 35, "base": "0x00012345", "pos": [200.0, 0.0, 0.0],
             "dist": 200.0, "hp": 110.0, "hp_base": 500.0, "hostile": 1, "dead": 0},
            {"ref": "0x02013426", "form_type": 35, "base": "0x00012346", "pos": [180.0, 120.0, 0.0],
             "dist": 216.0, "hp": 22.0, "hp_base": 200.0, "hostile": 1, "dead": 0},
        ],
    )
    raw["possessions"] = {"max_hp": 475.0, "max_mp": 252.0}
    obs = _model_obs(
        nearby=[
            {"ref": "02013423", "type": "NPC_", "name": "Marauder Warlord", "dist": 200, "dz": 0,
             "hostile": True, "dead": False, "health_pct": 22},
            {"ref": "02013426", "type": "NPC_", "name": "Marauder Mage", "dist": 216, "dz": 0,
             "hostile": True, "dead": False, "health_pct": 11},
        ]
    )
    state = SituationTracker().update(raw, obs)
    opts, _ = generate_options(state, obs)
    assert not any(o.action.get("type") == "retreat" for o in opts)


@pytest.mark.parametrize("behind, ref", [(63, "0007214D"), (700, None)])
def test_she_leaves_by_a_door_that_no_enemy_is_nearer_to(behind, ref) -> None:
    """vanilla_new_evil_031 stood at the door she had come out of, and ran past four Clannfears to another,
    566 away. Two of them were nearer to it, and she lost 160 of her 216 health on the way."""
    foes = [{"ref": f"FF00294{i}", "type": "CREA", "name": "Clannfear", "dist": dist, "dz": 0,
             "hostile": True, "bearing_deg": bearing}
            for i, dist, bearing in (("C", 582, 116), ("A", 833, 113))]
    came, other = ({"ref": door, "type": "DOOR", "name": "Door to Chapel of Akatosh", "dist": dist,
                    "dz": 121, "bearing_deg": bearing, **more}
                   for door, dist, bearing, more in (("0007214D", behind, 100, {"back_to_previous": True}),
                                                     ("0007214E", 566, 137, {"visited": True})))
    raw = _raw_obs(world_frame=120, hp=216.0, nearby=[
        {"ref": "0x" + f["ref"], "form_type": 36, "base": "0x00034EA3", "pos": [float(f["dist"]), 0.0, 0.0],
         "dist": float(f["dist"]), "hp": 142.0, "hostile": 1, "dead": 0} for f in foes])
    seen = _model_obs(nearby=[*foes, came, other])
    state = SituationTracker().update(raw, seen)
    state.tactical_spots = TacticalField().build_spots(state, seen)
    first = {spot.ref_id: spot.foe_first for spot in state.tactical_spots}
    assert first == {"0007214D": ref is None, "0007214E": True}
    pull = next(o for o in generate_options(state, seen)[0] if o.option_id == "pull_and_isolate")
    assert pull.action.get("ref") == ref if ref else pull.action["type"] == "retreat"
    assert all("nearer to it than you" in spot.label for spot in state.tactical_spots if spot.foe_first)
    assert state.tactical_spots[0].ref_id == (ref or state.tactical_spots[0].ref_id)


@pytest.mark.parametrize("action, door, stays", [
    ({"type": "go_to", "ref": "0000D001"}, True, True), ({"type": "go_to", "ref": "0000D001"}, False, False),
    ({"type": "travel", "option": 0}, True, False)])
def test_only_a_way_out_leaves_a_fighting_companion_behind(monkeypatch, action, door, stays):
    """Within one place her walk goes on: each step of Burd's fight in the tower was a new question."""
    from types import SimpleNamespace

    from vibqa.play.situation_v1 import runner

    monkeypatch.setattr(runner.skills, "is_load_door", lambda s, ref: door)
    monkeypatch.setattr(runner.companions, "fighting", lambda s, obs: True)
    me = SimpleNamespace(session=SimpleNamespace(cur={}))
    state = SimpleNamespace(active_commitment=SimpleNamespace(option_args=action))
    assert runner.SituationController._leaves_behind(me, state) is stays
