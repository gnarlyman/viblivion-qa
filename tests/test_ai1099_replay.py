"""Frozen adverse traces reduced to the inputs needed by the audit and Decisions.

Pilot admission is developed independently. These are historical proposal and
transition replays at the telemetry boundary, not a simulation of game physics.
"""

import json
import lzma
import os
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools.audit_ai1099_switches import corpus, review_flags, scan
from tools.audit_ai1099_switches import rows as json_rows
from vibqa.play import levers, lifts
from vibqa.play.decision_stats import DecisionStatsCollector
from vibqa.rt_play.focus import Focus
from vibqa.rt_play.pilot import RtPilot, read_plan

# The pilot PR can land before or after the independent telemetry PR.
if find_spec("vibqa.rt_play.commitment") is not None:
    from vibqa.rt_play import commitment
else:
    commitment = None


@pytest.fixture(scope="module")
def archive():
    """Opt in to checking the frozen excerpts against the full local traces."""
    if root := os.getenv("VIBQA_AI1099_ARCHIVE"):
        return Path(root), corpus(Path(root))
    return None


def observations(folder, first, last):
    events = {}
    for row in json_rows(folder / "events.jsonl"):
        if row["model_turn"] > last:
            break
        if row["model_turn"] >= first:
            events[row["model_turn"]] = row
    return events


def ride(folder):
    samples = []
    with lzma.open(folder / "chapters/000005/turns.jsonl.xz") as file:
        for line in file:
            row = json.loads(line)
            if row["turn"] in (10475, 10526, 10563, 10568):
                samples.append(row["after"])
            if row["turn"] == 10568:
                break
    assert [s["pos"][2] for s in samples] == pytest.approx([-528.5, -446.7, 188.4, 525.6], abs=0.1)
    return samples


def tower_samples():
    for frame, z, mid in [
        (541374, -528.52, -228.2),
        (541868, -446.68, -910.7),
        (542223, 188.37, -274.3),
        (542401, 525.63, 51.1),
    ]:
        yield dict(
            cell_id="00047549",
            world_frame=frame,
            pos=[-326.307, -53.8362, z],
            nearby=[dict(ref="0006C0DA", pos=[-208.04, -28.56, -506.38], mid=[-207.8, -28.8, mid])],
        )


def proposal(t, quest, goal, *actions, why="every step is done", takeover=None):
    plan = dict(
        strategy="Continue", quest=quest, goal=goal, steps=[{"action": {"type": verb}} for verb in actions]
    )
    parsed, _, _ = read_plan(plan)
    assert [step.action["type"] for step in parsed.steps] == list(actions)
    return dict(turn=t, taken_over=takeover or t, why=why, plan=plan)


def detail(ds):
    return ds.snapshot()["live"]["commitment"]


