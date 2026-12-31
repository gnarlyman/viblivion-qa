"""Every call of a decision model, with its tokens and what it was for (AI-549).

The user saw 2.8 million tokens and the sessions explained 1.8. The rest were two replays of recorded
situations that nothing had written down. So the count is kept where the request is made, and nowhere else:
whoever asks the model is in it, a session, a test or an answer that nobody waited for.

One line per call in `<sessions>/_usage/decision_calls.jsonl`. `calls` is there only in lines that stand for
several, from before there was a ledger.
"""

from __future__ import annotations

import heapq
import json
import threading
import time
from collections import Counter, defaultdict, deque
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vibqa.play import store

NAME = Path("_usage") / "decision_calls.jsonl"
CHOICE, PICTURE, DROPPED, SOAK, TEST = "choice", "picture", "dropped", "soak", "test"
HOUR, DAY = 3600.0, 86400.0
_LOCK = threading.Lock()


def note(path: Path | None, *, provider: str, model: str, about: str, tokens: int, usd: float | None,
         session: str | None = None, latency_s: float = 0.0, **more: Any) -> None:
    """Write one call down. The game never suffers from a full disk or a locked file."""
    if path is None:
        return
    row = {"at": datetime.now(UTC).isoformat(timespec="milliseconds"), "session": session, "for": about,
           "provider": provider, "model": model, "tokens": tokens, "usd": usd,
           "latency_s": round(latency_s, 3), **more}
    try:
        with _LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, separators=(",", ":")) + "\n")
    except OSError:
        pass


def _rows(text: str) -> list[dict[str, Any]]:
    rows = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
            row["t"] = datetime.fromisoformat(row["at"]).timestamp()
        except (ValueError, KeyError, TypeError):
            continue  # cut off when the program was stopped
        rows.append(row)
    return rows


def read(path: Path) -> list[dict[str, Any]]:
    try:
        return _rows(path.read_text(encoding="utf-8"))
    except OSError:
        return []


class Tail:
    """A file that grows by whole lines: each time only what was added since."""

    def __init__(self, path: Path) -> None:
        self.path, self.read_to = path, 0

    def more(self) -> tuple[str, bool]:
        """The new lines, and whether the file began anew."""
        try:
            size = self.path.stat().st_size
            if size == self.read_to:
                return "", False
            anew = size < self.read_to
            if anew:
                self.read_to = 0
            with self.path.open("rb") as f:
                f.seek(self.read_to)
                data = f.read(size - self.read_to)
        except OSError:
            return "", False
        whole = data[:data.rfind(b"\n") + 1]  # the last line may still be on its way
        self.read_to += len(whole)
        return whole.decode("utf-8", "replace"), anew


class _Total:
    def __init__(self):
        self.calls = self.tokens = 0
        self.usd = 0.0

    def add(self, calls, tokens, usd):
        self.calls += calls
        self.tokens += tokens
        self.usd += usd

    def view(self):
        return dict(calls=self.calls, tokens=self.tokens, usd=round(self.usd, 6))


class _Window(_Total):
    def __init__(self):
        super().__init__()
        self.pending = []

    def include(self, stamp, calls, tokens, usd):
        heapq.heappush(self.pending, (stamp, calls, tokens, usd))
        self.add(calls, tokens, usd)

    def expire(self, cutoff):
        while self.pending and self.pending[0][0] < cutoff:
            _, calls, tokens, usd = heapq.heappop(self.pending)
            self.add(-calls, -tokens, -usd)
        return self.view()


