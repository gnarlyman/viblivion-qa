"""The driver's ranked intentions, separate from observed facts and the campaign judge."""

from __future__ import annotations

import re
from typing import Any

from vibqa.compare.ess_diff import ATTRIBUTE_NAMES, SKILL_NAMES
from vibqa.play import hazards
from vibqa.play.protocol import KEY_DIK, ActionError, fmt_id, parse_hex_id

_LIMIT = 6
_CHOICES = {
    "horizon": ("short", "long"),
    "difficulty": ("unknown", "low", "medium", "high"),
    "need": ("none", "level", "gold", "healing", *SKILL_NAMES, *ATTRIBUTE_NAMES),
}
_TEXT = {"goal": 70, "reason": 120}
# Model decisions without any saved gain before a planning turn asks for a different place (AI-251 v9
# cycled the same Leyawiin guilds and plants for ~150 decisions).
RUT_DECISIONS = 120
FULL_BONUS = 10  # skill gains in one attribute that give +5 at the next level
RUT_RECHECK = 40  # decisions before asking again when the review kept the same first short goal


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
            # AI-297: DeepSeek v15cv ended driver_invalid on a plan reason a few characters too long.
            # Collapse whitespace and trim a long text at a word, as the note is (AI-281).
            text = " ".join(text.split()) if isinstance(text, str) else text
            if isinstance(text, str) and len(text) > n:
                text = text[:n].rsplit(" ", 1)[0] if " " in text[:n] else text[:n]
            if not isinstance(text, str) or not text or not text.isprintable():
                raise ActionError(f"plan {key} needs 1 to {n} printable characters")
            row[key] = text
        name = row["goal"].casefold()
        if name in seen:
            raise ActionError("use distinct goals")
        seen.add(name)
        n, need = row["minimum"], row["need"]
        if n == 0 and type(n) is int and need != "none":
            # AI-251 v15i: a goal with need "healing" and minimum 0 ended the session after three
            # rejections. A zero minimum names no personal target, so keep the goal without one.
            need = row["need"] = "none"
        cap =100 if need in (*SKILL_NAMES, *ATTRIBUTE_NAMES) else 999999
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


def _leveling(session: Any) -> bool:
    from vibqa.play import preparation

    return preparation.develops(getattr(session, "goal", None) or {})


def _level_gains(session: Any) -> dict[str, int]:
    """Skill gains toward each attribute since the last level: the first row is the one being filled."""
    rows = (session.saved_stats or {}).get("attribute_skill_counts")
    return rows[0] if rows and isinstance(rows[0], dict) else {}


def _values(session: Any, needs: set[str]) -> dict:
    """Use the same live supply definitions as the driver's consult. Missing evidence stays unknown."""
    saved = session.saved_stats or {}
    values = {**(saved.get("skills") or {}), **(saved.get("attributes") or {}), "level": saved.get("level")}
    if needs & {"healing", "gold"}:
        from vibqa.play import belongings

        inventory = session.cur.get("possessions") or {}
        if inventory.get("items_complete") is True and isinstance(inventory.get("items"), list):
            values["gold"] = belongings.gold_count(inventory)
            if "healing" in needs:
                supplies = belongings.query(session, {"topic": "supplies"})
                if supplies.get("complete") and not supplies.get("unresolved_bottles"):
                    values["healing"] = sum(supplies["known_self_potions"]["health"].values())
                free = belongings.free_remedies(inventory, getattr(session, "magic", None))
                if spell := free.get("heal_spell"):
                    values["heal_spell"] = spell
    return values


_ACQUIRE = re.compile(r"^\s*(obtain|get|buy|acquire|find|purchase|secure|collect)\b", re.IGNORECASE)


def _carried_names(session: Any) -> list[str]:
    """Names of items in a complete inventory sample; nothing when the sample is partial."""
    from vibqa.play import belongings

    source = (getattr(session, "cur", None) or {}).get("possessions") or {}
    if source.get("items_complete") is not True or not isinstance(source.get("items"), list):
        return []
    try:
        rows = list(belongings._rows(session, source, False))
    except (AttributeError, KeyError, TypeError):
        return []
    return [r["name"] for r in rows if isinstance(r.get("name"), str) and len(r["name"]) >= 6]