def test_knight_031_lift_and_false_continuations(archive):
    quest = "Allies for Bruma"
    rows = [
        proposal(268, quest, "quests", "go_to", "travel", takeover=269),
        proposal(
            274,
            None,
            "practice_weapon",
            "go_to",
            "travel",
            "fast_travel",
            "travel",
            "stash",
            why="a step failed: go to 000475F4 (lift_away)",
        ),
        proposal(
            277,
            quest,
            "practice_weapon",
            "heal",
            "listen",
            "travel",
            "fast_travel",
            "travel",
            "stash",
            takeover=278,
        ),
        proposal(294, quest, "practice_weapon", "go_to", "loot", "repair", takeover=295),
        proposal(
            299,
            quest,
            "quests",
            "repair",
            "fast_travel",
            "travel",
            "ask",
            why="a step failed: wrong_floor",
            takeover=300,
        ),
    ]
    samples = list(tower_samples())
    if archive:
        root, plans = archive
        folder = root / "vanilla_new_knight_031"
        rows = plans[folder.name][27:32]
        trace = observations(folder, 241, 319)
        assert trace[241]["outcome"] == "hammer_unavailable"
        assert "enemies" in trace[242]["model_obs"]["hud"][0]
        assert trace[246]["model_obs"]["place"] == trace[252]["model_obs"]["place"]
        assert trace[249]["model_obs"]["place"] != trace[252]["model_obs"]["place"]
        assert trace[273]["outcome"] == "lift_away"
        samples = ride(folder)
        assert [trace[t]["outcome"] for t in range(295, 299)] == [
            "wrong_floor",
            "arrived",
            "completed",
            "arrived",
        ]
        assert trace[319]["model_obs"]["place"] == "Anvil Castle"
    # The label-only scan misses both practice plans and the Anvil departure.
    _, changes, chores, trips = scan({"vanilla_new_knight_031": rows})
    assert [c["turn"] for c in changes] == [274]
    assert [c["turn"] for c in chores] == [277, 294]
    assert [c["turn"] for c in trips] == [299]
    assert [review_flags(quest, r["plan"]) for r in rows] == [
        [],
        ["omitted", "chore", "travel"],
        ["chore", "travel"],
        ["chore"],
        ["travel"],
    ]
    ds = DecisionStatsCollector()
    ds.on_commitment_change(
        event="acquire",
        turn=241,
        quest=quest,
        expedition_id="chorrol",
        site="The Fume Vaults",
        milestone="Reach the bridge",
    )
    ds.on_commitment_change(event="pause", turn=242, blocker="Enemies near during repair")
    ds.on_commitment_change(event="resume", turn=269, site="Tsunami")
    ds.on_commitment_change(event="pause", turn=273, blocker="lift_away")
    # Raw 10475 through 10568, BEFORE the planner response. Do not use later arrival.
    low = (-208.04, -28.56, -506.38)
    lift = levers.Lift("0006C0DA", "Corpse Masher", 0x47549, low, (*low[:2], 1600.0), ())
    tower = SimpleNamespace(
        _stash={"hours": 1.0},
        levers=levers.Levers({}, {}, {}, {lift.cell: (lift,)}, poses={0x6C0DA: (-442.7, 1.0)}),
    )
    motions = []
    for tower.cur in samples:
        lifts.observe(tower)
        motions.append(lifts.in_transit(tower))
    assert motions[0] is None
    assert motions[-1]["dir"] == "up"
    assert motions[-1]["z"] - samples[0]["pos"][2] > 120
    if commitment:
        site = commitment.Expedition(quest, "Gate open", "oblivion", "Chorrol")
        assert [commitment.step_leaves_expedition(r["plan"], site)[0] for r in rows] == [
            False,
            True,
            True,
            True,
            True,
        ]
        allowed, _ = commitment.verify_leave(
            {"reason": "needs_thing", "about": "Practice weapon"}, site, lacks_item=True
        )
        assert not allowed
    ds.on_commitment_change(
        event="stale_premise_dropped",
        turn=274,
        phase="moving_" + motions[-1]["dir"],
        reason="Lift started moving",
    )
    assert not detail(ds)["blocker"] and detail(ds)["site"] == "Tsunami"
    assert detail(ds)["history"][0]["turn"] == 242
    ds.on_commitment_change(event="reject_leave", turn=278, reason="Town chore", untried_ways=["Upper exit"])
    assert detail(ds)["untried_ways"] == ["Upper exit"]
    # The historical wrong_floor recovered at 296..298. Do not replace Chorrol
    # with Anvil at 319 just because plan 32 retained the same quest title.
    ds.on_commitment_change(event="stale_premise_dropped", turn=300, reason="Climbed")
    assert detail(ds)["expedition_id"] == "chorrol"
    assert detail(ds)["quest"] == quest
    assert "Tsunami" in ds.card_summary()["commitment"]


def test_evil_044_baenlin_each_departure_in_window(archive):
    quest = "Accidents Happen"
    ds = DecisionStatsCollector()
    ds.on_commitment_change(event="acquire", turn=255, site="Baenlin's House", quest=quest)
    if archive:
        root, plans = archive
        folder = root / "vanilla_new_evil_044"
        trace = observations(folder, 255, 449)
        replies = {r["turn"]: r for r in plans[folder.name]}
    for turn, clock, other, goal, action in [
        (256, "21:59", None, "level_up", "travel"),
        (307, "22:23", None, "willpower", "practice"),
        (373, "22:41", None, "sell", "sell"),
        (448, "20:56", "Through A Nightmare, Darkly", "quests", "fast_travel"),
    ]:
        assert "20:00" <= clock < "23:00"
        reply = proposal(turn, other, goal, action)
        if archive:
            reply = replies[turn]
            assert trace[turn - 1]["model_obs"]["place"] in ("Baenlin's House", "Bruma")
            assert reply["plan"]["goal"] == goal
            assert reply["plan"].get("quest") == other
            assert (
                "20:00"
                <= (trace[turn - 1]["model_obs"].get("game_clock") or trace[turn]["model_obs"]["game_clock"])
                < "23:00"
            )
        if commitment:
            site = commitment.Expedition(quest, "Contract", "city_interior", "Baenlin's House")
            assert commitment.step_leaves_expedition(reply["plan"], site)[0]
            assert not commitment.verify_leave({"reason": "needs_hour"}, site, had_shut=False)[0]
            assert not commitment.verify_leave({"reason": "no_way_left"}, site, untried_ways=["Inner door"])[
                0
            ]
        flags = review_flags(quest, reply["plan"])
        assert flags[0] == ("changed" if other else "omitted")
        ds.on_commitment_change(
            event="reject_leave",
            turn=turn,
            blocker="Crawlspace unreachable",
            reason=clock,
            untried_ways=["Inner door"],
        )
        assert detail(ds)["quest"] == quest
        assert "Baenlin's House" in ds.card_summary()["commitment"]
    assert [e["turn"] for e in detail(ds)["history"]] == [256, 307, 373, 448]


