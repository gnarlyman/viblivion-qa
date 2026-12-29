"""Offline switchover checks. Extract once, then score candidates without a game or model service."""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from vibqa.play.protocol import SHIM_FPS
from vibqa.play.state import WorldSnapshot
from vibqa.play.store import SESSION_ID_RE

from . import recording

_ROLE = re.compile(r"worn|best\([^)]+\)|ghosts|practice|spare_part|consumable\(\d+\)|quest|sell|drop")


@dataclass(frozen=True)
class Assignment:
    form_id: str
    stack_index: int
    role: str


def saved_inventories(root: Path, nodes: Iterable[Path]) -> Iterator[WorldSnapshot]:
    """Resolve node directories against the exact save turn, scanning each session only once.

    Missing observations stay in the denominator. A save's per-form totals cannot recover stacks.
    """
    wanted = defaultdict(list)
    for folder in nodes:
        node = json.loads((folder / "node.json").read_bytes())
        if "possessions" in node:
            yield WorldSnapshot.from_obs(node)
        else:
            sid = node["session_id"]
            if not SESSION_ID_RE.fullmatch(sid) or sid.startswith("."):
                raise ValueError("invalid session id")
            wanted[sid].append(node["turn"])
    for sid, numbers in wanted.items():
        remaining = set(numbers)
        snapshots = {}
        for row in recording.rows(root / sid):
            if row.get("turn") in remaining:
                snapshots[row["turn"]] = WorldSnapshot.from_obs(row.get("after") or {})
                remaining.remove(row["turn"])
                if not remaining:
                    break
        for number in numbers:
            yield snapshots.get(number) or WorldSnapshot.from_obs({})


def inventory_gate(
    observations: Iterable[WorldSnapshot | dict],
    view: Callable[[WorldSnapshot], Iterable[Assignment]],
) -> dict:
    """Pass InventoryModel.view or a small adapter. Count violations independently per observation."""
    states = (obs if isinstance(obs, WorldSnapshot) else WorldSnapshot.from_obs(obs) for obs in observations)
    return _inventory_score((state, view(state) if state.stacks is not None else ()) for state in states)


def _inventory_score(packs):
    cases = stacks = incomplete = missing = extra = duplicate = conflicts = invalid = 0
    all_conflicts = 0
    for state, assignments in packs:
        cases += 1
        incomplete += int(state.stacks is None or not state.stacks_complete)
        if state.stacks is None:
            continue
        expected = {(s.form, s.index) for s in state.stacks}
        stacks += len(expected)
        roles = defaultdict(list)
        for item in assignments:
            if (
                type(item.stack_index) is not int
                or not isinstance(item.role, str)
                or not _ROLE.fullmatch(item.role)
            ):
                invalid += 1
                continue
            roles[item.form_id, item.stack_index].append(item.role)
        missing += len(expected - roles.keys())
        extra += len(roles.keys() - expected)
        duplicate += sum(len(r) > 1 for r in roles.values())
        conflicts += sum("sell" in r and "drop" in r for r in roles.values())
        for r in roles.values():
            if len(r) > 1:
                destinations = {v if v in ("sell", "drop") else "keep" for v in r}
                all_conflicts += len(destinations) > 1
    return dict(
        passed=stacks > 0 and not any((incomplete, missing, extra, duplicate, all_conflicts, invalid)),
        keep_sell_drop_conflicts=all_conflicts,
        observations=cases,
        stacks=stacks,
        incomplete=incomplete,
        missing=missing,
        extra=extra,
        duplicates=duplicate,
        sell_drop_conflicts=conflicts,
        invalid=invalid,
    )


@dataclass(frozen=True)
class Attack:
    before: dict
    ref: str
    killed: bool
    seconds: float | None


@dataclass(frozen=True)
class Prediction:
    ttk_s: float
    p_win: float


def _finite(n):
    return type(n) in (int, float) and math.isfinite(n)


