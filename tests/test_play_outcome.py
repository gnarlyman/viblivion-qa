"""AI-340: the run outcome says how a session ended and what it did, from game data alone."""

from vibqa.play import outcome


def _obs(**kw):
    base = {"mode": 1, "cell_id": "0x0000080A", "pos": [0.0, 0.0, 0.0], "hp": 100.0,
            "frame": kw.pop("frame", 1), "watch": {"i0000000F": kw.pop("gold", 100)},
            "nearby": kw.pop("nearby", []),
            "possessions": {"items_complete": True, "items": kw.pop("items", [])}}
    base.update(kw)
    return base


WOLF = {"ref": "0xFF001C9E", "base": "0x0001E5F6", "ft": 36, "pos": [100.0, 0.0, 0.0],
        "hostile": 1, "dead": 0}
GUARD_KILL = {"ref": "0xFF000777", "base": "0x0001E649", "ft": 36, "pos": [200.0, 0.0, 0.0],
              "hostile": 1, "dead": 0}
SHIELD = [{"id": "00025056", "count": 1}]


def _turns():
    return [
        {"actor": "model", "action": {"type": "travel"},
         "before": _obs(frame=1, nearby=[WOLF, GUARD_KILL]),
         "after": _obs(frame=2, nearby=[WOLF, GUARD_KILL], hud_since=["You found Breakneck Cave."])},
        {"actor": "model", "action": {"type": "attack", "ref": "FF001C9E"},
         "before": _obs(frame=2, nearby=[WOLF, GUARD_KILL]),
         "after": _obs(frame=3, gold=130, nearby=[{**WOLF, "dead": 1}, {**GUARD_KILL, "dead": 1}],
                       items=SHIELD,
                       hud_since=["Your Blade skill increased.", "Quest updated: Legacy Lost"])},
        {"actor": "model", "action": {"type": "activate"}, "before": _obs(frame=3, gold=130, items=SHIELD),
         "after": _obs(frame=4, gold=130, items=SHIELD, mode=2, menu_tiles=[
             {"i": 1, "v": 1, "s": "Rejoice! Through faith, your afflictions are banished!"}])},
        {"actor": "model", "action": {"type": "menu_select"}, "before": _obs(frame=4, gold=130, items=SHIELD),
         "after": _obs(frame=5, gold=130, items=SHIELD, hud_since=["Quest completed: Legacy Lost"])},
    ]


def _names(ref, base):
    return {"FF001C9E": "Timber Wolf", "00025056": "Iron Shield"}.get(
        str(ref or "").upper().replace("0X", "").zfill(8)
    )


def test_a_run_that_missed_its_goal_still_reports_what_it_did():
    run = outcome.run_outcome(_turns(), stop_reason="stopped", verdict="failed", name_of=_names)
    done = run["done"]
    assert run["label"] == "progressed"
    assert done["foes_killed"] == [{"ref": "FF001C9E", "name": "Timber Wolf"}]  # not the guard's kill
    assert done["skill_increases"] == {"Blade": 1}
    assert done["places_discovered"] == ["Breakneck Cave"]
    assert done["quests_completed"] == ["Legacy Lost"] and done["quests_updated"] == []
    assert done["afflictions_cured"] == 1
    assert done["gold"] == {"start": 100, "end": 130, "change": 30}
    assert done["items_gained"] == [{"id": "00025056", "name": "Iron Shield", "count": 1}]
    assert run["headline"].startswith("Progressed · 1 quest completed · +1 skill · 1 foe killed · cured")


def test_how_the_run_ended_sets_the_label():
    turns = _turns()
    assert outcome.run_outcome(turns, stop_reason="dead", verdict="failed")["label"] == "died"
    assert outcome.run_outcome(turns, stop_reason="stalled", verdict="failed")["label"] == "stalled"
    assert outcome.run_outcome(turns, stop_reason="max_turns", verdict="passed")["label"] == "goal_met"
    idle = [{"actor": "model", "action": {"type": "wait"}, "before": _obs(), "after": _obs(frame=2)}]
    assert outcome.run_outcome(idle, stop_reason="stopped", verdict="failed")["label"] == "no_progress"
    died = outcome.run_outcome(turns, stop_reason="dead", verdict="failed",
                               label_of=lambda cell, pos: "Near Breakneck Cave")
    assert died["headline"].startswith("Died near Breakneck Cave ·")


def test_repeated_vampirism_notices_count_once():
    """AI-340: DeepSeek 5c6f's stage changes re-announced Vampirism and its gifts 13 times."""
    lines = ["Vampirism added.", "Vampire Attributes added.", "Vampirism added.", "Embrace of Shadows added.",
             "Vampire Skills added.", "Map marker added.", "You have contracted Witbane"]
    turns = [{"actor": "model", "action": {"type": "wait"}, "before": _obs(frame=1),
              "after": _obs(frame=2, hud_since=lines)}]
    done = outcome.run_outcome(turns, stop_reason="wall", verdict="failed")["done"]
    assert done["afflictions_added"] == ["Vampirism", "Witbane"]


