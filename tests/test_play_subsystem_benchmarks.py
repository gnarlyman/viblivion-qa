import json
import time
from itertools import cycle, islice

import pytest

from vibqa.play import replay_gate
from vibqa.play.soak import ChapterWriter
from vibqa.play.soak.benchmarks import (
    Assignment,
    Attack,
    Prediction,
    combat_gate,
    extract_attacks,
    inventory_gate,
    saved_inventories,
)

PACK = {
    "possessions": {
        "stacks_complete": True,
        "stacks": [
            {"id": "000000AD", "worn": True},
            {"id": "000000AD", "worn": False},
        ],
    }
}
WORN = Assignment("000000AD", 0, "worn")
SELL = Assignment("000000AD", 1, "sell")


def test_saved_nodes_and_recorded_stacks(tmp_path):
    folder = tmp_path / "run"
    folder.mkdir()
    node = tmp_path / "node.json"
    node.write_text(json.dumps({"session_id": "run", "turn": 4}))
    with ChapterWriter(folder) as writer:
        writer.append("turns", {"turn": 4, "after": PACK})
        writer.append("turns", {"turn": 5, "after": {}})
    states = list(saved_inventories(tmp_path, [tmp_path]))

    def view(state):
        return [Assignment(s.form, s.index, "worn" if s.worn else "best(blade)") for s in state.stacks]

    result = inventory_gate([*states, PACK], view)
    assert result["passed"] and result["stacks"] == 4
    node.write_text(json.dumps({"session_id": "run", "turn": 7}))
    assert not inventory_gate([PACK, *saved_inventories(tmp_path, [tmp_path])], view)["passed"]
    assert not inventory_gate([], view)["passed"]


@pytest.mark.parametrize(
    ("roles", "error"),
    [
        ([WORN], "missing"),
        ([WORN, SELL, SELL], "duplicates"),
        ([WORN, SELL, Assignment(SELL.form_id, 1, "drop")], "sell_drop_conflicts"),
        ([WORN, SELL, Assignment(SELL.form_id, 3, "quest")], "extra"),
        ([WORN, Assignment(SELL.form_id, 1, "junk")], "invalid"),
    ],
)
def test_role_violations(roles, error):
    result = inventory_gate([PACK], lambda state: roles)
    assert not result["passed"] and result[error] == 1


def test_ttk_boundaries_censoring_and_bucket_order():
    attacks = [
        Attack({"p": 0.1}, "foe", False, None),
        Attack({"p": 0.2}, "foe", True, 1),
        Attack({"p": 0.8}, "foe", False, None),
        Attack({"p": 0.9}, "foe", True, 1.5),
    ]

    def score(ttk, reverse=False):
        return combat_gate(attacks, lambda obs, ref: Prediction(ttk, 1 - obs["p"] if reverse else obs["p"]))

    result = score(1.5)
    assert result["passed"] and result["ttk_fraction"] == 0.5
    assert result["win_rates"] == [0, 0.5, 1]
    assert result["ttk_timed_fraction"] == 1 and result["ttk_all_fraction"] == 0.5
    boundary = score(1.501)
    assert boundary["passed"] and boundary["ttk_timed_fraction"] == 0.5
    assert boundary["ttk_all_fraction"] == 0.25
    assert not score(2.251)["passed"]
    assert not score(1, True)["monotonic"]
    assert not score(float("nan"))["passed"]
    assert not combat_gate(attacks, lambda *_: Prediction(1, 0.5))["passed"]
    assert not combat_gate([], lambda *_: Prediction(1, 0.5))["passed"]
    attacks.append(Attack({"p": 0.9}, "foe", True, None))
    censored = score(1)
    assert censored["passed"] and censored["ttk_timed_fraction"] == 1
    assert censored["ttk_all_fraction"] == 2 / 5
    assert censored["kills"] == 3 and censored["timed"] == 2
    assert censored["bucket_counts"] == [1, 2, 2]
    assert censored["brier_score"] == pytest.approx((0.1**2 + 0.8**2 + 0.8**2 + 0.1**2 + 0.1**2) / 5)


def test_recorded_turn_extraction():
    row = dict(
        action=dict(type="attack", ref="rat"),
        before={"world_frame": 60},
        result={"go_to": {"outcome": "killed", "frames": 120}},
        after={"world_frame": 360},
    )
    assert list(extract_attacks([{}, row, dict(row, sampled=True)])) == [
        Attack(row["before"], "rat", True, 2)
    ]
    with pytest.raises(ValueError):
        list(extract_attacks([dict(row, result={})]))


def test_offline_budget_with_repeated_frozen_attack_inputs():
    cases, _ = replay_gate.load(replay_gate.DEFAULT)
    attacks = list(extract_attacks(c for key, c in cases.items() if key.startswith("combat/")))
    assert len(attacks) == 3
    assert attacks[0].seconds == pytest.approx(3130 / 60)
    start = time.perf_counter()
    result = combat_gate(
        islice(cycle([*attacks, attacks[0]]), 1814),
        lambda before, ref: Prediction(52, 0.9 if ref == "FF006CB7" else 0.1),
    )
    assert result["attacks"] == 1814 and result["ttk_timed_fraction"] == 1
    assert not result["passed"]  # Two populated probability buckets only.
    assert inventory_gate([PACK] * 1814, lambda _: [WORN, SELL])["passed"]
    assert time.perf_counter() - start < 5