def _goal_item_owned(goal: str, held: list[str]) -> str:
    """The carried item an acquisition goal names, if any."""
    if not held or not _ACQUIRE.match(goal):
        return ""
    text = goal.casefold()
    return next((name for name in sorted(held, key=len, reverse=True) if name.casefold() in text), "")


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
        if not quest or form in seen or form in saved.done or quest.title.casefold() in done:
            continue
        seen.add(form)
        if len(seen) <= start:
            continue
        if len(rows) == 4:
            return {"journal": rows, "more": True}
        row = {"title": quest.title}
        if quest.title.casefold() in session.quest_updates.pending:
            row["pending_checkpoint"] = True
        elif entry := quest_log.further_on(quest, [(s, i) for f, s, i in saved.entries if f == form]) or (
                quest_log._entry_text(quest, stage, item)):
            row["entry"] = entry if len(entry) <= 140 else entry[:139].rsplit(" ", 1)[0] + "…"
        rows.append(row)
    return {"journal": rows}


_GEAR = r"(?:shield|armou?r|weapon|sword|blade|mace|axe|bow|cuirass|greaves|helmet|boots|gauntlets|gear)"
_BUY_GEAR = re.compile(
    rf"\b(?:gold|coin|money|afford|save)\b.*\b{_GEAR}\b|\bbuy\b.*\b{_GEAR}\b", re.IGNORECASE
)


def _buys_gear(goal: str) -> bool:
    """A goal to earn gold for gear or to buy it. Repairs alone are fine: they need a smith."""
    return bool(_BUY_GEAR.search(goal))