def extract_attacks(records: Iterable[dict]) -> Iterator[Attack]:
    """Accept recorded turn rows and replay-gate cases. Wall time includes planner waits."""
    for row in records:
        inputs = row.get("inputs", row)
        action = inputs.get("action") or {}
        if action.get("type") != "attack" or row.get("sampled"):
            continue
        result = row.get("observed", row).get("result") or {}
        detail = result.get("go_to") or result
        outcome = detail.get("outcome") or result.get("stop_reason")
        if not outcome or not action.get("ref") or not inputs.get("before"):
            raise ValueError("attack missing pre-state, target or recorded outcome")
        frames = detail.get("frames")
        if frames is None:
            start = inputs["before"].get("world_frame")
            end = (inputs.get("after") or {}).get("world_frame")
            if _finite(start) and _finite(end):
                frames = end - start
        killed = outcome == "killed"
        seconds = frames / SHIM_FPS if killed and _finite(frames) and frames > 0 else None
        yield Attack(inputs["before"], action["ref"], killed, seconds)


def combat_gate(attacks: Iterable[Attack], predict: Callable[[dict, str], Prediction]) -> dict:
    """Gate timing on timed kills, and probability ordering on all scored attacks."""
    return _score((a, predict(a.before, a.ref)) for a in attacks)


def _timing(hits, timed, cases):
    return dict(
        within_factor=hits,
        timed=timed,
        ttk_timed_fraction=hits / timed if timed else None,
        ttk_all_fraction=hits / cases if cases else None,
    )


def _score(predictions):
    totals = [0, 0, 0]
    wins = [0, 0, 0]
    cases = timed = hits = invalid = kills = 0
    squared_error = 0.0
    for attack, forecast in predictions:
        cases += 1
        kills += int(attack.killed)
        measurable = attack.killed and _finite(attack.seconds) and attack.seconds > 0
        timed += int(measurable)
        p, ttk = forecast.p_win, forecast.ttk_s
        if not _finite(p) or not 0 <= p <= 1:
            invalid += 1
            continue
        bucket = 0 if p < 0.2 else 2 if p > 0.8 else 1
        totals[bucket] += 1
        wins[bucket] += int(attack.killed)
        squared_error += (p - int(attack.killed)) ** 2
        if not measurable:
            continue
        if not _finite(ttk) or ttk <= 0:
            invalid += 1
        elif attack.seconds / 1.5 <= ttk <= attack.seconds * 1.5:
            hits += 1
    rates = [w / n if n else None for w, n in zip(wins, totals, strict=True)]
    monotonic = all(totals) and rates[0] <= rates[1] <= rates[2]
    return dict(
        passed=not invalid and timed > 0 and hits * 2 >= timed and monotonic,
        attacks=cases,
        kills=kills,
        **_timing(hits, timed, cases),
        ttk_fraction=hits / cases if cases else None,  # Preserve the original all-attack field.
        bucket_counts=totals,
        win_rates=rates,
        brier_score=squared_error / cases if cases and sum(totals) == cases else None,
        monotonic=monotonic,
        invalid=invalid,
    )


def legacy_prediction(before, ref):
    """Rehydrate rounded pre-action beliefs with the same priors as the frozen replay gate."""
    from dataclasses import asdict, fields

    from vibqa.play.replay_gate import situation
    from vibqa.play.situation_v1 import belief, dynamics

    registry = dynamics.PriorRegistry()
    hostiles = [
        dict(foe, prior=asdict(registry.lookup(None, foe["threat"]["archetype"])))
        for foe in before["hostiles"]
    ]
    player = {
        f.name: before["player"][f.name] for f in fields(belief.PlayerState) if f.name in before["player"]
    }
    state = situation(dict(before, player=player, hostiles=hostiles, cover=[]))
    f = dynamics.predict_exchange(state, player_base_dps=14.0)
    return Prediction(f.ttk_p50_s, f.p_win_before_reserve)


