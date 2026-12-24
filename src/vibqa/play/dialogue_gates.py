"""Disposition gates and costs from the master file's dialogue conditions and result scripts.

AI-258: Orgnolf's account for Canvas the Castle is on the topic "Gather Clues". The response with
the account needs GetIsID Orgnolf and GetDisposition >= 60; below that the same topic refuses.
DeepSeek bribed him to 65 and 69 but kept asking "Investigation", then chose "Yes, I accuse you
of the crime." without evidence. Those responses run ModDisposition player -10/-20/-30 (one also
sets the quest's mistake stage), and his disposition fell back to 59. Read both facts so dialogue
and persuasion screens can say which topic opens at what disposition, and which choice costs it.

AI-379: the game lights up a topic with something new behind it. Quill-Weave confesses under "I saw you
outside Arvena's house.", but the quest only moves with her "Mountain Lions". onward_try left it unasked in
five talks and went back and forth between her and Arvena for 90 decisions. `moves` has the topics whose
response to one person applies at a stage of a quest and sets a later one.
"""

from __future__ import annotations

import operator
import re
import struct
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from vibqa.play import esm_names as E

_GET_STAGE = 58
_GET_IS_ID = 72
_GET_DISPOSITION = 76
_COMPARE = (operator.eq, operator.ne, operator.gt, operator.ge, operator.lt, operator.le)
_DELETED = 0x20
_TOPIC_CHILDREN = 7
_MOD_DISPOSITION = re.compile(r"(?<![\w.])moddisposition\s+player\s+(-?\d+)", re.I)
_SET_STAGE = re.compile(r"\bsetstage\b", re.I)
_SETS = re.compile(r"\bsetstage\s+(\w+)[\s,]+(\d+)", re.I)


@dataclass(frozen=True)
class Gates:
    # {speaker (casefolded): {topic: lowest disposition that opens a response}}
    opens: dict[str, dict[str, int]] = field(default_factory=dict)
    # {(speaker casefolded or "", topic casefolded): (largest disposition loss, also sets a stage)}
    costs: dict[tuple[str, str], tuple[int, bool]] = field(default_factory=dict)
    # {(speaker, topic), both casefolded: ((quest, ((comparison, stage), ...), the stage it sets), ...)}
    moves: dict[tuple[str, str], tuple[tuple[int, tuple[tuple[int, float], ...], int], ...]] = field(
        default_factory=dict)

    def __bool__(self) -> bool:
        return bool(self.opens or self.costs or self.moves)

    def moves_on(self, speaker: str, topic: str, stages: dict[int, int]) -> int | None:
        """The quest this person's answer moves on, with the quests at these stages."""
        key = speaker.casefold(), " ".join(topic.casefold().split())
        for quest, needs, then in self.moves.get(key, ()):
            at = stages.get(quest)
            if at is not None and then > at and all(_COMPARE[op](at, value) for op, value in needs):
                return quest
        return None

    def cost(self, speaker: str, topic: str) -> tuple[int, bool] | None:
        # Responses for any speaker apply to this one as well: take the worst of both.
        key = topic.casefold()
        found = [c for c in (self.costs.get((speaker.casefold(), key)), self.costs.get(("", key))) if c]
        if not found:
            return None
        return max(c[0] for c in found), any(c[1] for c in found)


