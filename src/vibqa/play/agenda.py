"""The driver's ranked intentions, separate from observed facts and the campaign judge."""

from __future__ import annotations

from typing import Any

from vibqa.compare.ess_diff import SKILL_NAMES
from vibqa.play import hazards
from vibqa.play.protocol import KEY_DIK, ActionError, fmt_id, parse_hex_id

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


def check_planning_action(view: dict, reply: Any) -> None:
    if not view.get("planning_turn"):
        return
    action = reply.get("action") if isinstance(reply, dict) else None
    if not isinstance(action, dict) or action.get("type") not in ("plan", "done", "give_up"):
        raise ActionError("Planning turn. Submit plan with your ranked goals before taking another action.")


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
        self._decisions = self._first_read = self._reads = 0
        self._entry = ""
        self._checked_quest = ""
        self._attempts: dict[str, dict] = {}

    def _short_title(self) -> str:
        return next((g["goal"].casefold() for g in self.goals if g["horizon"] == "short"), "")

    def lower_priority(self, title: str) -> dict:
        short = [g for g in self.goals if g["horizon"] == "short"]
        for rank, g in enumerate(short[1:], 2):
            if g["goal"].casefold() == title.casefold():
                return {"short_rank": rank, "reason": g["reason"], "first": short[0]["goal"]}
        return {}

    def _remember_activation(self, rec: dict) -> None:
        """Count delivered inputs with the same live pick on both sides, never infer success."""
        target = (rec.get("model_obs") or {}).get("target") or {}
        a, b = rec.get("before") or {}, rec.get("after") or {}
        if not (
            target.get("type") == "ACTI" and target.get("ref") and target.get("name")
            and type(rec.get("seq")) is int and a.get("seq") == rec["seq"] and b.get("seq") == rec["seq"] + 1
            and a.get("cell_id") and a["cell_id"] == b.get("cell_id")
            and a.get("mode") == b.get("mode") == 1
            and (b.get("delivered") or {}).get("key_down") == 1
            and f"0 key_down 0x{KEY_DIK['activate']:02X}" in (rec.get("compiled") or "").splitlines()
        ):
            return
        ref = target["ref"]
        for obs in (a, b):
            pick = obs.get("target") or {}
            if (
                any((obs.get("valid") or {}).get(k) is not True for k in ("target", "cell", "player"))
                or pick.get("form_type") != 18 or fmt_id(parse_hex_id(pick.get("ref"))) != ref
            ):
                return
        prior = self._attempts.pop(ref, {})
        self._attempts[ref] = dict(name=target["name"], ref=ref, inputs=prior.get("inputs", 0) + 1)
        if len(self._attempts) > 8:
            self._attempts.pop(next(iter(self._attempts)))

    def observe(self, rec: dict, source_session: str | None = None) -> None:
        """Use the accepted zero-frame decision on this checkpoint's actual prefix."""
        action = rec.get("action") or {}
        result = (rec.get("result") or {}).get("go_to") or {}
        if (
            action.get("type") == "plan" and rec.get("phase") == "play" and rec.get("actor") == "model"
            and rec.get("seq") is None and result.get("outcome") == "planned"
            and result.get("frames") == result.get("steps") == 0
        ):
            previous = self._short_title()
            self.goals = validate(action.get("goals"))
            self.source_session = source_session
            self.model_turn = rec.get("model_turn")
            saved = (rec.get("model_obs") or {}).get("last_checkpoint") or {}
            self._when_planned = {
                key: saved[key] for key in ("level", "major_gains_left", "ranks_to_plus_4") if key in saved
            }
            self._decisions = self._first_read = self._reads = 0
            if previous != self._short_title() or not any(
                g["horizon"] == "short" and g["goal"].casefold() == self._checked_quest.casefold()
                for g in self.goals
            ):
                self._entry = ""
                self._checked_quest = ""
                self._attempts.clear()
            return
        if (
            not self.goals or rec.get("actor") != "model" or rec.get("phase") != "play"
            or type(rec.get("model_turn")) is not int
        ):
            return
        self._decisions += 1
        if action.get("type") == "activate" and self._entry:
            self._remember_activation(rec)
        if (
            action.get("type") != "consult" or action.get("topic") != "journal"
            or result.get("outcome") != "read" or result.get("page", 1) != 1
            or len(result.get("quests") or ()) != 1
        ):
            return
        row = result["quests"][0]
        title = row.get("title", "").casefold()
        query = " ".join(action.get("query", "").casefold().split())
        if (
            not title or (title != self._short_title() and not self.lower_priority(title))
            or query not in (title, "history " + title)
        ):
            return
        entry = row.get("entry") or (row.get("entries") or [""])[0]
        if entry and not row.get("pending_checkpoint"):
            if self._entry != entry or self._checked_quest.casefold() != title:
                self._checked_quest = row["title"]
                self._entry, self._reads = entry, 0
                self._attempts.clear()
            if not self._reads:
                self._first_read = self._decisions
            self._reads += 1

    def _journal_review(self, session: Any, title: str) -> dict:
        """Recheck against this branch's current journal. A quiet journal doesn't prove failure."""
        elapsed = self._decisions - self._first_read
        repeated = self._reads >= 4 and elapsed >= 24
        if not title or not (repeated or self._attempts):
            return {}
        from vibqa.play import quest_log

        latest = quest_log.query(
            session.quest_catalog, session.saved_journal, title, updates=session.quest_updates,
        )
        rows = latest["quests"]
        if latest["outcome"] == "read" and len(rows) == 1 and rows[0].get("entry") == self._entry:
            advice = {}
            if title.casefold() != self._short_title():
                advice["checked_quest"] = title
            if self._attempts:
                advice["object_attempts"] = list(self._attempts.values())[-3:]
            if repeated:
                advice["same_journal_entry"] = {"reads": self._reads, "decisions_since_first": elapsed}
            return advice
        return {}

    def request_review(self, session: Any, view: dict) -> None:
        """Use one zero-frame decision to reconsider a repeated search while safe."""
        if (
            not (view.get("your_plan") or {}).get("same_journal_entry")
            or view.get("mode") != "game" or view.get("pending_checkpoint") or view.get("stalled")
        ):
            return
        from vibqa.play import opportunities

        view["planning_turn"] = {
            "goals": self._rows(session),
            "action": "plan",
            **(opportunities.guild_goods(session) if view.get("healing_shortage") else {}),
            **(opportunities.field_option(session) if getattr(session, "training_focus", ()) else {}),
            "task": "Choose a concrete next activity and place for your first short goal. "
                    "Return to the repeated search only with new evidence or a different method. "
                    "Keep deferred goals worth returning to. Update your note for the next turn.",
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
        if not view.get("pending_checkpoint") and self._checked_quest.casefold() not in completed:
            result.update(self._journal_review(session, self._checked_quest))
        if any(g["goal"].casefold() in completed for g in self.goals):
            result["review"] = "Observed a completion notice for a listed quest. Review your priorities."
        elif result.get("same_journal_entry"):
            if "checked_quest" not in result:
                result["short"].pop("reason", None)
                other = [g["goal"] for g in self.goals if g["horizon"] == "short"]
                if len(other) > 1:
                    result["other_short_goal"] = other[1]
            result["review"] = (
                "You keep reading the same entry. Use plan to choose a different short goal "
                "or identify what changed that makes another attempt worthwhile."
            )
        elif changed:
            result["review"] = "Skill or level targets changed since planning. Use last_checkpoint for gaps."
        elif view.get("development_review"):
            result["review"] = "Compare actual changes with your reasons. Revise if this approach stalled."
        return result