def _exclusion(case):
    before = case.get("belief")
    if not case.get("ref") or not case.get("outcome"):
        return "missing_target_or_outcome"
    if not before or not before.get("player"):
        return "missing_belief"
    if not any(_live(h) for h in before.get("hostiles") or ()):
        return "no_live_hostiles"
    return None


def _live(h):
    return h.get("hostile") and h.get("visible") and not h.get("dead")


def _attack(case):
    killed = case["outcome"] == "killed"
    frames = case.get("frames")
    seconds = frames / SHIM_FPS if killed and _finite(frames) and frames > 0 else None
    return Attack(case["belief"], case["ref"], killed, seconds)


def legacy_combat(records):
    """Count exclusions explicitly. A missing forecast is never a recorded loss."""
    from collections import Counter

    excluded = Counter()
    attacks = []
    recorded = []
    for case in records:
        if reason := _exclusion(case):
            excluded[reason] += 1
            continue
        attack = _attack(case)
        attacks.append(attack)
        f = case.get("forecast") or {}
        if f.get("ttk_p50_s") and "p_win_before_reserve" in f:
            recorded.append(Attack(f, attack.ref, attack.killed, attack.seconds))
    scores = combat_gate(attacks, legacy_prediction)
    historical = combat_gate(recorded, lambda f, ref: Prediction(f["ttk_p50_s"], f["p_win_before_reserve"]))
    return dict(
        scores,
        player_dps=14,
        total_attacks=len(attacks) + sum(excluded.values()),
        excluded=dict(excluded),
        recorded_forecasts=historical,
        method=(
            "Replay dynamics.predict_exchange from rounded pre-action beliefs with archetype priors. "
            "The 50% timing gate uses timed kills. All attacks count for Brier and win rates. "
            "Win-rate buckets use p < 0.2, 0.2 through 0.8, and p > 0.8."
        ),
    )


def _catalog(esm, cache):
    from vibqa.play import apparel, commerce, esm_names, staffs

    names = esm_names.load_index(esm, cache).names
    return dict(
        apparel=apparel.load(esm),
        weights=commerce.weights(esm),
        quest_names=commerce.quest_names(esm),
        staffs=staffs.load(esm),
        name_of=lambda ref, fid: names.get(fid),
    )


def legacy_roles(observation, catalog):
    """Run the two form-based selectors on an isolated view. Never execute their actions."""
    from types import SimpleNamespace

    from vibqa.play import market, shed

    proxy = SimpleNamespace(
        **catalog, cur={"possessions": observation["pack"]}, saved_stats=observation.get("stats")
    )
    drop = {row[-1] for row in shed.spare(proxy, proxy.cur)}
    return drop, market.kept(proxy)


def legacy_inventory(sessions, catalog):
    from collections import Counter

    counts = Counter()
    conflicts = Counter()
    examples = []
    for data in sessions:
        counts["nodes"] += data["nodes"]
        for obs in data["inventories"]:
            counts["node_observations" if obs.get("node") else "session_observations"] += 1
            if obs["pack"].get("items_complete") is not True:
                counts["incomplete"] += 1
                continue
            drop, keep = legacy_roles(obs, catalog)
            overlap = drop & keep
            counts["observations"] += 1
            counts["drop_candidates"] += len(drop)
            counts["kept"] += len(keep)
            conflicts.update(overlap)
            if overlap:
                counts["conflicting_observations"] += 1
                if len(examples) < 8:
                    examples.append(dict(session=data["session"], turn=obs["turn"], forms=sorted(overlap)))
    return dict(
        passed=counts["observations"] > 0 and not conflicts,
        saved_nodes=counts["nodes"],
        missing_node_observations=counts["nodes"] - counts["node_observations"],
        session_observations=counts["session_observations"],
        node_observations=counts["node_observations"],
        incomplete=counts["incomplete"],
        observations=counts["observations"],
        kept=counts["kept"],
        drop_candidates=counts["drop_candidates"],
        conflicting_observations=counts["conflicting_observations"],
        keep_drop_conflicts=sum(conflicts.values()),
        distinct_conflicting_forms=len(conflicts),
        examples=examples,
        method=(
            "Compare shed.spare and market.kept once per form per complete pack at saved nodes and "
            "the first complete observation per session, excluding duplicate turns. Use master gear "
            "and available checkpoint skills. Live errands and dynamic gear history are unavailable. "
            "Overlap describes conflicting recommendations, not actions taken."
        ),
    )


