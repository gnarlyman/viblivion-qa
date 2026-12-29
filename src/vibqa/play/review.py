"""Where a session lost its time (AI-578): `vibqa rt-play review <session>`, and review.json when one ends.

Reads the session's own files, so it works on every finished or running session. It judges nothing about the
game: it lists what was done again without a result, and what took long, with the turns to look at."""

from __future__ import annotations

import bisect
import json
import math
from collections import Counter, defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play.soak import recording

LOOKS = {"aim", "sweep", "comb", "ring"}  # the crosshair searches for one thing
WALKS = {"walk", "detour"}
STILL = {"listen", "wait", "watch", "waiting", "settle", "regen", "breather", "wait_menu"}
VAIN_LOOKS = 5
SPOT, AWAY = 150.0, 400.0  # back at the same spot after she was this far from it
STILL_S, LONG_S, GAP_S = 10.0, 60.0, 5.0
AGAIN = 3
# Ends after which the same action is worth nothing. Everything else counts when it is repeated too often.
DONE = {"arrived", "done", "killed", "gained", "restored", "completed", "clicked", "searched", "menu_opened",
        "dead", "slept", "sold", "bought", "repaired", "brewed", "equipped", "learned"}


class Finding(NamedTuple):
    kind: str
    seconds: float
    turns: tuple[int, int]
    where: str
    text: str


class _Step(NamedTuple):
    turn: int
    kind: str
    seconds: float
    pos: tuple[float, ...] | None
    target: str | None
    why: dict[str, Any]


def rows(path: Path) -> Iterator[dict[str, Any]]:
    if path.name == "turns.jsonl":
        yield from recording.turns(path.parent)
    elif path.name in ("status.jsonl", "driver_io.jsonl"):
        yield from recording.rows(path.parent, path.stem)
    else:
        yield from recording.legacy(path)


def _hex(ref: Any) -> str | None:
    text = str(ref or "").upper().removeprefix("0X")
    return text.zfill(8) if text and text.strip("0") else None


def _step(row: dict[str, Any]) -> _Step:
    after = row.get("after") or {}
    pos = after.get("pos")
    return _Step(row["turn"], str((row.get("action") or {}).get("kind")),
                 float((row.get("wall") or {}).get("run_s") or 0.0),
                 tuple(pos) if isinstance(pos, list) and len(pos) == 3 else None,
                 _hex((after.get("target") or {}).get("ref")), row.get("because") or {})


def _named(action: dict[str, Any], names: dict[str, str]) -> str:
    what = action.get("ref") or action.get("query") or action.get("topic") or action.get("key") or ""
    called = names.get(str(what))
    return " ".join(str(x) for x in (action.get("type"), called, what) if x)


