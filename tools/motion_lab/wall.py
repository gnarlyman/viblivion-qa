"""Summarize a dedicated headless wall-clock run during steady horizontal input."""

import argparse
import json
import os
from pathlib import Path

import numpy as np


def metrics(a):
    start = np.flatnonzero(a["dx"] != 0)
    if len(start) != 144 or np.any(np.diff(start) != 1) or not np.all(a["dx"][start] == 6):
        raise ValueError("Expected one uninterrupted 120 FPS pan")
    x = a[start]
    if np.any(np.diff(x["frame"]) != 1) or np.any(x["vk_calls"] != 1) or np.any(x["last_vk_result"] != 0):
        raise ValueError("Missing frame or unsuccessful present")
    events = ["pump_end_us", "poll_begin_us", "vk_call_end_us"]
    if any(np.any(np.diff(x[event]) <= 0) or np.min(x[event]) < 0 for event in events):
        raise ValueError("Invalid event timing")
    if np.ptp(x["paced"]) or np.max(abs(x["game_dt_s"] - 1 / 120)) > 1e-5:
        raise ValueError("Pacing or clock changed")
    lag = x["poll_begin_us"] - x["pump_end_us"]
    if min(lag) < 0:
        raise ValueError("Poll before event collection")

    def distribution(d):
        return dict(
            p05_p50_p95_us=np.percentile(d, [5, 50, 95]).round(2).tolist(),
            sd_us=round(float(np.std(d)), 2),
            max_us=int(max(d)),
        )

    return dict(
        paced=bool(x["paced"][0]),
        samples=len(x),
        pump_to_poll=distribution(lag),
        pump_to_present_return=distribution(x["vk_call_end_us"] - x["pump_end_us"]),
        intervals={event: distribution(np.diff(x[event])) for event in events},
        yaw_holds=int(np.count_nonzero(abs(np.diff(np.unwrap(x["yaw"]))) < 1e-6)),
        simulated_1khz_count_sd=round(float(np.std(x["regular_1khz_reports"])), 4),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=int, nargs="+")
    args = parser.parse_args()
    home = Path(os.environ["VIBQA_HOME"])
    for run in args.runs:
        d = home / f"artifacts/vib_run_{run}"
        m = json.loads((d / "manifest.json").read_text())
        if not (
            m["headless_active"]
            and m["clean_quit"]
            and m["shim_fps"] == 120
            and int(m["harness_overrides"]["HAVOK:iPhysicsClockMode"]) == 5
            and int(m["harness_overrides"]["Display:iMaxFPS"]) == 0
        ):
            raise ValueError(f"Check V#{run} settings")
        a = np.genfromtxt(home / f"traces/vib_run_{run}_wall.csv", names=True, delimiter=",")
        out = metrics(a)
        log = (d / "RHI.log").read_text(errors="replace")
        actual = next(line for line in log.splitlines() if "Vulkan: command stream " in line)
        worker = int(m["harness_overrides"]["Display:iRHIWorkerThreads"])
        if ("worker on" if worker else "inline") not in actual:
            raise ValueError(actual)
        out["stream"] = actual
        (home / "motion").mkdir(exist_ok=True)
        (home / f"motion/wall-{run}.json").write_text(json.dumps(out, indent=2))
        print(run, json.dumps(out))


if __name__ == "__main__":
    main()