def qualify_inventory(sessions, catalog, legacy):
    """Check stack decisions and compare them to form-level recommendations on the same packs."""
    from collections import Counter

    from vibqa.play.ui import InventoryModel

    counts = Counter()
    by_legacy = defaultdict(Counter)
    resolutions = Counter()
    unknown = Counter()
    decisions_by_pair = {
        (True, True): "both",
        (True, False): "keep",
        (False, True): "drop",
        (False, False): "neither",
    }

    def evaluated():
        for data in sessions:
            counts["nodes"] += data["nodes"]
            for obs in data["inventories"]:
                counts["node" if obs.get("node") else "session"] += 1
                state = WorldSnapshot.from_obs({"possessions": obs["pack"]})
                counts["detailed"] += state.stacks_detailed
                skills = (obs.get("stats") or {}).get("skills") or {}
                rows = InventoryModel.view(state, catalog=catalog, skills=skills)
                drop, keep = legacy_roles(obs, legacy)
                overlap = drop & keep
                counts["legacy_conflicting"] += bool(overlap)
                decisions = defaultdict(set)
                for row in rows:
                    fid = row.form_id
                    old = decisions_by_pair[fid in keep, fid in drop]
                    by_legacy[old][row.role.partition("(")[0]] += 1
                    if row.record is None:
                        unknown[fid[:2]] += 1
                    elif fid.startswith("FF") and row.record.kind == "potion":
                        counts["brewed"] += 1
                    elif not fid.startswith(("00", "FF")):
                        counts["plugin"] += 1
                    disposal = row.to_sell or row.to_drop
                    protected = row.stack.worn or row.record is None or row.record.quest_item
                    counts["unsafe"] += disposal and protected
                    counts["projection_errors"] += (
                        row.to_sell != (row.role == "sell")
                        or row.to_drop != (row.role == "drop")
                        or (disposal and (row.to_store or row.to_repair or row.to_recharge))
                    )
                    if fid in overlap:
                        decisions[fid].add(row.role if disposal else "keep")
                # The old selectors voted once per form. Preserve that denominator even
                # when two instances of the same form now have different destinations.
                for fid in overlap:
                    resolutions["+".join(sorted(decisions[fid])) or "unobserved"] += 1
                yield state, rows

    result = _inventory_score(evaluated())
    result["passed"] &= not (counts["projection_errors"] or counts["unsafe"])
    return dict(
        result,
        model="inventory-model",
        saved_nodes=counts["nodes"],
        missing_node_observations=counts["nodes"] - counts["node"],
        node_observations=counts["node"],
        session_observations=counts["session"],
        detailed_observations=counts["detailed"],
        aggregate_observations=result["observations"] - counts["detailed"],
        plugin_stacks=counts["plugin"],
        dynamic_potion_stacks=counts["brewed"],
        unknown_stacks=sum(unknown.values()),
        unknown_by_form_prefix=dict(sorted(unknown.items())),
        protected_disposals=counts["unsafe"],
        projection_errors=counts["projection_errors"],
        legacy_keep_drop_conflicts=sum(resolutions.values()),
        legacy_conflicting_observations=counts["legacy_conflicting"],
        legacy_conflict_resolutions=dict(sorted(resolutions.items())),
        roles_by_legacy_decision=dict(by_legacy),
        method=(
            "Compare market.kept and shed.spare per form per pack. Conflict resolutions count each "
            "overlap once, combining distinct stack destinations. The role table counts individual "
            "stacks. Neither means neither legacy selector nominated the form. Aggregate observations "
            "use the recorded item rows without inventing per-instance extras. Missing skills use "
            "neutral ranks and cannot nominate trainers. Unknown forms are protected. This checks "
            "consistency of recommendations, not gameplay outcomes."
        ),
    )


