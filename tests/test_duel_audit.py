"""Legacy duel lab claims must be corroborated by live-to-dead transitions."""

import json

import pytest

from tools.duel_audit import audit, audit_session, summary


def actor(ref, dead=0):
    return {"ref": ref, "base": "0x00000FCE", "ft": 35, "dead": dead, "hp": 74.0 if not dead else 0}


def observation(*rows):
    return {"nearby": list(rows)}


def write_trial(folder, final, stop="done"):
    first, second = actor("0xFF002035"), actor("0xFF002036")
    ready = observation(first, second)
    rows = [
        ({"type": "console", "command": "player.placeatme 00000FCE 1"}, observation(), observation(first)),
        ({"type": "console", "command": "player.placeatme 00000FCE 1"}, observation(first), ready),
        ({"type": "attack"}, ready, final),
        ({"type": "done", "claim": "won"}, final, None),
    ]
    with (folder / "turns.jsonl").open("w", encoding="utf-8") as f:
        for i, (action, before, after) in enumerate(rows):
            row = dict(turn=i, action=action, before=before, after=after, result={"stop_reason": "killed"})
            f.write(json.dumps(row) + "\n")
    (folder / "result.json").write_text(json.dumps({"stop_reason": stop}), encoding="utf-8")


@pytest.mark.parametrize("other", [None, actor("0xFF002036"), actor("0xFF002037", 1)])
def test_disappearance_or_death_of_another_actor_is_not_a_win(tmp_path, other):
    final = observation(actor("0xFF002035", 1))
    if other:
        final["nearby"].append(other)
    write_trial(tmp_path, final)
    row = audit(tmp_path, expected=2)
    assert row["status"] == "incomplete"
    assert row["kills"] == 1
    assert summary([row])["unconfirmed"] == [tmp_path.name]


@pytest.mark.parametrize(
    ("stop", "status"), [("done", "cleared"), ("dead", "incomplete"), ("error", "invalid")]
)
def test_both_refs_and_survival_are_required(tmp_path, stop, status):
    write_trial(tmp_path, observation(actor("0xFF002035", 1), actor("0xFF002036", 1)), stop)
    row = audit(tmp_path, expected=2)
    assert row["status"] == status
    assert row["kills"] == 2


def test_pending_and_missing_spawn_do_not_count_as_clears(tmp_path):
    assert audit(tmp_path, expected=2)["status"] == "pending"
    write_trial(tmp_path, observation(actor("0xFF002035", 1), actor("0xFF002036", 1)))
    assert audit(tmp_path, expected=3)["status"] == "invalid"


def campaign_turn(turn, action, before, after, **result):
    return {"turn": turn, "action": action, "before": before, "after": after, "result": result}


def write_campaign(folder, rows, *, trailing="", stop=None):
    (folder / "turns.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows) + trailing, encoding="utf-8"
    )
    if stop:
        (folder / "result.json").write_text(json.dumps({"stop_reason": stop}), encoding="utf-8")
    return audit_session(folder)


def test_campaign_audits_without_spawns_and_checks_primary_and_incidental_flags(tmp_path):
    first = actor("0x00033478")
    second = actor("0xFF00203A")
    before = observation(first, second)
    scout_dead = {**actor("0x00033478", 1), "hp": 0.5}
    second_dead = actor("0xFF00203A", 1)
    report = write_campaign(
        tmp_path,
        [
            campaign_turn(10, {"type": "skill_step"}, before, observation(first, second_dead)),
            campaign_turn(
                11,
                {"type": "attack", "ref": "00033478"},
                before,
                observation(scout_dead),
                skill_turns=[10, 10],
                go_to={"outcome": "killed", "also_killed": ["FF00203A"]},
            ),
        ],
    )
    attack = report["attacks"][0]
    assert report["state"] == "running"
    assert [(c["role"], c["ref"], c["status"]) for c in attack["claims"]] == [
        ("primary", "00033478", "confirmed"),
        ("also_killed", "FF00203A", "confirmed"),
    ]
    assert attack["claims"][0]["first_death"]["hp"] == 0.5
    assert attack["claims"][1]["first_death"]["turn"] == 10
    assert report["summary"]["raw_deaths"] == 2


