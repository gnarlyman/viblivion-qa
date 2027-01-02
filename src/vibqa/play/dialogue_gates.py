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

AI-456: some answers are for whoever carries a thing. Carius hears nothing about Gelebourne without his
journal, and shara_after_055 had read it, left it in the room, and asked Carius three times over. The gate
sent her: one answer of his about Raynil needs a disposition of 70, and the quest was long past that one.

AI-475: some answers take gold, and the result script says how much.

AI-791: some refusals end the talk. batch1_knight asked Orgnolf for his account in nine talks, was thrown
out of each, and never came to win him over first. `turned_away` has the topics to leave alone until then.

AI-663: some hang on a variable of a script that nobody outside the game can read. Countess Umbranox sends
soldiers to Bruma once the gate before Anvil is closed. rt_shara_41 had asked her before that, closed the
gate, came back three times and did not ask again. `stirs` has the topics where one person has any answer that
sets a stage of a quest: they are worth another question when things have moved on.

AI-1227: to a question of theirs, often just one answer goes on with the quest. Eridor asked batch1_knight_228
where the vampires are. She named Bloodcrust Cavern, the first of three answers, where "They're already dead."
was the third. He never asked again, and no quest of hers could end there without blood any more. `asks` has
the answers to each question, with the stages that each of them leads to.
"""

from __future__ import annotations

import operator
import re
import struct
from dataclasses import dataclass, field, replace
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import protocol as P

_GOLD = 0xF
_GET_ITEM_COUNT = 47
_GET_STAGE = 58
_GET_IS_ID = 72
_GET_DISPOSITION = 76
_COMPARE = (operator.eq, operator.ne, operator.gt, operator.ge, operator.lt, operator.le)
_GOODBYE = 1  # among the flags of an answer
_HEALTH = 21  # where the attributes of a person have it
_MOD_DISPOSITION = re.compile(r"(?<![\w.])moddisposition\s+player\s+(-?\d+)", re.I)
_SET_STAGE = re.compile(r"\bsetstage\b", re.I)
_PAYS = re.compile(r"\bremoveitem\s+(?:gold001|0*f)\b[\s,]+(\d+)", re.I)
_SETS = re.compile(r"\bsetstage\s+(\w+)[\s,]+(\d+)", re.I)
_SETS_ANY = re.compile(r"\bsetstage\s+\"?(\w+)\"?[\s,]+(\d+)", re.I)
_LIKED = re.compile(r"\bgetdisposition\s+player\s*(>=?)\s*(\d+)")  # in a script, all in small letters
_AT = re.compile(r"\bgetstage\s+(\w+)\s*(==|!=|>=|<=|>|<)\s*(\d+)")
_SIGNS = ("==", "!=", ">", ">=", "<", "<=")  # as in _COMPARE
_STARTS = re.compile(r"\bstartquest\s+\"?(\w+)\"?", re.I)


@dataclass(frozen=True)
class Reply:
    """One of the answers to a topic. The game gives the first whose conditions hold."""
    who: str = ""  # casefolded, "" for anybody
    at: tuple[tuple[int, int, float], ...] = ()  # (quest, comparison, stage)
    needs: int | None = None  # disposition
    items: tuple[tuple[int, int, float], ...] = ()  # (item, comparison, how many the player carries)
    known: bool = True  # whether these are all of its conditions
    loss: int = 0  # of disposition
    moves: bool = False  # sets a stage as well
    quest: int = 0  # whose answer it is: that of a quest that is over is not given any more
    gold: int = 0  # it takes from the player
    to: int | None = None  # the stage it sets of its own quest
    way: int | None = None  # the stage that is set by what she can ask or say only after this answer
    ends: bool = False  # the talk is over with it
    choices: tuple[str, ...] = ()  # what she can say to it, casefolded

    def lacks(self, pack: dict[int, int]) -> tuple[tuple[int, int], ...]:
        """(item, how many) it wants to see and she does not carry."""
        wanted = ((item, int(n) + (op == 2)) for item, op, n in self.items if op in (0, 2, 3))
        return tuple((item, n) for item, n in wanted if pack.get(item, 0) < n)

    def fits(self, stages: dict[int, int], score: int | None,
             pack: dict[int, int] | None = None) -> bool | None:
        """None when it cannot be told."""
        sure = self.known
        for item, op, n in self.items:
            if pack is None:
                sure = False
            elif not _COMPARE[op](pack.get(item, 0), n):
                return False
        for quest, op, value in self.at:
            if quest not in stages:
                sure = False
            elif not _COMPARE[op](stages[quest], value):
                return False
        if self.needs is not None:
            if type(score) is not int:
                sure = False
            elif score < self.needs:
                return False
        return True if sure else None


GREETING = "GREETING"  # the title it has in the game's data. Nobody can ask for it: they say it first


@dataclass(frozen=True)
class Gates:
    # {speaker (casefolded): {topic: lowest disposition that opens a response}}
    opens: dict[str, dict[str, int]] = field(default_factory=dict)
    # {topic casefolded: every answer to it, in the game's order}, of topics where one costs disposition, or
    # is only for whoever they like or whoever carries a thing
    replies: dict[str, tuple[Reply, ...]] = field(default_factory=dict)
    # {(speaker, topic), both casefolded: ((quest, ((comparison, stage), ...), the stage it sets), ...)}
    moves: dict[tuple[str, str], tuple[tuple[int, tuple[tuple[int, float], ...], int], ...]] = field(
        default_factory=dict)
    # {(speaker, topic), both casefolded: the quests that one of their answers to it can move}
    stirs: dict[tuple[str, str], frozenset[int]] = field(default_factory=dict)
    # {(speaker or "", topic), both casefolded: quests started/set from stage 0 by StartQuest/SetStage}
    starts: dict[tuple[str, str], frozenset[int]] = field(default_factory=dict)
    # {speaker (casefolded): one {answer, casefolded: {quest: (the stage it leads to, title)}} per question}
    asks: dict[str, tuple[dict[str, dict[int, tuple[int, str]]], ...]] = field(default_factory=dict)
    # {(speaker, topic), both casefolded: for each answer of their own, in the game's order, the stages that
    # it asks for}, of topics where one asks for any
    staged: dict[tuple[str, str], tuple[tuple[tuple[int, int, float], ...], ...]] = field(
        default_factory=dict)

    def __bool__(self) -> bool:
        return bool(self.opens or self.replies or self.moves or self.stirs or self.starts or self.asks)

    def goes_on(self, speaker: str, answers: set[str], stages: dict[int, int]) -> tuple[str, str] | None:
        """(the one of these answers, casefolded, that takes a quest she has further, its title). None when
        several do, or when it depends on which question this is."""
        found = set()
        for question in self.asks.get(speaker.casefold(), ()):
            if answers <= question.keys():
                on = {label: title for label in answers for quest, (stage, title) in question[label].items()
                      if stage > stages.get(quest, stage)}
                found.add(next(iter(on.items())) if len(on) == 1 else None)
        return found.pop() if len(found) == 1 else None

    def _said(self, speaker: str, topic: str) -> list[Reply]:
        return [r for r in self.replies.get(topic.casefold(), ()) if r.who in ("", speaker.casefold())]

    def answer(self, speaker: str, topic: str, stages: dict[int, int],
               still: set[int] | frozenset[int]) -> int | None:
        """Which of their answers to this her quests bring now, if it is one for a quest that is `still` open.
        What else an answer may ask for is left out: that does not change with the quest."""
        for n, at in enumerate(self.staged.get((speaker.casefold(), topic.casefold()), ())):
            if all(_COMPARE[op](stages.get(quest, 0), value) for quest, op, value in at):
                return n if any(quest in still for quest, _, _ in at) else None
        return None

    def gated(self, speaker: str, stages: dict[int, int] | None = None,
              score: int | None = None) -> dict[str, int]:
        """{topic: the disposition it takes} for what this person can still say, with the quests at these
        stages. An answer the game never gets to is no reason to win anybody over (AI-456).

        The answer that moves the quest counts, where there is one. Soris Arenim has three refusals, for 30,
        50 and less, and sells the staff at 70. life_01_038 asked him five times at 41 and 59, and was told
        each time that he liked it well enough (AI-485). So does the one that opens the way to it: Volanaro
        has an excuse at 50, and at 70 he offers a deal, and the stage is set two answers later."""
        out, stages = {}, stages or {}
        for topic, needs in self.opens.get(speaker.casefold(), {}).items():
            rows, found, onward = self._said(speaker, topic), [], []
            for reply in rows:
                if reply.needs is not None and (topic != GREETING or reply.choices or reply.moves) and (
                        reply.fits(stages, 100) is not False):
                    found.append(reply.needs)
                    to = reply.to if reply.moves else reply.way
                    if (reply.moves or reply.way) and not reply.loss and reply.quest in stages and (
                            to is None or to > stages[reply.quest]):
                        onward.append(reply.needs)
                if reply.fits(stages, score):
                    break
            if found or not rows:
                out[topic] = min(onward or found, default=needs)
        return out

    def turned_away(self, speaker: str, stages: dict[int, int] | None = None,
                    score: int | None = None) -> dict[str, int]:
        """{topic: the disposition it takes} where asking any sooner ends the talk. A disposition that she has
        not seen yet counts as too low: a look at it costs nothing, and being shown the door does."""
        out, now = {}, -1 if score is None else score
        for topic, needs in self.gated(speaker, stages, score).items():
            said = (r for r in self._said(speaker, topic) if r.fits(stages or {}, now) is not False)
            if now < needs and (first := next(said, None)) and first.ends:
                out[topic] = needs
        return out

    def leads(self, speaker: str, stages: dict[int, int] | None = None) -> dict[str, tuple[int, str]]:
        """{topic, casefolded: (the disposition it takes, the answer)} where they ask her something back, and
        one of her answers moves a quest once they like her well enough for it.

        "Accuse" is open to anybody, and Chanel confesses at 70. canvas_1 had all three clues, accused her at
        about 50, and had nothing for the Countess (AI-794)."""
        out, stages, who = {}, stages or {}, speaker.casefold()
        gated = {t.casefold(): (needs, t) for t, needs in self.gated(speaker, stages).items()}
        for topic, rows in self.replies.items():
            for reply in rows if gated and topic != GREETING.casefold() else ():
                if reply.who not in ("", who) or not reply.choices or reply.fits(stages, None) is False:
                    continue
                found = [gated[c] for c in reply.choices if c in gated and any(
                    r.needs == gated[c][0] and r.moves and r.quest in stages and (
                        r.to is None or r.to > stages[r.quest]) for r in self._said(speaker, c))]
                if found:
                    out[topic] = min(found)
        return out

    def shows(self, speaker: str, topic: str, stages: dict[int, int] | None, score: int | None,
              pack: dict[int, int] | None, past: Any = ()) -> tuple[bool, tuple[tuple[int, int], ...]] | None:
        """(whether she carries it, ((item, how many), ...)) when this person has an answer for whoever
        carries something, and nothing that is said before it gets in the way. What belongs to a quest she
        has not begun is for her to find out. `past`: quests that are over and things she has handed over."""
        for reply in self._said(speaker, topic) if pack is not None and topic != "Goodbye" else ():
            wanted = reply.lacks({})
            if wanted and reply.who and not reply.gold and reply.quest not in past and all(
                    quest in (stages or {}) and quest not in past for quest, _, _ in reply.at) and not any(
                    item in past for item, _ in reply.lacks(pack)):
                lacks = reply.lacks(pack)
                held = {**pack, **dict(lacks)}  # as if she had it
                if reply.fits(stages or {}, score, held) is not False:
                    return not lacks, lacks or wanted
            if reply.fits(stages or {}, score, pack):
                break
        return None

    @cached_property
    def _bearers(self) -> dict[int, list[tuple[str, tuple[tuple[int, int], ...], Reply]]]:
        """By quest: (topic, what it takes, the answer). A few hundred answers of twenty thousand."""
        out: dict[int, list[tuple[str, tuple[tuple[int, int], ...], Reply]]] = {}
        for topic, rows in self.replies.items():
            for r in rows if topic != GREETING.casefold() else ():
                if r.who and not r.gold and (wanted := r.lacks({})):
                    out.setdefault(r.quest, []).append((topic, wanted, r))
        return out

    def takes(self, quest: int, stages: dict[int, int]) -> list[tuple[str, tuple[tuple[int, int], ...], str]]:
        """(topic, ((item, how many), ...), who) for every answer of this quest to whoever carries something,
        with the quests at these stages."""
        return [(topic, wanted, r.who) for topic, wanted, r in self._bearers.get(quest, ()) if all(
            at in stages and _COMPARE[op](stages[at], value) for at, op, value in r.at)]

    def price(self, speaker: str, topic: str, stages: dict[int, int] | None = None,
              score: int | None = None) -> Reply | None:
        """The answer that this person gives now to whoever has the gold for it."""
        for reply in self._said(speaker, topic):
            fits = reply.fits(stages or {}, score, {_GOLD: 10 ** 9})
            if fits is not False and reply.gold and reply.who:  # not a room of who knows whom
                return reply
            if fits:
                break
        return None

    def moves_to(self, speaker: str, topic: str, stages: dict[int, int]) -> tuple[int, int] | None:
        """(the quest this person's answer moves on, the stage it sets), with the quests at these stages."""
        key = speaker.casefold(), " ".join(topic.casefold().split())
        for quest, needs, then in self.moves.get(key, ()):
            at = stages.get(quest)
            if at is not None and then > at and all(_COMPARE[op](at, value) for op, value in needs):
                return quest, then
        return None

    def moves_on(self, speaker: str, topic: str, stages: dict[int, int]) -> int | None:
        """The quest alone."""
        found = self.moves_to(speaker, topic, stages)
        return found and found[0]

    def starts_all(self, speaker: str, topic: str, stages: dict[int, int] | None = None,
                   done: set[int] | None = None) -> tuple[int, ...]:
        """Unstarted quests whose StartQuest or stage-0 SetStage result script fires on this topic."""
        norm = " ".join(topic.casefold().split())
        if not norm or not self.starts:
            return ()
        started = stages or {}
        finished = done or set()
        found: list[int] = []
        for who in (speaker.casefold(), ""):
            for quest in sorted(self.starts.get((who, norm), ())):
                if quest not in started and quest not in finished and quest not in found:
                    found.append(quest)
        return tuple(found)

    def starts_quest(self, speaker: str, topic: str, stages: dict[int, int] | None = None,
                     done: set[int] | None = None) -> int | None:
        """The first unstarted quest started by this topic, or None."""
        found = self.starts_all(speaker, topic, stages, done)
        return found[0] if found else None

    def cost(self, speaker: str, topic: str, stages: dict[int, int] | None = None,
             score: int | None = None) -> tuple[int, bool] | None:
        """The worst this may do now: (loss of disposition, whether it also sets a stage).

        life_01_035 had all the evidence against Chanel, and backed out of the accusation four times: it was
        shown what accusing Orgnolf costs, and what accusing her without evidence does (AI-445)."""
        found = []
        for reply in self._said(speaker, topic):
            fits = reply.fits(stages or {}, score)
            if fits is False:
                continue
            if reply.loss:
                found.append(reply)
            if fits:
                break  # what comes after this one is not said
        return (max(r.loss for r in found), any(r.moves for r in found)) if found else None


def _once_liked(script: str, quests: dict[str, int]) -> list[Reply]:
    """What a person's own script waits for: Ajum-Kajin gives in at 70, and at 90 once more. Nothing that he
    says tells of it. The stage it sets lets him greet her in another way."""
    from vibqa.play import levers

    out, text = [], re.sub(r";[^\r\n]*", "", script).casefold()
    for line, guards in levers._guarded(levers._block(text, "gamemode")) if "getdisposition" in text else ():
        asks = " && ".join(guards)
        liked, sets, at = _LIKED.search(asks), _SETS.match(line), _AT.findall(asks)
        if liked and sets and "||" not in asks and all(name in quests for name, _, _ in at) and (
                sets[1] in quests):
            out.append(Reply(
                at=tuple((quests[name], _SIGNS.index(op), float(n)) for name, op, n in at), known=False,
                needs=int(liked[2]) + (liked[1] == ">"), moves=True, quest=quests[sets[1]], to=int(sets[2])))
    return out


def catalog(esm_path: Path, plugins: E.Plugins = None) -> Gates:
    """Only direct conditions count: a GetIsID speaker, GetDisposition > or >= a literal, no OR.

    A name shared by several living people is ambiguous and is left out of speaker keys.
    """
    return _catalog(*E.active(Path(esm_path), plugins))


@lru_cache(maxsize=2)
def _catalog(paths: E.Files, signature: str) -> Gates:
    names: dict[int, str] = {}
    topics: dict[int, str] = {}
    gates: dict[tuple[int, int], int] = {}
    replies: dict[int, list[tuple[int | None, Reply, list[tuple[str, str]]]]] = {}
    said_back: dict[int, list[tuple[int, ...]]] = {}  # the choices of each reply, in the same order
    opened: dict[int, list[tuple[int, ...]]] = {}  # and the topics that she can ask about from then on
    quests: dict[str, int] = {}
    steps: list[tuple[int, int, dict[int, list[tuple[int, float]]], list[tuple[str, str]]]] = []
    starters: list[
        tuple[int | None, int, dict[int, list[tuple[int, float]]], list[tuple[str, str]], list[str]]
    ] = []
    titles: dict[int, str] = {}  # of the quests
    scripts: dict[int, str] = {}
    scripted: dict[int, int] = {}  # which of them a person has
    for kind, form, record in E.records(paths, {b"NPC_", b"QUST", b"SCPT"}):
        row = dict(E._subrecords(record))
        if kind == b"SCPT":
            scripts[form] = E._zstr(row.get(b"SCTX", b""))
            continue
        if kind == b"NPC_" and len(link := row.get(b"SCRI", b"")) == 4:
            scripted[form] = struct.unpack("<I", link)[0]
        if name := E._zstr(row.get(b"FULL" if kind == b"NPC_" else b"EDID", b"")):
            if kind == b"NPC_":
                # Who has no health is a body from the start. Volanaro and three more of the mages in Bruma
                # have one, for a later quest, and nobody heard what the living Volanaro wants to be asked.
                if row.get(b"DATA", b"")[_HEALTH:_HEALTH + 2] != b"\0\0":
                    names[form] = name
            else:
                quests[name.casefold()] = form
                titles[form] = E._zstr(row.get(b"FULL", b""))
    for kind, _, topic, record in E.talk(paths):
        fields = list(E._subrecords(record))
        if kind == b"DIAL":
            if full := next((E._zstr(v) for t, v in fields if t == b"FULL"), ""):
                topics[topic] = full
            continue
        speaker = needs = None
        plain = known = True
        at: dict[int, list[tuple[int, float]]] = {}
        items: list[tuple[int, int, float]] = []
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
            elif function == _GET_ITEM_COUNT and op < len(_COMPARE) and flag & 7 == 2:  # 2: the player's
                items.append((param, op, limit))
            else:
                known = False
        if plain and speaker is not None and needs is not None:
            gates[(speaker, topic)] = min(gates.get((speaker, topic), 101), needs)
        script = " ".join(E._zstr(v) for t, v in fields if t == b"SCTX")
        pays = {int(n) for n in _PAYS.findall(script)}
        loss = max((-int(m.group(1)) for m in _MOD_DISPOSITION.finditer(script)), default=0)
        owner = next((v for t, v in fields if t == b"QSTI" and len(v) >= 4), None)
        said_back.setdefault(topic, []).append(tuple(
            struct.unpack_from("<I", v)[0] for t, v in fields if t == b"TCLT" and len(v) >= 4))
        opened.setdefault(topic, []).append(tuple(
            struct.unpack_from("<I", v)[0] for t, v in fields if t == b"NAME" and len(v) >= 4))
        replies.setdefault(topic, []).append((speaker if plain else None, Reply(
            at=tuple((quest, *c) for quest, rows in at.items() for c in rows) if plain else (),
            needs=needs if plain else None, items=tuple(items) if plain else (),
            known=plain and known, loss=max(loss, 0),
            moves=bool(_SET_STAGE.search(script)),
            quest=struct.unpack_from("<I", owner)[0] if owner else 0,
            gold=min(pays) if len(pays) == 1 else 0,
            ends=any(t == b"DATA" and len(v) >= 3 and v[2] & _GOODBYE for t, v in fields)),
            sets := _SETS.findall(script)))
        sets_any = _SETS_ANY.findall(script)
        starts_calls = _STARTS.findall(script)
        if loss > 0:
            pass  # no step on the way of a quest
        elif plain:
            if speaker is not None and sets:
                steps.append((speaker, topic, at, sets))
            if sets_any or starts_calls:
                starters.append((speaker, topic, at, sets_any, starts_calls))

    owners: dict[str, set[int]] = {}
    for form, name in names.items():
        owners.setdefault(name.casefold(), set()).add(form)

    def speaker_key(form: int | None) -> str | None:
        if form is None:
            return ""
        name = names.get(form, "").casefold()
        return name if name and len(owners[name]) == 1 else None

    def sets_own(reply: Reply, sets: list[tuple[str, str]]) -> int | None:
        return max((int(n) for name, n in sets if quests.get(name.casefold()) == reply.quest), default=None)

    def way(topic: int, n: int) -> int | None:
        """The stage that this person sets in answer to what this answer of theirs opens."""
        speaker, reply, _ = replies[topic][n]
        seen, ahead, found = {topic}, [*said_back[topic][n], *opened[topic][n]], []
        while speaker is not None and ahead:
            if (after := ahead.pop()) in seen:
                continue
            seen.add(after)
            for m, (who, answer, sets) in enumerate(replies.get(after, ())):
                if who == speaker and answer.quest == reply.quest and not answer.loss:
                    found.append(sets_own(answer, sets))
                    ahead += [*said_back[after][m], *opened[after][m]]
        return max((to for to in found if to is not None), default=None)

    opens: dict[str, dict[str, int]] = {}
    for (speaker, topic), needs in gates.items():
        if (who := speaker_key(speaker)) and (title := topics.get(topic)) and needs <= 100:
            opens.setdefault(who, {})[title] = needs
    said: dict[str, tuple[Reply, ...]] = {}
    held = {topic for _, topic in gates}
    for topic, rows in replies.items():
        title = topics.get(topic, "").casefold()
        choices = [tuple(topics.get(form, "").casefold() for form in back) for back in said_back[topic]]
        if title == GREETING.casefold():
            # Ajum-Kajin greets a friend with all he knows, and anybody else with a curse and an empty list.
            # Only such people's greetings count, with what each of them opens (AI-1214).
            friends = {who for who, at in gates if at == topic}
            kept = [n for n, (who, _, _) in enumerate(rows) if who in friends]
            choices = [(*choices[n], *(topics.get(form, "").casefold() for form in opened[topic][n]))
                       for n in kept]
        else:
            kept = range(len(rows))
        if not title or not kept or title != GREETING.casefold() and not any(
                r.loss or r.gold or r.needs is not None or r.lacks({}) for _, r, _ in rows) and not any(
                form in held for back in said_back[topic] for form in back):
            continue
        # One name for several people names nobody: what they say is left out, as in `opens`.
        named = [(speaker_key(speaker), replace(
            reply, choices=back, to=sets_own(reply, sets),
            way=way(topic, n) if reply.needs is not None else None))
            for n, back in zip(kept, choices, strict=True) for speaker, reply, sets in (rows[n],)]
        said[title] = (*said.get(title, ()),
                       *(replace(reply, who=who) for who, reply in named if who is not None))
    for form, script in scripted.items():
        if (who := speaker_key(form)) and (rows := _once_liked(scripts.get(script, ""), quests)):
            title = GREETING.casefold()
            said[title] = (*(replace(reply, who=who) for reply in rows), *said.get(title, ()))
            opens.setdefault(who, {})[GREETING] = min(reply.needs for reply in rows)
    staged: dict[tuple[str, str], tuple[tuple[tuple[int, int, float], ...], ...]] = {}
    for topic, rows in replies.items():
        title, own = topics.get(topic, "").casefold(), {}
        for speaker, reply, _ in rows if title and title != GREETING.casefold() else ():
            if who := speaker_key(speaker):
                own.setdefault(who, []).append(reply.at)
        staged.update({(who, title): tuple(ats) for who, ats in own.items() if any(ats)})
    moves: dict[tuple[str, str], list] = {}
    stirs: dict[tuple[str, str], set[int]] = {}
    starts: dict[tuple[str, str], set[int]] = {}
    for speaker, topic, at, sets in steps:
        who, title = speaker_key(speaker), " ".join(topics.get(topic, "").casefold().split())
        if not who or not title or title in ("greeting", "hello", "goodbye"):
            continue
        for name, stage in sets:
            if (quest := quests.get(name.casefold())) is not None:
                stirs.setdefault((who, title), set()).add(quest)
            if needs := at.get(quest):
                moves.setdefault((who, title), []).append((quest, tuple(needs), int(stage)))
    for speaker, topic, at, sets_any, starts_calls in starters:
        who, title = speaker_key(speaker), " ".join(topics.get(topic, "").casefold().split())
        if who is None or not title or title in ("greeting", "hello", "goodbye"):
            continue
        for name in starts_calls:
            if (quest := quests.get(name.casefold())) is not None:
                starts.setdefault((who, title), set()).add(quest)
        for name, stage in sets_any:
            quest = quests.get(name.casefold())
            if quest is None or int(stage) <= 0:
                continue
            conds = at.get(quest)
            if not conds or all(_COMPARE[op](0, value) for op, value in conds):
                starts.setdefault((who, title), set()).add(quest)
    lines = [(who, topic, said_back[topic][n], {} if reply.loss else {
        quests[name.casefold()]: int(stage) for name, stage in sets if name.casefold() in quests})
        for topic, rows in replies.items() for n, (who, reply, sets) in enumerate(rows) if who is not None]
    asks: dict[str, list[dict[str, dict[int, tuple[int, str]]]]] = {}
    ahead = _ahead([line for line in lines if line[2] or line[3]])
    for speaker, _, back, _ in lines:
        question = {topics[form].casefold(): {
            quest: (stage, titles[quest]) for quest, stage in ahead.get((speaker, form), {}).items()
            if titles[quest]} for form in back if topics.get(form)}
        if len(question) > 1 and (who := speaker_key(speaker)) and question not in asks.setdefault(who, []):
            asks[who].append(question)
    return Gates(opens, said, {k: tuple(v) for k, v in moves.items()},
                 {k: frozenset(v) for k, v in stirs.items()},
                 {k: frozenset(v) for k, v in starts.items()}, {k: tuple(v) for k, v in asks.items() if v},
                 staged)


def _ahead(lines: list[tuple[int, int, tuple[int, ...], dict[int, int]]]) -> dict[
        tuple[int, int], dict[int, int]]:
    """{(person, topic): {quest: the highest stage that the answer sets, or one of hers to what they ask
    next}}. `lines`: (person, topic, her answers to it, the stages it sets)."""
    out: dict[tuple[int, int], dict[int, int]] = {}
    grows = True
    while grows:
        grows = False
        for who, topic, back, sets in lines:
            found = out.setdefault((who, topic), {})
            for quest, stage in (*sets.items(), *(
                    at for form in back for at in tuple(out.get((who, form), {}).items()))):
                if stage > found.get(quest, -1):
                    found[quest], grows = stage, True
    return out


MOST_BRIBES = 6
BRIBE_CURVE = 0.75  # fBribeCurve of the game's data
SMALL_CHANGE = 0.05  # of her gold: worth paying for an answer she asked for
_WHEEL_WORDS = {"bribe", "rotate", "done", "admire", "boast", "coerce", "joke", "disposition maxed"}


def _speaker(menu: dict, gates: Gates) -> str | None:
    """The person's name. A persuasion screen's text starts with wheel labels (v17e: ['Bribe',
    'Orok gro-Ghoth', ...] made "Bribe" the speaker, so no gate or bribe advice was shown)."""
    text = [t for t in menu.get("text") or () if isinstance(t, str) and t.strip()]
    known = set(gates.opens) | {r.who for rows in gates.replies.values() for r in rows if r.who} | {
        who for who, _ in gates.stirs}
    for t in text:
        if t.casefold() in known:
            return t
    return next((t for t in text if t.casefold() not in _WHEEL_WORDS), None)


def bribes(offer: dict, score: int, needs: int) -> tuple[int, int] | None:
    """(payments, gold) that bring somebody to `needs`, or None: gold alone does not get everybody there.

    The price stays. The bonus is (100 - disposition) ^ fBribeCurve, less an amount that is the same for one
    person each time, cut to a whole number. Kithlan gave 9, 7, 5, 3, 2, 2, 1 and 1, and stopped at 77."""
    gold, bonus = offer.get("gold"), offer.get("disposition_bonus")
    if type(gold) is not int or type(bonus) is not int or not 0 <= score < needs <= 100:
        return None
    # What was cut off is not known, so half a point is taken for it.
    less, at, n = (100 - score) ** BRIBE_CURVE - bonus - 0.5, score, 0
    while at < needs and n < MOST_BRIBES and (more := int((100 - at) ** BRIBE_CURVE - less)) > 0:
        at, n = at + more, n + 1
    return (n, n * gold) if at >= needs else None


def carried(possessions: dict | None) -> dict[int, int] | None:
    """{item: how many}, or None when the list is not whole."""
    if (possessions or {}).get("items_complete") is not True:
        return None
    out: dict[int, int] = {}
    for item in possessions.get("items") or ():
        form, count = P.parse_hex_id(item.get("id")), item.get("count")
        if form is not None and type(count) is int:
            out[form] = out.get(form, 0) + count
    return out


def things(items: Any, name_of: Any) -> str:
    """"Gelebourne's Journal", "10 Nirnroot", or nothing when one of them has no name."""
    names = [(name_of(None, P.fmt_id(item)) if name_of else None, n) for item, n in items]
    return " and ".join(f"{n} {name}" if n > 1 else name for name, n in names) if all(
        name for name, _ in names) else ""


SAME = 2  # times the same answer came: then the thing in her pack changes nothing


def _for_the_bearer(option: dict, shown: tuple | None, name_of: Any) -> None:
    if not shown or not (what := things(shown[1], name_of)):
        return
    if not shown[0]:
        option["needs_item"] = (f"They have another answer for whoever carries {what}. It is not in your "
                                "pack: get it, then ask this.")
    elif (option.get("same_reply_count") or 0) < SAME:
        for key in ("already_heard", "heard_before", "heard_from", "heard_from_this_npc"):
            option.pop(key, None)
        option["new_answer"] = f"You carry {what}, and they have an answer for whoever does. Ask this now."


def annotate(menu: dict | None, gates: Gates | None, seen: dict[str, int] | None = None,
             stages: dict[int, int] | None = None, pack: dict[int, int] | None = None,
             name_of: Any = None, past: Any = (), over: dict[str, int] | None = None) -> None:
    """Persuasion: name the topics a higher disposition opens. Dialogue: mark gated and costly choices, and
    those that are for whoever carries a thing.

    `seen` remembers the last disposition shown on this speaker's persuasion screen. `stages` is where her
    quests stand, `pack` what she carries, `past` what is over (see `Gates.shows`). `over` remembers
    where the free rounds ended.
    """
    if not menu or not gates or menu.get("kind") not in ("dialogue", "persuasion"):
        return
    speaker = _speaker(menu, gates)
    if speaker is None:
        return
    if menu["kind"] == "persuasion":
        offer = menu.get("persuasion") or menu.get("wheel")
        score = offer.get("disposition") if isinstance(offer, dict) else None
        if type(score) is not int:
            return
        if seen is not None:
            seen[speaker.casefold()] = score
        if over is not None and offer.get("free_round") is False:
            over[speaker.casefold()] = score
        elif over is not None and offer.get("free_round"):
            over.pop(speaker.casefold(), None)
        gated = gates.gated(speaker, stages, score)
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
            ask = (f"choose {topic} itself, not the topic that was refused" if topic != GREETING else
                   "take leave and speak to them again")
            bribe["likely_worth_it"] = (
                f"One payment reaches {paid}, and {topic} needs {needs}: about {due[0]} payments, {due[1]} "
                f"gold of your {purse}." + (f" That is little. Pay it if you need the answer, then {ask}."
                                       if due[1] <= SMALL_CHANGE * purse else "")
                if paid < needs and due and due[1] <= purse else
                f"Paying reaches {paid}, enough for {topic} (needs {needs}). If you need it and can spare "
                f"the gold, pay, then {ask}."
                if paid >= needs else
                f"Paying reaches only {paid}; {topic} needs {needs}. Raise disposition another way first."
            )
        offer["opens_at_higher_disposition"] = {
            "topics": rows,
            "source": "Game dialogue conditions for this person. Ask that exact topic once disposition is "
                      "high enough; a topic may also need a quest stage, so check the reply. GREETING is "
                      "what they say first: take leave and speak to them again.",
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
    gated = gates.gated(speaker, stages, last if type(last) is int else None)
    labels = {" ".join(str(o.get("label") or "").split()).casefold() for o in menu.get("options") or ()}
    onward = gates.goes_on(speaker, labels, stages or {}) if len(labels) > 1 else None
    spent = type(last) is int and (over or {}).get(speaker.casefold()) == last
    for option in menu.get("options", []):
        label = option.get("label")
        if spent and label == "Persuasion":
            option["used_up"] = (f"No free round is left, and they still think {last} of you. "
                                 "Only gold, a Charm or a good deed raises that.")
        if onward and " ".join(str(label or "").split()).casefold() == onward[0]:
            option["goes_on"] = f"Of these answers, only this one goes on with {onward[1]}."
        if not isinstance(label, str):
            continue
        _for_the_bearer(option, gates.shows(speaker, label, stages, last, pack, past), name_of)
        if pack is not None and (reply := gates.price(speaker, label, stages, last)):
            purse = pack.get(_GOLD, 0)
            option["price"] = f"{reply.gold:,} gold. You carry {purse:,}" + (
                ", too little: come back when you have it." if purse < reply.gold else ".")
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
            if not gate.get("met") and not any(o.get("label") == "Goodbye" for o in menu["options"]):
                # onward_try_038 had all the evidence against Chanel and backed out twice, because nobody had
                # shown it what she thinks of it. She liked it well enough (AI-450).
                free = type(last) is not int and not gates.cost(speaker, label, stages, needs - 1)
                gate["hint"] = (
                    f"What they think of you is not known. Choose it now if you mean it: below {needs} they "
                    "only hold back, and that costs nothing. Then choose Persuasion and ask again." if free
                    else f"Below {needs} they hold back. If you are not sure of it, give another "
                         "answer for now, choose Persuasion, whose rounds are free, and ask again.")
            option["disposition_gate"] = gate
        if cost := gates.cost(speaker, label, stages, last):
            loss, stage = cost
            option["lowers_disposition"] = {
                "up_to": loss,
                "note": "In the game data some replies to this choice lower this person's disposition"
                        + (" and can move the quest to another stage, which may be a worse outcome"
                           if stage else "")
                        + ". Only choose it when the guide and your journal evidence support it.",
            }