def _version(esm, candidate):
    """Invalidate cached scores if a selector, the forecast, or the master changes."""
    import hashlib

    play = Path(__file__).resolve().parents[1]
    sha = hashlib.sha256()
    for module in (
        "soak/benchmarks",
        "soak/corpus",
        "replay_gate",
        "situation_v1/dynamics",
        "situation_v1/belief",
        "market",
        "shed",
        "staffs",
        "errands",
        "kit",
        "apparel",
        "made_gear",
        "recharge",
        "protocol",
        "loot",
        "commerce",
        "esm_names",
    ):
        sha.update((play / (module + ".py")).read_bytes().replace(b"\r\n", b"\n"))
    if candidate == "fight-model":
        for file in sorted((play / "combat").glob("*.py")):
            sha.update(file.read_bytes().replace(b"\r\n", b"\n"))
    if candidate == "inventory-model":
        from vibqa.play.state import ItemCatalog

        for path in ItemCatalog.load_order(esm.parent)[1:]:
            stat = path.stat()
            sha.update(str((path.name, stat.st_size, stat.st_mtime_ns)).encode())
        for folder in ("ui", "state"):
            for file in sorted((play / folder).glob("*.py")):
                sha.update(file.read_bytes().replace(b"\r\n", b"\n"))
    if esm.is_file():
        stat = esm.stat()
        sha.update(str((esm.name, stat.st_size, stat.st_mtime_ns)).encode())
    return sha.hexdigest()


def baseline(root: Path, esm: Path, suite="all", recent=None, candidate="legacy", through_session=None):
    """Return a reproducible scorecard. A failing legacy score is a measurement, not a CLI error."""
    import hashlib

    from . import corpus

    if recent is not None and recent < 1:
        raise ValueError("--recent must be positive")
    if candidate == "fight-model" and suite == "inventory":
        raise ValueError("fight-model needs --suite combat or all")
    if candidate == "inventory-model" and suite == "combat":
        raise ValueError("inventory-model needs --suite inventory or all")
    entries = list(corpus.sources(root, None if through_session else recent))
    if through_session:
        start = next((i for i, entry in enumerate(entries) if entry[1] == through_session), None)
        if start is None:
            raise ValueError("No recorded session matches --through-session")
        entries = entries[start:][:recent]
    if not entries:
        raise ValueError("no completed sessions with recorded turns")
    digest = hashlib.sha256()
    for _, sid, key, _ in entries:
        digest.update(sid.encode())
        digest.update(key.encode())
        if candidate == "fight-model":
            folder = str(root / sid)
            digest.update(
                str(
                    (corpus._stamp(folder + "/manifest.json"), corpus._journal(folder + "/events.jsonl"))
                ).encode()
            )
    identity = digest.hexdigest()
    version = _version(esm, candidate)
    cache = root / "_cache" / corpus.CACHE
    report = dict(
        schema="play-baseline/1",
        candidate=candidate,
        selection="Completed sessions with turn journals, newest result.json modification time first.",
        sources_sha256=identity,
        scorer_sha256=version,
        sessions=len(entries),
        recent=recent,
        through_session=through_session,
        newest=entries[0][1],
        oldest=entries[-1][1],
    )
    selected = ("combat", "inventory") if suite == "all" else (suite,)
    missing = []
    for name in selected:
        suffix = f"-{identity[:12]}" if through_session else ""
        path = cache / f"{candidate}-{name}-{recent or 'all'}{suffix}.json"
        if path.is_file():
            try:
                result = json.loads(path.read_bytes())
                if result["sources_sha256"] == identity and result["scorer_sha256"] == version:
                    report[name] = result[name]
                    continue
            except (KeyError, ValueError, TypeError):
                pass
        missing.append((name, path))
    if not missing:
        return report, True

    corpus.populate(entries)

    def sessions():
        for source in entries:
            data = corpus.read(source)
            if data is None:
                raise ValueError(f"Missing or stale corpus entry for {source[1]}")
            yield data

    for name, path in missing:
        if name == "combat" and candidate == "fight-model":
            report[name] = qualify(root, sessions())
        elif name == "combat":
            report[name] = legacy_combat(a for data in sessions() for a in data["attacks"])
        elif candidate == "inventory-model":
            from vibqa.play.state import ItemCatalog

            report[name] = qualify_inventory(
                sessions(), ItemCatalog.load_data_dir(esm.parent), _catalog(esm, root / "_cache")
            )
            report[name]["load_order"] = [p.name for p in ItemCatalog.load_order(esm.parent)]
        else:
            report[name] = legacy_inventory(sessions(), _catalog(esm, root / "_cache"))

        summary = {"sources_sha256": identity, "scorer_sha256": version, name: report[name]}
        corpus.atomic(path, json.dumps(summary, allow_nan=False).encode())
    return report, False