class _Session(_Total):
    def __init__(self):
        super().__init__()
        self.first, self.last = float("inf"), float("-inf")
        self.by_kind = Counter()
        self.span = self.model = None
        self.times = []
        self.minute = deque()
        self.peak = 0

    def record(self, row, kind, amounts):
        self.add(*amounts)
        self.by_kind[kind] += amounts[0]
        self.model = row.get("model")
        self.span = self.span or row.get("span_s")
        stamp = row["t"]
        self.first, self.last = min(self.first, stamp), max(self.last, stamp)
        if row.get("calls"):
            return
        self.times.append(stamp)
        if self.minute and stamp < self.minute[-1]:
            # Concurrent writers can append out of order. Repair just this session.
            self.times.sort()
            self.peak = busiest(self.times)
            self.minute = deque(t for t in self.times if self.last - t < 60)
            return
        self.minute.append(stamp)
        while stamp - self.minute[0] >= 60:
            self.minute.popleft()
        self.peak = max(self.peak, len(self.minute))

    def report(self, name):
        span = self.span or self.last - self.first
        return {"session": name, **self.view(), "for": dict(self.by_kind),
                "per_call": round(self.tokens / self.calls) if self.calls else 0,
                "per_minute": round(60 * self.calls / span, 1) if span >= 30 else None,
                "busiest_minute": self.peak or None, "first": self.first, "last": self.last,
                "model": self.model}


class Reader:
    """Aggregate each new ledger entry once. A card lookup never builds the fleet report."""

    FRESH = 5.0

    def __init__(self, path: Path) -> None:
        self.tail = Tail(path)
        self._lock = threading.Lock()
        self._reset()

    def _reset(self):
        self._summary, self._at = None, 0.0
        self.total = _Total()
        self.today, self.hour, self.minute = _Window(), _Window(), _Window()
        self.about = defaultdict(_Total)
        self.sessions = defaultdict(_Session)
        self.reports = {}
        self.changed = set()

    def _more(self):
        text, anew = self.tail.more()
        if anew:
            self._reset()
        if not text:
            return
        self._summary = None
        now = time.time()
        midnight = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        dirty = set()
        for row in _rows(text):
            kind = str(row.get("for") or "other")
            amounts = (int(row.get("calls") or 1), int(row.get("tokens") or 0), row.get("usd") or 0.0)
            self.total.add(*amounts)
            self.about[kind].add(*amounts)
            stamp = row["t"]
            if stamp >= midnight:
                self.today.include(stamp, *amounts)
            if stamp >= now - HOUR:
                self.hour.include(stamp, *amounts)
            if stamp >= now - 60 and not row.get("calls"):
                self.minute.include(stamp, *amounts)
            if name := row.get("session"):
                self.sessions[name].record(row, kind, amounts)
                dirty.add(name)
                if kind == CHOICE:
                    self.changed.add(name)
        for name in dirty:
            self.reports[name] = self.sessions[name].report(name)

    def changed_choices(self) -> set[str]:
        """Single consumer: Doings only needs to revisit sessions with new calls."""
        with self._lock:
            changed, self.changed = self.changed, set()
            return changed

    def summary(self) -> dict[str, Any]:
        with self._lock:
            self._more()
            now = time.time()
            if self._summary is None:
                self._summary = {
                    "all": self.total.view(),
                    "for": {k: v.view() for k, v in sorted(self.about.items(), key=lambda kv: -kv[1].tokens)},
                    "sessions": sorted(self.reports.values(), key=lambda item: -item["last"])}
                self._at = 0
            if not self._at or now - self._at > self.FRESH:
                self._at = now
                midnight = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0,
                                                               microsecond=0).timestamp()
                self._summary = {**self._summary, "today": self.today.expire(midnight),
                                 "hour": self.hour.expire(now - HOUR), "minute": self.minute.expire(now - 60)}
            return self._summary

    def of(self, session: str) -> dict[str, Any] | None:
        with self._lock:
            self._more()
            return self.reports.get(session)


