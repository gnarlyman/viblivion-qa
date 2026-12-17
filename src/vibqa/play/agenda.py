"""The driver's ranked intentions, separate from observed facts and the campaign judge."""

from __future__ import annotations

from typing import Any

from vibqa.compare.ess_diff import SKILL_NAMES
from vibqa.play import hazards
from vibqa.play.protocol import ActionError

_LIMIT = 6
_CHOICES = {
    "horizon": ("short", "long"),
    "difficulty": ("unknown", "low", "medium", "high"),
    "need": ("none", "level", "gold", "healing", *SKILL_NAMES),
}
_TEXT = {"goal": 70, "reason": 120}


def schema() -> dict:
    fields = {
        **{key: {"type": "string", "enum": list(values)} for key, values in _CHOICES.items()},
        **{key: {"type": "string", "minLength": 1, "maxLength": n} for key, n in _TEXT.items()},
        "minimum": {"type": "integer", "minimum": 0, "maximum": 999999},
    }
    return {
        "type": "array", "maxItems": _LIMIT,
        "items": {"type": "object", "properties": fields, "required": list(fields),
                  "additionalProperties": False},
    }


def validate(goals: Any) -> list[dict]:
    if not isinstance(goals, list) or len(goals) > _LIMIT:
        raise ActionError(f"plan needs up to {_LIMIT} goals in priority order")
    result = []
    seen = set()
    for goal in goals:
        if not isinstance(goal, dict) or goal.keys() != {*_CHOICES, *_TEXT, "minimum"}:
            raise ActionError("each goal needs horizon, goal, difficulty, reason, need and minimum")
        row = dict(goal)
        for key, options in _CHOICES.items():
            if row[key] not in options:
                raise ActionError(f"invalid plan {key}, choose from {options}")
        for key, n in _TEXT.items():
            text = row[key]
            if not isinstance(text, str) or not text.strip() or not text.isprintable() or len(text) > n:
                raise ActionError(f"plan {key} needs 1 to {n} printable characters")
            row[key] = " ".join(text.split())
        name = row["goal"].casefold()
        if name in seen:
            raise ActionError("use distinct goals")
        seen.add(name)
        n, need = row["minimum"], row["need"]
        cap = 100 if need in SKILL_NAMES else 999999
        if type(n) is not int or not (0 <= n <= cap) or (need == "none") != (n == 0):
            raise ActionError(f"minimum must be 0 for none or 1 to {cap} for a personal target")
        result.append(row)
    return result


def _values(session: Any, needs: set[str]) -> dict:
    """Use the same live supply definitions as the driver's consult. Missing evidence stays unknown."""
    saved = session.saved_stats or {}
    values = {**(saved.get("skills") or {}), "level": saved.get("level")}
    if needs & {"healing", "gold"}:
        from vibqa.play import belongings

        inventory = session.cur.get("possessions") or {}
        if inventory.get("items_complete") is True and isinstance(inventory.get("items"), list):
            values["gold"] = belongings.gold_count(inventory)
            if "healing" in needs:
                supplies = belongings.query(session, {"topic": "supplies"})
                if supplies.get("complete") and not supplies.get("unresolved_bottles"):
                    values["healing"] = sum(supplies["known_self_potions"]["health"].values())
    return values


def _journal(session: Any, page: int) -> dict:
    """Page saved titles independently of quest guides, markers and completed work."""
    from vibqa.play import quest_log

    saved = session.saved_journal
    if saved is None or not session.quest_catalog:
        return {"journal_unavailable": True}
    done = {title.casefold() for title in session.completed_quests}
    seen = set()
    rows = []
    start = (page - 1) * 4
    for form, stage, item in saved.entries:
        quest = session.quest_catalog.get(form)
        if not quest or form in seen or quest.title.casefold() in done:
            continue
        seen.add(form)
        if len(seen) <= start:
            continue
        if len(rows) == 4:
            return {"journal": rows, "more": True}
        row = {"title": quest.title}
        if quest.title.casefold() in session.quest_updates.pending:
            row["pending_checkpoint"] = True
        elif entry := quest_log._entry_text(quest, stage, item):
            row["entry"] = entry if len(entry) <= 140 else entry[:139].rsplit(" ", 1)[0] + "…"
        rows.append(row)
    return {"journal": rows}


