"""Audit recorded actions separately from judder and visual approval."""

import csv
import json
import os
import sqlite3
from pathlib import Path


def notes(summary, case):
    action = case["action"]
    fixture = case.get("fixture", action)
    flags = set(summary.get("active_flags", []))
    issues = []
    if action != "still" and "samples" not in summary:
        issues.append("no pose trace")
    if summary.get("repeated_luma_pairs", 0) and action not in (
        "still",
        "sparse",
        "quantized",
        "arc_sparse",
        "arc_quantized",
    ):
        issues.append("repeated grayscale frame during input")
    if summary["missing_flow"]:
        issues.append(f"{summary['missing_flow']} missing flow pairs")
    if summary.get("unexpected_angular_holds") and action not in ("orbit",):
        issues.append("camera held during horizontal input")
    if (
        action in ("run", "run_turn", "always", "gait")
        and not fixture.startswith("horse")
        and "run" not in flags
    ):
        issues.append("run state unconfirmed")
    if fixture == "flat_turn" and "samples" in summary:
        if "jump" in flags or summary["actor_z_span"] > 1:
            issues.append("running turn left level ground")
        # Both endpoints round independently. At 144 Hz [5745, 5917)
        # spans 172 frames (860 counts), not exactly 1.2 seconds.
        length = summary["end_label"] - summary["start_label"]
        fps = summary["fps"]
        if (
            abs(length - 1.2 * fps) >= 1
            or summary["samples"] != length
            or summary["dx_zero"]
            or summary["dx_total"] != round(720 * length / fps)
            or summary["actor_xy_distance"] < 900
        ):
            issues.append("full running arc unconfirmed")
    if fixture == "run_turn" and "jump" in flags:
        issues.append("airborne during turn / check obstacle contact")
    if action in ("sneak", "crouch") and "sneak" not in flags:
        issues.append("sneak state unconfirmed")
    if fixture.startswith("horse") and "mount" not in flags:
        issues.append("mount state unconfirmed")
    if fixture in ("swim", "dive", "surface", "surface_jump", "swim_turn") and "swim" not in flags:
        issues.append("swim state unconfirmed")
    if action in ("leap", "jump", "arc_jump", "riding_jump") and "jump" not in flags:
        issues.append("jump state unconfirmed")
    if action.startswith("orbit") and "vanity" not in flags:
        issues.append("orbit state unconfirmed")
    return issues


def market_notes(case, metrics):
    if not metrics:
        return ["runner measurements unavailable"]
    if not metrics["visible"] or not metrics.get("cloth", {}).get("triples"):
        return ["running NPC not verified on screen"]
    issues = []
    if case["fixture"] in ("market_sprint", "market_overtake") and not metrics.get("crosses_player"):
        issues.append("overtake not verified")
    if case["fixture"] == "market_stop" and metrics.get("final_speed", float("inf")) > 0.1:
        issues.append("stop not verified")
    if metrics.get("visible_draw", {}).get("holds"):
        issues.append("running NPC position repeated")
    if metrics.get("relative", {}).get("backward"):
        issues.append("check runner for apparent reversals")
    return issues


def mount_notes(metrics):
    if not metrics:
        return ["mount timing unverified"]
    issues = []
    if metrics["stale_input_frames"]:
        issues.append("mount sampled before forward input")
    if metrics["delay"]:
        issues.append(f"mounted start after {metrics['delay']} frames")
    if metrics["stall_frames"]:
        issues.append("mounted travel paused during input")
    if max(metrics["max_rider_xy_error"], metrics["max_model_xy_error"]) > 0.001:
        issues.append("check rider and horse alignment")
    return issues


def direction_notes(case, metrics):
    if not metrics:
        return ["direction changes unverified"]
    issues = []
    for kind in ("actor", "camera"):
        legs = metrics[kind]["legs"]
        if len(legs) != 8 or any(leg["delay"] is None for leg in legs):
            issues.append(f"{kind} missed a direction")
        if kind == "actor" and any(leg["delay"] for leg in legs):
            issues.append("actor direction changed late")
        if any(leg["holds"] for leg in legs):
            issues.append(f"{kind} held during movement")
        if any(leg["lost_direction"] for leg in legs):
            issues.append(f"{kind} left the requested direction after alignment")
    if case["fixture"] == "eight_run" and case["view"] == "tp":
        if "walls" not in metrics:
            issues.append("bridge reversal unverified")
        else:
            walls = metrics["walls"]
            results = walls["thresholds"].values()
            if any(q["backtracks"] for q in results):
                issues.append("bridge reversed again on screen")
            if any(q["first_inward"] != walls["switch"] + 1 or q["uncertain"] for q in results):
                issues.append("check timing of bridge reversal")
    return issues


def camera_notes(metrics):
    if not metrics:
        return ["camera response unverified"]
    issues = []
    if any(t["opposed"] or t["held"] for t in metrics.get("turns", [])):
        issues.append("camera held or turned against input")
    if any(t["image_delay"] != 0 for t in metrics.get("turns", [])):
        issues.append("inspect visible change in turn direction")
    # The expansion limit is a comparison for review, not a speed limit
    # on necessary collision pull-in.
    if metrics["peak_pull_over_zoom"] > 0.01:
        issues.append("camera pulled inward faster than zoom recovery")
    if metrics.get("open_path_dip", 0) > 0.01:
        issues.append("camera zoomed in and back out on a clear path")
    return issues