def _sum(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    calls = tokens = 0
    usd = 0.0
    for row in rows:
        calls, tokens = calls + int(row.get("calls") or 1), tokens + int(row.get("tokens") or 0)
        usd += row.get("usd") or 0.0
    return {"calls": calls, "tokens": tokens, "usd": round(usd, 6)}


def busiest(times: Iterable[float], span: float = 60.0) -> int:
    """The most calls within one minute."""
    times, most, first = sorted(times), 0, 0
    for last, at in enumerate(times):
        while at - times[first] >= span:
            first += 1
        most = max(most, last - first + 1)
    return most


def summary(rows: list[dict[str, Any]], now: float | None = None) -> dict[str, Any]:
    """Totals, what they were for, and each session, the latest first."""
    now = time.time() if now is None else now
    midnight = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    sessions: dict[str, list[dict[str, Any]]] = defaultdict(list)
    about: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        about[str(row.get("for") or "other")].append(row)
        if row.get("session"):
            sessions[row["session"]].append(row)
    out = []
    for name, own in sessions.items():
        single = [r["t"] for r in own if not r.get("calls")]
        first, last = min(r["t"] for r in own), max(r["t"] for r in own)
        span = next((r["span_s"] for r in own if r.get("span_s")), last - first)
        total = _sum(own)
        out.append({"session": name, **total, "for": dict(Counter(
            {k: _sum(r for r in own if (r.get("for") or "other") == k)["calls"]
             for k in {str(r.get("for") or "other") for r in own}})),
            "per_call": round(total["tokens"] / total["calls"]) if total["calls"] else 0,
            "per_minute": round(60 * total["calls"] / span, 1) if span >= 30 else None,
            "busiest_minute": busiest(single) or None, "first": first, "last": last,
            "model": own[-1].get("model")})
    return {
        "all": _sum(rows), "today": _sum(r for r in rows if r["t"] >= midnight),
        "hour": _sum(r for r in rows if r["t"] >= now - HOUR),
        "minute": _sum(r for r in rows if r["t"] >= now - 60 and not r.get("calls")),
        "for": {k: _sum(v) for k, v in sorted(about.items(), key=lambda kv: -_sum(kv[1])["tokens"])},
        "sessions": sorted(out, key=lambda s: -s["last"])}


def backfill(root: Path) -> int:
    """Sessions from before the ledger, from what they recorded themselves. Each once."""
    path = root / NAME
    known = {r.get("session") for r in read(path)}
    added: list[dict[str, Any]] = []
    for d in sorted(root.glob("rt_*")):
        if d.name in known or not (last := store.current_status(d)):
            continue
        spent = int((last.get("tokens") or {}).get("input") or 0)
        model = str(last.get("model") or "").split(" + ")[0]
        if not spent or "decision" not in model:
            continue
        base = {"session": d.name, "provider": "gemini-decision", "model": model, "backfilled": True}
        chosen = read(d / "situation" / "choices.jsonl")
        if not chosen:  # the soak keeps a total only
            added.append({"at": last.get("updated_at") or last["at"], **base, "for": SOAK,
                          "calls": int(last.get("turn") or 1),
                          "tokens": spent, "usd": round(spent * 1e-7, 7), "span_s": last.get("wall_s")})
            continue
        for row in chosen:
            added.append({"at": row["at"], **base, "for": CHOICE, "tokens": row.get("tokens") or 0,
                          "usd": row.get("cost_usd"), "latency_s": row.get("latency_s")})
        planned = 0
        for line in (d / "driver_io.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row.get("source") == "planner":
                planned += int((row.get("usage") or {}).get("input_tokens") or 0)
        pictures = d / "situation" / "looks.jsonl"
        left = spent - planned - sum(r.get("tokens") or 0 for r in chosen)
        if pictures.is_file() and left > 0:
            n = len(pictures.read_text(encoding="utf-8").splitlines())
            added.append({"at": chosen[-1]["at"], **base, "for": PICTURE, "calls": n, "tokens": left,
                          "usd": round(left * 1e-7, 7)})
    if added:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.writelines(json.dumps(row, separators=(",", ":")) + "\n" for row in added)
    return len(added)