def main(cfg, args):
    import lzma
    import sys
    import time

    from vibqa.play.session import sessions_root

    from . import corpus

    start = time.perf_counter()
    root = sessions_root(cfg)
    try:
        path = args.json_out
        if path and (
            path.resolve().is_relative_to(root.resolve())
            or (path.exists() and path.suffix.lower() != ".json")
        ):
            raise ValueError("Choose a new report or JSON file outside the session archive")
        report, cached = baseline(
            root,
            cfg.game_dir / "Data" / "Oblivion.esm",
            args.suite,
            args.recent,
            args.candidate,
            getattr(args, "through_session", None),
        )
        if path:
            corpus.atomic(path, (json.dumps(report, indent=2, allow_nan=False) + "\n").encode())
    except (OSError, ValueError, EOFError, lzma.LZMAError) as exc:
        print(f"Cannot benchmark recordings: {exc}", file=sys.stderr)
        return 1
    if "inventory" in report:
        inv = report["inventory"]
        if "keep_sell_drop_conflicts" in inv:
            print(
                f"Inventory: {inv['observations']} packs, {inv['stacks']} stacks, "
                f"{inv['keep_sell_drop_conflicts']} keep/sell/drop conflicts, "
                f"{inv['legacy_keep_drop_conflicts']} legacy keep/drop conflicts, passed={inv['passed']}"
            )
        else:
            print(
                f"Inventory: {inv['keep_drop_conflicts']} keep/drop conflicts across "
                f"{inv['conflicting_observations']}/{inv['observations']} complete observations"
            )
    if "combat" in report:
        combat = report["combat"]
        if "held_out" in combat:
            hold = combat["held_out"]
            print(
                f"Newest 30%: {hold['within_factor']}/{hold['timed']} timed kills within 1.5x TTK, "
                f"monotonic={hold['monotonic']}, qualified={combat['qualified']}"
            )
        rates = ", ".join("-" if r is None else f"{r:.1%}" for r in combat["win_rates"])
        print(
            f"Combat: {combat['within_factor']}/{combat['timed']} timed kills within 1.5x TTK, "
            f"{combat['attacks']} attacks, low/mid/high win rates {rates}, monotonic={combat['monotonic']}"
        )
    print(
        f"{report['sessions']} sessions, {'cached' if cached else 'computed'}, "
        f"{time.perf_counter() - start:.3f}s"
    )
    return 0