def test_campaign_distinguishes_false_claim_from_missing_and_preexisting_dead_refs(tmp_path):
    first = actor("0xFF002039")
    vanished = actor("0xFF00203A")
    already_dead = actor("0xFF00203B", 1)
    report = write_campaign(
        tmp_path,
        [
            campaign_turn(
                11,
                {"type": "attack", "ref": "FF002039"},
                observation(first, vanished, already_dead),
                observation({**first, "hp": 0}, already_dead),
                go_to={"outcome": "killed", "also_killed": ["FF00203A", "FF00203B"]},
            ),
        ],
    )
    assert [c["status"] for c in report["attacks"][0]["claims"]] == [
        "contradicted_alive",
        "unverified_missing",
        "unverified_already_dead",
    ]
    assert report["summary"]["raw_deaths"] == 0


def test_campaign_flags_partial_kill_on_bad_exit_and_ignores_torn_record(tmp_path):
    first = actor("0xFF002039")
    second = actor("0xFF00203A")
    report = write_campaign(
        tmp_path,
        [
            campaign_turn(
                12,
                {"type": "attack", "ref": "FF002039"},
                observation(first, second),
                observation(first, actor("0xFF00203A", 1)),
                go_to={"outcome": "menu_opened", "also_killed": ["FF00203A"]},
            ),
        ],
        trailing='{"turn":13',
    )
    assert report["trailing_record_ignored"]
    assert report["last_complete_turn"] == 12
    assert report["log_errors"] == []
    assert report["summary"]["partial_kill_turns"] == [12]
    assert report["summary"]["bad_attack_exits"] == [{"turn": 12, "outcome": "menu_opened"}]
    assert report["summary"]["claims"] == {"confirmed": 1}


def test_campaign_does_not_attribute_pull_kill_to_an_unspecified_effective_target(tmp_path):
    first = actor("0xFF002039")
    report = write_campaign(
        tmp_path,
        [
            campaign_turn(
                12,
                {"type": "attack", "ref": "FF002039"},
                observation(first),
                observation(actor("0xFF002039", 1)),
                go_to={"outcome": "killed", "pull": {"door": "00001234"}},
            ),
        ],
        stop="dead",
    )
    assert report["state"] == "finished"
    assert report["bad_session_exit"] == "dead"
    assert report["attacks"][0]["effective_ref"] is None
    assert report["summary"]["claims"] == {"unverified_target": 1}
    assert report["summary"]["raw_deaths"] == 1


def test_campaign_records_pull_cells_and_first_lethal_step_during_retreat(tmp_path):
    start = {"cell_id": "0x0001D0C8", "hp": 120}
    outside = {"cell_id": "0x00021082", "hp": 16.4}
    dead = {**outside, "hp": 0}
    plan = {"door": "00001234", "crowd": ["FF002088", "FF002089"]}
    report = write_campaign(
        tmp_path,
        [
            campaign_turn(
                23, {"type": "attack", "ref": "FF002087"}, start, outside,
                go_to={"outcome": "pull_alone", "pull": plan},
            ),
            campaign_turn(24, {"type": "skill_step", "kind": "evade"}, outside, dead),
            campaign_turn(25, {"type": "retreat"}, outside, dead),
        ],
        stop="dead",
    )
    attack = report["attacks"][0]
    assert (attack["start_cell"], attack["end_cell"]) == ("0x0001D0C8", "0x00021082")
    assert attack["pull"] == plan
    assert report["first_zero_hp"] == {
        "turn": 24, "action": "evade", "cell": "0x00021082", "hp": 0, "frame": None,
    }
    assert report["summary"]["raw_deaths"] == 0


def test_campaign_counts_hostiles_by_3d_range_even_if_they_disengage(tmp_path):
    near = dict(actor("0xFF002058"), hostile=1, pos=[720, 0, 960])
    above = dict(near, ref="0xFF002059", pos=[720, 0, 961])
    start = dict(observation(near, above), pos=[0, 0, 0])
    quiet = dict(observation(dict(near, hostile=0)), pos=[0, 0, 0])
    report = write_campaign(tmp_path, [campaign_turn(1, {"type": "move"}, start, quiet)], stop="stopped")
    assert report["summary"]["watch_list"] == {
        "seen": 1, "confirmed_dead": 0, "visible_alive": ["FF002058"], "last_seen_alive": [],
        "unreachable": [],
    }
    assert report["attackers"]["actors"]["FF002058"]["hostile"] == 0
    assert report["summary"]["must_die"]["seen"] == 0


