"""What the fights so far have shown of a kind of creature (AI-627, AI-639).

Which blows are worth it against this kind, how far it reaches, whether a sidestep saves from its spells,
whether it comes round a corner. Every fight adds a line to the file of the character that fought it, and all
of them read all files: what one has found out, everybody knows. The rules are the same for every kind, and
nothing about any kind is entered by hand: it comes from these fights and from those measured in the lab
(`START`). What the game itself knows of its creatures is in `bestiary`.

A session is the same character as the one that made the save it starts from.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from vibqa.play.state.memory import world_memory

HOME, NAME, WHO = "_characters", "creatures.jsonl", "character.txt"
START = Path(__file__).resolve().parents[3] / "knowledge" / "duel" / "strike_ledger_seed.json"
CAP = 8.0  # strikes of a class from before that count at most, so those of today soon weigh more
LEAST = 5  # strikes of a class before it says anything
DODGES = 20  # sidesteps from before that count at most
WAITS = 6  # the last waits for a kind that count
FIGHTS = 60  # the last fights with a kind that count: character and creatures grow
FIELDS = ("casts", "dodges", "dodge_hits", "block_ticks")

Usual = dict[str, tuple[float, float]]


def who(session: Any) -> str | None:
    """The character: named after the first session that is known of it."""
    if (known := world_memory(session).character) is not None:
        return known or None
    home, name = getattr(session, "dir", None), ""
    if home is not None:
        home = Path(home)
        node = getattr(session, "node", None)
        named = isinstance(node, dict) and node.get("node_id")
        name = str(node["node_id"]).rpartition("_t")[0] if named else home.name
        try:
            name = (home.parent / name / WHO).read_text(encoding="utf-8").strip() or name
        except OSError:
            pass  # from before anybody learned
        try:
            (home / WHO).write_text(name, encoding="utf-8")
        except OSError:
            pass
    world_memory(session).character = name
    return name or None


def path(session: Any) -> Path | None:
    name = who(session)
    return Path(session.dir).parent / HOME / name / NAME if name else None


def _start() -> dict[str, list[dict[str, Any]]]:
    """The strikes measured one on one before there were characters, with a weapon of usual length."""
    try:
        known = json.loads(START.read_text(encoding="utf-8"))["one_v_one"]
    except (OSError, ValueError, KeyError):
        return {}
    return {kind: [{"strikes": {c: v for c, v in strikes.items() if v[0] >= LEAST}}]
            for kind, strikes in known.items()}


def _rows(session: Any) -> dict[str, list[dict[str, Any]]]:
    """The fights of everybody before this session, by kind, the oldest first."""
    if (book := world_memory(session).kinds) is None:
        book = world_memory(session).kinds = _start()
        own, rows = path(session), []
        for at in sorted(own.parent.parent.glob(f"*/{NAME}")) if own else ():
            try:
                lines = at.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for text in lines:
                try:
                    row = json.loads(text)
                    rows.append((float(row.get("at") or 0.0), str(row["kind"]), row))
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
        for _, kind, row in sorted(rows, key=lambda r: r[0]):
            book.setdefault(kind, []).append(row)
    return book


def seed(session: Any, kind: str, arm: float, reach: Any, usual: Usual) -> Any:
    """Give this new `Reach` what is known of the kind. `arm`: how far the weapon in hand reaches,
    for the blows of another one say nothing. `usual`: the classes of strikes there are."""
    rows = _rows(session).get(kind, ())[-FIGHTS:]
    sums: dict[str, list[float]] = {}
    for row in rows:
        for cls, strikes in (row.get("strikes") or {}).items() if row.get("arm", 1.0) == arm else ():
            sums[cls] = [a + b for a, b in zip(sums.get(cls, (0.0, 0.0, 0.0)), strikes, strict=True)]
    for cls, (n, dealt, lost) in sums.items():
        if cls in usual and n >= LEAST:
            k = min(n, CAP) / n
            reach.ledger[cls] = [n * k, dealt * k, lost * k]
    counts = {name: sum(int(row.get(name) or 0) for row in rows) for name in FIELDS}
    k = min(1.0, DODGES / counts["dodges"]) if counts["dodges"] else 1.0
    for name, n in counts.items():
        setattr(reach, name, round(n * k) if name.startswith("dodge") else n)
    hits = sorted(float(d) for row in rows for d in row.get("their_hits") or ())
    if len(hits) >= LEAST:
        reach.struck(hits[int(0.9 * (len(hits) - 1))])  # one hit misread must not last for life
    reach.waits = [bool(v) for row in rows for v in row.get("waits") or ()][-WAITS:]
    reach.noted = _stands(reach)
    return reach


def _stands(reach: Any) -> dict[str, int]:
    return {"their_hits": len(reach.their_hits), "waits": len(reach.waits),
            **{name: getattr(reach, name) for name in FIELDS}}


def note(session: Any, kind: str, arm: float, reach: Any) -> None:
    """The end of a fight: write down what it showed of this kind."""
    strikes: dict[str, list[float]] = {}
    for cls, dealt, lost in reach.fresh:
        row = strikes.setdefault(cls, [0, 0.0, 0.0])
        for i, v in enumerate((1, dealt, lost)):
            row[i] = round(row[i] + v, 1)
    was, reach.fresh, reach.noted = reach.noted, [], _stands(reach)
    news = {"strikes": strikes, "their_hits": [round(d) for d in reach.their_hits[was["their_hits"]:]],
            "waits": reach.waits[was["waits"]:],
            **{name: getattr(reach, name) - was[name] for name in FIELDS}}
    if not any(news.values()) or (at := path(session)) is None:
        return
    try:
        at.parent.mkdir(parents=True, exist_ok=True)
        with open(at, "ab") as f:
            f.write((json.dumps({"kind": kind, "arm": arm, "session": Path(session.dir).name,
                                 "at": round(time.time(), 2),
                                 **{k: v for k, v in news.items() if v}}) + "\n").encode())
    except OSError:
        pass


def in_vain(reach: Any, waits: int) -> bool:
    """Whether none of this kind came round the corner in the last waits for one."""
    last = reach.waits[-WAITS:]
    return len(last) >= waits and not any(last)
