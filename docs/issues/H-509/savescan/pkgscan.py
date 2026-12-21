"""ExtraPackage / process-package pairing per actor, for created (0xFF) packages. Writes pkg_<set>.jsonl."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, r"C:\Users\mschon\repos\viblivion-qa\src")
DYN = 0xFF000000


def work(path):
    from vibqa.compare import ess_diff as E
    try:
        e = E.parse_ess(Path(path))
    except Exception as ex:  # noqa: BLE001
        return {"path": path, "fatal": str(ex)}
    rows = []
    for r in e.change_records:
        if r.form_type not in (50, 51):
            continue
        p = E._parse_world_actor_or_refr(r, e)
        if not p:
            continue
        xp = [v for t, v in p.get("extras", ()) if t == 0x1F]
        bp = p.get("base_pkg", (None,))[0]
        inline = bool((r.flags & 0x20000) and not (r.flags & 0x10000))
        if (xp and xp[0][0] >= DYN) or (bp and bp >= DYN):
            rows.append({"actor": f"{r.form_id:08X}", "flags": f"{r.flags:08X}", "proc_level": p.get("proc_level"),
                         "xpkg": f"{xp[0][0]:08X}" if xp else None,
                         "xpkg_type": (xp[0][5][0] if xp and xp[0][5] else None),
                         "xpkg_proc": (xp[0][5][1][3] if xp and xp[0][5] else None),
                         "proc_pkg": f"{bp:08X}" if bp else None, "proc_inline": inline})
    return {"path": path, "rows": rows}


if __name__ == "__main__":
    which = sys.argv[1]
    src = HERE / f"results_{which}.jsonl"
    items = [json.loads(l) for l in src.open(encoding="utf-8")]
    meta = {it["path"]: {k: it.get(k) for k in ("session", "build", "exit_code", "turn", "node", "scenario", "engine")}
            for it in items}
    with ProcessPoolExecutor(max_workers=10) as ex, (HERE / f"pkg_{which}.jsonl").open("w", encoding="utf-8") as fh:
        for res in ex.map(work, list(meta), chunksize=4):
            res.update(meta[res["path"]])
            fh.write(json.dumps(res) + "\n")
    print("done")
