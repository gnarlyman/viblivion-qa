import csv
import re
import statistics
import zipfile
from pathlib import Path

import numpy as np


def evaluate(run):
    with zipfile.ZipFile(Path(__file__).with_name("samples.zip")) as z:

        def read(name):
            path = f"V{run}/{name}"
            return z.read(path).decode(errors="replace") if path in z.namelist() else ""

        data = {n: read(n) for n in ("shim.log", "Harness.log", "vib_stdout.log")}
    read = data.get
    slog = read("shim.log")
    hl = read("Harness.log")
    log = read("vib_stdout.log")
    shots = {
        k: round((float(t) - 100) * 90)
        for t, k in re.findall(r"(?m)^([\d.]+) con: repro: screenshot Repro_(\w+)\.png", hl)
    }
    for at, stage in re.findall(r"(?m)^([\d.]+) con: repro: ([ABC]) - ", hl):
        shots["incident" + stage] = round((float(at) - 100) * 90) + 450
    periods = {}
    stamp = {}
    freq = int(re.search(r"qpf=(\d+)", slog)[1])
    offsets = {}
    for p, f, t, values in re.findall(r"market_ms: p=(\d+) f=(\d+) qpc=(\d+) (.*)", slog):
        vals = [float(a) for a in values.split()]
        tick = int(t)
        for j, v in enumerate(reversed(vals)):
            idx = int(p) - j
            offsets[idx] = int(p) - int(f)
            periods[idx] = v
            stamp[idx] = int(tick)
            tick -= v * freq / 1000
    obs = [
        list(map(int, line.split()[1:]))
        for line in log.splitlines()
        if line.startswith("QA_NODE ") and len(line.split()) == 9
    ]
    stats = []
    for end, fr in shots.items():
        if end in ("marketA", "empty") or end.startswith("guards"):
            continue
        # Use 180 presents with a 15-frame margin before capture.
        delta = round(
            statistics.median([val for idx, val in offsets.items() if fr - 190 < idx - val < fr - 10] or [0])
        )
        lo, hi = fr - 195 + delta, fr - 15 + delta
        if lo not in stamp or hi not in stamp:
            continue
        seq = [periods[j] for j in range(lo, hi)]
        active = [a for a in obs if stamp[lo] <= a[0] < stamp[hi]]
        main_thread = "opt RenderThread 0: set" in log
        if main_thread:
            active = [a for a in obs if fr - 195 <= round((a[0] / freq - 100) * 90) < fr - 15]
        row = dict(
            id=run,
            phase=end,
            lo=lo,
            hi=hi,
            ms=np.mean(seq),
            p50=np.median(seq),
            p95=np.percentile(seq, 95),
            fps=1000 / np.mean(seq),
            n=len(active),
        )
        if active:
            ar = np.asarray(active)
            row.update(
                interp=np.mean(ar[:, 7]),
                lookup=np.mean(ar[:, 6]),
                nodes=np.median(ar[:, 3]),
                calls=np.median(ar[:, 4]),
                probes=np.median(ar[:, 5]),
                scope_ms=np.median((ar[:, 1] - ar[:, 0]) * 1000 / freq),
                scope95=np.percentile((ar[:, 1] - ar[:, 0]) * 1000 / freq, 95),
                Mcycles=np.median(ar[:, 2]) / 1e6,
            )
            if main_thread:
                row["scope_ms"] = row["scope95"] = ""
        if active and "QA_CALLER " in log:
            counters = {
                int(z[1]): np.asarray([int(x) for x in z[2:]]).reshape(5, 6)
                for z in (
                    line.split()
                    for line in log.splitlines()
                    if line.startswith("QA_CALLER ") and len(line.split()) == 32
                )
            }
            for a in active:
                p = counters[a[0]]
                assert list(p[:, :3].sum(axis=0)) == [a[4], a[3], a[5]]
                assert p[:, 4].sum() == p[2:, 1].sum() and p[:, 5].sum() == p[2:, 2].sum()
            representative = min(active, key=lambda a: abs(a[5] - row["probes"]))
            mat = counters[representative[0]]
            row["sample_qpc"] = representative[0]
            for names, sub in [
                (("havok", "subtree", "entity", "ancestors", "bounds"), 0),
                (("player", "actors", "projectiles", "other_refs", "unowned"), 3),
            ]:
                for tag, line in zip(names, mat, strict=True):
                    for j, key in enumerate(("count", "new", "comparisons")):
                        row[tag + "_" + key] = int(line[j + sub])
        stats.append(
            {a: round(float(b), 4) if isinstance(b, (np.floating, float)) else b for a, b in row.items()}
        )
    return stats


if __name__ == "__main__":
    root = Path(__file__).parent
    with (root / "runs.csv").open(newline="") as f:
        runs = [int(r["run"]) for r in csv.DictReader(f)]
    rows = [r for i in runs for r in evaluate(i)]
    with (root / "windows.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        writer.writeheader()
        writer.writerows(rows)
