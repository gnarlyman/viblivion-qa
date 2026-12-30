"""Extract one class's observed skill gains from independently verified level transitions."""

import argparse
import hashlib
import json
from functools import cache
from pathlib import Path

from vibqa.play import advancement, checkpoints, esm_names, qualification

REFERENCE = Path(__file__).with_name("walkthroughs") / "level_history.json"


def measure(start: dict, before: dict, after: dict, gains: dict, majors) -> dict | None:
    """Only a single, unambiguous window with matching saved counters can teach a strategy."""
    a, b = start.get("skills", {}), before.get("skills", {})
    counts, ready = (s.get("attribute_skill_counts") or [] for s in (start, before))
    left = advancement._major_gains_left(start)
    if (
        not start.get("class_id") or not start.get("level")
        or not start["class_id"] == before.get("class_id") == after.get("class_id")
        or start["level"] != before.get("level") or start["level"] + 1 != after.get("level")
        or a.keys() != set(advancement.SKILL_NAMES) or a.keys() != b.keys() or b != after.get("skills")
        or not all(type(a[s]) is type(b[s]) is int and 1 <= a[s] <= b[s] <= 100 for s in a)
        or not set(majors) <= a.keys() or len(set(majors)) != 7
        or left is None or before.get("skill_advance_count") != 10
        or before.get("ready_to_level_up") is not True
        or advancement._major_gains_left(after) != 10 or len(counts) != 1 or len(ready) != 2
        or ready[:1] != after.get("attribute_skill_counts")
        or ready[0] != dict.fromkeys(advancement.ATTRIBUTE_NAMES, 0)
        or len(gains) != 3 or any(v not in (4, 5) for v in gains.values())
        or not gains.keys() <= set(advancement.ATTRIBUTE_NAMES)
    ):
        return None
    changes = {s: b[s] - a[s] for s in a if b[s] > a[s]}
    if sum(changes.get(s, 0) for s in majors) != left:
        return None
    ranks = {}
    for name, skills in advancement._GOVERNED_SKILLS.items():
        initial = counts[0].get(name)
        if type(initial) is not int or initial < 0:
            return None
        gained = {s: changes[s] for s in skills if s in changes}
        total = initial + sum(gained.values())
        if total != ready[1].get(name):
            return None
        if name in gains:
            if initial or advancement._attribute_bonus_mult(total) != gains[name]:
                return None
            ranks[name] = gained
    return {
        "class_id": start["class_id"], "from_level": start["level"], "actual_bonuses": gains,
        "majors_already_spent": 10 - left, "ranks_between_saves": ranks,
        "other_major_gains": {
            s: changes[s] for s in majors if s in changes and not any(s in group for group in ranks.values())
        },
    }


def mine(root: Path, start: str, end: str, training: advancement.Training) -> list[dict]:
    audit = qualification.assess(root, start, end)
    if audit["status"] not in ("passed", "in_progress") or audit["assisted"] is not False:
        raise ValueError("Unverified or unsuccessful level history")
    anchor = audit["start"]
    examples = []
    for step in audit["transitions"]:
        if step["status"] != "passed":
            break
        snapshots, sources = [], []
        for record in (anchor, step["before"], step["after"]):
            node = checkpoints.load(root, record["node_id"], verify=True)
            if node["save_sha256"] != record["save_sha256"]:
                raise ValueError("Save changed after qualification")
            snapshots.append(advancement.snapshot(Path(node["save"])))
            sources.append({k: record[k] for k in ("node_id", "save_sha256")})
        revision = (anchor.get("build") or {}).get("git_sha")
        gains = {k: v for k, v in step["deltas"].items() if v}
        majors = training.profile(snapshots[0]).get("major_skills", ())
        sample = measure(*snapshots, gains, majors)
        nodes = qualification._campaign_nodes(root, anchor["node_id"], step["after"]["node_id"])
        if sample and revision and all((n.get("build") or {}).get("git_sha") == revision for n in nodes):
            examples.append({**sample, "sources": sources, "git_sha": revision})
        anchor = step["after"]
    return examples


@cache
def reference() -> tuple[list[dict], dict]:
    if not REFERENCE.is_file():
        return [], {}
    raw = REFERENCE.read_bytes()
    return json.loads(raw)["examples"], {"file": REFERENCE.name, "sha256": hashlib.sha256(raw).hexdigest()}


def example(session) -> dict:
    stats = getattr(session, "saved_stats", None) or {}
    sha = (getattr(session, "build", None) or {}).get("git_sha")
    if not sha or not stats.get("class_id") or type(stats.get("level")) is not int:
        return {}
    matches = [
        row for row in reference()[0] if row["class_id"] == stats["class_id"]
        and row["git_sha"] == sha and row["from_level"] <= stats["level"]
    ]
    if not matches:
        return {}
    prior = max(matches, key=lambda row: row["from_level"])
    return {"prior_level_example": {
        **{k: prior[k] for k in ("from_level", "actual_bonuses", "majors_already_spent",
                                  "ranks_between_saves", "other_major_gains")},
        "check": "Past same-class saves only. Higher ranks take more practice. Compare your own "
                 "resources and remaining major gains before choosing a plan.",
    }}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "master", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("start")
    parser.add_argument("end")
    args = parser.parse_args()
    plugins = esm_names.load_order(args.master, None)[1:]
    rows = mine(args.root, args.start, args.end, advancement.training(args.master, plugins))
    if not rows:
        parser.error("No reconciled level windows")
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump({"examples": rows}, stream, indent=2, sort_keys=True)
        stream.write("\n")


if __name__ == "__main__":
    main()