def test_campaign_freezes_unresolved_attackers_at_sigil_and_gate_closure(tmp_path):
    foe = dict(actor("0xFF002058"), hostile=1, pos=[0, 1, 2], act=2, los=1)
    inventory = {"items_complete": True, "items": [{"ft": 42, "count": 1}]}
    start = dict(observation(foe), pos=[0, 0, 0], possessions=inventory)
    missing = dict(observation(), possessions={"items_complete": False, "items": []})
    pickup = dict(observation(), possessions={"items_complete": True, "items": [{"ft": 42, "count": 2}]})
    close = dict(observation(dict(foe, hostile=0)), watch={"q000224D8": {"stage": 50}})
    dead = observation(dict(foe, dead=1))
    report = write_campaign(
        tmp_path,
        [
            campaign_turn(1, {"type": "move"}, start, missing),
            campaign_turn(2, {"type": "activate"}, missing, pickup),
            campaign_turn(3, {"type": "wait"}, pickup, close),
            campaign_turn(4, {"type": "skill_step"}, close, dead),
            campaign_turn(5, {"type": "attack"}, close, observation(), skill_turns=[4, 4]),
        ],
        stop="done",
    )
    events = report["attackers"]["milestones"]
    assert events["sigil_acquired"]["turn"] == 2
    assert events["sigil_acquired"]["must_die"]["last_seen_alive"] == ["FF002058"]
    assert events["gate_closed"]["must_die"]["visible_alive"] == ["FF002058"]
    assert report["summary"]["must_die"]["confirmed_dead"] == 1


@pytest.mark.parametrize(("previous", "act", "yaw", "mp", "expected"), [
    (5, 3, 0.0, 100, "aimed_arrow"), (5, 3, 3.14, 100, None), (4, 5, 0.0, 100, None),
    (5, 4, 0.0, 100, None), (2, 3, 0.0, 90, "aimed_cast"), (2, 3, 0.0, 100, None), (2, 3, 3.14, 90, None),
])
@pytest.mark.parametrize("los", [0, 1])
def test_directed_release_outside_watch_range(tmp_path, previous, act, yaw, mp, expected, los):
    foe = dict(actor("0x00033478"), hostile=1, pos=[0, -1500, 0], los=los, act=previous, yaw=yaw, mp=100)
    before = dict(observation(foe), pos=[0, 0, 0])
    after = dict(observation(dict(foe, act=act, mp=mp)), pos=[0, 0, 0])
    report = write_campaign(tmp_path, [campaign_turn(3, {"type": "move"}, before, after)])
    assert report["summary"]["watch_list"]["seen"] == 0
    assert report["summary"]["must_die"]["seen"] == int(bool(expected))
    if expected:
        assert report["attackers"]["actors"]["00033478"]["attack"]["reason"] == expected


def test_hp_loss_in_reach_is_only_inferred_and_distant_idle_runt_stays_on_watch_list(tmp_path):
    near = dict(actor("0xFF002039"), hostile=1, pos=[0, 175, 0], act=-1)
    high = dict(near, ref="0xFF002055", pos=[0, 0, 784], los=0)
    before = dict(observation(near, high), pos=[0, 0, 0], hp=170)
    report = write_campaign(tmp_path, [campaign_turn(9, {"type": "move"}, before, dict(before, hp=160))])
    assert report["summary"]["watch_list"]["seen"] == 2
    assert report["summary"]["must_die"]["visible_alive"] == ["FF002039"]
    assert report["attackers"]["actors"]["FF002039"]["attack"]["reason"] == "inferred_hit_in_reach"


def duel_step(turn, start, end, *, kind="duel_chase", cell="A", destination="A", flags=18):
    return campaign_turn(
        turn, {"type": "skill_step", "kind": kind},
        {"pos": start, "cell_id": cell, "cflags": flags},
        {"pos": end, "cell_id": destination, "cflags": flags},
    )


def test_campaign_tracks_steep_drop_across_chase_and_close_in_before_duel_ends(tmp_path):
    rows = [
        duel_step(856 + i, [i * 5, 0, 470 - 30 * i], [(i + 1) * 5, 0, 440 - 30 * i],
                  kind="duel_chase" if i < 5 else "duel_close_in",
                  cell="A" if i < 6 else "B", destination="A" if i < 5 else "B")
        for i in range(10)
    ]
    event, = write_campaign(tmp_path, rows)["summary"]["steep_drops"]
    assert event["first_flag"] == 861
    assert (event["start"], event["end"], event["kind"]) == (856, 865, "duel_close_in")
    assert (event["drop"], event["xy"]) == (300, 50)


