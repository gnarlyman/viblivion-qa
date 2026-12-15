"""Search prose references and support older guides with ordered hints."""

from __future__ import annotations

import hashlib
import json
import re
import textwrap
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

_SOURCE_FIELDS = ("url", "section", "retrieved", "sha256", "edition", "attribution")
_PREDICATES = {"mode", "cell", "menu", "text_any", "actor_near", "actor_dead", "any_of"}
_ACTOR_TYPES = ("NPC_", "CREA")


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _http_url(value: str) -> bool:
    if any(char.isspace() or ord(char) < 32 for char in value):
        return False
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.hostname)


def _cell(value: Any) -> int | None:
    if isinstance(value, str) and re.fullmatch(r"(?:0[xX])?[0-9A-Fa-f]{1,8}", value):
        return int(value, 16)
    return None


def _distance(value: Any) -> bool:
    return type(value) in (int, float) and 0 <= value < float("inf")


def _predicate(raw: Any, where: str) -> dict[str, Any]:
    if not isinstance(raw, dict) or not raw or raw.keys() - _PREDICATES:
        raise ValueError(f"{where} must contain supported observation predicates")
    result = dict(raw)
    for key, value in raw.items():
        field = f"{where}.{key}"
        if key == "mode" and value not in ("game", "menu"):
            raise ValueError(f"{field} must be game or menu")
        if key in ("menu", "actor_dead") and not _text(value):
            raise ValueError(f"{field} must be non-empty text")
        if key == "cell":
            result[key] = _cell(value)
            if result[key] is None:
                raise ValueError(f"{field} must be a hex cell ID")
        if key == "text_any":
            if not isinstance(value, list) or not value or not all(_text(line) for line in value):
                raise ValueError(f"{field} must be a non-empty list of text strings")
            result[key] = tuple(line.strip().casefold() for line in value)
        if key == "actor_near":
            if (
                not isinstance(value, dict)
                or value.keys() != {"name", "distance"}
                or not _text(value["name"])
                or not _distance(value["distance"])
            ):
                raise ValueError(f"{field} requires a name and a finite non-negative distance")
            result[key] = (value["name"].strip().casefold(), value["distance"])
        if key == "actor_dead":
            result[key] = value.strip().casefold()
        if key == "any_of":
            if not isinstance(value, list) or not value:
                raise ValueError(f"{field} must be a non-empty list of predicates")
            result[key] = tuple(_predicate(branch, field) for branch in value)
    return result