@lru_cache(maxsize=2)
def catalog(esm_path: Path) -> Gates:
    """Only direct conditions count: a GetIsID speaker, GetDisposition > or >= a literal, no OR.

    A name shared by several NPC records is ambiguous and is left out of speaker keys.
    """
    buf = memoryview(Path(esm_path).read_bytes())
    kind, header_size, _, _ = E._REC.unpack_from(buf)
    if kind != b"TES4":
        return Gates()
    names: dict[int, str] = {}
    topics: dict[int, str] = {}
    gates: dict[tuple[int, int], int] = {}
    losses: dict[tuple[int | None, int], tuple[int, bool]] = {}
    quests: dict[str, int] = {}
    steps: list[tuple[int, int, dict[int, list[tuple[int, float]]], list[tuple[str, str]]]] = []

    def walk(off: int, end: int, topic: int | None = None) -> None:
        while off + E._REC.size <= end:
            if buf[off : off + 4] == b"GRUP":
                _, size, label, group = E._GRP.unpack_from(buf, off)
                start, stop = off + E._GRP.size, off + size
                if not start <= stop <= end:
                    raise ValueError("Invalid ESM group size")
                if group == 0 and label in (b"DIAL", b"NPC_", b"QUST"):
                    walk(start, stop)
                elif group == _TOPIC_CHILDREN:
                    walk(start, stop, struct.unpack("<I", label)[0])
                off = stop
                continue
            kind, size, flags, form = E._REC.unpack_from(buf, off)
            body = off + E._REC.size
            off = body + size
            if off > end:
                raise ValueError("Invalid ESM record size")
            if flags & _DELETED or kind not in (b"NPC_", b"DIAL", b"INFO", b"QUST"):
                continue
            fields = list(E._subrecords(E._record_data(buf, body, size, flags)))
            if kind == b"QUST":
                if name := next((E._zstr(v) for t, v in fields if t == b"EDID"), ""):
                    quests[name.casefold()] = form
                continue
            if kind in (b"NPC_", b"DIAL"):
                full = next((E._zstr(v) for t, v in fields if t == b"FULL"), "")
                if full:
                    (names if kind == b"NPC_" else topics)[form] = full
                continue
            if topic is None:
                continue
            speaker = needs = None
            plain = True
            at: dict[int, list[tuple[int, float]]] = {}
            for tag, value in fields:
                if tag not in (b"CTDA", b"CTDT") or len(value) < 20:
                    continue
                flag, limit, function, param = struct.unpack_from("<B3xfII", value)
                if flag & 1:  # OR'd with the next condition: not a plain requirement
                    plain = False
                    break
                op = flag >> 5
                if function == _GET_IS_ID and op == 0 and limit == 1:
                    speaker = param
                elif function == _GET_DISPOSITION and op in (2, 3) and 0 <= limit <= 100:
                    needs = int(limit) + (1 if op == 2 else 0)
                elif function == _GET_STAGE and op < len(_COMPARE) and not flag & 4:  # 4: against a global
                    at.setdefault(param, []).append((op, limit))
            if plain and speaker is not None and needs is not None:
                gates[(speaker, topic)] = min(gates.get((speaker, topic), 101), needs)
            script = " ".join(E._zstr(v) for t, v in fields if t == b"SCTX")
            loss = max((-int(m.group(1)) for m in _MOD_DISPOSITION.finditer(script)), default=0)
            if loss > 0:
                key = (speaker if plain else None, topic)
                old = losses.get(key, (0, False))
                losses[key] = (max(old[0], loss), old[1] or bool(_SET_STAGE.search(script)))
            elif plain and speaker is not None and at and (sets := _SETS.findall(script)):
                steps.append((speaker, topic, at, sets))

    walk(E._REC.size + header_size, len(buf))
    owners: dict[str, set[int]] = {}
    for form, name in names.items():
        owners.setdefault(name.casefold(), set()).add(form)

    def speaker_key(form: int | None) -> str | None:
        if form is None:
            return ""
        name = names.get(form, "").casefold()
        return name if name and len(owners[name]) == 1 else None

    opens: dict[str, dict[str, int]] = {}
    for (speaker, topic), needs in gates.items():
        if (who := speaker_key(speaker)) and (title := topics.get(topic)) and needs <= 100:
            opens.setdefault(who, {})[title] = needs
    costs: dict[tuple[str, str], tuple[int, bool]] = {}
    for (speaker, topic), (loss, stage) in losses.items():
        who, title = speaker_key(speaker), topics.get(topic)
        if who is None or not title or title.casefold() == "greeting":
            continue
        # A response for any speaker also covers a named one; keep the worst case per key.
        for key in {(who, title.casefold()), ("", title.casefold())}:
            old = costs.get(key, (0, False))
            costs[key] = (max(old[0], loss), old[1] or stage)
    moves: dict[tuple[str, str], list] = {}
    for speaker, topic, at, sets in steps:
        who, title = speaker_key(speaker), " ".join(topics.get(topic, "").casefold().split())
        if not who or not title or title in ("greeting", "hello", "goodbye"):
            continue
        for name, stage in sets:
            if needs := at.get(quest := quests.get(name.casefold())):
                moves.setdefault((who, title), []).append((quest, tuple(needs), int(stage)))
    return Gates(opens, costs, {k: tuple(v) for k, v in moves.items()})


MOST_BRIBES = 6
SMALL_CHANGE = 0.05  # of her gold: worth paying for an answer she asked for
_WHEEL_WORDS = {"bribe", "rotate", "done", "admire", "boast", "coerce", "joke", "disposition maxed"}


def _speaker(menu: dict, gates: Gates) -> str | None:
    """The person's name. A persuasion screen's text starts with wheel labels (v17e: ['Bribe',
    'Orok gro-Ghoth', ...] made "Bribe" the speaker, so no gate or bribe advice was shown)."""
    text = [t for t in menu.get("text") or () if isinstance(t, str) and t.strip()]
    known = {s for s in gates.opens} | {s for s, _ in gates.costs if s}
    for t in text:
        if t.casefold() in known:
            return t
    return next((t for t in text if t.casefold() not in _WHEEL_WORDS), None)