def test_campaign_ignores_shallow_slope_long_descent_loads_and_separate_duels(tmp_path):
    rows = [
        duel_step(i, [0, 0, 500 - i * 15], [0, 0, 485 - i * 15]) for i in range(14)
    ]
    rows += [
        duel_step(14, [0, 0, 290], [0, 0, 30], destination="B", flags=1),
        duel_step(15, [0, 0, 400], [300, 0, 200]),
        duel_step(16, [300, 0, 200], [0, 0, 100], kind="pull_door"),
        duel_step(17, [0, 0, 100], [0, 0, 0]),
        campaign_turn(18, {"type": "attack"}, {}, {}),
        duel_step(19, [0, 0, 0], [0, 0, -100]),
        duel_step(20, [0, 0, -100], [0, 0, -100], kind="duel_hold_ledge"),
    ]
    summary = write_campaign(tmp_path, rows)["summary"]
    assert not summary["steep_drops"]
    assert summary["hold_ledge_turns"] == [20]


def combat_hp(turn, hp, after, kind="duel_block"):
    return campaign_turn(turn, {"type": "skill_step", "kind": kind}, {"hp": hp}, {"hp": after})


def test_probe_steps_keep_observed_targets_even_on_an_interrupted_look(tmp_path):
    start = {"cell_id": "A", "pos": [0, 0, 0], "hp": 176}
    other = dict(start, target={"ref": "0x00000022"}, stop_reason="target_changed")
    door = dict(start, pos=[0, 45, 0], target={"ref": "0x00085F69"})
    rows = [
        campaign_turn(1, {"type": "skill_step", "kind": "ring"}, start, start),
        campaign_turn(2, {"type": "skill_step", "kind": "probe"}, start, other),
        campaign_turn(3, {"type": "skill_step", "kind": "probe"}, other, door),
    ]
    first, second = write_campaign(tmp_path, rows)["summary"]["probe_steps"]
    assert first["turn"] == 2 and first["stop"] == "target_changed" and first["target"] == "0x00000022"
    assert second["target"] == "0x00085F69" and second["to"] == [0, 45, 0]


@pytest.mark.parametrize("reported, matches", [(["FF0020B2"], True), (["FF0020A0"], False)])
def test_finish_refusal_compares_prior_cell_attackers_before_later_death(tmp_path, reported, matches):
    foe = dict(actor("0xFF0020B2"), pos=[150, 0, 0], hostile=1, act=2, los=1)
    start = dict(observation(foe), pos=[0, 0, 0], cell_id="A")
    stone = {"cell_id": "B", "target": {"ref": "0x0001D4E0"}, "nearby": []}
    rows = [
        campaign_turn(1, {"type": "activate"}, start, stone),
        campaign_turn(2, {"type": "activate"}, stone, stone,
                      go_to={"outcome": "refused", "attackers_alive": reported}),
        campaign_turn(3, {"type": "move"}, stone, observation(actor("0xFF0020B2", 1))),
    ]
    summary = write_campaign(tmp_path, rows)["summary"]
    refusal, = summary["attacker_refusals"]
    assert refusal["expected"] == ["FF0020B2"] and refusal["matches"] is matches
    assert summary["must_die"]["confirmed_dead"] == 1


def test_below_30_counts_decisions_once_per_attack_and_keeps_combat_exit_hp(tmp_path):
    rows = [
        combat_hp(10, 30, 21),
        combat_hp(11, 21, 33, "duel_mend"),
        combat_hp(12, 33, 22),
        combat_hp(13, 22, 16),
        combat_hp(14, 16, 16, "duel_lower_shield"),
        combat_hp(15, 16, 176, "heal_cast"),
        campaign_turn(
            16, {"type": "attack", "ref": "FF002039"}, {}, {"hp": 176},
            skill_turns=[10, 15], go_to={"outcome": "killed"},
        ),
        combat_hp(17, 25, 18),
        campaign_turn(
            18, {"type": "attack", "ref": "FF00203A"}, {}, {"hp": 18},
            skill_turns=[17, 17], go_to={"outcome": "hp_low"},
        ),
        combat_hp(19, 18, 0, "walk"),
    ]
    summary = write_campaign(tmp_path, rows, stop="dead")["summary"]
    assert summary["below_30_outcomes"] == {"killed": 1, "hp_low": 1}
    first, second = summary["duels_below_30"]
    assert first["first_turn"] == 11 and not first["started_low"]
    assert first["last_combat_hp"] == 16 and first["steps_below_30"] == 2
    assert second["started_low"] and second["ref"] == "FF00203A"


