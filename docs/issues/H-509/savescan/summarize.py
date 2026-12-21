import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent


def load(name):
    return [json.loads(l) for l in (HERE / f"results_{name}.jsonl").open(encoding="utf-8")]


def summary(name, rows, split=None):
    groups = defaultdict(list)
    for r in rows:
        groups[split(r) if split else name].append(r)
    for g, rs in sorted(groups.items(), key=lambda x: str(x[0])):
        ok = [r for r in rs if "fatal" not in r]
        print(f"== {g}: {len(rs)} saves, fatal {len(rs) - len(ok)}")
        for r in rs:
            if "fatal" in r:
                print("   FATAL", r["path"], r["size"] if "size" in r else "", r["fatal"][:100])
        kinds = Counter()
        tot = Counter()
        for r in ok:
            for k, n in r["counts"].items():
                kinds[k] += 1
                tot[k] += n
        gaps = Counter()
        for r in ok:
            for k, n in r.get("gaps", {}).items():
                if "_flags_" not in k:
                    gaps[k] += n
        for k in sorted(kinds):
            print(f"   {k:45s} saves {kinds[k]:5d} ({100*kinds[k]/max(1,len(ok)):5.1f}%) total {tot[k]}")
        recs = sum(r["records"] for r in ok)
        print("   gaps per save:", {k: round(v / max(1, len(ok)), 1) for k, v in gaps.items()},
              "records/save", round(recs / max(1, len(ok))))


if __name__ == "__main__":
    for n in sys.argv[1:]:
        rows = load(n)
        if n.startswith("ai"):
            summary(n, rows, lambda r: (r["build"], "crash" if r.get("exit_code") not in (0, None) else "clean"))
        elif n == "runs":
            summary(n, rows, lambda r: (r["build"], r["engine"]))
        else:
            summary(n, rows)
