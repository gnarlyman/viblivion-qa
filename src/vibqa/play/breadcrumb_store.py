"""Immutable, local breadcrumb batches. Only offline review changes confidence."""

from __future__ import annotations

import json
import re
from pathlib import Path
from statistics import median

from vibqa.play import journal
from vibqa.play.breadcrumb_audit import load_attempt
from vibqa.play.breadcrumbs import (
    WINDOW,
    Row,
    Trail,
    dialogue_evidence,
    digest,
    for_driver,
    mine,
    review_retreat,
)


def scope(manifest: Row, exe_sha256: str) -> Row:
    return {
        "goal": manifest["goal"],
        "goal_sha256": manifest["goal_sha256"],
        "build": manifest["build"]["id"],
        "git_sha": manifest["build"]["git_sha"],
        "exe_sha256": exe_sha256,
        "shim_sha256": manifest["shim"]["shim_dll_sha256"],
        "senses": manifest["senses"],
    }


def snapshot(data: Row) -> Row:
    return {**data, "sha256": digest(data)}


def load(path: Path) -> Row:
    data = json.loads(path.read_bytes())
    try:
        if data["schema"] not in (1, 2) or data["sha256"] != digest(
            {k: v for k, v in data.items() if k != "sha256"}
        ):
            raise ValueError("unsupported or corrupt breadcrumb snapshot")
        if (
            not {"goal", "goal_sha256", "build", "git_sha", "exe_sha256", "shim_sha256", "senses"}
            <= data["scope"].keys()
        ):
            raise ValueError("missing breadcrumb scope")
        fields = {
            "retreat": {"speaker", "phrases"},
            "exit": {"dest", "destination"},
            "meet": {"speaker"},
            "key": {"item", "item_name"},
            "escort": {"after_dialogue"},
        }
        if not data["entries"] or len({e["id"] for e in data["entries"]}) != len(data["entries"]):
            raise ValueError("missing or duplicate entries")
        for e in data["entries"]:
            if (
                e["id"] != digest(e["rule"])[:16]
                or not (fields[e["rule"]["kind"]] | {"cell", "ref", "name"}) <= e["rule"].keys()
                or not {"session_id", "turn"} <= e["source"].keys()
                or not all(type(e[k]) is int and e[k] >= 0 for k in ("wins", "losses"))
                or e != _update(e, [])
            ):
                raise ValueError("invalid breadcrumb entry")
        _validate_timing(data)
        return data
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("malformed breadcrumb snapshot") from exc


def merge_timing(previous: Row, observations: dict[str, dict[str, Row]]) -> Row:
    """Reconcile the entire batch before applying any delay. Keep one refutation per rejected cue."""
    grouped: dict[str, dict[str, Row]] = {}
    for session, items in sorted(observations.items()):
        for uid, item in items.items():
            grouped.setdefault(uid, {})[session] = item
    merged = dict(previous)
    for uid, items in grouped.items():
        prior = previous.get(uid, {})
        candidates = {}
        if "after_death" in prior:
            candidates[prior["after_death"]] = dict(prior["witnesses"])
        for session, item in items.items():
            if ref := item.get("after_death"):
                candidates.setdefault(ref, {}).setdefault(session, item["turns"])
        rejected = dict(prior.get("ruled_out", {}))
        for ref in candidates:
            for session, item in items.items():
                if ref in item.get("alive", {}):
                    rejected.setdefault(ref, [session, item["alive"][ref]])
        remaining = candidates.keys() - rejected.keys()
        result: Row = {"ruled_out": rejected} if rejected else {}
        if len(remaining) == 1:
            (ref,) = remaining
            result.update(after_death=ref, witnesses=dict(list(candidates[ref].items())[:2]))
        if result:
            merged[uid] = result
        else:
            merged.pop(uid, None)
    return merged


def _validate_timing(data: Row) -> None:
    by_id = {e["id"]: e["rule"] for e in data["entries"]}
    for uid, timing in data.get("timing", {}).items():
        rule = by_id[uid]
        ruled_out = timing.get("ruled_out", {})
        refs = set(ruled_out)
        if "after_death" in timing:
            refs.add(timing["after_death"])
        for ref in refs:
            if (
                rule["kind"] != "meet"
                or not re.fullmatch("[0-9A-F]{8}", ref)
                or ref in (rule["ref"], "00000000")
            ):
                raise ValueError("invalid dialogue timing")
        for session, turn in ruled_out.values():
            if session not in data["history"] or type(turn) is not int or turn < 0:
                raise ValueError("invalid dialogue counterevidence")
        if "after_death" not in timing and ruled_out and "witnesses" not in timing:
            continue
        witnesses = timing["witnesses"]
        if timing["after_death"] in ruled_out or not 1 <= len(witnesses) <= 2:
            raise ValueError("invalid dialogue timing")
        for session, pair in witnesses.items():
            attempt = data["history"][session]
            if (
                attempt["verdict"] != "passed"
                or attempt["votes"].get(uid) not in ("ignored", "inconclusive")
                or not isinstance(pair, list)
                or len(pair) != 2
                or not all(type(n) is int and n >= 0 for n in pair)
                or pair[1] - pair[0] <= WINDOW["meet"]
            ):
                raise ValueError("invalid dialogue timing evidence")