def bribes(offer: dict, score: int, needs: int) -> tuple[int, int] | None:
    """(payments, gold) that bring somebody to `needs`. The price stays. The bonus is a share of what is
    missing to 100: 11, 9 and 7 for Chanel at 55, 61 and 67."""
    gold, bonus = offer.get("gold"), offer.get("disposition_bonus")
    if type(gold) is not int or type(bonus) is not int or not 0 <= score < needs <= 100:
        return None
    share, at, n = bonus / (100 - score), score, 0
    while at < needs and n < MOST_BRIBES:
        at, n = at + max(1, int(share * (100 - at))), n + 1
    return (n, n * gold) if at >= needs else None


def annotate(menu: dict | None, gates: Gates | None, seen: dict[str, int] | None = None) -> None:
    """Persuasion: name the topics a higher disposition opens. Dialogue: mark gated and costly choices.

    `seen` remembers the last disposition shown on this speaker's persuasion screen.
    """
    if not menu or not gates or menu.get("kind") not in ("dialogue", "persuasion"):
        return
    speaker = _speaker(menu, gates)
    if speaker is None:
        return
    gated = gates.opens.get(speaker.casefold(), {})
    if menu["kind"] == "persuasion":
        offer = menu.get("persuasion") or menu.get("wheel")
        score = offer.get("disposition") if isinstance(offer, dict) else None
        if type(score) is not int:
            return
        if seen is not None:
            seen[speaker.casefold()] = score
        above = sorted((needs, topic) for topic, needs in gated.items() if needs > score)
        if not above:
            return
        bribe = offer.get("bribe") if isinstance(offer.get("bribe"), dict) else {}
        paid = bribe.get("disposition_if_paid")
        rows = []
        for needs, topic in above[:3]:
            row = {"topic": topic, "needs_disposition": needs}
            if type(paid) is int:
                row["bribe_reaches_it"] = paid >= needs
            rows.append(row)
        if type(paid) is int and bribe:
            needs, topic = above[0]
            # The game data names the topic; it replaces the guess to repeat whichever topic was refused.
            due, left = bribes(bribe, score, needs), bribe.get("gold_if_paid")
            purse = left + bribe["gold"] if due and type(left) is int else 0
            # Olav's answer took two bribes of 45 gold. "Raise disposition another way first" sent
            # shara_after_048 to him seven times, with 2,783 gold in her pocket (AI-442).
            bribe["likely_worth_it"] = (
                f"One payment reaches {paid}, and {topic} needs {needs}: about {due[0]} payments, {due[1]} "
                f"gold of your {purse}." + (" That is little. Pay it if you need the answer, then choose "
                                       f"{topic}." if due[1] <= SMALL_CHANGE * purse else "")
                if paid < needs and due and due[1] <= purse else
                f"Paying reaches {paid}, enough for {topic} (needs {needs}). If you need it and can spare "
                f"the gold, pay, then choose {topic} itself, not the topic that was refused."
                if paid >= needs else
                f"Paying reaches only {paid}; {topic} needs {needs}. Raise disposition another way first."
            )
        offer["opens_at_higher_disposition"] = {
            "topics": rows,
            "source": "Game dialogue conditions for this person. Ask that exact topic once disposition is "
                      "high enough; a topic may also need a quest stage, so check the reply.",
        }
        return
    last = (seen or {}).get(speaker.casefold())
    # After a restart no persuasion screen is remembered, but this speaker's other topics carry the
    # latest score as [before, after] (v15v: Investigation showed [56, 62] while Gather Clues needed 60).
    for option in menu.get("options", []):
        for key in ("disposition_since_reply", "same_reply_after_gain"):
            pair = option.get(key)
            if isinstance(pair, list) and len(pair) == 2 and type(pair[1]) is int and type(last) is not int:
                last = pair[1]
    for option in menu.get("options", []):
        label = option.get("label")
        if not isinstance(label, str):
            continue
        if (needs := gated.get(label)) is not None:
            gate: dict = {"needs_disposition": needs}
            if type(last) is int:
                gate["last_seen_disposition"] = last
                gate["met"] = last >= needs
                if last >= needs:
                    gate["hint"] = (
                        f"Disposition {last} meets the {needs} this person needs for {label}. Ask {label} "
                        "now. Hearing it from someone else is not this person's answer."
                    )
            option["disposition_gate"] = gate
        if cost := gates.cost(speaker, label):
            loss, stage = cost
            option["lowers_disposition"] = {
                "up_to": loss,
                "note": "In the game data some replies to this choice lower this person's disposition"
                        + (" and can move the quest to another stage, which may be a worse outcome"
                           if stage else "")
                        + ". Only choose it when the guide and your journal evidence support it.",
            }