def test_crossing_30_on_exit_or_closing_a_notice_is_not_continued_combat(tmp_path):
    rows = [
        combat_hp(10, 30, 22),
        combat_hp(11, 22, 22, "duel_promotion"),
        combat_hp(12, 22, 22, "duel_lower_shield"),
        campaign_turn(13, {"type": "attack"}, {}, {}, skill_turns=[10, 12], go_to={"outcome": "hp_low"}),
    ]
    assert not write_campaign(tmp_path, rows)["summary"]["duels_below_30"]


def test_lethal_combat_step_can_end_before_the_attack_record_is_written(tmp_path):
    rows = [combat_hp(10, 16, 8)]
    assert write_campaign(tmp_path, rows)["summary"]["below_30_outcomes"] == {"in_progress": 1}
    rows.append(combat_hp(11, 8, 0))
    assert write_campaign(tmp_path, rows, stop="dead")["summary"]["below_30_outcomes"] == {"dead": 1}


def test_sig_p36_lethal_recovery_precedes_controller_hp_low_exit(tmp_path):
    rows = [
        combat_hp(2907, 7.217, 0, "duel_recover"),
        combat_hp(2908, 0, 0, "duel_recover"),
        campaign_turn(
            2909, {"type": "attack", "ref": "FF00209C"}, {}, {"hp": 0},
            skill_turns=[2907, 2908], go_to={"outcome": "hp_low"},
        ),
    ]
    summary = write_campaign(tmp_path, rows, stop="dead")["summary"]
    duel, = summary["duels_below_30"]
    assert duel["steps_below_30"] == 1 and duel["zero_hp_turn"] == 2907
    assert duel["controller_exit"] == "hp_low" and duel["outcome"] == "dead"
    assert summary["below_30_outcomes"] == {"dead": 1}


@pytest.mark.parametrize("outcome, exits", [("killed", 1), ("outnumbered", 2)])
def test_follower_can_end_a_second_duel_without_a_second_escape(tmp_path, outcome, exits):
    original, follower = "FF002086", "FF002087"
    rows = [
        combat_hp(5, 26, 42, "duel_mend"),
        campaign_turn(
            6, {"type": "skill_step", "kind": "escape_door"},
            {"cell_id": "A", "hp": 42}, {"cell_id": "B", "hp": 39, **observation(actor(follower))},
        ),
        combat_hp(7, 22, 18),
        campaign_turn(
            8, {"type": "attack", "ref": original}, observation(actor(original)),
            {"hp": 176, **observation(actor(original), actor(follower, int(outcome == "killed")))},
            skill_turns=[5, 7], go_to={
                "before": {"outcome": "outnumbered"}, "outcome": outcome,
                "escape": {"escape": "0001D0E3", "outcome": "pulled", "first": follower},
                "exchange": {"player_hp": [39, 18]},
            },
        ),
    ]
    summary = write_campaign(tmp_path, rows)["summary"]
    assert summary["outnumbered_exits"] == exits
    assert summary["escape_outcomes"] == {"pulled": 1}
    event, = summary["escapes"]
    assert event["crossed"] and event["door_turn"] == 6
    assert (event["hp_at_door"], event["hp_after_door"]) == (42, 39)
    assert event["hp_after_follower"] == 18 and event["hp_after_action"] == 176
    assert [row["ref"] for row in summary["duels_below_30"]] == [original, follower]
    if outcome == "killed":
        assert summary["claims"] == {"confirmed": 1}