def test_neutral_201_turned_down_and_supported_exit(archive):
    museum, hunt, lady = "The Museum of Oddities", "Taxonomy of Obsession", "The Lady of Paranoia"
    retry = "you changed quests, and nothing stands in the way"
    rows = [
        proposal(237, museum, "quests", "travel", takeover=250),
        proposal(255, hunt, "quests", "travel", takeover=256),
        proposal(256, hunt, "quests", "travel", why=retry, takeover=258),
        proposal(268, lady, "quests", "listen"),
        proposal(268, "Understanding Madness", "quests", "ask", why=retry, takeover=280),
        proposal(280, hunt, "quests", "survey", why=retry),
        proposal(354, lady, "quests", "listen", takeover=355),
        proposal(357, hunt, "quests", "travel"),
    ]
    if archive:
        root, plans = archive
        folder = root / "batch1_neutral_201"
        rows = [plans[folder.name][n - 1] for n in (28, 29, 30, 33, 34, 35, 48, 49)]
        trace = observations(folder, 354, 357)
        assert trace[354]["action"]["type"] == "activate"
        assert trace[355]["action"]["type"] == "listen" and trace[355]["outcome"] == "quiet"
        assert any(
            "stage 130" in r["prompt"] and lady in r["prompt"]
            for file in sorted((folder / "chapters").glob("*/driver_io.jsonl"))
            for r in json_rows(file)
            if r.get("source") == "planner" and r["turn"] == 357
        )
    totals, changes, _, _ = scan({"batch1_neutral_201": rows})
    assert totals["inferred_refusals"] == 3
    assert [(r["turn"], r["before"]) for r in changes] == [(256, museum), (354, hunt), (357, lady)]
    ds = DecisionStatsCollector()
    ds.on_commitment_change(event="acquire", turn=355, quest=lady, site="House of Dementia")
    ds.on_commitment_change(event="advance", turn=356, milestone="Stage 130")
    assert "Stage 130" in ds.card_summary()["commitment"]
    if commitment:
        focus = Focus(museum, "Eye")
        journal = {museum: "Eye"}
        for _ in range(2):
            assert focus.strays(hunt, journal)
            verdict = focus.admit_leave(journal=journal, untried_ways=["Curator"])
            assert not verdict.allowed
        assert focus.admit_leave(journal=journal, untried_ways=["Curator"]).surrender
        site = commitment.Expedition(lady, "Stage 130", "city_interior", "House of Dementia")
        claim = {"reason": "no_way_left", "about": "Silent scene"}
        assert not commitment.verify_leave(claim, site, untried_ways=["Listen"])[0]
        verdict = Focus(lady, site.entry).admit_leave(leaves_spec=claim, expedition=site, untried_ways=[])
        assert verdict.allowed and not verdict.surrender
    # Silence after both activation and listening, not merely reaching the stage.
    ds.on_commitment_change(event="close", turn=357, reason="Scene silent after activating and listening")
    assert "commitment" not in ds.card_summary()
    assert detail(ds)["quest"] == lady and detail(ds)["reason"].startswith("Scene silent")
    ds.on_commitment_change(event="acquire", turn=357, quest=hunt)
    assert not detail(ds)["milestone"] and not detail(ds)["site"]


@pytest.mark.parametrize("version", [1, 2])
def test_death_on_lift_cuts_at_raw_save_and_ignores_sibling_and_torn_suffix(tmp_path, version):
    def checkpoint(t, target):
        row = dict(
            t=t,
            strategy="Cross safely",
            goal="quests",
            steps=[
                {"state": "done", "action": {"type": "travel", "query": "Lower landing"}},
                {"state": "open", "action": {"type": "travel", "query": target}},
            ],
        )
        if version == 2:
            row.update(schema_version=2, expedition=dict(quest="Allies for Bruma", root_cell="Chorrol"))
        return json.dumps(row) + "\n"

    for sid, target in (("parent", "Upper landing"), ("sibling", "Other gate")):
        path = tmp_path / sid / "situation" / "plan_state.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text(
            checkpoint(10388, "Board")
            + checkpoint(10568, target)
            + checkpoint(10569, "Chorrol")
            + '{"t":10568',
            encoding="utf-8",
        )
    if commitment:
        restored = commitment.read_lineage_plan_state(tmp_path, "parent_t10568", chunk_bytes=64)
        assert restored["t"] == 10568
        assert restored["steps"][-1]["action"]["query"] == "Upper landing"
        if version == 2:
            assert restored["expedition"]["root_cell"] == "Chorrol"
        return
    p = object.__new__(RtPilot)
    p.session = SimpleNamespace(dir=tmp_path / "child", opt=SimpleNamespace(from_node="parent_t10568"))
    p.plan, p._who, p.since_plan = None, "", []
    p._journal = lambda: ()
    p._go_on({"lost_before": "Died on the lift."}, 0)
    assert [s.action["query"] for s in p.plan.steps] == ["Upper landing"]
    assert p.plan.strategy.startswith("Died on the lift.")