def pad_notes(metrics):
    if not metrics:
        return ["controller response unverified"]
    issues = []
    if metrics["run_mismatches"]:
        issues.append("controller gait mismatch")
    if metrics["airborne"]:
        issues.append("controller route left ground")
    if metrics.get("stops") or metrics.get("wrong_direction"):
        issues.append("controller movement held or opposed")
    if "release" in metrics:
        release = metrics["release"]
        if release["restarts"] or not release["stopped"]:
            issues.append("controller movement resumed or did not settle")
        elif release["last_move_ms"] > 200:
            issues.append("still moving 200 ms after stick release")
    if "turns" in metrics:
        if metrics["peak_error_deg"] > metrics["tolerance_deg"]:
            issues.append("stick acceleration differs from integrated curve")
        if metrics["camera_step_error_deg"] > metrics["step_tolerance_deg"]:
            issues.append("stick camera step differs from actor turn")
        if metrics["body_held_or_opposed"] or metrics["release_step_deg"] != 0:
            issues.append("stick turn held, opposed or continued after release")
        if any(t["camera_delay"] != 0 or t["opposed"] or t["held"] for t in metrics["turns"]):
            issues.append("stick camera delayed, held or opposed")
        if metrics["image_held_or_opposed"] or any(t["image_delay"] != 0 for t in metrics["turns"]):
            issues.append("stick image response delayed, unclear or opposed")
    return issues


def orbit_notes(metrics):
    if not metrics:
        return ["free look unverified"]
    issues = []
    if metrics["delay_frames"] != 0 or metrics["wrong_way"]:
        issues.append("manual view missed input")
    if metrics["case"].startswith("orbit_exit_"):
        test = metrics.get("exit")
        if not test:
            issues.append("release input unverified")
        else:
            if test["release_input_error_deg"] > 0.001:
                issues.append("release input did not reach player once")
            if max(test["peak_offset_error_deg"]) > 0.01:
                issues.append("view departed from return path")
            if test["peak_heading_step_deg"] > 90:
                issues.append("camera flipped on release")
            if max(map(abs, test["end_relative_deg"])) > 0.01:
                issues.append("camera did not recenter")
    return issues


def main():
    p = Path(os.environ["VIBQA_HOME"])
    db = sqlite3.connect((p / "db/vibqa.sqlite").resolve().as_uri() + "?mode=ro", uri=True)
    rows = []
    for f in sorted((p / "motion").glob("[0-9]*.json")):
        s = json.loads(f.read_text())["summary"]
        i = s["run"]
        manifest = json.loads((p / f"artifacts/vib_run_{i}/manifest.json").read_text())
        case = manifest["harness_shots_encoding"]["motion"]
        b = db.execute("select build_id from runs where id=?", (i,)).fetchone()[0]
        issues = notes(s, case)
        if case["action"].startswith("pad_"):
            stats = p / f"motion/pad-{i}.json"
            issues.extend(pad_notes(json.loads(stats.read_text()) if stats.exists() else None))
        elif case["action"].startswith("orbit_"):
            stats = p / f"motion/orbit-{i}.json"
            issues.extend(orbit_notes(json.loads(stats.read_text()) if stats.exists() else None))
        elif (
            (p / f"traces/vib_run_{i}_camera.csv").exists()
            and case.get("view") == "tp"
            and case["action"] != "still"
        ):
            stats = p / f"motion/camera-{i}.json"
            issues.extend(camera_notes(json.loads(stats.read_text()) if stats.exists() else None))
        if (
            case.get("fixture") in ("pad_arc", "pad_flat", "flat_turn")
            and (p / f"traces/vib_run_{i}_root.csv").exists()
        ):
            release = p / f"motion/release-{i}.json"
            if not release.exists():
                issues.append("turn release unverified")
            elif not json.loads(release.read_text())["nearest"]:
                issues.append("idle switch missed nearest Retail timing boundary")
        if case.get("fixture") in ("eight", "eight_run", "eight_sneak", "circle"):
            stats = p / f"motion/directions-{i}.json"
            metrics = json.loads(stats.read_text()) if stats.exists() else None
            issues.extend(direction_notes(case, metrics))
        if case.get("fixture", "").startswith("market_"):
            stats = p / f"motion/market-{i}.json"
            metrics = json.loads(stats.read_text()) if stats.exists() else None
            issues.extend(market_notes(case, metrics))
        if case.get("fixture", "").startswith("horse"):
            stats = p / f"motion/mount-{i}.json"
            metrics = json.loads(stats.read_text()) if stats.exists() else None
            issues.extend(mount_notes(metrics))
        rows.append(
            dict(
                run=i,
                build=b,
                case=s["name"],
                fps=s["fps"],
                cycle_hz="/".join(map(str, s.get("rates", []))),
                frames=s["frames"],
                movement_flags=" ".join(s.get("active_flags", [])),
                flow_pairs=s["pairs"] - s["missing_flow"],
                flags=" / ".join(issues),
            )
        )
    db.close()
    if not rows:
        raise SystemExit("Run analyze.py first")
    with (p / "motion/coverage.csv").open("w", newline="", encoding="utf8") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(
        len(rows),
        "recordings,",
        sum(r["frames"] for r in rows),
        "frames,",
        sum(bool(r["flags"]) for r in rows),
        "with review flags. Recordings are not pass verdicts.",
    )


if __name__ == "__main__":
    main()
