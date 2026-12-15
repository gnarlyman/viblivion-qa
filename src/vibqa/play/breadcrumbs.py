"""Learn short, optional advice from observed effects. No quest names or progression script."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from typing import Any

from vibqa.play import protocol as P

Row = dict[str, Any]
WINDOW = {"retreat": 6, "escort": 10, "meet": 12, "key": 26, "exit": 48}


def digest(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _id(value: Any) -> str | None:
    return P.fmt_id(P.parse_hex_id(value))


def _live(raw: Row, ref: str) -> Row | None:
    return next((o for o in raw.get("nearby") or [] if _id(o.get("ref")) == ref), None)


def _distance(raw: Row, obj: Row) -> float:
    if raw.get("pos") and obj.get("pos"):
        return math.dist(raw["pos"], obj["pos"])
    return math.inf


def _keys(raw: Row) -> set[str] | None:
    bag = raw.get("possessions") or {}
    if not bag.get("items_complete") or "items" not in bag:
        return None
    return {
        _id(i["id"])
        for i in bag["items"]
        if P.FORM_TYPES.get(i.get("ft")) == "KEYM" and i.get("count", 0) > 0
    }


def _speaker(raw: Row, view: Row) -> str | None:
    menu = view.get("menu") or {}
    if raw.get("top_menu") != 1009 or menu.get("kind") != "dialogue":
        return None
    # Check the live tile, including when the skill has already advanced the voiced lines.
    shown = {t.get("s") for t in raw.get("menu_tiles") or [] if t.get("v") and t.get("s")}
    return next((s for s in menu.get("text", []) if s in shown), None)


def _target(raw: Row) -> str | None:
    return _id((raw.get("target") or {}).get("ref"))


def _activated(rec: Row, ref: str) -> bool:
    delivered = (rec.get("after") or {}).get("delivered") or {}
    return bool(
        rec["action"]["type"] == "activate" and _target(rec["before"]) == ref and delivered.get("key_down")
    )


def _crossed(rec: Row, ref: str, dest: str) -> bool:
    after = rec.get("after") or {}
    before = rec["before"]
    return (
        _activated(rec, ref)
        and before["target"].get("form_type") == 24
        and before.get("mode") == 1
        and _id(before.get("cell_id")) != dest
        and after.get("mode") == 1
        and _id(after.get("cell_id")) == dest
        and after.get("hp", 0) > 0
        and all((after.get("valid") or {}).get(k) for k in ("player", "cell"))
    )


def _phrases(lines: list[str]) -> Counter:
    counts = Counter()
    for line in lines:
        words = re.findall(r"\w+", line.casefold())
        counts.update({" ".join(words[i : i + 4]) for i in range(len(words) - 3)})
    return counts


def _named(view: Row, ref: str) -> Row:
    for obj in [view.get("target"), *view.get("nearby", []), *view.get("survey", [])]:
        if obj and obj.get("ref") == ref and not obj.get("static") and obj.get("name"):
            return obj
    return {}


def _actor(raw: Row, ref: str, *, dead: bool) -> bool:
    obj = _live(raw, ref)
    return bool(
        obj
        and obj.get("ft") in (35, 36)
        and obj.get("dead") == int(dead)
        and (dead or obj.get("hostile") == 0)
    )


def _arrived(rec: Row, ref: str) -> bool:
    before, after = rec["before"], rec.get("after") or {}
    return bool(
        _actor(after, ref, dead=False)
        and _target(after) == ref
        and _distance(after, _live(after, ref)) < 240
        and before.get("pos")
        and after.get("pos")
        and math.dist(before["pos"], after["pos"]) > 450
    )


def _transfer(rec: Row) -> set[str]:
    """Inventory deltas only on the container side of a physically clicked transaction."""
    after = rec.get("after") or {}
    delivered = after.get("delivered") or {}
    menu = rec["model_obs"].get("menu") or {}
    if not (
        rec["action"]["type"] == "menu_select"
        and rec["before"].get("top_menu") == 1008
        and menu.get("showing") == "container"
        and delivered.get("btn_down")
        and delivered.get("btn_up")
    ):
        return set()
    a, b = _keys(rec["before"]), _keys(after)
    return b - a if a is not None and b is not None else set()


def _describe(rule: Row) -> tuple[str, str]:
    name, kind = rule["name"], rule["kind"]
    if kind == "exit":
        return (
            f"Survey exits. When safe, take {name}. Check your target before activating.",
            f"Enter {rule['destination']} alive."
            if rule.get("destination") != rule.get("dest")
            else "Reach the other side alive.",
        )
    if kind == "key":
        return (
            f"Search {name} (dead) for {rule['item_name']}. Survey by name to locate the body.",
            f"Check inventory for {rule['item_name']}.",
        )
    if kind == "retreat":
        if rule.get("clearance"):
            return (
                f"Retreat from {name} and listen. A previous success reached about {rule['clearance']} "
                "horizontal units from it. If blocked short and the order repeats, sidestep to clear "
                "the obstruction before backing away again.",
                f"Dialogue opens with {rule['speaker']}.",
            )
        return (
            f"Retreat from {name} to make room, then listen. Reaching a wall can be fine.",
            f"Dialogue opens with {rule['speaker']}.",
        )
    if kind == "meet":
        return f"Approach {name} (alive) when safe.", f"Dialogue opens with {rule['speaker']}."
    return f"Follow {name} (alive) when the way opens.", f"Reach {name} beyond the current position."


def mine(session_id: str, turns: list[Row]) -> list[Row]:
    """Extract candidates from an audited passing trace. Never copy model prose, buttons or coordinates."""
    rows = [t for t in turns if t["actor"] == "model"]
    candidates: dict[str, Row] = {}
    cell = speaker = key = None
    closed_at = -100
    for i, rec in enumerate(rows):
        raw, view, action = rec["before"], rec["model_obs"], rec["action"]
        after = rec.get("after") or {}
        new_cell = _id(raw.get("cell_id"))
        if new_cell != cell:
            cell, speaker, key, closed_at = new_cell, None, None, -100
        if not cell:
            continue
        if heard := _speaker(raw, view):
            speaker = heard
            if (rec["result"].get("dialogue") or {}).get("outcome") == "closed":
                closed_at = i
        ref = action.get("ref") or _target(raw)
        if not ref or not (obj := _named(view, ref)) or not _live(raw, ref):
            continue
        name = obj["name"]
        params = {"cell": cell, "ref": ref, "name": name}
        evidence = rec
        kind = action["type"]
        dest = _id(after.get("cell_id"))
        if kind == "activate" and dest and _crossed(rec, ref, dest):
            place = (rec.get("model_obs_after") or {}).get("place") or obj.get("leads_to") or name
            params.update(kind="exit", dest=dest, destination=place, after_dialogue=speaker, key=key)
        elif kind == "activate" and _activated(rec, ref) and _actor(raw, ref, dead=True):
            if after.get("top_menu") != 1008:
                continue
            # Stop at the first close. A later container may belong to someone else.
            for item in rows[i + 1 : i + 13]:
                if item["before"].get("top_menu") != 1008:
                    break
                delta = _transfer(item)
                if len(delta) == 1:
                    # The inventory delta establishes the prerequisite even when the
                    # displayed label is ambiguous. Never guess which of several keys it was.
                    key = next(iter(delta))
                    options = item["model_obs"]["menu"]["options"]
                    clicked = next((o for o in options if o["i"] == item["action"]["option"]), {})
                    labels = [o["label"] for o in options if o.get("category") == "Keys"]
                    label = clicked.get("label") if clicked.get("category") == "Keys" else None
                    if clicked.get("label") == "Take All" and len(labels) == 1:
                        label = labels[0]
                    if label:
                        evidence = item
                        params.update(kind="key", item=key, item_name=label, after_dialogue=speaker)
                    break
        elif kind == "retreat" and _live(raw, ref).get("ft") == 24 and _distance(raw, _live(raw, ref)) <= 320:
            phrases = sorted(k for k, count in _phrases(view.get("heard", [])).items() if count > 1)
            if not phrases or not rec["result"].get("skill_turns"):
                continue
            for step in rows[i : i + 4]:
                if step is not rec and step["action"]["type"] not in ("listen", "wait"):
                    break
                if other := _speaker(step.get("after") or {}, step.get("model_obs_after") or {}):
                    evidence = step
                    params.update(kind="retreat", speaker=other, phrases=phrases[:5])
                    break
        elif kind == "go_to" and _actor(raw, ref, dead=False):
            if _speaker(after, rec.get("model_obs_after") or {}) == name:
                params.update(kind="meet", speaker=name)
                if speaker and speaker != name:
                    params["after_dialogue"] = speaker
            elif speaker and i - closed_at <= 3 and _arrived(rec, ref):
                params.update(kind="escort", after_dialogue=speaker)
        if "kind" not in params or not _directed(rec, params, turns):
            continue
        identity = digest(params)[:16]
        candidates.setdefault(
            identity,
            {
                "id": identity,
                "rule": params,
                "confidence": 0.5,
                "status": "candidate",
                "source": {
                    "session_id": session_id,
                    "turn": rec["model_turn"],
                    "evidence_turn": evidence["model_turn"],
                    "frame": evidence.get("frame"),
                },
                "wins": 0,
                "losses": 0,
            },
        )
    return list(candidates.values())


def _playable(raw: Row) -> bool:
    return bool(
        raw.get("mode") == 1
        and raw.get("hp", 0) > 0
        and all((raw.get("valid") or {}).get(k) for k in ("player", "cell"))
    )


def _fits(rule: Row, raw: Row, view: Row, heard: set[str]) -> bool:
    ref, kind = rule["ref"], rule["kind"]
    obj = _live(raw, ref)
    if not obj or _id(raw.get("cell_id")) != rule["cell"]:
        return False
    if rule.get("after_dialogue") and rule["after_dialogue"] not in heard:
        return False
    if kind == "retreat":
        return (
            obj.get("ft") == 24
            and rule["speaker"] not in heard
            and _distance(raw, obj) <= 320
            and bool(_phrases(view.get("heard") or []).keys() & set(rule["phrases"]))
        )
    if kind == "key":
        keys = _keys(raw)
        return (
            keys is not None
            and rule["item"] not in keys
            and _actor(raw, ref, dead=True)
            and _distance(raw, obj) < 1200
        )
    if kind == "exit":
        return obj.get("ft") == 24 and (not rule.get("key") or rule["key"] in (_keys(raw) or ()))
    if kind == "escort":
        return _actor(raw, ref, dead=False) and _distance(raw, obj) > 450
    return kind == "meet" and rule["speaker"] not in heard and _actor(raw, ref, dead=False)


def _directed(rec: Row, rule: Row, steps: list[Row]) -> bool:
    ref, kind = rule["ref"], rule["kind"]
    if (rec.get("decision") or {}).get("source") != "model":
        return False
    if kind in ("exit", "key") and _activated(rec, ref):
        if kind == "key":
            return _actor(rec["before"], ref, dead=True)
        return rec["before"]["target"].get("form_type") == 24
    action = rec["action"]
    target = action.get("ref")
    if action["type"] == "travel":
        target = next(
            (
                o.get("ref")
                for o in rec["model_obs"].get("survey") or []
                if o.get("i") == action["option"] and not o.get("static")
            ),
            None,
        )
    allowed = ("retreat",) if kind == "retreat" else ("go_to", "travel")
    span = rec["result"].get("skill_turns")
    if target != ref or action["type"] not in allowed or not span:
        return False
    # Both the session and the auditor keep a dense journal in physical turn order.
    for s in steps[span[0] : span[1] + 1]:
        if s["actor"] == "skill" and ((s.get("after") or {}).get("delivered") or {}).get("key_down"):
            return True
    return False


def review_retreat(rule: Row, vote: Row, turns: list[Row]) -> Row:
    """Resolve blocked movement only with corroborating speech in the same observation window."""
    if rule["kind"] != "retreat" or vote["state"] not in ("verified", "inconclusive") or "turn" not in vote:
        return vote
    directed = stalled = repeated = False
    distance = None
    for t in turns:
        if t["actor"] != "model" or not vote["shown_turn"] <= t["model_turn"] <= vote["turn"]:
            continue
        raw = t.get("after") or {}
        obj = _live(raw, rule["ref"])
        if _directed(t, rule, turns):
            if (
                not obj
                or obj.get("ft") != 24
                or not _playable(raw)
                or _id(raw.get("cell_id")) != rule["cell"]
            ):
                return vote
            directed = True
            distance = round(math.dist(raw["pos"][:2], obj["pos"][:2]))
            if t["result"].get("stop_reason") == "blocked" and math.dist(raw["pos"], t["before"]["pos"]) < 50:
                stalled = True
        elif directed and _playable(raw) and _id(raw["cell_id"]) == rule["cell"]:
            if _phrases(raw.get("hud_since") or []).keys() & set(rule["phrases"]):
                repeated = True
    if distance is None:
        return vote
    if vote["state"] == "verified":
        return {**vote, "distance": distance}
    if repeated and stalled:
        return {
            **vote,
            "distance": distance,
            "state": "failed",
            "live_state": vote["state"],
            "reason": f"A blocked retreat moved under 50 units and the order recurred after "
            f"input. Last retreat ended {distance} horizontal units from {rule['name']}.",
        }
    return vote


def dialogue_evidence(base: Row, turns: list[Row], votes: dict[str, Row]) -> dict[str, Row]:
    """A late conversation can explain a mistimed offer. It never retroactively earns credit."""
    meetings = defaultdict(list)
    for entry in base.get("entries", []):
        rule = entry["rule"]
        if rule["kind"] == "meet" and entry["status"] != "retired":
            meetings[rule["cell"], rule["speaker"]].append(entry)
    if not meetings:
        return {}
    prior: set[str] = set()
    early: dict[str, tuple[int, set[str]]] = {}
    evidence: dict[str, Row] = {}
    cell = None
    for t in turns:
        if t["actor"] != "model":
            continue
        raw, after = t["before"], t.get("after") or {}
        view = t["model_obs"]
        if cell != (here := _id(raw.get("cell_id"))):
            early.clear()
            cell = here
        if name := _speaker(raw, view):
            prior.add(name)
        uid = (t.get("breadcrumb") or {}).get("id")
        if uid and (votes.get(uid) or {}).get("state") in ("ignored", "inconclusive"):
            # Restrict possible cues to actual earlier speakers, not every bystander or enemy.
            nearby = view.get("nearby", [])
            counts = Counter(obj.get("name") for obj in nearby)
            peers = {
                obj["ref"] for obj in nearby
                if obj.get("name") in prior and counts[obj["name"]] == 1
                and obj.get("ref") and _actor(raw, obj["ref"], dead=False)
            }
            early[uid] = (t["model_turn"], peers)
        name = _speaker(after, t.get("model_obs_after") or {})
        if not name:
            continue
        prior.add(name)
        if _id(after.get("cell_id")) != cell or not _playable(raw):
            continue
        for entry in meetings.get((cell, name), ()):
            uid, rule = entry["id"], entry["rule"]
            offer = early.pop(uid, None)
            ref = rule["ref"]
            if not _actor(raw, ref, dead=False) or not (_directed(t, rule, turns) or _activated(t, ref)):
                continue
            # Use the dialogue frame itself. An actor can die during a long approach.
            # A sibling run may propose a delay we don't know about yet.
            details = evidence.setdefault(uid, {"alive": {}})
            for actor in after.get("nearby") or []:
                if actor.get("ft") in (35, 36) and actor.get("dead") == 0:
                    details["alive"].setdefault(_id(actor.get("ref")), t["model_turn"])
            if not offer or t["model_turn"] - offer[0] <= WINDOW["meet"] or "after_death" in details:
                continue
            changed = [r for r in offer[1] if r != ref and _actor(raw, r, dead=True)]
            if len(changed) == 1:
                details.update(after_death=changed[0], turns=[offer[0], t["model_turn"]])
    return evidence


def for_driver(hint: Row) -> Row:
    return {k: hint[k] for k in ("advice", "expected", "confidence")}


class Trail:
    """Per-attempt state only. All runs in a batch see the same frozen entries."""

    def __init__(self, snapshot: Row | None):
        self.areas = defaultdict(list)
        timing = (snapshot or {}).get("timing", {})
        # Variants of a meeting share one offer. Hold all of them only for an unambiguous cue.
        required = defaultdict(set)
        rejected = defaultdict(set)
        for e in sorted(
            (snapshot or {}).get("entries", []), key=lambda e: (-e["confidence"], "revision_of" not in e)
        ):
            if e["status"] == "retired":
                continue
            rule = e["rule"]
            self.areas[rule["cell"]].append(e)
            if cue := timing.get(e["id"]):
                context = (rule["cell"], rule["kind"], rule["ref"])
                rejected[context].update(cue.get("ruled_out", {}))
                if len(cue.get("witnesses", {})) >= 2:
                    required[context].add(cue["after_death"])
        self.timing = {}
        for context, refs in required.items():
            remaining = refs - rejected[context]
            if len(remaining) == 1:
                self.timing[context] = remaining.pop()
        self.offered = set()
        self.pending: dict[str, Row] = {}
        self.heard: set[str] = set()
        self.cell = None

    def checkpoint(self, raw: Row) -> Row | None:
        if self.heard and self.cell and self.cell == _id(raw.get("cell_id")):
            return {"cell": self.cell, "speakers": sorted(self.heard)}
        return None

    def restore(self, context: Row | None) -> None:
        """The next offer checks the live cell. No pending actions follow a reload."""
        if context:
            self.cell = context["cell"]
            self.heard = set(context["speakers"])

    def offer(self, raw: Row, view: Row) -> Row | None:
        cell = _id(raw.get("cell_id"))
        if cell and self.cell != cell:
            self.heard.clear()
            self.cell = cell
        if (
            view.get("mode") != "game"
            or not _playable(raw)
            or raw["hp"] < 0.4 * (view.get("max_hp") or 0)
            or any(
                o.get("hostile") and not o.get("dead") and _distance(raw, o) < 450
                for o in raw.get("nearby") or []
            )
        ):
            return None
        for entry in self.areas.get(cell, ()):
            r = entry["rule"]
            context = (cell, r["kind"], r["ref"])
            if context in self.offered or not _fits(r, raw, view, self.heard):
                continue
            prerequisite = self.timing.get(context)
            if prerequisite and not _actor(raw, prerequisite, dead=True):
                continue
            self.offered.add(context)
            advice, expected = _describe(r)
            hint = {k: entry[k] for k in ("id", "source", "confidence", "status")}
            hint.update(turn=view["turn"], advice=advice, expected=expected)
            self.pending[entry["id"]] = dict(rule=r, hint=hint, followed=False, blocks=0, opened=False)
            return hint
        return None

    def observe(self, rec: Row, steps: list[Row]) -> list[Row]:
        before, after = rec["before"], rec.get("after") or {}
        turn, events = rec["model_turn"], []
        speaker = _speaker(after, rec.get("model_obs_after") or {})
        for name in (_speaker(before, rec["model_obs"]), speaker):
            if name:
                self.heard.add(name)
        for uid, p in list(self.pending.items()):
            hint, r = p["hint"], p["rule"]
            kind, ref = r["kind"], r["ref"]
            base = {**hint, "turn": turn, "shown_turn": hint["turn"]}
            directed = _directed(rec, r, steps)
            if directed and not p["followed"]:
                events.append(
                    dict(base, state="followed", reason="Input delivered for the suggested target.")
                )
                p["followed"] = True
            effect = None
            failure = None
            if directed and kind == "exit" and _crossed(rec, ref, r["dest"]):
                effect = f"Entered {r['destination']} through {r['name']} alive."
            if directed and kind == "escort" and _arrived(rec, ref):
                effect = f"Reached the living {r['name']} after moving over 450 units."
            if p["followed"] and kind in ("meet", "retreat") and speaker == r["speaker"]:
                effect = f"Dialogue opened with {speaker}."
            if kind == "key":
                if p["opened"] and r["item"] in _transfer(rec):
                    effect = f"Inventory gained {r['item_name']} from {r['name']}."
                p["opened"] = bool(
                    after.get("top_menu") == 1008 and (p["opened"] or (directed and _activated(rec, ref)))
                )
            changed = _playable(after) and _id(after.get("cell_id")) != r["cell"]
            if changed and kind == "exit" and directed and _activated(rec, ref) and not effect:
                failure = "The suggested door led to a different area."
            if directed and kind != "retreat" and _playable(after):
                if (
                    rec["result"].get("stop_reason") == "stuck"
                    and math.dist(before["pos"], after["pos"]) < 50
                ):
                    p["blocks"] += 1
                else:
                    p["blocks"] = 0
                if p["blocks"] >= 3:
                    failure = "Three attempts at this target were blocked with negligible movement."
            if effect or failure:
                state, reason = ("verified", effect) if effect else ("failed", failure)
            elif changed or turn - hint["turn"] >= WINDOW[kind] or not after or after.get("hp", 1) <= 0:
                state = "inconclusive" if p["followed"] else "ignored"
                reason = "No attributable outcome before leaving the area, death, stop or expiry."
            else:
                continue
            events.append(dict(base, state=state, reason=reason))
            del self.pending[uid]
        return events
