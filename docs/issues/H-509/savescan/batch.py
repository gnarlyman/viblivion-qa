"""Build the save list and scan it in parallel. Writes results_<set>.jsonl (read-only on inputs)."""
import json
import os
import sqlite3
import sys
import glob
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
CAP = 40


def targets(which: str):
    inv = json.loads((HERE / "inventory.json").read_text(encoding="utf-8"))
    out = []
    if which in ("ai323", "ai135crash", "ai135sample"):
        if which == "ai323":
            ss = [s for s in inv if s["build"] == 323]
        elif which == "ai135crash":
            ss = [s for s in inv if s["build"] == 135 and s.get("exit_code") not in (0, None)]
        else:
            import random
            pool = [s for s in inv if s["build"] == 135 and s.get("exit_code") in (0,) and s["nodes"]
                    and (s.get("virtual_ms") or 0) > 800000]
            random.Random(7).shuffle(pool)
            ss = pool[:40]
        for s in ss:
            meta = {"session": s["session"], "build": s["build"], "goal": s["goal"],
                    "exit_code": s.get("exit_code"), "virtual_ms": s.get("virtual_ms"), "cells": s.get("cells")}
            for n in s["nodes"]:
                out.append(dict(meta, kind="node", node=n["node"], turn=n["turn"], path=n["path"]))
            for p in s["saves"]:
                out.append(dict(meta, kind="session_save", node=None, turn=10**9, path=p))
    elif which == "runs":
        con = sqlite3.connect(r"file:E:\ViblivionQA\db\vibqa.sqlite?mode=ro", uri=True)
        for rid, b, sn, st, ec, ad, ek in con.execute(
                "select id, build_id, scenario_name, status, exit_code, artifact_dir, engine_kind from runs "
                "where build_id in (323, 337)"):
            if ad and os.path.isdir(ad):
                for p in glob.glob(os.path.join(ad, "**", "*.ess"), recursive=True):
                    out.append({"run": rid, "build": b, "scenario": sn, "status": st, "exit_code": ec,
                                "engine": ek, "kind": "run_save", "path": p})
    elif which == "golden":
        for p in glob.glob(r"E:\ViblivionQA\golden\**\*.ess", recursive=True):
            out.append({"kind": "golden", "engine": "retail", "scenario": Path(p).relative_to(
                r"E:\ViblivionQA\golden").parts[0], "path": p})
    return out


def work(t):
    import scan
    try:
        r = scan.scan_save(t["path"])
    except Exception as ex:  # noqa: BLE001
        r = {"path": t["path"], "fatal": f"scanner crash {type(ex).__name__}: {ex}"}
    fs = r.pop("findings", {})
    r["findings"] = {k: v[:CAP] for k, v in fs.items()}
    r.update({k: v for k, v in t.items() if k != "path"})
    return r


if __name__ == "__main__":
    which = sys.argv[1]
    ts = targets(which)
    print(which, len(ts), "saves", flush=True)
    outp = HERE / f"results_{which}.jsonl"
    with ProcessPoolExecutor(max_workers=10) as ex, outp.open("w", encoding="utf-8") as fh:
        for i, r in enumerate(ex.map(work, ts, chunksize=4)):
            fh.write(json.dumps(r) + "\n")
            if i % 200 == 0:
                print(i, flush=True)
    print("done", outp)