def _case(turn, frames=600):
    return dict(
        turn=turn,
        model_turn=turn,
        ref="target",
        frames=frames,
        outcome="killed",
        belief=dict(
            player=dict(hp=180, max_hp=200, mp=80),
            hostiles=[dict(ref="target", hp=70, hostile=True, visible=True, dead=False)],
        ),
    )


def test_causal_replay_and_checkpoint_fork(tmp_path):
    from vibqa.play.soak import benchmarks as b

    parent = tmp_path / "parent"
    parent.mkdir()
    (parent / "events.jsonl").write_text(
        json.dumps(dict(model_turn=1, action=dict(type="attack", ref="target"), outcome="killed", hp=120))
        + "\n"
        + json.dumps(dict(model_turn=1, action=dict(type="attack", ref="target"), outcome="killed", hp=180))
        + "\n"
    )
    node = tmp_path / "_nodes/parent_t00002"
    node.mkdir(parents=True)
    (node / "node.json").write_text(json.dumps(dict(session_id="parent", turn=2, advancement={"level": 4})))

    def simulate(first, late):
        runs = [
            (1, "parent", [_case(1, first), _case(2, late), _case(4)], None),
            (2, "fork", [_case(0)], node.name),
            (3, "new", [_case(1)], None),
        ]
        return list(b._replay(tmp_path, runs))

    base = simulate(600, 200)
    earlier = simulate(120, 200)
    later = simulate(600, 10000)
    assert base[0][-1] == earlier[0][-1]
    assert base[1][-1] != earlier[1][-1]
    assert base[1][-1] == later[1][-1]
    assert base[2][-1] != later[2][-1]
    assert base[3][-1] == later[3][-1]
    assert base[3][2].level == 4
    pace = base[3][3]
    from vibqa.play.combat.model import effective_work

    assert pace.last_turn == -1 and pace.dealt.count == 1
    assert pace.dealt.mean == pytest.approx(effective_work(base[0][2]) / 10)
    assert pace.rates("unknown", None, 0)[0] == pytest.approx(1.5)
    assert base[4][3].dealt.count == 0


def test_fight_model_cli_chronological_split_and_cache(tmp_path):
    import argparse
    from types import SimpleNamespace

    from vibqa.play import cli

    root = tmp_path / "ai_sessions"
    # Lexical and file modification order disagree with play order.
    for n in (4, 3, 2, 1):
        folder = root / str(5 - n)
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(json.dumps({"created_at": f"2026-12-0{n}T01:00:00Z"}))
        (folder / "result.json").write_text("{}")
        case = _case(2)
        step = dict(revision=7, sim_frame=31)
        action = dict(type="attack", ref=case["ref"])
        with ChapterWriter(folder) as writer:
            writer.append(
                "turns",
                dict(
                    turn=2,
                    model_turn=2,
                    action=action,
                    result=dict(go_to=dict(outcome="killed" if n <= 2 else "timeout", frames=600)),
                ),
            )
        logs = folder / "situation"
        logs.mkdir()
        (logs / "decisions.jsonl").write_text(json.dumps(dict(step, turn=2, action=action)))
        (logs / "beliefs.jsonl").write_text(json.dumps(dict(step, **case["belief"])))

    out = tmp_path / "out.json"
    parser = argparse.ArgumentParser()
    cli.add_play_parser(parser.add_subparsers())
    args = parser.parse_args(
        ["play", "benchmark", "--suite", "combat", "--candidate", "fight-model", "--json-out", str(out)]
    )
    cfg = SimpleNamespace(artifacts_root=tmp_path, game_dir=tmp_path)
    assert cli.play_main(cfg, args) == 0
    data = json.loads(out.read_bytes())
    assert data["candidate"] == "fight-model"
    report = data["combat"]
    assert report["calibration_sessions"] == report["held_out_sessions"] == 2
    assert report["calibration"]["kills"] == 2
    assert report["held_out"]["misses"] == {"outcome/timeout": 2}
    assert report["attacks"] == 4 and not report["qualified"]
    assert report["groups"]["cold"]["timed"] == 2
    assert report["held_out"]["groups"]["cold"]["ttk_timed_fraction"] is None
    assert cli.play_main(cfg, args) == 0
    assert json.loads(out.read_bytes()) == data


def test_qualification_needs_all_three_buckets():
    from vibqa.play.soak.benchmarks import _score

    pairs = [
        (Attack({}, "foe", False, None), Prediction(1, 0.1)),
        (Attack({}, "foe", True, 1), Prediction(1, 0.9)),
    ]
    assert not _score(pairs)["passed"]
    pairs.append((Attack({}, "foe", True, 1), Prediction(1, 0.4)))
    assert _score(pairs)["passed"]
    untimed = _score((Attack(a.before, a.ref, a.killed, None), p) for a, p in pairs)
    assert untimed["monotonic"] and not untimed["passed"]
    assert untimed["ttk_timed_fraction"] is None and untimed["ttk_all_fraction"] == 0


