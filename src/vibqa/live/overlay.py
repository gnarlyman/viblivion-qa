"""Decision-log & telemetry compositor for standalone Twitch broadcasting.

PyAV, Pillow, and NumPy compositor producing even-dimension RGB/BGRA frames (default 1920x1080).
Reads session logs incrementally with a 2 Hz stat-cache refresh, scales non-native game frames via
a capped-thread libswscale filter graph, caches rendered panel overlays with dirty-rect 1 Hz timer
updates, and caches transition slates across PID rollovers.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from typing import Any

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from vibqa.procinfo import probe_process

REFRESH_INTERVAL_S = 0.5
TAIL_READ_BYTES = 196_608
MAX_DECISIONS = 8
HUD_MAX_DECISIONS = 6
_WIN_EPOCH_100NS = 116_444_736_000_000_000

# Oblivion-inspired dark broadcast palette.
BG_SLATE = (11, 14, 20)
BG_GAME = (6, 8, 12)
PANEL_BG = (14, 17, 23, 255)
CARD_BG = (12, 15, 22, 214)
BADGE_BG = (14, 17, 24, 232)
GOLD = (204, 164, 92, 255)
GOLD_DIM = (118, 96, 56, 255)
LINE_SUBTLE = (46, 53, 66, 255)
TEXT_BRIGHT = (236, 240, 246, 255)
TEXT_BODY = (196, 204, 216, 255)
TEXT_MUTED = (132, 142, 158, 255)
ROW_BG = (22, 27, 36, 220)
ROW_TOP_BG = (33, 39, 52, 245)
ERR_TEXT = (242, 118, 112, 255)
OK_TEXT = (120, 204, 156, 255)
WARN_TEXT = (232, 190, 98, 255)

_WINDOWS_FONTS = Path(r"C:\Windows\Fonts")
_BOLD_CANDIDATES = ("segoeuib.ttf", "arialbd.ttf", "calibrib.ttf", "DejaVuSans-Bold.ttf")
_REGULAR_CANDIDATES = ("segoeui.ttf", "arial.ttf", "calibri.ttf", "DejaVuSans.ttf")
_MONO_CANDIDATES = ("consolab.ttf", "consola.ttf", "DejaVuSansMono.ttf")
_GENERIC_WHO_PREFIXES = ("female ", "male ", "a ", "an ", "the ", "play ")
_HEX_TAIL_RE = re.compile(r"\s*[0-9A-Fa-f]{6,8}\b")


def _even(value: int, minimum: int = 2) -> int:
    return max(minimum, int(value)) & ~1


def _clean_text(value: Any, limit: int = 120) -> str:
    text = " ".join(str(value or "").split())
    if len(text) > limit:
        return text[: limit - 1].rstrip() + "…"
    return text


def _short_time(value: Any) -> str:
    if not isinstance(value, str) or not value:
        return "--:--:--"
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.astimezone().strftime("%H:%M:%S")
    except ValueError:
        m = re.search(r"(\d{2}:\d{2}:\d{2})", value)
        return m.group(1) if m else "--:--:--"


def _fmt_uptime(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    return f"{minutes}m {secs:02d}s"


def _timer_labels(snap: OverlaySnapshot) -> tuple[str, str]:
    played = f"Played {_fmt_uptime(snap.uptime_s)}" if snap.uptime_s > 0 else ""
    engine = f"Engine {_fmt_uptime(snap.engine_uptime_s)}" if snap.engine_uptime_s > 0 else ""
    return played, engine


def _fmt_alignment(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    return " ".join(part.capitalize() for part in raw.replace("-", "_").split("_") if part)


def _format_action(action: Any) -> str:
    if not isinstance(action, dict):
        return _clean_text(action, 36)
    verb = str(action.get("type") or action.get("kind") or "act").replace("_", " ")
    for key in ("query", "topic", "item", "spell", "option", "dir", "ref"):
        val = action.get(key)
        if val is not None and val != "":
            label = str(val)
            if key == "ref":
                label = label[-6:] if len(label) > 6 else label
            return _clean_text(f"{verb} {label}", 34)
    return _clean_text(verb, 34)


def _load_font(candidates: tuple[str, ...], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in candidates:
        path = _WINDOWS_FONTS / name
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size)
            except OSError:
                continue
    return ImageFont.load_default()


class _FontSet:
    def __init__(self, scale: float) -> None:
        s = max(0.6, min(2.0, scale))
        self.title = _load_font(_BOLD_CANDIDATES, max(16, round(26 * s)))
        self.subtitle = _load_font(_REGULAR_CANDIDATES, max(12, round(15 * s)))
        self.section = _load_font(_BOLD_CANDIDATES, max(10, round(12 * s)))
        self.body = _load_font(_REGULAR_CANDIDATES, max(11, round(14 * s)))
        self.body_bold = _load_font(_BOLD_CANDIDATES, max(11, round(14 * s)))
        self.small = _load_font(_REGULAR_CANDIDATES, max(10, round(12 * s)))
        self.mono = _load_font(_MONO_CANDIDATES, max(10, round(12 * s)))
        self.slate_title = _load_font(_BOLD_CANDIDATES, max(22, round(40 * s)))
        self.slate_sub = _load_font(_REGULAR_CANDIDATES, max(14, round(22 * s)))
        self.badge = _load_font(_BOLD_CANDIDATES, max(16, round(24 * s)))


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int, max_lines: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for word in words[1:]:
        cand = f"{cur} {word}"
        if draw.textlength(cand, font=font) <= max_width:
            cur = cand
        else:
            lines.append(cur)
            if len(lines) >= max_lines:
                break
            cur = word
    else:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    if len(lines) == max_lines and len(" ".join(lines)) < len(" ".join(words)):
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > max_width:
            last = last[:-1].rstrip()
        lines[-1] = (last or lines[-1][:1]) + "…"
    return lines


@dataclass(frozen=True, slots=True)
class DecisionEntry:
    timestamp: str
    action: str
    metric: str = ""
    detail: str = ""
    outcome: str = ""
    is_error: bool = False
    turn: int | None = None

    def key(self) -> tuple[Any, ...]:
        return (self.timestamp, self.action, self.metric, self.detail, self.outcome, self.is_error)


@dataclass(frozen=True, slots=True)
class OverlaySnapshot:
    career: str = ""
    session_id: str = ""
    character_name: str = ""
    race_class: str = ""
    level: int | None = None
    alignment: str = ""
    build_id: int | str | None = None
    uptime_s: float = 0.0
    engine_uptime_s: float = 0.0
    active_quest: str = ""
    location: str = ""
    gold: int | None = None
    hp: float | None = None
    max_hp: float | None = None
    plan_goal: str = ""
    plan_step: str = ""
    plan_strategy: str = ""
    decisions: tuple[DecisionEntry, ...] = ()
    state: str = ""

    def static_key(self) -> tuple[Any, ...]:
        """Cache key for all layout/content fields except the 1 Hz timer values."""
        return (
            self.career,
            self.session_id,
            self.character_name,
            self.race_class,
            self.level,
            self.alignment,
            self.build_id,
            self.uptime_s > 0,
            self.engine_uptime_s > 0,
            self.active_quest,
            self.location,
            self.gold,
            round(self.hp) if isinstance(self.hp, (int, float)) else None,
            round(self.max_hp) if isinstance(self.max_hp, (int, float)) else None,
            self.plan_goal,
            self.plan_step,
            self.plan_strategy,
            self.state,
            tuple(d.key() for d in self.decisions),
        )

    def timer_key(self) -> tuple[int, int]:
        return (int(self.uptime_s), int(self.engine_uptime_s))

    def display_key(self) -> tuple[Any, ...]:
        return (
            self.career,
            self.session_id,
            self.character_name,
            self.race_class,
            self.level,
            self.alignment,
            self.build_id,
            int(self.uptime_s),
            int(self.engine_uptime_s),
            self.active_quest,
            self.location,
            self.gold,
            round(self.hp) if isinstance(self.hp, (int, float)) else None,
            round(self.max_hp) if isinstance(self.max_hp, (int, float)) else None,
            self.plan_goal,
            self.plan_step,
            self.plan_strategy,
            self.state,
            tuple(d.key() for d in self.decisions),
        )


def _stat_sig(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def _read_tail_lines(path: Path, max_bytes: int = TAIL_READ_BYTES) -> list[str]:
    try:
        with path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            start = max(0, size - max_bytes)
            fh.seek(start)
            chunk = fh.read()
    except OSError:
        return []
    text = chunk.decode("utf-8", errors="replace")
    lines = text.splitlines()
    if start > 0 and lines:
        lines = lines[1:]
    return lines


def _parse_jsonl_tail(lines: list[str], limit: int = 24) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in reversed(lines):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            rows.append(obj)
            if len(rows) >= limit:
                break
    rows.reverse()
    return rows


def _extract_who(who: str) -> tuple[str, str]:
    text = " ".join(str(who or "").split())
    if not text:
        return "", ""
    parts = [p.strip() for p in text.split(",") if p.strip()]
    head = parts[0]
    low = head.lower()
    if not any(low.startswith(prefix) for prefix in _GENERIC_WHO_PREFIXES) and len(head) <= 28:
        rest = parts[1].split(".")[0].strip() if len(parts) > 1 else ""
        return head, _clean_text(rest, 48)
    return "", _clean_text(head.split(".")[0].strip(), 48)


def _extract_level(*docs: dict[str, Any]) -> int | None:
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        for candidate in (
            doc.get("level"),
            (doc.get("advancement") or {}).get("level") if isinstance(doc.get("advancement"), dict) else None,
            (doc.get("stats") or {}).get("level") if isinstance(doc.get("stats"), dict) else None,
        ):
            if isinstance(candidate, int) and not isinstance(candidate, bool) and candidate > 0:
                return candidate
    return None


@lru_cache(maxsize=4)
def _saved_level(path: Path, signature: tuple[int, int], seed_hash: str | None) -> int | None:
    """Cache only the level, not an ever-growing history of checkpoint documents."""
    try:
        node = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None
    if not isinstance(node, dict) or node.get("node_id") != path.parent.name:
        return None
    if seed_hash is not None and node.get("save_sha256") != seed_hash:
        return None
    return _extract_level(node)


def _checkpoint_level(root: Path, session: str, status: dict, manifest: dict) -> int | None:
    # Before the first save the checkpoint may be the previous session's pinned seed.
    nid = status.get("checkpoint_id") or manifest.get("from_node")
    if not isinstance(nid, str):
        return None
    match = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9_.-]{0,79})_t[0-9]{5,12}", nid)
    if not match:
        return None
    seed_hash = None
    if match[1] != session:
        seed_hash = manifest.get("seed_save_sha256")
        if nid != manifest.get("from_node") or not isinstance(seed_hash, str) or not seed_hash:
            return None
    path = root / "ai_sessions" / "_nodes" / nid / "node.json"
    signature = _stat_sig(path)
    return _saved_level(path, signature, seed_hash) if signature else None


def _extract_hp(*docs: dict[str, Any]) -> tuple[float | None, float | None]:
    hp: float | None = None
    max_hp: float | None = None
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        if hp is None and isinstance(doc.get("hp"), (int, float)) and not isinstance(doc.get("hp"), bool):
            hp = float(doc["hp"])
        if (
            max_hp is None
            and isinstance(doc.get("max_hp"), (int, float))
            and not isinstance(doc.get("max_hp"), bool)
        ):
            max_hp = float(doc["max_hp"])
        if hp is not None and max_hp is not None:
            break
    return hp, max_hp


def _extract_quest_from_goals(status: dict[str, Any]) -> str:
    plan = status.get("plan")
    if not isinstance(plan, dict):
        return ""
    goals = plan.get("goals")
    if not isinstance(goals, list):
        return ""
    for item in goals:
        if isinstance(item, dict) and item.get("id") == "quests" and item.get("horizon") == "now":
            text = str(item.get("goal") or "").strip()
            for prefix in ("Under way:", "Active:", "Quest:"):
                if text.lower().startswith(prefix.lower()):
                    text = text[len(prefix):].strip()
            return _clean_text(text, 70)
    for item in goals:
        if isinstance(item, dict) and item.get("state") == "open":
            return _clean_text(item.get("goal") or "", 70)
    return ""


def _extract_health_from_goals(status: dict[str, Any]) -> float | None:
    plan = status.get("plan")
    if not isinstance(plan, dict):
        return None
    for item in plan.get("goals") or ():
        if isinstance(item, dict) and item.get("id") == "health":
            val = item.get("have")
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                return float(val)
    return None


def _metric_from_row(row: dict[str, Any]) -> str:
    parts: list[str] = []
    tier = row.get("tier")
    if tier is not None and str(tier).strip():
        parts.append(str(tier).strip().upper()[:8])
    p_win = row.get("p_win")
    if isinstance(p_win, (int, float)) and not isinstance(p_win, bool):
        pct = p_win * 100 if 0.0 <= p_win <= 1.0 else p_win
        parts.append(f"p={pct:.0f}%")
    sure = row.get("sure")
    if not parts and isinstance(sure, (int, float)) and not isinstance(sure, bool):
        pct = sure * 100 if 0.0 <= sure <= 1.0 else sure
        parts.append(f"{pct:.0f}%")
    return " ".join(parts)


class DecisionFeed:
    """Stat-cached incremental reader over an AI play session and its career directory."""

    def __init__(self, artifacts_root: Path, refresh_interval_s: float = REFRESH_INTERVAL_S) -> None:
        self.root = Path(artifacts_root)
        self.refresh_interval_s = max(0.05, float(refresh_interval_s))
        self._last_poll = -1e9
        self._career = ""
        self._session_id = ""
        self._session_dir: Path | None = None
        self._file_sigs: dict[Path, tuple[int, int]] = {}
        self._file_data: dict[Path, Any] = {}
        self._engine_start_cache: tuple[int, int | None, float] | None = None
        self._last_game_pid: int | None = None
        self._snapshot = OverlaySnapshot()

    def _reset_session_cache(self, session_dir: Path | None) -> None:
        if session_dir == self._session_dir:
            return
        self._session_dir = session_dir
        self._file_sigs = {k: v for k, v in self._file_sigs.items() if "_careers" in k.parts}
        self._file_data = {k: v for k, v in self._file_data.items() if "_careers" in k.parts}

    def _cached_json(self, path: Path) -> dict[str, Any]:
        sig = _stat_sig(path)
        if sig is None:
            self._file_sigs.pop(path, None)
            self._file_data.pop(path, None)
            return {}
        if self._file_sigs.get(path) == sig:
            return self._file_data.get(path) or {}
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return self._file_data.get(path) or {}
        data = obj if isinstance(obj, dict) else {}
        self._file_sigs[path] = sig
        self._file_data[path] = data
        return data

    def _cached_jsonl_tail(self, path: Path, limit: int = 24) -> list[dict[str, Any]]:
        sig = _stat_sig(path)
        if sig is None:
            self._file_sigs.pop(path, None)
            self._file_data.pop(path, None)
            return []
        if self._file_sigs.get(path) == sig:
            return self._file_data.get(path) or []
        rows = _parse_jsonl_tail(_read_tail_lines(path), limit=limit)
        self._file_sigs[path] = sig
        self._file_data[path] = rows
        return rows

    def _cached_career(self, career_name: str) -> dict[str, Any]:
        if not career_name:
            return {}
        path = self.root / "ai_sessions" / "_careers" / career_name / "career.jsonl"
        sig = _stat_sig(path)
        if sig is None:
            return {}
        if self._file_sigs.get(path) == sig:
            return self._file_data.get(path) or {}
        lines = _read_tail_lines(path, max_bytes=262_144)
        for line in reversed(lines):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict):
                self._file_sigs[path] = sig
                self._file_data[path] = obj
                return obj
        return self._file_data.get(path) or {}

    def poll(
        self,
        career: str,
        session_dir: Path | None,
        *,
        force: bool = False,
        now: float | None = None,
        game_pid: int | None = None,
        wall_now: float | None = None,
    ) -> OverlaySnapshot:
        ts = time.monotonic() if now is None else now
        pid_changed = game_pid is not None and game_pid != self._last_game_pid
        changed_target = career != self._career or session_dir != self._session_dir or pid_changed
        if not force and not changed_target and ts - self._last_poll < self.refresh_interval_s:
            return self._snapshot
        self._last_poll = ts
        self._career = career
        self._last_game_pid = game_pid
        self._reset_session_cache(session_dir)
        self._session_id = session_dir.name if session_dir is not None else ""
        wall_ts = time.time() if wall_now is None else float(wall_now)
        self._snapshot = self._build(career, session_dir, live_pid=game_pid, wall_ts=wall_ts)
        return self._snapshot

    def _engine_uptime_s(
        self,
        game_doc: dict[str, Any],
        status: dict[str, Any],
        live_pid: int | None,
        wall_ts: float,
    ) -> float:
        pid = next(
            (
                cand
                for cand in (live_pid, status.get("game_pid"), game_doc.get("pid"))
                if isinstance(cand, int) and not isinstance(cand, bool) and cand > 0
            ),
            None,
        )
        if pid is None:
            return 0.0
        proc_state, born = probe_process(pid)
        if proc_state != "alive":
            return 0.0
        start_ts: float | None = None
        cached = self._engine_start_cache
        if cached is not None and born is not None and cached[0] == pid and cached[1] == born:
            start_ts = cached[2]
        else:
            since_raw = game_doc.get("since")
            doc_born = game_doc.get("born")
            if (
                game_doc.get("pid") == pid
                and isinstance(since_raw, str)
                and since_raw.strip()
                and (not doc_born or born is None or doc_born == born)
            ):
                try:
                    start_ts = datetime.fromisoformat(since_raw.replace("Z", "+00:00")).timestamp()
                except ValueError:
                    start_ts = None
            if (
                start_ts is None
                and sys.platform == "win32"
                and isinstance(born, int)
                and born > _WIN_EPOCH_100NS
            ):
                start_ts = (born - _WIN_EPOCH_100NS) / 10_000_000.0
            if start_ts is not None:
                self._engine_start_cache = (pid, born, start_ts)
        if start_ts is None:
            return 0.0
        return max(0.0, wall_ts - start_ts)

    def _build(
        self,
        career_name: str,
        session_dir: Path | None,
        *,
        live_pid: int | None = None,
        wall_ts: float | None = None,
    ) -> OverlaySnapshot:
        career_doc = self._cached_career(career_name)
        game_doc = (
            self._cached_json(self.root / "ai_sessions" / "_careers" / career_name / "game.json")
            if career_name
            else {}
        )
        status = self._cached_json(session_dir / "status.json") if session_dir else {}
        manifest = self._cached_json(session_dir / "manifest.json") if session_dir else {}
        events = self._cached_jsonl_tail(session_dir / "events.jsonl", limit=24) if session_dir else []
        plans = (
            self._cached_jsonl_tail(session_dir / "situation" / "plans.jsonl", limit=4) if session_dir else []
        )
        choices = (
            self._cached_jsonl_tail(session_dir / "situation" / "choices.jsonl", limit=16)
            if session_dir
            else []
        )
        turns_tail = self._cached_jsonl_tail(session_dir / "turns.tail.jsonl", limit=8) if session_dir else []

        latest_plan_row = plans[-1] if plans else {}
        plan_obj = latest_plan_row.get("plan") if isinstance(latest_plan_row.get("plan"), dict) else {}
        who_name, who_desc = _extract_who(str(plan_obj.get("who") or ""))

        char_name = (
            str(status.get("character_name") or status.get("character") or "").strip()
            or who_name
            or str(career_doc.get("character") or "").replace("_", " ").title()
            or career_name
        )
        race_class = who_desc
        if not race_class:
            arch = str((manifest.get("options") or {}).get("archetype") or "")
            if arch:
                race_class = _clean_text(arch.split(".")[0].split(",")[0], 44)
            elif career_doc.get("character"):
                race_class = str(career_doc["character"]).replace("_", " ").title()

        alignment = _fmt_alignment(
            str(
                status.get("alignment")
                or career_doc.get("alignment")
                or (manifest.get("options") or {}).get("alignment")
                or ""
            )
        )
        build_id = (
            (manifest.get("build") or {}).get("id")
            or game_doc.get("build")
            or career_doc.get("build_id")
            or status.get("build_id")
        )

        last_ev = events[-1] if events else {}
        last_obs = last_ev.get("model_obs") if isinstance(last_ev.get("model_obs"), dict) else {}
        last_turn_after = (
            turns_tail[-1].get("after")
            if turns_tail and isinstance(turns_tail[-1].get("after"), dict)
            else {}
        )
        # A career loss records the level at that encounter, possibly many sessions ago.
        level = _extract_level(status, last_turn_after, last_obs)
        if level is None and session_dir is not None:
            level = _checkpoint_level(self.root, session_dir.name, status, manifest)
        if level is None:
            level = _extract_level(last_obs.get("last_checkpoint"))

        hp, max_hp = _extract_hp(status, last_ev, last_obs, last_turn_after)
        if hp is None:
            hp = _extract_health_from_goals(status)

        gold_raw = status.get("gold")
        gold = (
            int(gold_raw)
            if isinstance(gold_raw, (int, float)) and not isinstance(gold_raw, bool)
            else None
        )

        active_quest = (
            _extract_quest_from_goals(status)
            or _clean_text(plan_obj.get("quest") or "", 70)
            or _clean_text(str(status.get("goal") or "").replace("_", " ").title(), 50)
        )
        location = _clean_text(
            status.get("location")
            or status.get("cell_name")
            or status.get("place")
            or last_obs.get("cell_name")
            or last_obs.get("place")
            or last_turn_after.get("cell_name")
            or last_turn_after.get("place")
            or "",
            52,
        )

        plan_goal = _clean_text(plan_obj.get("quest") or plan_obj.get("goal") or "", 58)
        steps = plan_obj.get("steps") if isinstance(plan_obj.get("steps"), list) else []
        plan_step = ""
        if steps and isinstance(steps[0], dict):
            step_why = str(steps[0].get("why") or "").strip()
            step_act = _format_action(steps[0].get("action"))
            plan_step = _clean_text(f"{step_act}: {step_why}" if step_why else step_act, 120)
        plan_strategy = _clean_text(plan_obj.get("strategy") or "", 140)

        wall_raw = status.get("wall_s")
        uptime_s = float(wall_raw or 0.0) if isinstance(wall_raw, (int, float)) else 0.0
        for row in career_doc.get("sessions") or ():
            if (
                isinstance(row, dict)
                and row.get("session") != status.get("session_id")
                and isinstance(row.get("wall_s"), (int, float))
            ):
                uptime_s += float(row["wall_s"])

        engine_uptime_s = self._engine_uptime_s(
            game_doc, status, live_pid, time.time() if wall_ts is None else wall_ts
        )

        decisions = self._merge_decisions(choices, events)
        return OverlaySnapshot(
            career=career_name,
            session_id=str(status.get("session_id") or (session_dir.name if session_dir else "")),
            character_name=_clean_text(char_name, 30),
            race_class=race_class,
            level=level,
            alignment=alignment,
            build_id=build_id,
            uptime_s=uptime_s,
            engine_uptime_s=engine_uptime_s,
            active_quest=active_quest,
            location=location,
            gold=gold,
            hp=hp,
            max_hp=max_hp,
            plan_goal=plan_goal,
            plan_step=plan_step,
            plan_strategy=plan_strategy,
            decisions=decisions,
            state=str(status.get("state") or ""),
        )

    @staticmethod
    def _merge_decisions(
        choices: list[dict[str, Any]], events: list[dict[str, Any]]
    ) -> tuple[DecisionEntry, ...]:
        events_by_turn: dict[int, dict[str, Any]] = {}
        for ev in events:
            t = ev.get("model_turn")
            if isinstance(t, int) and not isinstance(t, bool):
                events_by_turn[t] = ev

        out: list[DecisionEntry] = []
        if choices:
            for row in choices[-MAX_DECISIONS:]:
                turn = row.get("turn") if isinstance(row.get("turn"), int) else None
                ev = events_by_turn.get(turn) if turn is not None else None
                err = str(row.get("error") or "").strip()
                outcome = _clean_text(err or (ev.get("outcome") if ev else "") or "", 24)
                detail = _clean_text(
                    row.get("text")
                    or (ev.get("why") if ev else "")
                    or row.get("chosen")
                    or "",
                    88,
                )
                detail = _HEX_TAIL_RE.sub("", detail).strip()
                out.append(
                    DecisionEntry(
                        timestamp=_short_time(row.get("at") or (ev.get("at") if ev else "")),
                        action=_format_action(row.get("action") or (ev.get("action") if ev else {})),
                        metric=_metric_from_row(row),
                        detail=detail,
                        outcome=outcome,
                        is_error=bool(err) or outcome.lower() in ("error", "failed", "blocked", "dead"),
                        turn=turn,
                    )
                )
        else:
            for ev in events[-MAX_DECISIONS:]:
                turn = ev.get("model_turn") if isinstance(ev.get("model_turn"), int) else None
                outcome = _clean_text(ev.get("outcome") or "", 24)
                detail = _clean_text(ev.get("why") or ev.get("note") or "", 88)
                out.append(
                    DecisionEntry(
                        timestamp=_short_time(ev.get("at")),
                        action=_format_action(ev.get("action")),
                        metric=_metric_from_row(ev),
                        detail=detail,
                        outcome=outcome,
                        is_error=outcome.lower() in ("error", "failed", "blocked", "dead"),
                        turn=turn,
                    )
                )
        out.reverse()  # newest first for instant glanceability
        return tuple(out[:MAX_DECISIONS])


BG_GAME_BGRA = (BG_GAME[2], BG_GAME[1], BG_GAME[0], 255)
BG_SLATE_BGRA = (BG_SLATE[2], BG_SLATE[1], BG_SLATE[0], 255)
_SCALE_THREADS = 2


class _FrameScaler:
    """Persistent capped-thread libswscale filter graph for fast bilinear scaling."""

    def __init__(self, threads: int = _SCALE_THREADS) -> None:
        self._threads = max(1, int(threads))
        self._key: tuple[int, int, str, int, int, str] | None = None
        self._graph: Any = None
        self._src: Any = None
        self._sink: Any = None
        self._pts = 0

    def scale(
        self,
        pixels: np.ndarray,
        in_fmt: str,
        out_w: int,
        out_h: int,
        out_fmt: str | None = None,
    ) -> np.ndarray:
        sh, sw = pixels.shape[:2]
        dst_fmt = out_fmt or in_fmt
        key = (sw, sh, in_fmt, out_w, out_h, dst_fmt)
        if self._key != key:
            graph = av.filter.Graph()
            src = graph.add_buffer(width=sw, height=sh, format=in_fmt, time_base=Fraction(1, 30))
            sc = graph.add(
                "scale",
                f"w={out_w}:h={out_h}:flags=bilinear:threads={self._threads}",
            )
            fmt = graph.add("format", dst_fmt)
            sink = graph.add("buffersink")
            src.link_to(sc)
            sc.link_to(fmt)
            fmt.link_to(sink)
            graph.configure()
            self._key = key
            self._graph, self._src, self._sink = graph, src, sink
            self._pts = 0
        arr = np.ascontiguousarray(pixels, dtype=np.uint8)
        frame = av.VideoFrame.from_numpy_buffer(arr, format=in_fmt)
        frame.pts = self._pts
        self._pts += 1
        self._src.push(frame)
        out = self._sink.pull()
        return out.to_ndarray()


def _fit_rgb(
    src: np.ndarray, dst_w: int, dst_h: int, scaler: _FrameScaler | None = None
) -> np.ndarray:
    """Scale and letterbox an RGB uint8 array into `(dst_h, dst_w, 3)` preserving aspect ratio."""
    sh, sw = src.shape[:2]
    if sw == dst_w and sh == dst_h:
        return np.ascontiguousarray(src[:, :, :3], dtype=np.uint8)
    scale = min(dst_w / max(1, sw), dst_h / max(1, sh))
    nw = max(1, min(dst_w, round(sw * scale)))
    nh = max(1, min(dst_h, round(sh * scale)))
    resized = (scaler or _FrameScaler()).scale(src[:, :, :3], "rgb24", nw, nh, "rgb24")
    if nw == dst_w and nh == dst_h:
        return np.ascontiguousarray(resized)
    canvas = np.empty((dst_h, dst_w, 3), dtype=np.uint8)
    canvas[:] = BG_GAME
    oy = (dst_h - nh) // 2
    ox = (dst_w - nw) // 2
    canvas[oy : oy + nh, ox : ox + nw] = resized
    return canvas


def _fit_bgra_into(
    src: np.ndarray, dst: np.ndarray, scaler: _FrameScaler | None = None
) -> None:
    """Scale/letterbox a BGRA `(sh, sw, 4)` array directly into pre-allocated `dst` `(dst_h, dst_w, 4)`."""
    dst_h, dst_w = dst.shape[:2]
    sh, sw = src.shape[:2]
    if sw == dst_w and sh == dst_h and src.shape[2] == 4:
        np.copyto(dst, src)
        return
    scale = min(dst_w / max(1, sw), dst_h / max(1, sh))
    nw = max(1, min(dst_w, round(sw * scale)))
    nh = max(1, min(dst_h, round(sh * scale)))
    in_fmt = "bgra" if src.shape[2] == 4 else "rgb24"
    in_pix = src if src.shape[2] == 4 else src[:, :, :3]
    resized = (scaler or _FrameScaler()).scale(in_pix, in_fmt, nw, nh, "bgra")
    if nw == dst_w and nh == dst_h:
        np.copyto(dst, resized)
        return
    oy = (dst_h - nh) // 2
    ox = (dst_w - nw) // 2
    if oy > 0:
        dst[:oy, :] = BG_GAME_BGRA
        dst[oy + nh :, :] = BG_GAME_BGRA
    if ox > 0:
        dst[oy : oy + nh, :ox] = BG_GAME_BGRA
        dst[oy : oy + nh, ox + nw :] = BG_GAME_BGRA
    np.copyto(dst[oy : oy + nh, ox : ox + nw], resized)


def _rgb_to_bgra(rgb: np.ndarray) -> np.ndarray:
    """Convert contiguous `(H, W, 3)` RGB uint8 to `(H, W, 4)` BGRA uint8."""
    h, w = rgb.shape[:2]
    out = np.empty((h, w, 4), dtype=np.uint8)
    out[:, :, 0] = rgb[:, :, 2]
    out[:, :, 1] = rgb[:, :, 1]
    out[:, :, 2] = rgb[:, :, 0]
    out[:, :, 3] = 255
    return out


def _rgba_to_premul_bgra(rgba: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pre-compute `(premul_bgr_u16, inv_alpha_u16)` for fast ROI alpha blending onto BGRA."""
    alpha = rgba[:, :, 3:4].astype(np.uint16)
    bgr = rgba[:, :, 2::-1].astype(np.uint16)
    premul = bgr * alpha + 127
    inv_alpha = (255 - alpha).astype(np.uint16)
    return np.ascontiguousarray(premul), np.ascontiguousarray(inv_alpha)