def _replay(turns: list[Row], base: Row | None) -> dict[str, Row]:
    trail = Trail(base)
    outcomes = {}
    for t in turns:
        if t["actor"] != "model":
            continue
        hint = trail.offer(t["before"], t["model_obs"])
        if hint != t.get("breadcrumb") or (hint and for_driver(hint)) != t["model_obs"].get("breadcrumb"):
            raise ValueError(f"breadcrumb exposure mismatch at turn {t['model_turn']}")
        if hint:
            outcomes[hint["id"]] = dict(
                **hint, shown_turn=hint["turn"], state="ignored", reason="No matching action before end."
            )
        events = trail.observe(t, turns)
        if events != t.get("breadcrumb_events", []):
            raise ValueError(f"breadcrumb event mismatch at turn {t['model_turn']}")
        for ev in events:
            outcomes[ev["id"]] = (
                {**ev, "state": "inconclusive", "reason": "Attempt ended before verification."}
                if ev["state"] == "followed"
                else ev
            )
    rules = {e["id"]: e["rule"] for e in (base or {}).get("entries", [])}
    return {k: review_retreat(rules[k], v, turns) for k, v in outcomes.items()}


def _alternatives(entries: dict[str, Row], outcomes: dict[Path, dict]) -> list[Row]:
    """A measured contrast can propose a more specific alternative. Give it no inherited votes."""
    result = []
    for uid, entry in entries.items():
        rule = entry["rule"]
        if rule["kind"] != "retreat" or "clearance" in rule:
            continue
        evidence = [v[uid] for v in outcomes.values() if "distance" in v.get(uid, {})]
        wins = [v["distance"] for v in evidence if v["state"] == "verified"]
        blocks = [v["distance"] for v in evidence if v["state"] == "failed"]
        if wins and blocks and min(wins) > max(blocks) + 100:
            revised = {**rule, "clearance": round(median(wins) / 50) * 50}
            result.append(
                {
                    **entry,
                    "id": digest(revised)[:16],
                    "rule": revised,
                    "revision_of": uid,
                    "confidence": 0.5,
                    "status": "candidate",
                    "wins": 0,
                    "losses": 0,
                }
            )
    return result


def _update(entry: Row, states: list[str]) -> Row:
    wins = entry["wins"] + states.count("verified")
    losses = entry["losses"] + states.count("failed")
    conf = round((1 + wins) / (2 + wins + losses), 4)
    status = "candidate"
    if conf <= 0.25:
        status = "retired"
    elif wins >= 3 and conf >= 0.8:
        status = "permanent"
    return {**entry, "wins": wins, "losses": losses, "confidence": conf, "status": status}


def learn(
    folders: list[Path], out: Path, base: Row | None = None, *, review_dir: Path | None = None
) -> Row:
    """Score the whole batch against its parent before admitting any new candidates."""
    data = base or {}
    context = data.get("scope")
    history = dict(data.get("history", {}))
    outcomes: dict[Path, dict] = {}
    observations = {}
    entries = {e["id"]: e for e in data.get("entries", [])}
    for folder in sorted(folders):
        manifest, result, turns = load_attempt(folder, require_pass=base is None)
        actual = scope(manifest, result["run"]["exe_sha256"])
        if context is None:
            context = actual
        if actual != context or manifest["options"].get("breadcrumbs") != base:
            raise ValueError(f"{folder.name} used a different scope or snapshot")
        fingerprint = digest(
            [
                (t["action"], (t.get("after") or {}).get("world_frame"), (t.get("after") or {}).get("pos"))
                for t in turns
            ]
        )
        if folder.name in history or any(v["trace"] == fingerprint for v in history.values()):
            raise ValueError(f"duplicate attempt {folder.name}")
        votes = _replay(turns, base)
        outcomes[folder] = votes
        history[folder.name] = {
            "trace": fingerprint,
            "verdict": result["verdict"],
            "votes": {k: v["state"] for k, v in votes.items()},
        }
        # A later failure cannot erase an earlier counterexample, but only a pass can add a delay.
        passed = result["verdict"] == "passed"
        observations[folder.name] = dialogue_evidence(data, turns, votes if passed else {})
        if passed:
            for e in mine(folder.name, turns):
                entries.setdefault(e["id"], e)
    for alternative in _alternatives(entries, outcomes):
        entries.setdefault(alternative["id"], alternative)
    if not entries:
        raise ValueError("no supported effects found")
    updated = {
        k: _update(e, [v[k]["state"] for v in outcomes.values() if k in v]) for k, e in entries.items()
    }
    timing = merge_timing(data.get("timing", {}), observations)
    batch = snapshot(
        {
            "schema": 2 if timing else 1,
            "scope": context,
            "parent": data.get("sha256"),
            "history": history,
            "entries": list(updated.values()),
            **({"timing": timing} if timing else {}),
        }
    )
    reviews = {}
    if base:
        for folder, votes in outcomes.items():
            # Re-audits can retain the original session reports as historical evidence.
            path = review_dir / f"{folder.name}.json" if review_dir else folder / "breadcrumbs_review.json"
            reviews[path] = {
                "parent": base["sha256"],
                "batch_size": len(outcomes),
                "snapshot": batch["sha256"],
                "changes": [
                    {
                        "id": k,
                        "advice": v.get("advice"),
                        "shown_turn": v.get("shown_turn"),
                        "outcome_turn": v.get("turn"),
                        "live_state": v.get("live_state", v["state"]),
                        "outcome": v["state"],
                        "before": entries[k]["confidence"],
                        "after": updated[k]["confidence"],
                        "status": updated[k]["status"],
                        "reason": f"{v['state']} — {v['reason']}",
                    }
                    for k, v in votes.items()
                ],
            }
    for path, review in reviews.items():
        if path.exists() and json.loads(path.read_bytes()) != review:
            raise ValueError(f"already reviewed in a different batch: {path}")
    out.parent.mkdir(parents=True, exist_ok=True)
    if review_dir and reviews:
        review_dir.mkdir(parents=True, exist_ok=True)
    journal.write_once(out, batch)
    for path, review in reviews.items():
        if not path.exists():
            journal.write_once(path, review)
    return batch