def _world(before, ref, turn, level):
    """Project only the pre-decision belief. Preserve an unseen target as unknown."""
    from vibqa.play.combat import FightWorld, Opponent

    p = before["player"]
    foes = []
    for h in before["hostiles"]:
        if not _live(h):
            continue
        threat = h.get("threat") or {}
        foes.append(
            Opponent(
                ref=h["ref"],
                hp=h.get("hp"),
                archetype=threat.get("archetype", "unknown"),
                form=h.get("base"),
                distance=h.get("dist") or 0,
                dz=h.get("dz") or 0,
                incoming_dps=threat.get("expected_dps"),
                ranged=bool(threat.get("ranged")),
                reachable=h.get("reachable"),
                immune=h.get("immune", False),
            )
        )
    foes.sort(key=lambda foe: foe.ref != ref)
    if foes[0].ref != ref:
        foes.insert(0, Opponent(ref, None, incoming_dps=0))
    return FightWorld(
        turn=turn,
        hp=p["hp"],
        max_hp=p["max_hp"],
        foes=tuple(foes),
        level=level,
        mp=p.get("mp") or 0,
        weapon_out=p.get("weapon_out", False),
        can_heal=bool(p.get("instant_heal_potions") or p.get("has_heal_spell")),
        on_pathgrid=p.get("on_pathgrid", True),
    )


def _advance(pace, world, case, event):
    """Invert the forward model only after scoring. Keep the full exposure for incoming damage."""
    from vibqa.play.combat.model import approach_time, effective_work

    target = world.foes[0]
    frames = case.get("frames")
    if not _finite(frames) or frames <= 0 or not target.hp or target.hp <= 0:
        return pace
    seconds = frames / SHIM_FPS
    dealt = effective_work(world) if case["outcome"] == "killed" else None
    taken = None
    if (
        len(world.foes) == 1
        and event
        and event.get("outcome") == case["outcome"]
        and _finite(event.get("hp"))
    ):
        taken = max(0, world.hp - event["hp"])
    if dealt is None and taken is None:
        return pace
    return pace.observe(
        turn=world.turn,
        seconds=seconds,
        combat_seconds=max(1.0, seconds - approach_time(target)),
        archetype=target.archetype,
        form=target.form,
        dealt=dealt,
        taken=taken,
    )


def _chronology(root, sessions):
    from collections import Counter
    from datetime import datetime

    excluded = Counter()
    runs = []
    for data in sessions:
        cases = []
        for case in data["attacks"]:
            if reason := _exclusion(case):
                excluded[reason] += 1
            else:
                cases.append(case)
        if cases:
            sid = data["session"]
            manifest = json.loads((root / sid / "manifest.json").read_bytes())
            stamp = datetime.fromisoformat(manifest["created_at"]).timestamp()
            runs.append((stamp, sid, sorted(cases, key=lambda c: c["turn"]), manifest.get("from_node")))
    return sorted(runs), dict(excluded)


def _initial(root, node, history, stamp):
    from datetime import datetime

    from vibqa.play.combat import CharacterPace

    pace = CharacterPace()
    if not node or not re.fullmatch(r"[A-Za-z0-9_.-]+_t[0-9]+", node):
        return pace, None
    path = root / "_nodes" / node / "node.json"
    if not path.is_file():
        return pace, None
    saved = json.loads(path.read_bytes())
    if saved.get("created_at") and datetime.fromisoformat(saved["created_at"]).timestamp() > stamp:
        return pace, None
    for turn, prior in history.get(saved["session_id"], ()):
        if turn >= saved["turn"]:
            break
        pace = prior
    return pace.fork(), (saved.get("advancement") or {}).get("level")


def _replay(root, runs):
    from vibqa.play.combat import FightModel
    from vibqa.play.soak import recording

    history = {}
    for index, (stamp, sid, cases, node) in enumerate(runs):
        pace, level = _initial(root, node, history, stamp)
        checkpoints = [(-1, pace)]
        events = {}
        for event in recording.legacy(root / sid / "events.jsonl"):
            action = event.get("action") or {}
            if action.get("type") == "attack" and type(event.get("model_turn")) is int:
                # A later retry must never supply an earlier attack's health reading.
                key = event["model_turn"], action.get("ref")
                events.setdefault(key, {"outcome": event.get("outcome"), "hp": event.get("hp")})
        for case in cases:
            world = _world(case["belief"], case["ref"], case["turn"], level)
            assessment = FightModel.assess(world, pace=pace)
            predicted = Prediction(assessment.foes[0].seconds_to_kill[1], assessment.p_win)
            yield index, case, world, pace, predicted
            event = events.get((case.get("model_turn"), case["ref"]))
            pace = _advance(pace, world, case, event)
            checkpoints.append((case["turn"], pace))
        history[sid] = checkpoints


