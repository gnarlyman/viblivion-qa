"""Has she gained anything lately? (AI-378)

Every loop so far had its own cause: two doors, a shield the smith did not list, three bandits who came
along through every door. All looked the same from outside: decision after decision and nothing to show for
it. So this counts the decisions since the last gain, whatever she was doing.

A gain is a kill, a place not seen before, more of anything carried than ever before, a skill or level, or a
quest that moved on.

Measured on recorded sessions: the runs that passed Kvatch went 43 decisions without a gain at most, the
loops 62 to 376 (docs/issues/AI-378).

A walk to another town is one decision and ten steps: look, go, open the door, look again. The harness takes
those steps by itself. They count toward telling her, which costs nothing, and not toward ending the session:
two characters were ended on the way to the new errand they had chosen after being told.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from vibqa.play import protocol as P
from vibqa.play import v3

TELL = 45  # decisions without a gain before she is told
STOP = 100  # decisions of her own before the session ends as stalled
CHAIN = 2 * STOP  # steps of any kind: a chain of the harness's own that never ends must end too
SHOWN = 4
_NOTICE = re.compile(r"skill increased|you found|quest|journal|completed|added|level", re.I)


class Gains:
    def __init__(self) -> None:
        self.dry = 0  # the steps since the last gain
        self.own = 0  # those of them she decided on herself
        self.since: int | None = None  # the record the last gain came with
        self.last = ""  # what it was
        self._tried: Counter[str] = Counter()
        self._cells: set[int] = set()
        self._stages: set[tuple[Any, Any]] = set()
        self._news: set[tuple[Any, Any]] = set()  # what a quest said in a box of its own
        self._dead: set[Any] = set()
        self.foes: set[str] = set()  # whoever was seen alive and after her: a dead one is hostile no more
        self._most: dict[Any, int] = {}
        self._fresh = ""

    def see(self, rec: dict[str, Any]) -> None:
        """Take in one record, also the small steps between two decisions."""
        obs = rec.get("after")
        if isinstance(obs, dict) and (gain := self._gain(obs)):
            self._fresh = gain
        if rec.get("actor") != "model":
            return
        if self._fresh or self.since is None:
            self.dry = self.own = 0
            self.since, self.last, self._fresh = rec.get("turn"), self._fresh, ""
            self._tried.clear()
            return
        # The clicks of a persuasion are the harness's own, eight for one decision. They told life_01_034 that
        # she was going in circles, and she left the witness, the castle and the quest.
        led = (rec.get("decision") or {}).get("source") == "onward"
        if led and (rec.get("action") or {}).get("type") == "menu_select":
            return
        self.dry += 1
        self.own += not led
        self._tried[_label(rec)] += 1

    def _gain(self, obs: dict[str, Any]) -> str:
        out = ""
        cell = P.parse_hex_id(obs.get("cell_id"))
        if cell and cell not in self._cells:
            self._cells.add(cell)
            out = "a new place"
        stage = (obs.get("active_quest"), obs.get("active_quest_stage"))
        if stage[0] and stage not in self._stages:
            self._stages.add(stage)
            out = "a quest step"
        # Only the active quest has its stage in the observation.
        news = v3.quest_popup(obs)
        if said := (news.get("qadd_quest_name"), news.get("map_item_body")):
            if any(said) and said not in self._news:
                self._news.add(said)
                out = "a quest step"
        for r in obs.get("nearby") or ():
            ref = P.fmt_id(P.parse_hex_id(r.get("ref"))) if isinstance(r, dict) else None
            if not ref:
                continue
            if r.get("hostile") and not r.get("dead"):
                self.foes.add(ref)
            elif r.get("dead") and (r.get("hostile") or ref in self.foes) and ref not in self._dead:
                self._dead.add(ref)
                out = "a kill"
        held = obs.get("possessions") or {}
        if held.get("items_complete") and isinstance(held.get("items"), list):
            now: Counter[Any] = Counter()
            for i in held["items"]:
                if isinstance(i, dict) and type(i.get("count")) is int:
                    now[P.parse_hex_id(i.get("id"))] += i["count"]
            first = not self._most
            for fid, n in now.items():
                if n > self._most.get(fid, 0):
                    self._most[fid] = n
                    out = out if first else "an item"
        if any(isinstance(h, str) and _NOTICE.search(h) for h in obs.get("hud_since") or ()):
            out = "a skill or quest notice"
        return out

    def told(self) -> str | None:
        """The plain fact, and what she kept doing."""
        if self.dry < TELL:
            return None
        often = [f"{what} ({n} times)" for what, n in self._tried.most_common(SHOWN) if n > 2]
        return (f"You are going in circles: {self.dry} decisions without a kill, a new place, an item, a "
                "skill or a quest step."
                + (f" Mostly {', '.join(often)}." if often else "")
                + " More of the same will not help. Give up what you are trying here. Take another way, or "
                  "work on something else in another place.")

    @property
    def stuck(self) -> bool:
        return self.own >= STOP or self.dry >= CHAIN


def _label(rec: dict[str, Any]) -> str:
    """One decision in a few words, the same words for the same attempt."""
    action, seen = rec.get("action") or {}, rec.get("model_obs") or {}
    kind = str(action.get("type"))
    if kind in ("activate", "go_to", "attack", "retreat", "travel", "follow", "ask", "spar"):
        rows = [seen.get("target"), *(seen.get("nearby") or ()), *(seen.get("survey") or ())]
        ref = action.get("ref")
        if kind == "activate":
            row = seen.get("target") or {}
        elif kind == "travel":
            row = next((r for r in seen.get("survey") or () if r.get("i") == action.get("option")), {})
        else:
            row = next((r for r in rows if r and ref and r.get("ref") == ref), {})
        thing = row.get("name") or row.get("label") or row.get("ref") or ref or ""
        return f"{kind} {thing}".strip()
    if kind in ("menu_select", "press", "set_quantity", "drop"):
        menu = (seen.get("menu") or {}).get("kind")
        return f"steps in the {menu} menu" if menu else f"{kind} {action.get('key') or ''}".strip()
    if kind in ("survey", "consult", "fast_travel"):
        return f"{kind} {action.get('query') or action.get('topic') or ''}".strip()
    return kind