@pytest.mark.parametrize("outcome", ["escaped", "escape_stuck", "escape_door_failed"])
def test_escape_with_no_follower_never_attributes_the_first_exchange_to_it(tmp_path, outcome):
    rows = []
    if outcome != "escape_stuck":
        rows.append(campaign_turn(
            8, {"type": "skill_step", "kind": "escape_door"},
            {"cell_id": "A", "hp": 61}, {"cell_id": "B" if outcome == "escaped" else "A", "hp": 61},
        ))
    rows.append(campaign_turn(
        9, {"type": "attack"}, {}, {"hp": 176}, skill_turns=[7, 8],
        go_to={"outcome": "outnumbered", "escape": {"outcome": outcome}, "exchange": {"player_hp": [90, 64]}},
    ))
    summary = write_campaign(tmp_path, rows)["summary"]
    assert summary["outnumbered_exits"] == 1 and summary["escape_outcomes"] == {outcome: 1}
    event, = summary["escapes"]
    assert event["crossed"] is (None if outcome == "escape_stuck" else outcome == "escaped")
    assert event["hp_after_follower"] is None and event["follower_exit"] is None


def test_p44_escape_records_both_followers_and_distinguishes_the_next_door(tmp_path):
    def room(*foes):
        return {"cell_id": "C8", "pos": [0, 0, 0], "nearby": list(foes)}

    first = dict(actor("0xFF0020D9"), hostile=1, pos=[0, 519, 0])
    late = dict(actor("0xFF0020DB"), hostile=1, pos=[577, 0, 0])
    resident = dict(actor("0xFF0020AA"), hostile=1, pos=[1, 0, 0])
    start = dict(room(first, late), cell_id="C7", target={"ref": "0x0001D11A"})
    rows = [
        campaign_turn(5282, {"type": "skill_step", "kind": "escape_door"}, start, room(resident)),
        campaign_turn(5287, {"type": "skill_step", "kind": "escape_wait"}, room(), room(first)),
        campaign_turn(5288, {"type": "skill_step", "kind": "duel_mend"}, room(first), room(first, late)),
        campaign_turn(
            5323, {"type": "attack"}, start, room(first, late), skill_turns=[5024, 5322],
            go_to={
                "before": {"outcome": "outnumbered"}, "outcome": "outnumbered", "door": "0001D127",
                "escape": {"escape": "0001D11A", "outcome": "pulled", "first": "FF0020D9"},
            },
        ),
    ]
    for turn, who, current in (
        (5328, "model", room(first, late)), (5330, "human", room(first)),
        (5332, "model", room(resident, dict(late, dead=1))),
    ):
        row = campaign_turn(turn, {"type": "activate"}, current, start)
        rows.append(dict(row, actor=who))
    summary = write_campaign(tmp_path, rows)["summary"]
    crossing, = summary["model_crossings_with_followers"]
    assert crossing["turn"] == 5328 and crossing["hostile_followers"] == ["FF0020D9", "FF0020DB"]
    event, = summary["escapes"]
    assert event["observed_door"] == event["door"] == "0001D11A"
    assert event["next_door"] == "0001D127"
    followers = event["observed_followers"]
    assert {key: row["turn"] for key, row in followers.items()} == {"FF0020D9": 5287, "FF0020DB": 5288}
    assert followers["FF0020DB"]["distance"] == 577


def test_manual_crossing_after_escape_timeout_observes_late_followers_until_next_cell(tmp_path):
    first, late, absent = [dict(actor(ref), hostile=1) for ref in ("FF002089", "FF002087", "FF002090")]
    start = dict(observation(first, late, absent), cell_id="C7", target={"ref": "0001D11A"})
    end = dict(observation(), cell_id="C8")
    rows = [
        campaign_turn(3114, {"type": "attack"}, start, start,
                      go_to={"outcome": "outnumbered", "escape": {"outcome": "escape_timeout"}}),
        dict(campaign_turn(3144, {"type": "activate"}, start, end), actor="model"),
        campaign_turn(3148, {"type": "skill_step", "kind": "walk"}, end, dict(end, nearby=[first])),
        campaign_turn(3155, {"type": "skill_step", "kind": "duel_block"}, end, dict(end, nearby=[late])),
        campaign_turn(3161, {"type": "skill_step", "kind": "escape_door"}, end, start),
        campaign_turn(3200, {"type": "wait"}, start, dict(end, nearby=[absent])),
    ]
    crossing, = write_campaign(tmp_path, rows)["summary"]["model_crossings_with_followers"]
    assert crossing["turn"] == 3144 and not crossing["hostile_followers"]
    assert {k: v["turn"] for k, v in crossing["observed_followers"].items()} == {
        "FF002089": 3148, "FF002087": 3155,
    }
