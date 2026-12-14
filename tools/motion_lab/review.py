"""Create an offline evidence viewer beside the plan, using the original captures."""

import csv
import html
import json
import os
from pathlib import Path

root = Path(os.environ["VIBQA_HOME"])
data = [json.loads(f.read_text()) for f in sorted((root / "motion").glob("[0-9]*.json"))]
if not data:
    raise ValueError("Run analyze.py first")
by_id = {d["summary"]["run"]: d["summary"] for d in data}
for run, summary in by_id.items():
    control = root / f"motion/orbit-{run}.json"
    if control.is_file() and "start" in summary:
        metrics = json.loads(control.read_text())
        if metrics["fps"] != summary["fps"] or metrics["run"] != run:
            raise ValueError(f"Mismatched orbit measurements for V#{run}")
        # The image with the seed label precedes the first sample.
        for event in ("entry", "release"):
            label = summary["start_label"] + 1 + metrics[f"{event}_frame"] - summary["start"]
            summary[f"orbit_{event}"] = label
coverage = root / "motion/coverage.csv"
if coverage.exists():
    with coverage.open(encoding="utf8") as stream:
        for row in csv.DictReader(stream):
            if int(row["run"]) in by_id:
                by_id[int(row["run"])].update(build=int(row["build"]), flags=row["flags"])
options = []
custom = root / "motion/presets.json"
if custom.exists():
    for a, b, title in json.loads(custom.read_text(encoding="utf8")):
        if a in by_id and b in by_id:
            options.append(f'<option value="{a},{b}">{html.escape(title)}</option>')
for f in sorted((root / "motion").glob("pair-*.json")):
    pair = json.loads(f.read_text())
    a, b = pair["before"]["run"], pair["after"]["run"]
    if a not in by_id or b not in by_id:
        continue
    rates = by_id[a].get("rates", [])
    clock = "/".join(map(str, rates)) + " Hz cycle" if rates else f"{pair['fps']} FPS"
    title = f"{pair['name'][9:-2].replace('_', ' ')} at {clock} / V#{a} vs V#{b}"
    options.append(f'<option value="{a},{b}">{html.escape(title)}</option>')
template = Path(__file__).with_name("review.html").read_text(encoding="utf8")
encoded = json.dumps(data, allow_nan=False).replace("<", r"\u003c")
page = template.replace("<!--PRESETS-->", "".join(options)).replace("/*RUNS*/[]", encoded)
dest = root / "motion/review.html"
temp = dest.with_suffix(".tmp")
temp.write_text(page, encoding="utf8")
temp.replace(dest)
