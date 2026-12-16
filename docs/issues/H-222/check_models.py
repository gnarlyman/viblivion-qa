"""Summarize completed model trials from local session journals without sending prompts or casting votes."""

import argparse
import hashlib
import json
import runpy
from collections import Counter
from pathlib import Path
from statistics import median

from vibqa.play import checkpoints
from vibqa.play.breadcrumb_audit import load_attempt
from vibqa.play.breadcrumb_store import _replay
from vibqa.play.judge import judge_exit_transition, load_goal


def _prior_check(name: str, folder: Path) -> dict:
    script = Path(__file__).resolve().parents[1] / name
    return runpy.run_path(str(script))["check"](folder)


def check(folder: Path) -> dict:
    m = json.loads((folder / "manifest.json").read_bytes())
    r = json.loads((folder / "result.json").read_bytes())
    with (folder / "turns.jsonl").open("rb") as stream:
        turns = sorted(map(json.loads, stream), key=lambda t: t["turn"])
    with (folder / "driver_io.jsonl").open("rb") as stream:
        calls = list(map(json.loads, stream))
    models = [t for t in turns if t["actor"] == "model"]
    options = m["options"]
    batch = options["breadcrumbs"]
    if not (folder.name == m["session_id"] == r["session_id"] and m["goal"] == "new_game"):
        raise ValueError("Unexpected trial identity")
    if r["model"] != m["model"] or r["driver"] != m["driver"] or len(models) != r["model_turns"]:
        raise ValueError("Check driver and decision counts")
    if any(t["actor"] not in {"model", "skill", "harness"} for t in turns) or any(
        t["decision"]["source"] != "model" or t["action"]["type"] == "raw" for t in models
    ):
        raise ValueError("Non-model decision or raw input")
    if any("compass" in t["model_obs"] or "marker" in t["action"] for t in models):
        raise ValueError("Marker exposure or travel")
    goal = load_goal("new_game")
    verdict = judge_exit_transition(turns, goal, forced_stop=r["judge_checks"]["forced_stop"])
    if verdict["verdict"] != r["verdict"] or not r["first_obs_check"]["ok"]:
        raise ValueError("Independent judge or starting observation disagrees")
    if m["from_node"]:
        node = checkpoints.load(folder.parent, m["from_node"], verify=True)
        if checkpoints.clean_progress(folder.parent, node)["assisted"]:
            raise ValueError("Assisted checkpoint")
        audit = "checkpoint branch, no vote"
    else:
        try:
            load_attempt(folder, require_pass=False)
            _replay(turns, batch)
            audit = "verified"
        except ValueError as exc:
            audit = str(exc)
    areas = {}
    for t in models:
        obs = t.get("model_obs_after") or {}
        if name := obs.get("place"):
            areas.setdefault(name, t["model_turn"])

    def progress(prefix):
        return judge_exit_transition(prefix, goal, forced_stop=False)["checks"]

    allowed = goal["private"]["exit_transition"]["exterior_notice_menus"]
    notices = []
    for t in models:
        if (t["before"] or {}).get("top_menu") not in allowed:
            continue
        # Score the prefix just before a decision at an interrupted arrival.
        prefix = [row for row in turns if row["turn"] < t["turn"]]
        span = (t.get("result") or {}).get("skill_turns")
        if span:
            prefix = [row for row in prefix if row["turn"] < span[0]]
        if len(prefix) < 2:
            continue
        at_notice = progress(prefix)
        if at_notice["exterior_notice"]:
            notices.append(
                {
                    "decision": t["model_turn"],
                    "exit_turn": at_notice["exit_turn"],
                    "samples_before_notice": progress(prefix[:-1])["outside_valid_samples"],
                    "last_play_frame": prefix[-2].get("frame"),
                    "notice_frame": prefix[-1].get("frame"),
                    "resume_play": bool((t["model_obs"].get("last") or {}).get("resume_play")),
                    "action": t["action"]["type"],
                }
            )
    result = {
        "session": folder.name,
        "driver": m["driver"],
        "model": m["model"],
        "effort": m.get("reasoning_effort"),
        "build": m["build"]["id"],
        "goal": m["goal_sha256"],
        "prompt": m["prompt_sha256"],
        "shim": m["shim"]["shim_dll_sha256"],
        "snapshot": batch["sha256"],
        "walkthrough_text": hashlib.sha256(m["walkthrough"]["text"].encode()).hexdigest(),
        "images_enabled": options["driver_images"],
        "max_decisions": options["max_turns"],
        "from_node": m["from_node"],
        "start": r["first_obs_check"],
        "areas": areas,
        "decisions": len(models),
        "wall_s": r["wall_s"],
        "game_ms": r["virtual_ms"],
        "tokens": r["tokens"],
        "cost_usd": r["cost_usd"],
        "median_call_s": round(median(c["latency_s"] for c in calls), 3) if calls else None,
        "requests": len(calls),
        "images": sum(bool(c.get("screenshot")) for c in calls),
        "errors": [[c["turn"], c["call"], c["error"]] for c in calls if c.get("error")],
        "offers": sum(bool(t.get("breadcrumb")) for t in models),
        "effects": dict(
            Counter(
                e["state"] for t in models for e in t.get("breadcrumb_events", []) if e["state"] != "followed"
            )
        ),
        "learning_audit": audit,
        "verdict": verdict["verdict"],
        "exterior_samples": verdict["checks"]["outside_valid_samples"],
        "stop": r["stop_reason"],
        "notices": notices,
        "final_frame": next((t["frame"] for t in reversed(turns) if t.get("frame")), None),
        "sandbox_removed": r["sandbox_removed"],
    }
    if not m["from_node"]:
        result["opening"] = _prior_check("H-210/check_opening.py", folder)
    if "The Sanctum" in areas:
        result["timing"] = _prior_check("H-218/check_timing.py", folder)
    if "Sewers" in areas:
        result["passage"] = _prior_check("H-216/check_passage.py", folder)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("sessions", nargs="+")
    args = parser.parse_args()
    print(json.dumps([check(args.root / sid) for sid in args.sessions], indent=2))