def _blend_premul_bgra(
    dst_bgra: np.ndarray,
    premul_bgr: np.ndarray,
    inv_alpha: np.ndarray,
    x: int = 0,
    y: int = 0,
) -> None:
    """In-place blend of pre-multiplied BGR overlay onto a BGRA uint8 canvas."""
    oh, ow = premul_bgr.shape[:2]
    dh, dw = dst_bgra.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dw, x + ow), min(dh, y + oh)
    if x1 <= x0 or y1 <= y0:
        return
    sx0, sy0 = x0 - x, y0 - y
    sx1, sy1 = x1 - x, y1 - y
    roi = dst_bgra[y0:y1, x0:x1, :3]
    blended = (
        premul_bgr[sy0:sy1, sx0:sx1] + roi.astype(np.uint16) * inv_alpha[sy0:sy1, sx0:sx1]
    ) // 255
    roi[:] = blended.astype(np.uint8)


def _alpha_blend(dst: np.ndarray, rgba: np.ndarray, x: int = 0, y: int = 0) -> None:
    """In-place vectorized blend of an RGBA uint8 overlay onto an RGB uint8 canvas."""
    oh, ow = rgba.shape[:2]
    dh, dw = dst.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dw, x + ow), min(dh, y + oh)
    if x1 <= x0 or y1 <= y0:
        return
    src = rgba[y0 - y : y1 - y, x0 - x : x1 - x]
    alpha = src[:, :, 3:4].astype(np.uint16)
    region = dst[y0:y1, x0:x1].astype(np.uint16)
    blended = (src[:, :, :3].astype(np.uint16) * alpha + region * (255 - alpha) + 127) // 255
    dst[y0:y1, x0:x1] = blended.astype(np.uint8)


