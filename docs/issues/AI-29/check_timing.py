"""AI-29. Compare offer times on identical recorded observations. Never rescore the old journals."""

import argparse
import json
from pathlib import Path

from vibqa.play import breadcrumbs as b
from vibqa.play.breadcrumb_store import load

HERE = Path(__file__).parent


def project(rows, batch, uid):
    trail = b.Trail(batch)
    result = {}
    for t in rows:
        if t["actor"] != "model":
            continue
        offer = trail.offer(t["before"], t["model_obs"])
        if offer and offer["id"] == uid:
            result["shown"] = t["model_turn"]
        for event in trail.observe(t, rows):
            if event["id"] == uid:
                result[event["state"]] = t["model_turn"]
    return result


def check(folder: Path):
    old = load(HERE / "NG_v3_review_v4.json")
    timed = load(HERE / "NG_v3_review_v4_timed.json")
    original = {k: v for k, v in timed.items() if k != "timing"}
    original["sha256"] = old["sha256"]
    if old != original:
        raise ValueError("unexpected change outside timing metadata")
    (uid,) = timed["timing"]
    ref = timed["timing"][uid]["after_death"]
    rule = next(e["rule"] for e in timed["entries"] if e["id"] == uid)
    manifest = json.loads((folder / "manifest.json").read_bytes())
    live = manifest["options"].get("breadcrumbs") == timed
    with (folder / "turns.jsonl").open("rb") as stream:
        rows = sorted(map(json.loads, stream), key=lambda t: t["turn"])
    observations = {}
    for t in rows:
        raw = t.get("before") or {}
        if t["actor"] != "model" or b._id(raw.get("cell_id")) != rule["cell"]:
            continue
        n = t["model_turn"]
        if b._actor(raw, ref, dead=False):
            observations.setdefault("alive", n)
        if b._actor(raw, ref, dead=True):
            observations.setdefault("dead", n)
        if (t.get("breadcrumb") or {}).get("id") == uid:
            observations["offered"] = n
            observations["after_death"] = b._actor(raw, ref, dead=True)
        for event in t.get("breadcrumb_events", []):
            if event["id"] == uid:
                observations[event["state"]] = n
        if b._speaker(t.get("after") or {}, t.get("model_obs_after") or {}) == rule["speaker"]:
            observations.setdefault("dialogue", n)
            observations.setdefault("frame", t.get("frame"))
    plain = project(rows, old, uid)
    gated = project(rows, timed, uid)
    if live and (
        observations.get("offered") != gated.get("shown")
        or observations.get("after_death") is False
        or observations.get("verified") != gated.get("verified")
    ):
        raise ValueError(f"{folder.name} does not match the frozen timing rule")
    return {
        "session": folder.name,
        "used_timed_v4": live,
        "observed": observations,
        "projection_original_v4": plain,
        "projection_timed_v4": gated,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("sessions", nargs="+")
    args = parser.parse_args()
    for session in args.sessions:
        print(json.dumps(check(args.root / session)))