def _breakdown(samples):
    from collections import Counter, defaultdict

    from vibqa.play.combat import CharacterPace, FightModel

    misses = Counter()
    groups = defaultdict(Counter)
    prior_hits = 0
    for attack, predicted, case, world, cold in samples:
        hit = False
        if not attack.killed:
            misses["outcome/" + case["outcome"]] += 1
        elif not attack.seconds:
            misses["missing_timing"] += 1
        elif predicted.ttk_s < attack.seconds / 1.5:
            misses["predicted_too_short"] += 1
        elif predicted.ttk_s > attack.seconds * 1.5:
            misses["predicted_too_long"] += 1
        else:
            hit = True
        # Compare like for like. First encounters and measured encounters differ in difficulty.
        if not cold and attack.seconds:
            prior = FightModel.assess(world, pace=CharacterPace()).foes[0].seconds_to_kill[1]
            prior_hits += int(attack.seconds / 1.5 <= prior <= attack.seconds * 1.5)
        for group in (
            "cold" if cold else "measured",
            "one_foe" if len(world.foes) == 1 else "multiple_foes",
            "unknown_hp" if world.foes[0].hp is None else "known_hp",
        ):
            row = groups[group]
            row["attacks"] += 1
            row["kills"] += int(attack.killed)
            row["timed"] += int(bool(attack.seconds))
            row["within_factor"] += int(hit)
    scores = _score((a, p) for a, p, *_ in samples)
    summaries = {
        name: dict(
            attacks=row["attacks"],
            kills=row["kills"],
            **_timing(row["within_factor"], row["timed"], row["attacks"]),
        )
        for name, row in groups.items()
    }
    if measured := summaries.get("measured"):
        measured["prior_only"] = _timing(prior_hits, measured["timed"], measured["attacks"])
    return dict(scores, misses=dict(misses), groups=summaries)


def qualify(root, sessions):
    from datetime import UTC, datetime

    runs, excluded = _chronology(root, sessions)
    split = len(runs) * 7 // 10
    older = []
    newest = []
    for index, case, world, pace, predicted in _replay(root, runs):
        partition = older if index < split else newest
        partition.append((_attack(case), predicted, case, world, not pace.dealt.count))
    full = _breakdown(older + newest)
    hold = _breakdown(newest)
    return dict(
        full,
        model="fight-model",
        total_attacks=len(older) + len(newest) + sum(excluded.values()),
        excluded=excluded,
        qualified=bool(older and full["passed"] and hold["passed"]),
        calibration_sessions=split,
        held_out_sessions=len(runs) - split,
        held_out_start=datetime.fromtimestamp(runs[split][0], UTC).isoformat() if runs else None,
        calibration=_breakdown(older),
        held_out=hold,
        method=(
            "Chronological split by manifest creation time of sessions with eligible attacks. "
            "Coefficients frozen on the original older 698 sessions (5,403 attacks). "
            "A new subset does not refit the model. Update pace only after each prediction. "
            "Fork pace at the starting save, discarding parent outcomes at or after the checkpoint. "
            "At least 50% of timed kills must be within 1.5x. All attacks count for Brier and "
            "ordered win rates across all three buckets. Work is divided by attack time less "
            "approach (minimum one combat second), then smoothed in log space. "
            "The prior_only comparison resets pace for each of the same measured encounters."
        ),
        limitations=(
            "Measured pace can include unlogged assistance and delays beyond the estimated approach. "
            "Single-foe before/after HP is net damage. Archived beliefs lack reliable ally targeting, "
            "foe healing, resistance, weapon condition and route evidence. Non-kills are censored."
        ),
    )