class OverlayCompositor:
    """Composites game video frames, decision-log sidebar/HUD cards, and holding slates."""

    def __init__(
        self,
        *,
        canvas_width: int = 1920,
        canvas_height: int = 1080,
        game_width: int = 1440,
        game_height: int = 1080,
        overlay_enabled: bool = True,
        overlay_layout: str = "sidebar",
    ) -> None:
        self.canvas_width = _even(canvas_width, 320)
        self.canvas_height = _even(canvas_height, 240)
        self.game_width = _even(game_width, 320)
        self.game_height = _even(game_height, 240)
        self.overlay_enabled = bool(overlay_enabled)
        self.overlay_layout = overlay_layout if overlay_layout in ("sidebar", "hud") else "sidebar"
        self._scaler = _FrameScaler()
        self._fonts = _FontSet(self.canvas_height / 1080.0)
        self._sidebar_static: tuple[Any, np.ndarray, int, int] | None = None
        self._sidebar_cache: tuple[Any, np.ndarray] | None = None
        self._sidebar_bgra_cache: tuple[Any, np.ndarray] | None = None
        self._hud_static: tuple[Any, np.ndarray, int, int, int, int] | None = None
        self._hud_cache: tuple[Any, np.ndarray, int, int] | None = None
        self._hud_premul_cache: tuple[Any, np.ndarray, np.ndarray, int, int] | None = None
        self._slate_cache: tuple[Any, np.ndarray] | None = None
        self._slate_bgra_cache: tuple[Any, np.ndarray] | None = None
        self._trans_dim_cache: tuple[Any, np.ndarray] | None = None
        self._trans_badge_cache: tuple[Any, np.ndarray] | None = None
        self._trans_badge_premul_cache: tuple[Any, np.ndarray, np.ndarray] | None = None
        self._trans_slate_cache: tuple[Any, np.ndarray] | None = None

    def update_config(
        self,
        *,
        overlay_enabled: bool | None = None,
        overlay_layout: str | None = None,
    ) -> None:
        changed = False
        if overlay_enabled is not None and bool(overlay_enabled) != self.overlay_enabled:
            self.overlay_enabled = bool(overlay_enabled)
            changed = True
        if overlay_layout in ("sidebar", "hud") and overlay_layout != self.overlay_layout:
            self.overlay_layout = overlay_layout
            changed = True
        if changed:
            self._sidebar_static = None
            self._sidebar_cache = None
            self._sidebar_bgra_cache = None
            self._hud_static = None
            self._hud_cache = None
            self._hud_premul_cache = None
            self._slate_cache = None
            self._slate_bgra_cache = None
            self._trans_dim_cache = None
            self._trans_slate_cache = None

    def _sidebar_dims(self) -> tuple[int, int]:
        desired_game_w = min(self.game_width, self.canvas_width - 320)
        desired_game_w = max(self.canvas_width // 2, desired_game_w) & ~1
        sidebar_w = self.canvas_width - desired_game_w
        return desired_game_w, sidebar_w

    def sidebar_bgra(self, snap: OverlaySnapshot | None = None) -> tuple[Any, np.ndarray]:
        """Return `(cache_key, (H, side_w, 4) BGRA)` sidebar panel with 1 Hz dirty-rect updates."""
        _, side_w = self._sidebar_dims()
        s = snap or OverlaySnapshot()
        key = (side_w, self.canvas_height, s.display_key())
        if self._sidebar_bgra_cache and self._sidebar_bgra_cache[0] == key:
            return key, self._sidebar_bgra_cache[1]
        rgb = self._sidebar_rgb(side_w, s)
        bgra = _rgb_to_bgra(rgb)
        self._sidebar_bgra_cache = (key, bgra)
        return key, bgra

    def hud_premul_bgra(
        self, snap: OverlaySnapshot | None = None
    ) -> tuple[Any, np.ndarray, np.ndarray, int, int]:
        """Return `(cache_key, premul_bgr_u16, inv_alpha_u16, x, y)` for fast BGRA HUD blending."""
        s = snap or OverlaySnapshot()
        card_w = min(460, max(340, round(self.canvas_width * 0.25)))
        key = (card_w, s.display_key())
        if self._hud_premul_cache and self._hud_premul_cache[0] == key:
            return self._hud_premul_cache
        rgba, x, y = self._hud_card_rgba(s)
        premul, inv_alpha = _rgba_to_premul_bgra(rgba)
        entry = (key, premul, inv_alpha, x, y)
        self._hud_premul_cache = entry
        return entry

    def compose_bgra_into(
        self,
        dst_bgra: np.ndarray,
        game_pixels: np.ndarray | None,
        snapshot: OverlaySnapshot | None = None,
        *,
        sidebar_bgra: np.ndarray | None = None,
        hud_premul: tuple[np.ndarray, np.ndarray, int, int] | None = None,
    ) -> None:
        """Composite `game_pixels` (BGRA or RGB) directly into pre-allocated `(H, W, 4)` BGRA canvas."""
        snap = snapshot or OverlaySnapshot()
        if not self.overlay_enabled:
            if game_pixels is None:
                dst_bgra[:] = BG_SLATE_BGRA
                return
            _fit_bgra_into(game_pixels, dst_bgra, self._scaler)
            return

        if self.overlay_layout == "sidebar":
            left_w, _ = self._sidebar_dims()
            if game_pixels is not None:
                _fit_bgra_into(game_pixels, dst_bgra[:, :left_w], self._scaler)
            else:
                dst_bgra[:, :left_w] = BG_SLATE_BGRA
            panel = sidebar_bgra if sidebar_bgra is not None else self.sidebar_bgra(snap)[1]
            np.copyto(dst_bgra[:, left_w:], panel)
            return

        # "hud" layout: full-canvas game frame with translucent corner card.
        if game_pixels is not None:
            _fit_bgra_into(game_pixels, dst_bgra, self._scaler)
        else:
            dst_bgra[:] = BG_SLATE_BGRA
        if hud_premul is not None:
            premul, inv_alpha, x, y = hud_premul
        else:
            _, premul, inv_alpha, x, y = self.hud_premul_bgra(snap)
        _blend_premul_bgra(dst_bgra, premul, inv_alpha, x, y)

    def render_slate_bgra_into(
        self,
        dst_bgra: np.ndarray,
        message: str,
        subtext: str = "",
        snapshot: OverlaySnapshot | None = None,
        last_game_frame: np.ndarray | None = None,
        *,
        sidebar_bgra: np.ndarray | None = None,
        hud_premul: tuple[np.ndarray, np.ndarray, int, int] | None = None,
    ) -> None:
        """Render holding or transition slate directly into `(H, W, 4)` BGRA canvas, fully cached."""
        snap = snapshot or OverlaySnapshot()
        if last_game_frame is not None:
            target_w = (
                self._sidebar_dims()[0]
                if self.overlay_enabled and self.overlay_layout == "sidebar"
                else self.canvas_width
            )
            dim_key = (
                "bgra",
                id(last_game_frame),
                last_game_frame.shape,
                target_w,
                self.canvas_height,
                message,
                subtext,
            )
            if self._trans_dim_cache and self._trans_dim_cache[0] == dim_key:
                dimmed_region = self._trans_dim_cache[1]
            else:
                region = np.empty((self.canvas_height, target_w, 4), dtype=np.uint8)
                _fit_bgra_into(last_game_frame, region, self._scaler)
                region[:, :, :3] = (region[:, :, :3].astype(np.uint16) * 82 // 255).astype(np.uint8)
                region[:, :, 3] = 255
                premul, inv_a = self._transition_badge_premul(target_w, self.canvas_height, message, subtext)
                bx = (target_w - premul.shape[1]) // 2
                by = (self.canvas_height - premul.shape[0]) // 2
                _blend_premul_bgra(region, premul, inv_a, bx, by)
                self._trans_dim_cache = (dim_key, region)
                dimmed_region = region
            np.copyto(dst_bgra[:, :target_w], dimmed_region)
            if self.overlay_enabled and self.overlay_layout == "sidebar":
                panel = sidebar_bgra if sidebar_bgra is not None else self.sidebar_bgra(snap)[1]
                np.copyto(dst_bgra[:, target_w:], panel)
            elif self.overlay_enabled:
                if hud_premul is not None:
                    premul, inv_alpha, x, y = hud_premul
                else:
                    _, premul, inv_alpha, x, y = self.hud_premul_bgra(snap)
                _blend_premul_bgra(dst_bgra, premul, inv_alpha, x, y)
            return

        key = (
            "cold_bgra",
            self.canvas_width,
            self.canvas_height,
            self.overlay_enabled,
            self.overlay_layout,
            message,
            subtext,
            snap.display_key(),
        )
        if self._slate_bgra_cache and self._slate_bgra_cache[0] == key:
            np.copyto(dst_bgra, self._slate_bgra_cache[1])
            return
        rgb = self.render_slate(message, subtext=subtext, snapshot=snap, last_game_frame=None)
        bgra = _rgb_to_bgra(rgb)
        self._slate_bgra_cache = (key, bgra)
        np.copyto(dst_bgra, bgra)

    def compose(self, game_rgb: np.ndarray | None, snapshot: OverlaySnapshot | None = None) -> np.ndarray:
        snap = snapshot or OverlaySnapshot()
        if not self.overlay_enabled:
            if game_rgb is None:
                out = np.empty((self.canvas_height, self.canvas_width, 3), dtype=np.uint8)
                out[:] = BG_SLATE
                return out
            return _fit_rgb(game_rgb, self.canvas_width, self.canvas_height, self._scaler)

        if self.overlay_layout == "sidebar":
            left_w, side_w = self._sidebar_dims()
            canvas = np.empty((self.canvas_height, self.canvas_width, 3), dtype=np.uint8)
            if game_rgb is not None:
                canvas[:, :left_w] = _fit_rgb(game_rgb, left_w, self.canvas_height, self._scaler)
            else:
                canvas[:, :left_w] = BG_SLATE
            canvas[:, left_w:] = self._sidebar_rgb(side_w, snap)
            return canvas

        # "hud" layout: full-canvas game frame with translucent corner card.
        if game_rgb is not None:
            canvas = _fit_rgb(game_rgb, self.canvas_width, self.canvas_height, self._scaler).copy()
        else:
            canvas = np.empty((self.canvas_height, self.canvas_width, 3), dtype=np.uint8)
            canvas[:] = BG_SLATE
        card, x, y = self._hud_card_rgba(snap)
        _alpha_blend(canvas, card, x, y)
        return canvas

    def render_slate(
        self,
        message: str,
        subtext: str = "",
        snapshot: OverlaySnapshot | None = None,
        last_game_frame: np.ndarray | None = None,
    ) -> np.ndarray:
        snap = snapshot or OverlaySnapshot()
        if last_game_frame is not None:
            trans_key = (
                "trans_rgb",
                id(last_game_frame),
                last_game_frame.shape,
                self.canvas_width,
                self.canvas_height,
                self.overlay_enabled,
                self.overlay_layout,
                message,
                subtext,
                snap.display_key(),
            )
            if self._trans_slate_cache and self._trans_slate_cache[0] == trans_key:
                return self._trans_slate_cache[1].copy()
            target_w = (
                self._sidebar_dims()[0]
                if self.overlay_enabled and self.overlay_layout == "sidebar"
                else self.canvas_width
            )
            dim_key = (
                "rgb",
                id(last_game_frame),
                last_game_frame.shape,
                target_w,
                self.canvas_height,
                message,
                subtext,
            )
            if self._trans_dim_cache and self._trans_dim_cache[0] == dim_key:
                dimmed_region = self._trans_dim_cache[1]
            else:
                fitted = _fit_rgb(last_game_frame, target_w, self.canvas_height, self._scaler)
                dimmed_region = (fitted.astype(np.uint16) * 82 // 255).astype(np.uint8)
                badge = self._transition_badge_rgba(target_w, self.canvas_height, message, subtext)
                bx = (target_w - badge.shape[1]) // 2
                by = (self.canvas_height - badge.shape[0]) // 2
                _alpha_blend(dimmed_region, badge, bx, by)
                self._trans_dim_cache = (dim_key, dimmed_region)

            canvas = np.empty((self.canvas_height, self.canvas_width, 3), dtype=np.uint8)
            canvas[:, :target_w] = dimmed_region
            if self.overlay_enabled and self.overlay_layout == "sidebar":
                _, side_w = self._sidebar_dims()
                canvas[:, target_w:] = self._sidebar_rgb(side_w, snap)
            elif self.overlay_enabled:
                card, x, y = self._hud_card_rgba(snap)
                _alpha_blend(canvas, card, x, y)
            self._trans_slate_cache = (trans_key, canvas)
            return canvas.copy()

        key = ("cold", self.canvas_width, self.canvas_height, self.overlay_enabled,
               self.overlay_layout, message, subtext, snap.display_key())
        if self._slate_cache and self._slate_cache[0] == key:
            return self._slate_cache[1].copy()

        canvas = np.empty((self.canvas_height, self.canvas_width, 3), dtype=np.uint8)
        canvas[:] = BG_SLATE
        left_w = (
            self._sidebar_dims()[0]
            if self.overlay_enabled and self.overlay_layout == "sidebar"
            else self.canvas_width
        )
        panel_img = Image.new("RGB", (left_w, self.canvas_height), BG_SLATE)
        draw = ImageDraw.Draw(panel_img)
        pad = max(28, round(self.canvas_height * 0.055))
        draw.rectangle([pad, pad, left_w - pad, self.canvas_height - pad], outline=GOLD_DIM[:3], width=2)
        cx = left_w // 2
        cy = self.canvas_height // 2
        title_lines = _wrap_text(draw, message, self._fonts.slate_title, left_w - pad * 3, 2)
        y = cy - 42 * len(title_lines)
        for line in title_lines:
            tw = draw.textlength(line, font=self._fonts.slate_title)
            draw.text((cx - tw / 2, y), line, font=self._fonts.slate_title, fill=TEXT_BRIGHT[:3])
            y += round(52 * (self.canvas_height / 1080.0))
        bar_w = min(220, left_w // 4)
        draw.line([(cx - bar_w // 2, y + 8), (cx + bar_w // 2, y + 8)], fill=GOLD[:3], width=3)
        y += 28
        if subtext:
            for line in _wrap_text(draw, subtext, self._fonts.slate_sub, left_w - pad * 3, 2):
                sw = draw.textlength(line, font=self._fonts.slate_sub)
                draw.text((cx - sw / 2, y), line, font=self._fonts.slate_sub, fill=TEXT_BODY[:3])
                y += round(30 * (self.canvas_height / 1080.0))
        meta_bits = []
        if snap.active_quest:
            meta_bits.append(f"Quest: {snap.active_quest}")
        if snap.location:
            meta_bits.append(f"Location: {snap.location}")
        if snap.build_id is not None:
            meta_bits.append(f"Build #{snap.build_id}")
        if meta_bits:
            meta_line = "  •  ".join(meta_bits)
            mw = draw.textlength(meta_line, font=self._fonts.subtitle)
            draw.text((cx - mw / 2, y + 18), meta_line, font=self._fonts.subtitle, fill=GOLD[:3])
        canvas[:, :left_w] = np.asarray(panel_img, dtype=np.uint8)
        if self.overlay_enabled and self.overlay_layout == "sidebar":
            _, side_w = self._sidebar_dims()
            canvas[:, left_w:] = self._sidebar_rgb(side_w, snap)
        elif self.overlay_enabled:
            card, x, cy_card = self._hud_card_rgba(snap)
            _alpha_blend(canvas, card, x, cy_card)
        self._slate_cache = (key, canvas)
        return canvas.copy()

    def _transition_badge_rgba(self, region_w: int, region_h: int, message: str, subtext: str) -> np.ndarray:
        bkey = (region_w, region_h, message, subtext)
        if self._trans_badge_cache and self._trans_badge_cache[0] == bkey:
            return self._trans_badge_cache[1]
        bw = min(region_w - 80, max(440, round(region_w * 0.56)))
        bh = max(124, round(region_h * 0.14))
        img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=12, fill=BADGE_BG, outline=GOLD, width=2)
        title = message or "Loading next session..."
        tw = draw.textlength(title, font=self._fonts.badge)
        draw.text(((bw - tw) / 2, 26), title, font=self._fonts.badge, fill=TEXT_BRIGHT)
        if subtext:
            sub_lines = _wrap_text(draw, subtext, self._fonts.body, bw - 48, 2)
            sy = 66
            for line in sub_lines:
                sw = draw.textlength(line, font=self._fonts.body)
                draw.text(((bw - sw) / 2, sy), line, font=self._fonts.body, fill=TEXT_BODY)
                sy += 22
        rgba = np.ascontiguousarray(np.asarray(img, dtype=np.uint8))
        self._trans_badge_cache = (bkey, rgba)
        return rgba

    def _transition_badge_premul(
        self, region_w: int, region_h: int, message: str, subtext: str
    ) -> tuple[np.ndarray, np.ndarray]:
        bkey = (region_w, region_h, message, subtext)
        if self._trans_badge_premul_cache and self._trans_badge_premul_cache[0] == bkey:
            return self._trans_badge_premul_cache[1], self._trans_badge_premul_cache[2]
        rgba = self._transition_badge_rgba(region_w, region_h, message, subtext)
        premul, inv_a = _rgba_to_premul_bgra(rgba)
        self._trans_badge_premul_cache = (bkey, premul, inv_a)
        return premul, inv_a

    def _draw_timer_strip(
        self,
        draw: ImageDraw.ImageDraw,
        x0: int,
        y0: int,
        played: str,
        engine: str,
    ) -> None:
        tx = x0
        if played:
            draw.text((tx, y0), played, font=self._fonts.small, fill=TEXT_BODY)
            tx += draw.textlength(played, font=self._fonts.small)
        if played and engine:
            sep = " • "
            draw.text((tx, y0), sep, font=self._fonts.small, fill=TEXT_MUTED)
            tx += draw.textlength(sep, font=self._fonts.small)
        if engine:
            draw.text((tx, y0), engine, font=self._fonts.small, fill=OK_TEXT)

    def _sidebar_rgb(self, width: int, snap: OverlaySnapshot) -> np.ndarray:
        key = (width, self.canvas_height, snap.display_key())
        if self._sidebar_cache and self._sidebar_cache[0] == key:
            return self._sidebar_cache[1]

        # Dirty-rect fast path: when only the 1 Hz Played/Engine timer changed, patch just the 22px strip.
        skey = (width, self.canvas_height, snap.static_key())
        played, engine = _timer_labels(snap)
        if (
            self._sidebar_static is not None
            and self._sidebar_static[0] == skey
            and (played or engine)
        ):
            _, base_rgb, timer_y, pad = self._sidebar_static
            rgb = base_rgb.copy()
            strip_w = width - pad * 2
            strip_h = 22
            strip_img = Image.new("RGBA", (strip_w, strip_h), PANEL_BG)
            self._draw_timer_strip(ImageDraw.Draw(strip_img), 0, 0, played, engine)
            rgb[timer_y : timer_y + strip_h, pad : width - pad] = np.asarray(
                strip_img.convert("RGB"), dtype=np.uint8
            )
            self._sidebar_cache = (key, rgb)
            return rgb

        img = Image.new("RGBA", (width, self.canvas_height), PANEL_BG)
        draw = ImageDraw.Draw(img)
        draw.line([(0, 0), (0, self.canvas_height)], fill=GOLD_DIM, width=2)

        pad = 22
        inner_w = width - pad * 2
        y = 20

        # Header
        tag = "VIBLIVION AI PLAY"
        draw.text((pad, y), tag, font=self._fonts.section, fill=GOLD)
        if snap.build_id is not None:
            btxt = f"BUILD #{snap.build_id}"
            bw = draw.textlength(btxt, font=self._fonts.section)
            draw.text((width - pad - bw, y), btxt, font=self._fonts.section, fill=TEXT_MUTED)
        y += 22
        name = snap.character_name or snap.career or "Awaiting Character"
        draw.text((pad, y), _clean_text(name, 22), font=self._fonts.title, fill=TEXT_BRIGHT)
        if snap.level:
            lvl_txt = f"Lv.{snap.level}"
            lw = draw.textlength(lvl_txt, font=self._fonts.subtitle)
            draw.text((width - pad - lw, y + 10), lvl_txt, font=self._fonts.subtitle, fill=GOLD)
        y += 34

        if snap.race_class:
            rc = snap.race_class
            if rc.lower().startswith("a "):
                rc = rc[2:]
            elif rc.lower().startswith("an "):
                rc = rc[3:]
            rc = rc[:1].upper() + rc[1:] if rc else rc
            draw.text((pad, y), _clean_text(rc, 48), font=self._fonts.subtitle, fill=TEXT_BODY)
            y += 22
        sub_parts = [
            p
            for p in (
                snap.alignment,
                f"{snap.gold}g" if snap.gold is not None else "",
            )
            if p
        ]
        if sub_parts:
            draw.text((pad, y), " • ".join(sub_parts), font=self._fonts.small, fill=TEXT_MUTED)
            y += 20
        timer_y = y
        if played or engine:
            self._draw_timer_strip(draw, pad, y, played, engine)
            y += 22

        y += 6
        draw.line([(pad, y), (width - pad, y)], fill=LINE_SUBTLE, width=1)
        y += 14

        # Quest & Location
        draw.text((pad, y), "QUEST & LOCATION", font=self._fonts.section, fill=GOLD)
        y += 20
        quest_text = snap.active_quest or "Exploring Cyrodiil"
        for line in _wrap_text(draw, quest_text, self._fonts.body_bold, inner_w, 2):
            draw.text((pad, y), line, font=self._fonts.body_bold, fill=TEXT_BRIGHT)
            y += 20
        loc_bits = [snap.location or "Unknown location"]
        if snap.hp is not None:
            hp_str = f"HP {int(snap.hp)}/{int(snap.max_hp)}" if snap.max_hp else f"HP {int(snap.hp)}"
            loc_bits.append(hp_str)
        loc_line = _clean_text("  •  ".join(loc_bits), 44)
        draw.text((pad, y + 2), loc_line, font=self._fonts.small, fill=TEXT_BODY)
        y += 28

        draw.line([(pad, y), (width - pad, y)], fill=LINE_SUBTLE, width=1)
        y += 14

        # Current Plan
        draw.text((pad, y), "CURRENT PLAN", font=self._fonts.section, fill=GOLD)
        y += 20
        plan_text = snap.plan_step or snap.plan_strategy or snap.plan_goal or "Observing situation..."
        plan_lines = _wrap_text(draw, plan_text, self._fonts.body, inner_w - 20, 4)
        box_h = max(44, len(plan_lines) * 19 + 18)
        draw.rounded_rectangle([pad, y, width - pad, y + box_h], radius=8, fill=ROW_BG, outline=LINE_SUBTLE)
        py = y + 9
        for line in plan_lines:
            draw.text((pad + 10, py), line, font=self._fonts.body, fill=TEXT_BODY)
            py += 19
        y += box_h + 18

        draw.line([(pad, y), (width - pad, y)], fill=LINE_SUBTLE, width=1)
        y += 14

        # Rolling Decision Log
        draw.text((pad, y), "RECENT DECISIONS", font=self._fonts.section, fill=GOLD)
        y += 22
        footer_y = self.canvas_height - 34
        entries = snap.decisions[:MAX_DECISIONS]
        if not entries:
            draw.text((pad, y + 6), "Waiting for model decisions...", font=self._fonts.body, fill=TEXT_MUTED)
        else:
            for idx, entry in enumerate(entries):
                row_h = 74 if (entry.detail and entry.outcome) else (64 if entry.detail else 44)
                if y + row_h > footer_y - 8:
                    break
                bg = ROW_TOP_BG if idx == 0 else ROW_BG
                outline = GOLD_DIM if idx == 0 else LINE_SUBTLE
                draw.rounded_rectangle([pad, y, width - pad, y + row_h], radius=7, fill=bg, outline=outline)
                # First row: timestamp + action + metric badge
                head_y = y + 7
                draw.text((pad + 10, head_y), entry.timestamp, font=self._fonts.mono, fill=TEXT_MUTED)
                tx = pad + 78
                right_budget = width - pad - 10
                if entry.metric:
                    mw = draw.textlength(entry.metric, font=self._fonts.mono)
                    draw.text((right_budget - mw, head_y), entry.metric, font=self._fonts.mono, fill=GOLD)
                    right_budget -= int(mw) + 10
                avail_w = max(80, right_budget - tx)
                action_label = entry.action
                while action_label and draw.textlength(action_label, font=self._fonts.body_bold) > avail_w:
                    action_label = action_label[:-1].rstrip()
                draw.text(
                    (tx, head_y - 1),
                    action_label or entry.action[:10],
                    font=self._fonts.body_bold,
                    fill=TEXT_BRIGHT,
                )
                if entry.detail:
                    det_lines = _wrap_text(draw, entry.detail, self._fonts.small, inner_w - 20, 2)
                    dy = y + 27
                    for dline in det_lines:
                        draw.text((pad + 10, dy), dline, font=self._fonts.small, fill=TEXT_BODY)
                        dy += 15
                if entry.outcome:
                    ow = draw.textlength(entry.outcome, font=self._fonts.mono)
                    ocolor = ERR_TEXT if entry.is_error else (OK_TEXT if idx == 0 else WARN_TEXT)
                    draw.text((width - pad - 10 - ow, y + row_h - 17), entry.outcome,
                              font=self._fonts.mono, fill=ocolor)
                y += row_h + 7

        # Footer
        draw.line([(pad, footer_y - 8), (width - pad, footer_y - 8)], fill=LINE_SUBTLE, width=1)
        foot_left = snap.session_id or snap.career or ""
        if foot_left:
            draw.text((pad, footer_y), _clean_text(foot_left, 34), font=self._fonts.mono, fill=TEXT_MUTED)
        if snap.state:
            stxt = snap.state.upper()
            sw = draw.textlength(stxt, font=self._fonts.mono)
            draw.text((width - pad - sw, footer_y), stxt, font=self._fonts.mono, fill=GOLD_DIM)

        rgb = np.ascontiguousarray(np.asarray(img.convert("RGB"), dtype=np.uint8))
        self._sidebar_static = (skey, rgb, timer_y, pad)
        self._sidebar_cache = (key, rgb)
        return rgb

    def _hud_card_rgba(self, snap: OverlaySnapshot) -> tuple[np.ndarray, int, int]:
        card_w = min(460, max(340, round(self.canvas_width * 0.25)))
        margin = 22
        x = self.canvas_width - card_w - margin
        y = margin
        key = (card_w, snap.display_key())
        if self._hud_cache and self._hud_cache[0] == key:
            return self._hud_cache[1], self._hud_cache[2], self._hud_cache[3]

        played, engine = _timer_labels(snap)
        skey = (card_w, snap.static_key())
        if (
            self._hud_static is not None
            and self._hud_static[0] == skey
            and (played or engine)
        ):
            _, base_rgba, timer_y, pad, cx, cy_pos = self._hud_static
            rgba = base_rgba.copy()
            strip_w = card_w - pad * 2
            strip_h = 18
            strip_img = Image.new("RGBA", (strip_w, strip_h), CARD_BG)
            self._draw_timer_strip(ImageDraw.Draw(strip_img), 0, 0, played, engine)
            rgba[timer_y : timer_y + strip_h, pad : card_w - pad] = np.asarray(strip_img, dtype=np.uint8)
            self._hud_cache = (key, rgba, cx, cy_pos)
            return rgba, cx, cy_pos

        entries = snap.decisions[:HUD_MAX_DECISIONS]
        card_h = 152 + (18 if played or engine else 0) + max(1, len(entries)) * 38
        card_h = min(card_h, self.canvas_height - margin * 2)
        img = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle(
            [0, 0, card_w - 1, card_h - 1], radius=12, fill=CARD_BG, outline=GOLD_DIM, width=2
        )

        pad = 16
        cy = 12
        title = snap.character_name or snap.career or "Viblivion AI"
        draw.text((pad, cy), _clean_text(title, 22), font=self._fonts.body_bold, fill=TEXT_BRIGHT)
        if snap.level:
            lvl = f"Lv.{snap.level}"
            lw = draw.textlength(lvl, font=self._fonts.mono)
            draw.text((card_w - pad - lw, cy + 2), lvl, font=self._fonts.mono, fill=GOLD)
        cy += 22
        sub = " • ".join(p for p in (snap.alignment, snap.location) if p)
        if sub:
            draw.text((pad, cy), _clean_text(sub, 44), font=self._fonts.small, fill=TEXT_MUTED)
            cy += 18
        timer_y = cy
        if played or engine:
            self._draw_timer_strip(draw, pad, cy, played, engine)
            cy += 18
        if snap.active_quest:
            draw.text((pad, cy), _clean_text(snap.active_quest, 44), font=self._fonts.small, fill=GOLD)
            cy += 20
        plan = snap.plan_step or snap.plan_goal
        if plan:
            for line in _wrap_text(draw, plan, self._fonts.small, card_w - pad * 2, 2):
                draw.text((pad, cy), line, font=self._fonts.small, fill=TEXT_BODY)
                cy += 16
        cy += 6
        draw.line([(pad, cy), (card_w - pad, cy)], fill=LINE_SUBTLE, width=1)
        cy += 8
        for entry in entries:
            if cy + 32 > card_h - 10:
                break
            draw.text((pad, cy), entry.timestamp, font=self._fonts.mono, fill=TEXT_MUTED)
            right_edge = card_w - pad
            if entry.metric:
                mw = draw.textlength(entry.metric, font=self._fonts.mono)
                draw.text((right_edge - mw, cy), entry.metric, font=self._fonts.mono, fill=GOLD)
                right_edge -= int(mw) + 8
            act_budget = max(80, right_edge - (pad + 70))
            act_txt = entry.action
            while act_txt and draw.textlength(act_txt, font=self._fonts.small) > act_budget:
                act_txt = act_txt[:-1].rstrip()
            draw.text(
                (pad + 70, cy - 1),
                act_txt or entry.action[:10],
                font=self._fonts.small,
                fill=TEXT_BRIGHT,
            )
            if entry.detail:
                detail_line = _clean_text(entry.detail, 56)
                draw.text((pad, cy + 15), detail_line, font=self._fonts.small, fill=TEXT_MUTED)
            cy += 36

        rgba = np.ascontiguousarray(np.asarray(img, dtype=np.uint8))
        self._hud_static = (skey, rgba, timer_y, pad, x, y)
        self._hud_cache = (key, rgba, x, y)
        return rgba, x, y