def test_a_vampire_at_the_start_did_not_catch_vampirism():
    """AI-340: DeepSeek 4b59 started as a vampire; its stage change re-announced Vampirism."""
    start = _obs(frame=1)
    start["possessions"]["effects"] = [{"code": "VAMP", "active": True, "magnitude": 50}]
    turns = [{"actor": "model", "action": {"type": "wait"}, "before": start,
              "after": _obs(frame=2, hud_since=["Vampirism added.", "Vampire Skills added."])}]
    done = outcome.run_outcome(turns, stop_reason="wall", verdict="failed")["done"]
    assert done["afflictions_added"] == []


def test_a_completed_goal_reads_goal_met_even_when_unverified():
    """AI-340: DeepSeek 7f0b reached level 8 (stop_reason complete); the verdict was unverified (assisted)."""
    turns = [{"actor": "model", "action": {"type": "wait"}, "before": _obs(frame=1), "after": _obs(frame=2)}]
    assert outcome.run_outcome(turns, stop_reason="complete", verdict="unverified")["label"] == "goal_met"



def _notice(turn, frame, skill="Destruction", rest=False):
    line = f"Your {skill} skill increased."
    if rest:
        line += " You should rest and meditate on what you've learned."
    return dict(turn=turn, after=_obs(frame=frame, world_frame=frame, hud_since=[line]))


def _counts(turns, **kwargs):
    result = outcome.run_outcome(turns, stop_reason="stopped", verdict="failed", **kwargs)
    return result["done"]["skill_increases"]


def test_lingering_skill_notice_does_not_give_three_ranks():
    turns = [_notice(663, 8252), _notice(664, 8269), _notice(666, 8411)]
    assert _counts(turns) == {"Destruction": 1}
    assert _counts(turns + [_notice(700, 9000, rest=True)]) == {"Destruction": 2}


def test_saved_ranks_cover_silent_gains_and_notices_on_both_sides_of_save():
    turns = [_notice(1, 50), _notice(3, 90), _notice(4, 410)]
    start = dict(class_id="00022843", skills=dict(Destruction=5, Alchemy=12))
    end = dict(class_id="00022843", skills=dict(Destruction=6, Alchemy=19))
    nodes = [dict(turn=2, advancement=end), dict(turn=5, error="quicksave incomplete")]
    assert _counts(turns, start_stats=start, nodes=nodes) == {"Destruction": 2, "Alchemy": 7}
    assert _counts([], start_stats=start, nodes=nodes) == {"Destruction": 1, "Alchemy": 7}
    end["custom_class"] = {"major_skills": ["Alchemy"]}
    assert _counts(turns, start_stats=start, nodes=nodes) == {"Destruction": 2}


def test_archived_skill_report_uses_the_resumed_save_when_available(tmp_path, monkeypatch):
    import json

    d = tmp_path / "sample"
    d.mkdir()
    nid = "start_t00012"
    end = dict(class_id="00022843", skills=dict(Blunt=16))
    result = dict(from_node=nid, nodes=[dict(turn=3, advancement=end)])
    (d / "result.json").write_text(json.dumps(result))
    (d / "turns.jsonl").write_text(json.dumps(_notice(2, 15, "Blunt")))
    assert outcome.summarize_session(d)["done"]["skill_increases"] == {"Blunt": 1}
    node = tmp_path / "_nodes" / nid
    node.mkdir(parents=True)
    (node / "save.ess").touch()
    start = dict(class_id="00022843", skills=dict(Blunt=14))
    (node / "node.json").write_text(json.dumps(dict(advancement={"skills": {"Blunt": 99}})))
    from vibqa.play import advancement

    monkeypatch.setattr(advancement, "snapshot", lambda p: start if p == node / "save.ess" else {})
    assert outcome.summarize_session(d)["done"]["skill_increases"] == {"Blunt": 2}


def test_a_summary_counted_along_is_the_one_that_is_read_back():
    turns = [{**t, "turn": n} for n, t in enumerate(_turns())]
    save = {"actor": "harness", "phase": "checkpoint", "action": {"type": "press", "key": "quicksave"},
            "before": turns[-1]["after"], "after": turns[-1]["after"], "turn": len(turns)}
    turns.append(save)
    told = {"stop_reason": "stopped", "verdict": "failed", "name_of": _names}
    tally = outcome.Tally(window=2)
    for turn in (turns[1], turns[0], *turns[2:]):  # a decision is written down after its steps
        tally.add(turn)
    assert outcome.run_outcome(tally.settle(), **told) == outcome.run_outcome(turns, **told)
    assert [t["turn"] for t in tally.proofs] == [save["turn"]]
    assert outcome.run_outcome(tally.settle(), **told) == outcome.run_outcome(turns, **told)  # asked twice
