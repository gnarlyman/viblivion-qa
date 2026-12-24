"""Controls for the prepared-save Kvatch trial scorer."""

import json

import pytest

from tools.kvatch_audit import door_pulls, evaluate, review_action


@pytest.mark.parametrize("case", ["alone", "another", "missing", "uncleared", "wrong_room", "different"])
def test_a_solo_pull_requires_the_same_pursuer_to_die_back_on_quiet_ground(case):
    first = dict(ref="0xFF00208E", hostile=1, dead=0)
    second = dict(first, ref="0xFF00208F")
    outside = dict(cell_id="outside", hp=174, nearby=[])
    after = dict(outside, cell_id="other" if case == "wrong_room" else "outside")
    steps = [
        dict(outside, nearby=[second] if case == "uncleared" else []),
        dict(outside, cell_id="inside", nearby=[first]),
        dict(after, crossing="door", world_frame=4135),
        dict(after, nearby=[second if case == "different" else first], world_frame=4492),
        dict(after, nearby=[second] if case == "another" else []),
        dict(after, nearby=[] if case == "missing" else [dict(first, dead=1)], hp=98),
    ]
    report, = door_pulls({i: (i, step, None) for i, step in reversed(list(enumerate(steps)))})
    assert report["solo_kill"] == (case == "alone")
    assert report["first_arrival_frames"] == 357


def write_run(folder, fault=None):
    manifest = dict(
        session_id="trial", goal="kvatch_sigil", from_node="pregate", origin_assisted=True,
        seed_save_sha256="save", driver="codex-cli", model="model", decision_mode="situation-v1",
        reasoning_effort="low", senses=3, prompt_sha256="prompt", build=dict(id=323, git_sha="build"),
        shim=dict(shim_dll_sha256="shim"),
        options=dict(archetype="knight", allow_console=False, lab=False, checkpoints=False, recovery=None),
    )
    checks = dict(origin_verified=True, gate_turns={"gate_closed": 4}, human_turns=[], watch_faults=0,
                  forced_stop=False)
    result = dict(
        judge_checks=checks, records=4, first_obs_check={"ok": True}, verdict="unverified",
        outcome={"label": "goal_met"}, stop_reason="complete",
    )
    actor = dict(ref="0xFF0020A0", ft=35, hostile=1, dead=0, pos=[0, 125, 0], los=1, act=2)
    rows = []
    for seq in range(5):
        nearby = [actor] if seq == 1 else []
        if seq == (4 if fault == "late" else 2) and fault != "missing":
            nearby = [dict(actor, dead=1)]
        items = [{"id": "stone", "count": 1, "ft": 42}] if seq >= 3 and fault != "no_stone" else []
        rows.append(dict(
            seq=seq, hp=0 if seq == 2 and fault == "death" else 176, nearby=nearby, pos=[0, 0, 0],
            watch={"q000224D8": {"stage": 50 if seq == 4 else 40}},
            possessions=dict(items_complete=True, items=items),
        ))
    turns = [
        dict(turn=i, actor="model", attempt=0, action={"type": "attack"}, before=rows[i-1],
             after=rows[i], compiled={"frames": 4})
        for i in (1, 3, 2, 4)
    ]
    if fault == "second_attempt":
        turns[-1]["attempt"] = 1
    if fault == "console":
        turns[0]["action"]["kind"] = "console"
    if fault == "gap":
        turns[2]["compiled"] = None
    (folder / "result.json").write_text(json.dumps(result))
    (folder / "manifest.json").write_text(json.dumps(manifest))
    (folder / "turns.jsonl").write_text("".join(json.dumps(t) + "\n" for t in turns))


def test_score_observation_order_and_preserve_assisted_origin(tmp_path):
    write_run(tmp_path)
    report = evaluate(tmp_path)
    assert report["passed_from_save"]
    assert report["attackers"]["FF0020A0"]["death_seq"] == 2
    assert report["origin_assisted"] and report["result"]["verdict"] == "unverified"


@pytest.mark.parametrize("fault", ["missing", "late"])
def test_an_enemy_left_alive_is_listed_and_does_not_fail_the_run(tmp_path, fault):
    write_run(tmp_path, fault)
    report = evaluate(tmp_path)
    assert report["passed_from_save"] and report["unconfirmed_before_stone"]


@pytest.mark.parametrize("fault", ["no_stone", "death", "second_attempt", "console", "gap"])
def test_goal_met_alone_does_not_prove_a_clean_run(tmp_path, fault):
    write_run(tmp_path, fault)
    assert not evaluate(tmp_path)["passed_from_save"]


def test_cast_without_sight_is_available_for_review():
    actor = dict(act=3, hostile=1, pos=[0, 750, 883], yaw=0, mp=40, los=0)
    row = review_action(dict(seq=1654, pos=[0, 0, 0], hp=176), actor, dict(mp=50))
    assert row["mp_spent"] == 10 and not row["los"] and abs(row["angle_deg"]) == 180