def test_prior_comparison_uses_the_same_measured_observations():
    from vibqa.play.combat import CharacterPace, FightModel, FightWorld, Opponent
    from vibqa.play.soak.benchmarks import _breakdown

    world = FightWorld(3, 180, 180, (Opponent("foe", 80),))
    prior = FightModel.assess(world, pace=CharacterPace()).foes[0].seconds_to_kill[1]
    result = _breakdown(
        [
            (Attack({}, "foe", True, prior), Prediction(prior, 0.9), {}, world, True),
            (Attack({}, "foe", True, prior), Prediction(2 * prior, 0.7), {}, world, False),
            (
                Attack({}, "foe", False, None),
                Prediction(float("inf"), 0.1),
                {"outcome": "lost"},
                world,
                False,
            ),
        ]
    )
    measured = result["groups"]["measured"]
    assert result["passed"] and result["timed"] == 2
    assert measured["within_factor"] == 0
    assert measured["prior_only"]["within_factor"] == measured["prior_only"]["timed"] == 1
    assert measured["prior_only"]["ttk_all_fraction"] == 0.5


def test_keep_disposal_conflict_is_distinct_from_sell_drop():
    result = inventory_gate([PACK], lambda _: [WORN, SELL, Assignment(SELL.form_id, 1, "practice")])
    assert result["keep_sell_drop_conflicts"] == 1
    assert not result["passed"] and not result["sell_drop_conflicts"]


def test_inventory_candidate_compares_each_form_once_and_pins_archive(tmp_path, monkeypatch):
    import os

    from vibqa.play.soak import benchmarks
    from vibqa.play.state import ItemCatalog, ItemRecord

    fid = WORN.form_id
    record = ItemRecord(fid, "Ring", "CLOT", weight=1, gold_value=100)
    pack = dict(PACK["possessions"], items_complete=True, items=[{"id": fid, "count": 2}])
    root = tmp_path / "ai_sessions"
    for i, name in enumerate(("original", "newer"), 1):
        folder = root / name
        folder.mkdir(parents=True)
        result = folder / "result.json"
        result.write_text("{}")
        os.utime(result, (i, i))
        (folder / "turns.jsonl").write_text(json.dumps({"turn": 1, "after": {"possessions": pack}}))
    monkeypatch.setattr(ItemCatalog, "load", lambda path: ItemCatalog({fid: record}))
    monkeypatch.setattr(benchmarks, "_catalog", lambda *args: {})
    monkeypatch.setattr(benchmarks, "legacy_roles", lambda *args: ({fid}, {fid}))
    args = dict(root=root, esm=tmp_path / "master", suite="inventory", candidate="inventory-model")
    data, cached = benchmarks.baseline(**args, through_session="original")
    assert not cached and data["sessions"] == 1
    score = data["inventory"]
    assert score["passed"] and score["stacks"] == 2 and score["detailed_observations"] == 1
    assert score["legacy_keep_drop_conflicts"] == 1
    assert score["legacy_conflict_resolutions"] == {"keep+sell": 1}
    assert score["roles_by_legacy_decision"] == {"both": {"worn": 1, "sell": 1}}
    assert benchmarks.baseline(**args)[0]["inventory"]["observations"] == 2
    assert benchmarks.baseline(**args, through_session="original") == (data, True)
    with pytest.raises(ValueError, match="through-session"):
        benchmarks.baseline(**args, through_session="absent")
    with pytest.raises(ValueError, match="inventory-model"):
        benchmarks.baseline(root, args["esm"], suite="combat", candidate="inventory-model")


def test_inventory_qualification_rejects_protected_sale(monkeypatch):
    from vibqa.play.soak import benchmarks
    from vibqa.play.state import ItemCatalog
    from vibqa.play.ui import EvaluatedStack, InventoryModel

    monkeypatch.setattr(benchmarks, "legacy_roles", lambda *args: (set(), set()))

    def unsafe(snapshot, **options):
        return tuple(EvaluatedStack(stack, None, 0, "sell") for stack in snapshot.stacks)

    monkeypatch.setattr(InventoryModel, "view", staticmethod(unsafe))
    sessions = [{"nodes": 0, "inventories": [{"pack": PACK["possessions"]}]}]
    result = benchmarks.qualify_inventory(sessions, ItemCatalog({}), {})
    assert result["protected_disposals"] == 2 and not result["passed"]
    assert result["unknown_by_form_prefix"] == {"00": 2}


def test_inventory_cache_includes_active_plugin_changes(tmp_path):
    from vibqa.play.soak.benchmarks import _version

    esm = tmp_path / "Oblivion.esm"
    esm.write_bytes(b"master")
    plugin = tmp_path / "Knights.esp"
    plugin.write_bytes(b"first")
    version = _version(esm, "inventory-model")
    plugin.write_bytes(b"second")
    changed = _version(esm, "inventory-model")
    assert version != changed
    (tmp_path / "Plugins.txt").write_text("")
    assert _version(esm, "inventory-model") not in (version, changed)