def _result(row: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    result = row.get("result") or {}
    more = next((v for v in result.values() if isinstance(v, dict) and "outcome" in v), {})
    return str(more.get("outcome") or result.get("stop_reason") or ""), more


def _vain_looks(steps: list[_Step], sought: str | None) -> Iterator[tuple[list[_Step], str]]:
    """Runs of looks after which the thing was still not under the crosshair."""
    run: list[_Step] = []
    for step in [*steps, None]:
        if step and step.kind in LOOKS:
            run.append(step)
            continue
        ref = next((s.why["ref"] for s in run if s.why.get("ref")), sought)
        if len(run) >= VAIN_LOOKS and (ref is None or run[-1].target != ref):
            yield run, ref or ""
        run = []


def _back(steps: list[_Step]) -> tuple[_Step, _Step, float] | None:
    """The longest loop of one walk: she left a spot and came back to it."""
    walked = [s for s in steps if s.pos and (s.kind in WALKS or s.kind.startswith("unstuck"))]
    best = None
    for i, first in enumerate(walked):
        far = 0.0
        for j in range(i + 1, len(walked)):
            apart = math.dist(first.pos, walked[j].pos)
            far = max(far, apart)
            if far >= AWAY and apart <= SPOT and (best is None or j - i > best[1] - best[0]):
                best = i, j
        if best and len(walked) - i <= best[1] - best[0]:
            break
    if best is None:
        return None
    a, b = walked[best[0]], walked[best[1]]
    return a, b, sum(s.seconds for s in steps if a.turn < s.turn <= b.turn)


def _same_place(times: list[tuple[int, float, Any]], end: Any) -> list[tuple[int, float, Any]]:
    return [t for t in times if t[2] and end and math.dist(t[2], end) <= AWAY]


def review(directory: Path) -> dict[str, Any]:
    flight = not recording.has_turns(directory) and recording.has_flight(directory)
    places = [(int(r.get("records") or 0), str(r["location"])) for r in rows(directory / "status.jsonl")
              if r.get("location")]
    marks = [turn for turn, _ in places]

    def where(turn: int, pos: Any = None) -> str:
        at = bisect.bisect_right(marks, turn) - 1
        spot = f" ({', '.join(str(round(v)) for v in pos)})" if pos else ""
        return (places[max(at, 0)][1] if places else "") + spot

    found: list[Finding] = []
    names: dict[str, str] = {}
    by_kind: Counter[str] = Counter()
    by_action: Counter[str] = Counter()
    actions: Counter[str] = Counter()
    again: dict[tuple[str, str], list[tuple[int, float, Any]]] = defaultdict(list)
    steps: list[_Step] = []
    gap: list[tuple[int, float]] = []
    turns = 0
    total = 0.0

    def idle() -> None:
        if gap and (spent := sum(s for _, s in gap)) >= GAP_S:
            found.append(Finding("no move", spent, (gap[0][0], gap[-1][0]), where(gap[0][0]),
                                 "stood and waited for the next move"))
        gap.clear()

    for row in rows(directory / "turns.jsonl"):
        action = row.get("action") or {}
        turns += 1
        for near in (row.get("model_obs") or {}).get("nearby") or ():
            if near.get("name"):
                names[near["ref"]] = near["name"]
        spent = float((row.get("wall") or {}).get("run_s") or 0.0)
        total += spent
        if action.get("type") == "skill_step":
            steps.append(_step(row))
            by_kind[steps[-1].kind] += spent
            idle()
            continue
        if row.get("actor") != "model":
            by_kind["between moves"] += spent
            gap.append((row["turn"], spent))
            continue
        idle()
        spent += sum(s.seconds for s in steps)
        outcome, more = _result(row)
        what, kind = _named(action, names), str(action.get("type"))
        by_action[kind] += spent
        actions[kind] += 1
        span = (steps[0].turn if steps else row["turn"], row["turn"])
        pos = (row.get("after") or {}).get("pos")
        for run, ref in _vain_looks(steps, _hex(action.get("ref"))):
            spots = {tuple(round(v / SPOT) for v in s.pos) for s in run if s.pos}
            found.append(Finding(
                "looked in vain", sum(s.seconds for s in run), (run[0].turn, run[-1].turn),
                where(run[0].turn, run[0].pos),
                f"{len(run)} looks for {names.get(ref, '')} {ref}".rstrip() + f" from {len(spots) or 1} "
                f"spot{'s' if len(spots) > 1 else ''}, during {what}"))
        if kind not in ("attack", "retreat") and (loop := _back(steps)):
            first, last, took = loop
            why = Counter(s.why.get("why") for s in steps if first.turn < s.turn <= last.turn and s.why)
            found.append(Finding("doubled back", took, (first.turn, last.turn), where(first.turn, first.pos),
                                 f"came back to the same spot during {what}"
                                 + (f": {why.most_common(1)[0][0]}" if why else "")))
        still = [s for s in steps if s.kind in STILL]
        if (stood := sum(s.seconds for s in still)) >= STILL_S:
            found.append(Finding("stood still", stood, (still[0].turn, still[-1].turn), where(span[0], pos),
                                 f"{', '.join(sorted({s.kind for s in still}))} during {what} ({outcome})"))
        elif spent >= LONG_S:
            brought = {k: more[k] for k in ("gains", "casts", "swings", "legs", "took") if more.get(k)}
            most = Counter({k: sum(s.seconds for s in steps if s.kind == k) for k in {s.kind for s in steps}})
            found.append(Finding("took long", spent, span, where(span[0], pos), f"{what} ({outcome}) "
                                 + ", ".join([f"{k} {v:.0f} s" for k, v in most.most_common(3)]
                                             + [f"{k}: {v}" for k, v in brought.items()])))
        if not row.get("sampled"):
            again[what, outcome].append((row["turn"], spent, pos))
        steps.clear()
    idle()
    for (what, outcome), times in again.items():
        limit = 2 * AGAIN if outcome in DONE else AGAIN
        same = max((_same_place(times, end) for *_, end in times), key=len)
        if len(same) >= limit and not what.startswith(("wait", "menu_select", "activate", "press")):
            found.append(Finding(
                "same again", sum(s for _, s, _ in same[1:]), (same[0][0], same[-1][0]),
                where(same[-1][0], same[-1][2]),
                f"{what} ended {len(same)} times at the same place with {outcome or 'nothing'}"))

    picks = list(rows(directory / "situation/choices.jsonl"))
    plans = list(rows(directory / "situation/plans.jsonl"))
    if flight:
        for record in recording.flight_decisions(directory):
            usage = record.get("usage") or {}
            if record.get("role") == "decision":
                tokens = sum(int(usage.get(k) or 0) for k in ("input_tokens", "output_tokens"))
                picks.append({"source": "decision", "tokens": tokens,
                              "waited_s": (record.get("latency_ms") or 0) / 1000})
            else:
                plans.append(record)
    asked = [p for p in picks if p.get("source") == "decision"]
    failed = [p for p in plans if "failed" in str(p.get("why"))]
    for plan in failed:
        found.append(Finding("plan step failed", 0.0, (plan["turn"], plan["turn"]), "", str(plan["why"])))
    return {
        "sampled": flight, "session_id": directory.name, "turns": turns, "seconds": round(total, 1),
        "lost_s": {k: round(sum(f.seconds for f in found if f.kind == k), 1) for k in
                   dict.fromkeys(f.kind for f in sorted(found, key=lambda f: -f.seconds))},
        "by_action": {k: {"seconds": round(v, 1), "times": actions[k]} for k, v in by_action.most_common()},
        "by_step": {k: round(v, 1) for k, v in by_kind.most_common(20)},
        "minds": {
            "picks": len(picks), "asked": len(asked),
            "pick_tokens": sum(int(p.get("tokens") or 0) for p in asked),
            "picks_usd": round(sum(float(p.get("cost_usd") or 0) for p in picks), 4),
            "plans": len(plans), "plans_usd": round(sum(float(p.get("cost_usd") or 0) for p in plans), 4),
            "plan_reasons": dict(Counter(str(p.get("why")).split(":")[0] for p in plans).most_common()),
            "waited_s": round(sum(float(p.get("waited_s") or 0) for p in picks), 1)},
        "findings": [f._asdict() for f in sorted(found, key=lambda f: -f.seconds)],
    }


def write(directory: Path) -> dict[str, Any]:
    out = review(directory)
    (directory / "review.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def text(out: dict[str, Any], limit: int = 25) -> str:
    whole, minds = max(out["seconds"], 1.0), out["minds"]
    share = [f"{k} {v['seconds']:.0f} s ({100 * v['seconds'] / whole:.0f}%, {v['times']}x)"
             for k, v in list(out["by_action"].items())[:8]]
    lines = [
        f"{out['session_id']}: {whole / 60:.1f} minutes, {out['turns']} turns. "
        f"{minds['asked']} of {minds['picks']} moves asked for ({minds['pick_tokens']:,} tokens, "
        f"${minds['picks_usd']:.3f}), {minds['plans']} plans (${minds['plans_usd']:.2f})",
        "Time: " + ", ".join(share) + f", between moves {out['by_step'].get('between moves', 0):.0f} s",
        "Plans: " + ", ".join(f"{v}x {k}" for k, v in minds["plan_reasons"].items()),
        "Lost: " + (", ".join(f"{k} {v:.0f} s" for k, v in out["lost_s"].items()) or "nothing found"), ""]
    if out.get("sampled"):
        lines.append("Flight log timings are sampled. Action outcomes are unverified.")
    for f in out["findings"][:limit]:
        lines.append(f"{f['seconds']:6.1f} s  {f['turns'][0]:>6}-{f['turns'][1]:<6} {f['kind']:<16} "
                     f"{f['text']}" + (f"  [{f['where']}]" if f["where"] else ""))
    if (left := len(out["findings"]) - limit) > 0:
        lines.append(f"... and {left} more in review.json")
    return "\n".join(lines)