# AI-318: Haiku v17cs/v17ct kept "Earn gold from lawful work for repairs and a shield" first after the
# goal said gear comes free from defeated enemies; the user: most things can be had by looting them.
BUY_GEAR_HINT = (
    "Gear does not need gold: bandits, marauders and other armed enemies carry weapons, shields and armor. "
    "Defeat them, search their bodies and unowned chests, and equip anything better than yours. Keep gold "
    "for repairs, and buy a piece only when looting has not turned one up."
)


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
        self._progress_key: tuple | None = None
        self._since_progress = 0
        self._places: list[str] = []
        self._rut_requested = False
        self._rut_session: str | None = None
        self._rut_kept = ""

    def _note_progress(self, rec: dict, source_session: str | None) -> None:
        """Count decisions since the last saved gain in level or focus ranks, within one session.

        A continued branch replays its parents' records; their idle stretch is not this run's rut.
        """
        if source_session != self._rut_session:
            self._rut_session, self._progress_key = source_session, None
        obs = rec.get("model_obs") or {}
        saved = obs.get("last_checkpoint") or {}
        gaps = saved.get("ranks_to_plus_4")
        if saved.get("level") is None and not isinstance(gaps, dict):
            return
        key = (saved.get("level"), sum(v for v in (gaps or {}).values() if isinstance(v, int)))
        if key != self._progress_key:
            self._progress_key, self._since_progress, self._places = key, 0, []
            self._rut_kept = ""
            return
        self._since_progress += 1
        if (area := obs.get("place") or obs.get("current_area")) and area not in self._places:
            self._places.append(area)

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
            if self._rut_requested:
                # Keeping the same first short goal after a rut review does not reset the full count:
                # AI-251 v16f Haiku kept "Canvas the Castle" in Castle Chorrol at t144 and chased a
                # missing witness for 60 more turns. Ask again sooner, naming the repeat.
                kept = bool(previous) and previous == self._short_title()
                self._since_progress = RUT_DECISIONS - RUT_RECHECK if kept else 0
                self._rut_kept = next(
                    (g["goal"] for g in self.goals if g["horizon"] == "short"), ""
                ) if kept else ""
                self._rut_requested, self._places = False, []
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
        self._note_progress(rec, source_session)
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
        self._request_rut_review(session, view)
        if (
            not (view.get("your_plan") or {}).get("same_journal_entry")
            or view.get("mode") != "game" or view.get("pending_checkpoint") or view.get("stalled")
            or view.get("planning_turn")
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

    def _request_rut_review(self, session: Any, view: dict) -> None:
        """After many decisions without a saved gain, ask for a different place or activity."""
        if (
            self._since_progress < RUT_DECISIONS or view.get("mode") != "game" or view.get("injury")
            or view.get("pending_checkpoint") or view.get("planning_turn")
            or any(r.get("hostile") and not r.get("dead") for r in view.get("nearby", ()))
        ):
            return
        from vibqa.play import opportunities

        listed = opportunities.jobs(session).get("jobs") or []
        self._rut_requested = True
        view["planning_turn"] = {
            "rut": {"decisions_without_saved_gain": self._since_progress, "places": self._places[-6:]},
            "goals": self._rows(session),
            "action": "plan",
            **({"listed_work": [
                {k: row[k] for k in ("title", "area", "risk") if k in row} for row in listed
            ]} if listed else {}),
            "task": "Your recent activity here has not produced a saved gain. Do not repeat the same "
                    "conversations, searches or errands. Choose a concrete activity in a different place "
                    "that trains your missing focus skills or pays, travel there, and update your note.",
        }
        if self._rut_kept:
            view["planning_turn"]["kept_after_last_review"] = (
                f"Last review you kept \"{self._rut_kept}\" first and it has still produced nothing. "
                "Set it aside as a long goal and put a different activity first."
            )

    def status(self, session: Any) -> dict | None:
        if self.goals:
            return {"goals": self._rows(session), "source_session": self.source_session or session.id,
                    "model_turn": self.model_turn}
        return None

    def _rows(self, session: Any) -> list[dict]:
        values = _values(session, {goal["need"] for goal in self.goals})
        held = _carried_names(session)
        rows = []
        for goal in self.goals:
            row = {k: goal[k] for k in ("horizon", "goal", "difficulty", "reason")}
            if owned := _goal_item_owned(goal["goal"], held):
                # AI-251 v15d: "Obtain a Novice Mortar & Pestle" stayed first after two inventory reads
                # showed the mortar.
                row["already_carried"] = owned
                row["hint"] = f"You already carry {owned}. This goal is done: replace it with your next goal."
            elif _buys_gear(goal["goal"]):
                row["hint"] = BUY_GEAR_HINT
            need = goal["need"]
            if need != "none":
                check = row["personal_check"] = {
                    "need": need, "minimum": goal["minimum"],
                    "source": "inventory" if need in ("gold", "healing") else "last save",
                }
                if need in ATTRIBUTE_NAMES and goal["minimum"] <= FULL_BONUS and _leveling(session):
                    # Shara asked for 6 more Endurance gains, and her 65 Endurance passed as "6 or more".
                    check.update(minimum=FULL_BONUS, source="skill gains this level, 10 give +5")
                    values = {**values, need: _level_gains(session).get(need)}
                if type(value := values.get(need)) is int:
                    check.update(observed=value, met=value >= check["minimum"])
                if need == "healing" and check.get("met") is False and (spell := values.get("heal_spell")):
                    # An unmet potion count kept DeepSeek chasing unreachable recipes, then browsing shop
                    # potions in v15b despite an "optional" note (AI-251). A heal spell meets the need.
                    check.update(met=True, met_by=spell, optional=(
                        f"{spell} already heals you. Potions are a reserve, not a blocker: brew "
                        "Restore Health from gathered plants or loot them; do not shop for them. "
                        # AI-311: Haiku v17cn died in a three-person quest ambush with none: a drained
                        # Intelligence left its heal spell without magicka.
                        "A spell needs magicka, and enemies can drain it: carry at least two healing "
                        "potions before a fight you know is coming, such as a quest ambush or a gang."
                    ))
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
        elif (result.get("short") or {}).get("already_carried"):
            result["review"] = "Your first short goal is already met. Use plan to set the next one."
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