class Agenda:
    def __init__(self) -> None:
        self.goals: list[dict] = []
        self.source_session: str | None = None
        self.model_turn: int | None = None
        self._when_planned: dict = {}

    def observe(self, rec: dict, source_session: str | None = None) -> None:
        """Use the accepted zero-frame decision on this checkpoint's actual prefix."""
        action = rec.get("action") or {}
        result = (rec.get("result") or {}).get("go_to") or {}
        if (
            action.get("type") == "plan" and rec.get("phase") == "play" and rec.get("actor") == "model"
            and rec.get("seq") is None and result.get("outcome") == "planned"
            and result.get("frames") == result.get("steps") == 0
        ):
            self.goals = validate(action.get("goals"))
            self.source_session = source_session
            self.model_turn = rec.get("model_turn")
            saved = (rec.get("model_obs") or {}).get("last_checkpoint") or {}
            self._when_planned = {
                key: saved[key] for key in ("level", "major_gains_left", "ranks_to_plus_4") if key in saved
            }

    def status(self, session: Any) -> dict | None:
        if self.goals:
            return {"goals": self._rows(session), "source_session": self.source_session or session.id,
                    "model_turn": self.model_turn}
        return None

    def _rows(self, session: Any) -> list[dict]:
        values = _values(session, {goal["need"] for goal in self.goals})
        rows = []
        for goal in self.goals:
            row = {k: goal[k] for k in ("horizon", "goal", "difficulty", "reason")}
            need = goal["need"]
            if need != "none":
                check = row["personal_check"] = {
                    "need": need, "minimum": goal["minimum"],
                    "source": "inventory" if need in ("gold", "healing") else "last save",
                }
                if type(value := values.get(need)) is int:
                    check.update(observed=value, met=value >= goal["minimum"])
            rows.append(row)
        return rows

    def read(self, session: Any, page: int = 1) -> dict:
        return {
            "outcome": "read", "goals": self._rows(session), "page": page, **_journal(session, page),
            "source": "Your reasons at planning time. Recheck estimates against current saves. "
                      "Thresholds are personal. Journal excerpts come "
                      "from saves, excluding observed completions. Check full entries before committing.",
        }

    def summary(self, session: Any, view: dict, turn: int) -> dict:
        """Show only the leading goal in each horizon during safe gameplay."""
        if (
            view.get("mode") != "game" or view.get("injury") or view.get("pursuit")
            or any(not hazards.distant_trigger(h) for h in view.get("possible_hazards") or [])
            or ((view.get("last") or {}).get("result") or {}).get("outcome") == "hazard_near"
            or any(r.get("hostile") and not r.get("dead") for r in view.get("nearby", []))
        ):
            return {}
        if not self.goals:
            if not turn or view.get("development_review"):
                return {
                    "choose": "Set your own priorities with plan. Consult goals for more journal entries.",
                    **_journal(session, 1),
                }
            return {}
        latest = view.get("last_checkpoint") or {}
        changed = any(
            key in latest and latest[key] != value for key, value in self._when_planned.items()
        )
        result = {}
        for row in self._rows(session):
            horizon = row.pop("horizon")
            if horizon not in result:
                if changed:
                    # Keep the original justifications in consult goals and the session record.
                    row.pop("reason")
                result[horizon] = row
        if len(self.goals) > len(result):
            result["others"] = len(self.goals) - len(result)
        completed = {s.casefold() for s in session.completed_quests}
        if any(g["goal"].casefold() in completed for g in self.goals):
            result["review"] = "Observed a completion notice for a listed quest. Review your priorities."
        elif changed:
            result["review"] = "Skill or level targets changed since planning. Use last_checkpoint for gaps."
        elif view.get("development_review"):
            result["review"] = "Compare actual changes with your reasons. Revise if this approach stalled."
        return result
