"""Inventory AI-play sessions and their saves (read-only). Writes inventory.json."""
import json, re, sys
from pathlib import Path

ROOT = Path(r"E:\ViblivionQA\ai_sessions")
OUT = Path(__file__).with_name("inventory.json")
CELL_RE = re.compile(rb'"cell(?:_id)?"\s*:\s*"(?:0x)?([0-9A-Fa-f]{8})"')

nodes_by_session: dict[str, list] = {}
for nd in (ROOT / "_nodes").iterdir():
    nj = nd / "node.json"
    if not nj.is_file() or not (nd / "save.ess").is_file():
        continue
    try:
        n = json.loads(nj.read_text(encoding="utf-8"))
    except Exception:
        continue
    nodes_by_session.setdefault(n.get("session_id", "?"), []).append(
        {"node": nd.name, "turn": n.get("turn"), "build": (n.get("build") or {}).get("id"),
         "created_at": n.get("created_at"), "path": str(nd / "save.ess")}
    )

sessions = []
for sd in ROOT.iterdir():
    if not sd.is_dir() or sd.name.startswith("_"):
        continue
    m = sd / "manifest.json"
    if not m.is_file():
        continue
    try:
        man = json.loads(m.read_text(encoding="utf-8"))
    except Exception:
        continue
    b = man.get("build") or {}
    rec = {"session": sd.name, "build": b.get("id"), "build_label": b.get("label"), "goal": man.get("goal"),
           "from_node": man.get("from_node"), "created_at": man.get("created_at")}
    rj = sd / "result.json"
    if rj.is_file():
        try:
            r = json.loads(rj.read_text(encoding="utf-8"))
            fin = ((r.get("game") or {}).get("final")) or {}
            rec.update(stop_reason=r.get("stop_reason"), detail=r.get("detail"), wall_s=r.get("wall_s"),
                       virtual_ms=r.get("virtual_ms"), clean_exit=fin.get("clean_exit"),
                       exit_code=fin.get("exit_code"), crash_dump=fin.get("crash_dump"))
        except Exception as e:
            rec["result_err"] = str(e)
    ev = sd / "events.jsonl"
    if ev.is_file():
        try:
            rec["cells"] = len(set(CELL_RE.findall(ev.read_bytes())))
        except Exception:
            pass
    rec["saves"] = [str(p) for p in sd.rglob("*.ess")] + [str(p) for p in sd.rglob("*.ess.bak")]
    rec["crash_dir"] = [p.name for p in (sd / "crash").iterdir()] if (sd / "crash").is_dir() else []
    rec["nodes"] = sorted(nodes_by_session.get(sd.name, []), key=lambda x: x["turn"] or 0)
    sessions.append(rec)

OUT.write_text(json.dumps(sessions, indent=1), encoding="utf-8")
print(len(sessions), "sessions;", sum(len(v) for v in nodes_by_session.values()), "nodes")