def _lines(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value.casefold()
    elif isinstance(value, list):
        yield from (line.casefold() for line in value if isinstance(line, str))


def _actor(entry: Any, name: str, *, dead: bool) -> bool:
    return (
        isinstance(entry, dict)
        and entry.get("type") in _ACTOR_TYPES
        and entry.get("dead") is dead
        and isinstance(entry.get("name"), str)
        and entry["name"].strip().casefold() == name
    )


def _matches(predicate: dict[str, Any], raw: dict[str, Any], visible: dict[str, Any]) -> bool:
    menu = visible.get("menu")
    menu = menu if visible.get("mode") == "menu" and isinstance(menu, dict) else {}
    nearby = visible.get("nearby")
    nearby = nearby if isinstance(nearby, list) else []
    for key, value in predicate.items():
        if key == "mode" and visible.get("mode") != value:
            return False
        if key == "cell" and _cell(raw.get("cell_id")) != value:
            return False
        if key == "menu" and menu.get("kind") != value:
            return False
        if key == "text_any":
            observed = (
                raw.get("hud"),
                raw.get("hud_since"),
                visible.get("hud"),
                menu.get("text"),
                visible.get("heard"),
            )
            if not any(phrase in line for field in observed for line in _lines(field) for phrase in value):
                return False
        if key == "actor_near":
            name, distance = value
            if not any(
                _actor(entry, name, dead=False) and _distance(entry.get("dist")) and entry["dist"] <= distance
                for entry in nearby
            ):
                return False
        if key == "actor_dead" and not any(
            _actor(entry, value, dead=True) for entry in [visible.get("target"), *nearby]
        ):
            return False
        if key == "any_of" and not any(_matches(branch, raw, visible) for branch in value):
            return False
    return True


def describe_condition(condition: dict[str, Any]) -> str:
    """Read a plan predicate in plain language for the session viewer."""
    parts = []
    for key, value in condition.items():
        if key == "cell":
            parts.append(f"enter cell {value}")
        elif key == "mode":
            parts.append(f"{value} mode")
        elif key == "menu":
            parts.append(f"{value} menu opens")
        elif key == "text_any":
            parts.append("see or hear " + " or ".join(f"“{v}”" for v in value))
        elif key == "actor_dead":
            parts.append(f"observe {value} dead")
        elif key == "actor_near":
            parts.append(f"living {value['name']} within {value['distance']} units")
        elif key == "any_of":
            parts.append(" or ".join(describe_condition(v) for v in value))
    return " and ".join(parts)


def _evidence(condition: dict[str, Any], raw: dict[str, Any], visible: dict[str, Any]) -> str:
    """Record the branch and cue that matched on this sample. Never consult the model's note."""
    if "any_of" in condition:
        for branch in condition["any_of"]:
            if _matches(_predicate(branch, "branch"), raw, visible):
                return _evidence(branch, raw, visible)
    if "text_any" in condition:
        fields = (
            raw.get("hud_since"),
            raw.get("hud"),
            visible.get("heard"),
            (visible.get("menu") or {}).get("text"),
        )
        for lines in fields:
            for line in lines or []:
                if isinstance(line, str) and any(
                    term.casefold().strip() in line.casefold() for term in condition["text_any"]
                ):
                    return line[:240]
    if "actor_near" in condition:
        name = condition["actor_near"]["name"]
        for obj in visible.get("nearby") or ():
            if (
                _actor(obj, name.strip().casefold(), dead=False)
                and obj["dist"] <= condition["actor_near"]["distance"]
            ):
                return f"{name} alive at {obj['dist']} units"
    return describe_condition(condition)


def load_plan(path: Path) -> dict[str, Any]:
    """A local guide can be ordinary paragraphs. Preserve the exact edition alongside the trace."""
    data = path.read_bytes().removeprefix(b"\xef\xbb\xbf")
    if path.suffix.lower() == ".json":
        return json.loads(data.decode("utf-8-sig"))
    return {
        "version": 1,
        "source": {"file": path.name, "sha256": hashlib.sha256(data).hexdigest()},
        "text": data.decode("utf-8-sig"),
    }


class Walkthrough:
    """Session-local reference index or legacy ordered guide, separate from judging the goal."""

    def __init__(self, plan: dict[str, Any]) -> None:
        if not isinstance(plan, dict) or type(plan.get("version")) is not int or plan["version"] != 1:
            raise ValueError("walkthrough version must be 1")
        source = plan.get("source")
        self.reference = "text" in plan
        local = self.reference and isinstance(source, dict) and _text(source.get("file"))
        if local:
            if not _text(plan["text"]) or hashlib.sha256(plan["text"].encode()).hexdigest() != source.get(
                "sha256"
            ):
                raise ValueError("invalid local walkthrough or source hash")
        elif not isinstance(source, dict) or not all(_text(source.get(key)) for key in _SOURCE_FIELDS):
            raise ValueError(
                "walkthrough source requires url, section, retrieved, sha256, edition, attribution"
            )
        if not local and not _http_url(source["url"]):
            raise ValueError("walkthrough source.url must be an HTTP or HTTPS URL")
        if not re.fullmatch(r"[0-9A-Fa-f]{64}", source["sha256"]):
            raise ValueError("walkthrough source.sha256 must contain 64 hex characters")
        self._source = dict(source) if local else {key: source[key] for key in _SOURCE_FIELDS}
        self._conditions: list[dict[str, Any]] = []
        self.last_change: dict[str, Any] | None = None
        self.pages: list[str] = []
        if self.reference:
            if not _text(plan["text"]) or "steps" in plan:
                raise ValueError("a reference guide requires text and no steps")
            for paragraph in re.split(r"\n\s*\n", plan["text"]):
                self.pages.extend(textwrap.wrap(" ".join(paragraph.split()), width=600))
        steps = plan.get("steps", [])
        if not self.reference and (not isinstance(steps, list) or not steps):
            raise ValueError("walkthrough steps must be a non-empty list")
        self._steps: list[tuple[str, str, dict[str, Any]]] = []
        self._landmarks: dict[int, int] = {}
        self._saves: set[str] = set()
        self._skipped: set[str] = set()
        ids: set[str] = set()
        for index, step in enumerate(steps, start=1):
            if (
                not isinstance(step, dict)
                or step.keys() - {"landmark", "checkpoint"} != {"id", "instruction", "until"}
                or type(step.get("landmark", False)) is not bool
                or type(step.get("checkpoint", False)) is not bool
                or not _text(step["id"])
                or not _text(step["instruction"])
            ):
                raise ValueError(f"step {index} requires id, instruction and until")
            step_id = step["id"]
            if step_id in ids:
                raise ValueError(f"duplicate walkthrough step ID {step_id!r}")
            ids.add(step_id)
            self._conditions.append(step["until"])
            if step.get("checkpoint"):
                self._saves.add(step_id)
            if step.get("landmark"):
                until = step["until"]
                if (
                    not isinstance(until, dict)
                    or set(until) != {"mode", "cell"}
                    or until.get("mode") != "game"
                    or not (cell := _cell(until["cell"]))
                    or cell in self._landmarks
                ):
                    raise ValueError("landmark requires a unique playable destination cell")
                self._landmarks[cell] = index - 1
            self._steps.append(
                (step_id, step["instruction"], _predicate(step["until"], f"step {index}.until"))
            )
        if not self.reference:
            self.pages = [instruction for _, instruction, _ in self._steps]
        self._words = [set(re.findall(r"\w+", text.casefold())) for text in self.pages]
        # Only a distinctive phrase unique to one page can supply dialogue context.
        # No progress or step state depends on matching a line.
        self._phrases: dict[tuple[str, ...], int | None] = {}
        self._by_word: dict[str, set[int]] = {}
        for index, words in enumerate(self._words):
            for word in words:
                self._by_word.setdefault(word, set()).add(index)
        if self.reference:
            for page, text in enumerate(self.pages, 1):
                for phrase in self._phrases_in(text):
                    if self._phrases.setdefault(phrase, page) != page:
                        self._phrases[phrase] = None
        self._matched: list[tuple[str, int | None]] = []
        self._last_seq: int | None = None

    @staticmethod
    def _phrases_in(text: str):
        words = re.findall(r"\w+", text.casefold())
        for i in range(len(words) - 3):
            yield tuple(words[i : i + 4])

    def match_speech(self, heard: list[str], place: str = "") -> dict[str, Any] | None:
        """Look up a uniquely matching phrase from the most recent dialogue or notification."""
        # A guard naming the room ("in the ...") can also match a much later paragraph.
        location = re.compile(r"(?<!\w)" + re.escape(place) + r"(?!\w)", re.I) if place else None
        for line in reversed(heard):
            matches = {
                page
                for part in (location.split(line) if location else [line])
                for phrase in self._phrases_in(part)
                if (page := self._phrases.get(phrase))
            }
            if len(matches) == 1:
                passage = self.read(page=matches.pop(), reason="speech")
                if passage:
                    return {**passage, "query": line[:160]}
        return None

    def match_lock(self, place: str, target: str | None) -> dict[str, Any] | None:
        """Only offer unsolicited lock advice if one paragraph names both ends of the problem."""
        if not self.reference or not place or not target or place.casefold() == target.casefold():
            return None
        names = [re.compile(r"(?<!\w)" + re.escape(s) + r"(?!\w)", re.I) for s in (place, target)]
        words = re.findall(r"\w+", f"{place} {target}".casefold())
        if not words:
            return None
        candidates = set.intersection(*(self._by_word.get(w, set()) for w in words))
        hits = [
            i + 1 for i in candidates
            if self._words[i] & {"lock", "locked", "key", "barred"}
            and all(pattern.search(self.pages[i]) for pattern in names)
        ]
        if len(hits) != 1:
            return None
        passage = self.read(page=hits[0], reason="locked")
        return {**passage, "query": f"{place} / {target}"} if passage else None

    def read(
        self, query: str = "", page: int | None = None, *, reason: str = "requested", place: str = ""
    ) -> dict[str, Any] | None:
        """Return one bounded passage. Reading ahead or back never records progress."""
        if page is None and query:
            words = set(re.findall(r"\w+", query.casefold()))
            candidates = set().union(*(self._by_word.get(w, set()) for w in words))
            if not candidates:
                return None

            def rank(index: int) -> tuple:
                text = self.pages[index].casefold()
                return (
                    text.startswith(query.casefold()),
                    query.casefold() in text,
                    len(words & self._words[index]),
                    bool(place) and place.casefold() in text,
                    -index,
                )

            page = 1 + max(candidates, key=rank)
        if page is None:
            page = min(len(self._matched) + 1, len(self.pages))
        if not 1 <= page <= len(self.pages):
            return None
        instruction = self.pages[page - 1]
        # A search often matches the problem while the next paragraph explains the solution.
        # Explicit page lookups remain exact. Keep the combined excerpt within one page budget.
        if query and self.reference and page < len(self.pages):
            continuation = f" [Page {page + 1}] {self.pages[page]}"
            if len(instruction) + len(continuation) <= 600:
                instruction += continuation
        return {
            "page": page,
            "total": len(self.pages),
            "instruction": instruction,
            "reason": reason,
            **({"query": query} if query else {}),
        }

    def observe(self, raw: dict[str, Any], visible: dict[str, Any], *, seq: int) -> str | None:
        """Check the next instruction on a fresh physical sample."""
        if self._last_seq is not None and seq <= self._last_seq:
            return
        self._last_seq = seq
        index = len(self._matched)
        start = index
        # Only explicitly unique, playable destinations can recover a missed intermediate cue.
        cell = _cell(raw.get("cell_id"))
        if visible.get("mode") == "game" and not raw.get("fade_lock") and cell in self._landmarks:
            destination = self._landmarks[cell]
            if destination > index:
                for step_id, _, _ in self._steps[index:destination]:
                    self._skipped.add(step_id)
                    self._matched.append((step_id, seq))
                index = destination
        if index < len(self._steps):
            step_id, _, predicate = self._steps[index]
            if _matches(predicate, raw, visible):
                self._matched.append((step_id, seq))
                self.last_change = {
                    "seq": seq,
                    "step": index + 1,
                    "id": step_id,
                    "evidence": _evidence(self._conditions[index], raw, visible),
                    "skipped": [s[0] for s in self._steps[start:index]],
                }
                if step_id in self._saves:
                    return step_id
        return None

    def resolved(self) -> list[str]:
        return [step_id for step_id, _ in self._matched]

    def restore(
        self, matched: list[str], previous: dict[str, Any] | None, skipped: list[str] | None = None
    ) -> None:
        """Carry forward the unchanged prefix earned before the save, never the parent's final state."""
        if not previous or not matched:
            return
        prior = Walkthrough(previous)
        for old, new, step_id in zip(prior._steps, self._steps, matched, strict=False):
            if old[0] != step_id or new[0] != step_id or old[2] != new[2]:
                break
            self._matched.append((step_id, None))
            if skipped and step_id in skipped:
                self._skipped.add(step_id)

    def guidance(self, turn: int, passage: dict[str, Any] | None = None) -> dict[str, Any]:
        """The exact instruction being delivered plus viewer-only timing and provenance."""
        index = len(self._matched)
        return {
            "turn": turn,
            "hint": passage or self.current(),
            **({"reference": True} if self.reference or passage else {}),
            "until": describe_condition(self._conditions[index]) if index < len(self._steps) else None,
            "source": self._source,
            "trigger": self.last_change,
            "restored": bool(index and self._matched[-1][1] is None),
        }

    def current(self) -> dict[str, Any] | None:
        index = len(self._matched)
        if index == len(self._steps):
            return None
        return {"step": index + 1, "total": len(self._steps), "instruction": self._steps[index][1]}

    def report(self) -> dict[str, Any]:
        if self.reference:
            return {"source": dict(self._source), "pages": len(self.pages), "mode": "reference"}
        return {
            "source": dict(self._source),
            "matched": [
                {"id": step_id, "seq": seq} for step_id, seq in self._matched if step_id not in self._skipped
            ],
            **({"skipped": [s for s, _ in self._matched if s in self._skipped]} if self._skipped else {}),
            "pending": [step_id for step_id, _, _ in self._steps[len(self._matched) :]],
        }
