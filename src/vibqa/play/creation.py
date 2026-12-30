"""A new character, from the title screen to the first steps (AI-758).

Who she is, is one decision: the model that plays or plans is asked for it once, while the intro runs, and
gets the words of the character file. Everything after that is clicks, and the harness does them. life_01_001
took 95 questions for the menus alone, with the game standing still for each. The answer is kept with every
save, because the sign and the class are only asked for at the end of the tutorial.

Every driver gets this, since it hangs on `onward`. Without an answer the menus are left to the model."""

from __future__ import annotations

import json
import math
import re
import threading
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from vibqa.play import drivers, journal
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

RACES = ("Argonian", "Breton", "Dark Elf", "High Elf", "Imperial", "Khajiit", "Nord", "Orc", "Redguard",
         "Wood Elf")
SIGNS = ("The Apprentice", "The Atronach", "The Lady", "The Lord", "The Lover", "The Mage", "The Ritual",
         "The Serpent", "The Shadow", "The Steed", "The Thief", "The Tower", "The Warrior")
CLASSES = ("Acrobat", "Agent", "Archer", "Assassin", "Barbarian", "Bard", "Battlemage", "Crusader", "Healer",
           "Knight", "Mage", "Monk", "Nightblade", "Pilgrim", "Rogue", "Scout", "Sorcerer", "Spellsword",
           "Thief", "Warrior", "Witchhunter")
CUSTOM = "Custom Class"
ATTRIBUTES = ("Strength", "Intelligence", "Willpower", "Agility", "Speed", "Endurance", "Personality", "Luck")
SKILLS = {  # by specialization
    "Combat": ("Armorer", "Athletics", "Blade", "Block", "Blunt", "Hand To Hand", "Heavy Armor"),
    "Magic": ("Alchemy", "Alteration", "Conjuration", "Destruction", "Illusion", "Mysticism", "Restoration"),
    "Stealth": ("Acrobatics", "Light Armor", "Marksman", "Mercantile", "Security", "Sneak", "Speechcraft"),
}
EVERY = tuple(sorted(s for row in SKILLS.values() for s in row))

RULES = """\
You decide who a new character in The Elder Scrolls IV: Oblivion is. A program then fills in the menus with
your answer, and the character plays by herself for a whole life, to the end of the main quest and beyond.
`goal_text` holds what is wished for. Keep to everything it settles, and choose the rest yourself.

`name`: 1 to 16 letters of the English alphabet, no spaces.
`race`, `sex`, `birthsign`: for life.
`class`: one of the listed classes, or `Custom Class`. With `Custom Class` also `specialization`, two
different `attributes` and seven different `major_skills`. With a listed class leave those lists empty.
A level is earned with ten gains in major skills.
`why`: one sentence.
"""


def _one(names: tuple[str, ...]) -> dict[str, Any]:
    return {"type": "string", "enum": list(names)}


SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "race": _one(RACES),
        "sex": _one(("Female", "Male")),
        "birthsign": _one(SIGNS),
        "class": _one((*CLASSES, CUSTOM)),
        "specialization": _one(tuple(SKILLS)),
        "attributes": {"type": "array", "items": _one(ATTRIBUTES)},
        "major_skills": {"type": "array", "items": _one(EVERY)},
        "why": {"type": "string"},
    },
    "required": ["name", "race", "sex", "birthsign", "class", "specialization", "attributes", "major_skills",
                 "why"],
    "additionalProperties": False,
}

ASKS = 3  # how often the model is asked, when no usable answer comes
CLICKS = 40  # on one menu. After that the model has to see for itself
OPENS_MS = 600.0  # a page that has just come up takes no click yet: The Lady stayed The Apprentice

_SURE = re.compile(r"are you sure you want to be (?:born under the sign of |an? )?(.+?)\?", re.I)


def _ess_pc_name(save: Path) -> str:
    """Character name from an Oblivion .ess header, stripped to letters like creation does."""
    from vibqa.compare.ess_diff import ESS_MAGIC, _read_bstr

    try:
        with save.open("rb") as stream:
            header = stream.read(560)
        if header.startswith(ESS_MAGIC):
            name, _ = _read_bstr(header, 12 + 2 + 16 + 12)
            return re.sub(r"[^A-Za-z]", "", name)[:16]
    except (OSError, ValueError, IndexError):
        pass
    return ""


def _session_sheet_name(events_path: Path) -> str:
    """First recorded character_sheet.name from a session's events.jsonl (covers pre-save tutorials)."""
    try:
        with events_path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if "character_sheet" not in line:
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                sheet_doc = ev.get("character_sheet") if isinstance(ev, dict) else None
                name = sheet_doc.get("name") if isinstance(sheet_doc, dict) else None
                if isinstance(name, str) and name.strip():
                    return re.sub(r"[^A-Za-z]", "", name)[:16]
    except OSError:
        pass
    return ""


def taken_names(root: Path | None, *, current_sid: str = "", goal_text: str = "") -> tuple[str, ...]:
    """Existing career character names under `root/_careers`, excluding words mandated in `goal_text`."""
    if root is None or not (careers := root / "_careers").is_dir():
        return ()
    explicit = {w.casefold() for w in re.findall(r"[A-Za-z]+", goal_text)}
    found: dict[str, str] = {}

    def _keep(raw_name: Any) -> None:
        if not isinstance(raw_name, str):
            return
        cleaned = re.sub(r"[^A-Za-z]", "", raw_name)[:16]
        low = cleaned.casefold()
        if cleaned and low not in explicit and low not in found:
            found[low] = cleaned

    for cdir in sorted(careers.iterdir()):
        cfile = cdir / "career.jsonl"
        if not cdir.is_dir() or not cfile.is_file():
            continue
        row = journal.last_line(cfile)
        if not isinstance(row, dict):
            continue
        node = row.get("node")
        if isinstance(node, str) and node:
            ndir = root / "_nodes" / node
            node_name = ""
            njson = ndir / "node.json"
            if njson.is_file():
                try:
                    ndoc = json.loads(njson.read_text(encoding="utf-8"))
                    nsheet = ndoc.get("character_sheet") if isinstance(ndoc, dict) else None
                    if isinstance(nsheet, dict) and isinstance(nsheet.get("name"), str):
                        node_name = nsheet["name"]
                except (OSError, ValueError):
                    pass
            _keep(node_name or _ess_pc_name(ndir / "save.ess"))
        sessions = row.get("sessions")
        latest = (
            sessions[-1]
            if isinstance(sessions, list) and sessions and isinstance(sessions[-1], dict)
            else {}
        )
        sid = latest.get("session")
        if isinstance(sid, str) and sid and sid != current_sid:
            _keep(_session_sheet_name(root / sid / "events.jsonl"))
    return tuple(sorted(found.values(), key=str.casefold))


def _name_collides(name: str, taken: Iterable[str]) -> bool:
    low = name.casefold()
    for other in taken:
        olow = re.sub(r"[^A-Za-z]", "", str(other)).casefold()
        if not olow:
            continue
        if low == olow:
            return True
        if len(low) >= 5 and len(olow) >= 5 and (low.startswith(olow) or olow.startswith(low)):
            return True
    return False


def tidy(raw: Any, *, taken: Iterable[str] = ()) -> dict[str, Any] | None:
    """The answer, if it says who she is. Lists that are too long or too short are put right."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
        except ValueError:
            return None
    if not isinstance(raw, dict):
        return None

    def among(value: Any, names: tuple[str, ...]) -> str | None:
        want = " ".join(str(value).split()).casefold()
        return next((n for n in names if want in (n.casefold(), n.casefold().removeprefix("the "))), None)

    name = re.sub(r"[^A-Za-z]", "", str(raw.get("name") or ""))[:16]
    if name and _name_collides(name, taken):
        return None
    out: dict[str, Any] = {"name": name, "race": among(raw.get("race"), RACES),
                           "sex": among(raw.get("sex"), ("Female", "Male")),
                           "birthsign": among(raw.get("birthsign"), SIGNS),
                           "class": among(raw.get("class"), (*CLASSES, CUSTOM))}
    if not all(out.values()):
        return None
    if out["class"] == CUSTOM:
        field = among(raw.get("specialization"), tuple(SKILLS)) or "Combat"

        def some(key: str, names: tuple[str, ...], most: int, spare: tuple[str, ...]) -> list[str]:
            named = [among(x, names) for x in raw.get(key) or ()]
            return list(dict.fromkeys(x for x in (*named, *spare) if x))[:most]

        out |= {"specialization": field,
                "attributes": some("attributes", ATTRIBUTES, 2, ("Endurance", "Strength")),
                "major_skills": some("major_skills", EVERY, 7, SKILLS[field])}
    return {**out, "why": str(raw.get("why") or "")[:300]}


class Asked:
    """The question, asked from its own thread, so that the intro can run meanwhile."""

    def __init__(self, session: Any) -> None:
        self.done, self.sheet, self.calls = threading.Event(), None, []
        sdir = getattr(session, "dir", None)
        root = sdir.parent if isinstance(sdir, Path) else None
        sid = str(getattr(session, "id", "") or "")
        goal_text = str(session.goal["goal_text"])
        self.taken = taken_names(root, current_sid=sid, goal_text=goal_text)
        obs: dict[str, Any] = {"task": "Decide who the new character is."}
        rules_text = RULES
        if self.taken:
            obs["taken_names"] = list(self.taken)
            rules_text += "\nDo not reuse or closely prefix-match any name in `taken_names`.\n"
        request = drivers.DecisionRequest(
            goal_text=goal_text, rules_text=rules_text, recent=[], note="", turn=0,
            observation=obs, cancel=session._cancelled)
        mind = getattr(session.driver, "planner", None) or session.driver

        def ask() -> None:
            nonlocal request
            try:
                for _ in range(ASKS):
                    d = drivers.once(mind, rules_text, SCHEMA, request)
                    self.calls.append(d)
                    if d.error is not None:
                        self.sheet = None
                        if d.error == "cancelled":
                            return
                        continue
                    ans = d.reply if d.reply is not None else d.raw
                    self.sheet = tidy(ans, taken=self.taken)
                    if self.sheet:
                        return
                    tried = tidy(ans)
                    if tried is not None and self.taken:
                        note = (
                            f"The name {tried['name']!r} collides with an existing character "
                            f"({', '.join(self.taken)}). Pick a completely different name."
                        )
                        request = drivers.DecisionRequest(
                            goal_text=goal_text, rules_text=rules_text, recent=[], note=note, turn=0,
                            observation=obs, cancel=session._cancelled)
            except Exception as exc:  # noqa: BLE001 - the menus are left to the model then
                self.calls.append(drivers.Decision(reply=None, error=f"{type(exc).__name__}: {exc}"[:200]))
            finally:
                self.done.set()

        threading.Thread(target=ask, name="creation", daemon=True).start()


class Making:
    """What is known of her, and how far the menus are."""

    def __init__(self, sheet: dict[str, Any] | None = None) -> None:
        self.sheet, self.asked, self.given_up = sheet, None, False
        self.page: Any = None  # the menu page she is on
        self.picked: list[str] = []  # there
        self.clicks = 0  # on this kind of menu
        self.kind: str | None = None
        self.opened = False  # the page has had its moment
        self.trying: tuple[int, int] | None = None  # which pick is clicked again, and how often
        self.looked = False  # at the page with the race and the sex
        self.met = self.told = False  # in the prison cell: the Emperor, and what the neighbor had to say
        self.lesson = False  # how to walk: the game's script begins with it
        self.at_gate = self.begun = self.under = 0


def of(session: Any) -> Making:
    if (making := world_memory(session).making) is None:
        kept = (getattr(session, "node", None) or {}).get("character_sheet")
        making = world_memory(session).making = Making(tidy(kept))
    return making


def sheet(session: Any) -> dict[str, Any] | None:
    """Who she is, once that is known. For the save."""
    return of(session).sheet


MADE = "The character is made already, and this settles all that was left to choose:"


def settle(session: Any) -> None:
    """Who she is goes into the goal, once she is made. The goal of start_01_001 went on asking for
    "a character of your own", and the planner planned for another class than the one she had."""
    who, goal = of(session).sheet, getattr(session, "goal", None) or {}
    if not who or MADE in str(goal.get("goal_text", MADE)):
        return
    kind = who["class"] if who["class"] != CUSTOM else (
        f"a class of her own ({who['specialization']}; {', '.join(who['attributes'])}; "
        f"{', '.join(who['major_skills'])})")
    goal["goal_text"] += (f" {MADE} {who['name']}, {who['sex']} {who['race']}, {who['birthsign']}, {kind}.")


def _known(session: Any, making: Making) -> dict[str, Any] | None:
    """Ask, and wait for the answer: a menu stands still by itself."""
    if making.sheet or making.given_up:
        return making.sheet
    if making.asked is None:
        making.asked = Asked(session)
    while not making.asked.done.wait(0.1):
        session._honour_control()
        session._check_wall()
        session._check_shim_end()
    taken = making.asked.taken
    for n, d in enumerate(making.asked.calls):
        session._account(d)
        session._append("driver_io.jsonl", {
            "turn": 0, "call": n, "source": "creation", "driver": session.driver.name, "model_id": d.model_id,
            "prompt": d.prompt, "screenshot": None, "raw": (d.raw or "")[-20000:], "usage": d.usage,
            "cost_usd": d.cost_usd, "latency_s": round(d.latency_s, 3), "error": d.error,
            "valid": (
                d.error is None
                and tidy(d.reply if d.reply is not None else d.raw, taken=taken) is not None
            )})
    making.sheet, making.asked = making.asked.sheet, None
    making.given_up = making.sheet is None
    if making.sheet:
        session._append("events.jsonl", {"actor": "harness", "character_sheet": making.sheet})
        settle(session)
    return making.sheet


def step(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The next click in the menus that make a character, or None when this is none of them."""
    menu = seen.get("menu") or {}
    kind, making = menu.get("kind"), of(session)
    if kind == "generic" and getattr(session, "fresh", False):
        making.lesson = True  # how to walk. It is read and clicked away before `first_room` is asked
    if kind not in ("title", "message", "character_creation", "birthsign", "class", "text_entry"):
        return None
    rows = {str(r.get("label")): r for r in menu.get("options") or ()}
    said = menu.get("text") or ()
    text = " ".join([said] if isinstance(said, str) else map(str, said))
    if kind == "title":
        if "New" not in rows or not getattr(session, "fresh", False):
            return None
        if making.sheet is None and making.asked is None and not making.given_up:
            making.asked = Asked(session)
        return _click(rows["New"], "a new life begins")
    if kind == "message":
        return _confirm(session, making, rows, text)
    if making.kind != kind:
        making.kind, making.clicks = kind, 0
    making.clicks += 1
    if making.clicks > CLICKS or not (who := _known(session, making)):
        return None
    if kind == "text_entry":
        return _click(rows["Ok"], "the class keeps this name") if "Ok" in rows and "class" in text else None
    if kind == "character_creation":
        return _looks(making, who, menu, rows)
    page = kind, frozenset(rows) - {"Ok", "Back"}
    if making.page != page:
        making.page, making.picked, making.trying, making.opened = page, [], None, False
    if not making.opened:
        making.opened = True
        return {"action": {"type": "wait", "ms": OPENS_MS}, "why": "the page has just come up"}
    if set(SIGNS) <= set(rows):
        return _take(making, rows, who["birthsign"], "her sign")
    if set(CLASSES) <= set(rows):
        return _class(making, who, rows)
    if who["class"] != CUSTOM:
        return _click(rows["Back"], "a listed class it is") if "Back" in rows else None
    for want, all_of, what in (([who["specialization"]], SKILLS, "specialization"),
                               (who["attributes"], ATTRIBUTES, "favored attributes"),
                               (who["major_skills"], EVERY, "major skills")):
        if set(all_of) <= set(rows):
            return _several(making, rows, want, what)
    return None


def _click(row: dict[str, Any], why: str) -> dict[str, Any]:
    return {"action": {"type": "menu_select", "option": row["i"]}, "why": why}


def _confirm(session: Any, making: Making, rows: dict[str, Any], text: str) -> dict[str, Any] | None:
    if "Finished - Exit Sewers" in rows:  # each of these was asked back and confirmed
        return _click(rows["Finished - Exit Sewers"], "race, sign and class are as decided") if (
            making.sheet) else None
    if not {"Yes", "No"} <= set(rows):
        return None
    if text.startswith("Start new game") and getattr(session, "fresh", False):
        return _click(rows["Yes"], "a new life begins")
    who = making.sheet
    if who and re.match(r"Create .+ class\?", text):
        return _click(rows["Yes"], "her own class")
    if not who or not (asked := _SURE.search(text)):
        return None
    named = asked[1].casefold()
    listed = {n.casefold() for n in (*RACES, *SIGNS, *CLASSES)}
    right = named in {who["race"].casefold(), who["birthsign"].casefold(), who["class"].casefold()} or (
        who["class"] == CUSTOM and named not in listed)  # it goes by the name she gave it
    making.page = None  # on a No the page is gone through again
    return _click(rows["Yes" if right else "No"], f"{asked[1]}: {'that is she' if right else 'not she'}")


def _looks(making: Making, who: dict[str, Any], menu: dict[str, Any],
           rows: dict[str, Any]) -> dict[str, Any] | None:
    """The first page asks for the name, and the row with the race opens the page for race and sex. There
    every click on the race goes to the next one."""
    options = menu.get("options") or ()
    race = next((r for r in options if r.get("detail") == "Race"), None)
    if not options or race is None:
        return None
    if "Return" in rows:
        sex = next((r for r in options if r.get("detail") == "Gender"), None)
        if race["label"] != who["race"]:
            return _click(race, f"on to the next race, until it is {who['race']}")
        if sex and sex["label"] != who["sex"]:
            return _click(sex, who["sex"])
        return _click(rows["Return"], f"{who['sex']} {who['race']}")
    if options[0]["label"] != who["name"]:
        return {"action": {"type": "name_character", "name": who["name"]}, "why": "her name"}
    if race["label"] != who["race"] or not making.looked:
        making.looked = True  # the sex stands on the other page only
        return _click(race, "race and sex are on the next page")
    return _click(rows["Done"], "name, race and sex are set") if "Done" in rows else None


def _take(making: Making, rows: dict[str, Any], want: str, what: str) -> dict[str, Any] | None:
    """One of a list, and then `Done`, which asks back what it understood."""
    label = "Done" if want in making.picked else want
    if label not in rows:
        return None
    making.picked.append(label)
    return _click(rows[label], f"{what}: {want}")


def _class(making: Making, who: dict[str, Any], rows: dict[str, Any]) -> dict[str, Any] | None:
    if who["class"] != CUSTOM:
        return _take(making, rows, who["class"], "her class")
    own = [n for n in rows if n not in {*CLASSES, CUSTOM, "Done", "Back"}]
    if own:  # it is made, and the list has it marked
        return _take(making, rows, own[0], "her own class")
    return _click(rows[CUSTOM], "a class of her own") if CUSTOM in rows else None


def _several(making: Making, rows: dict[str, Any], want: list[str], what: str) -> dict[str, Any] | None:
    """So many of a list. Nothing shows which are chosen: only that `Ok` comes up once there are enough. A
    second click takes one away again, so when one was lost, each is clicked again, and once more to undo it,
    until `Ok` is there."""
    if any(w not in rows for w in want):
        return None
    if "Ok" in rows:
        return _click(rows["Ok"], f"{what}: {', '.join(want)}")
    if left := [w for w in want if w not in making.picked]:
        making.picked.append(left[0])
        return _click(rows[left[0]], f"{what}: {left[0]}")
    n, again = making.trying or (0, 0)
    if n >= len(want):
        return None
    making.trying = (n, 1) if not again else (n + 1, 0)
    return _click(rows[want[n]], f"{what}: {want[n]} again, one click was lost")


# --- the prison cell ---

CELL, GATE = 0x0001FBB9, "0001FC44"
# The guards wait for her in a box under the window (00097A3B, a `TrigZone02` that reaches from y -537 to -3).
# To the side of it the order to stand back goes on for ever: life_01_001 took nine tries.
WINDOW = [795.0, -15.0, -112.0]
ROOM = (352.0, 860.0), (-130.0, 150.0), (-140.0, 60.0)
# Seconds at the gate and turns at the window. Seven waits in a row are a stalled run (start_02_001).
AT_GATE, AT_WINDOW = 5, 25
BEGUN = 2  # seconds at the gate after the first lesson. The prisoner has begun then, and goes on by himself
NEAR_GATE, UNDER = 160.0, 22.0


def first_room(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The first room of the game. The prisoner across the hall begins to talk once she is at the gate, and
    when he has done, the guards bring the Emperor. They come in when she stands under the window."""
    making, obs = of(session), getattr(session, "cur", None) or {}
    menu, pos = seen.get("menu") or {}, obs.get("pos")
    if not getattr(session, "fresh", False) or making.met or P.parse_hex_id(obs.get("cell_id")) != CELL:
        return None
    if menu.get("kind") == "dialogue":
        making.met = True  # the Emperor speaks to her: from here on it is her own story
        return None
    if menu or seen.get("mode") != "game" or not pos or any(
            not low <= p <= high for p, (low, high) in zip(pos, ROOM, strict=True)):
        return None
    # A line that began while the lesson was up is on the screen, but not among what is new to hear.
    lines = [*(seen.get("heard") or ()), *(obs.get("hud") or ())]
    making.told = making.told or any(len(str(line).split()) > 4 for line in lines)
    if not making.told and making.at_gate < AT_GATE and making.begun < BEGUN:
        if any(r.get("ref") == GATE and r.get("dist", 0) > NEAR_GATE for r in seen.get("nearby") or ()):
            making.at_gate += 1
            return {"action": {"type": "go_to", "ref": GATE}, "why": "to the gate, to hear the neighbor"}
        making.at_gate += 1
        making.begun += making.lesson
        return {"action": {"type": "wait", "ms": 1000.0}, "why": "the prisoner over there begins to talk"}
    if making.under >= AT_WINDOW:
        return None
    making.under += 1
    if math.dist(pos[:2], WINDOW[:2]) > UNDER:
        return {"action": {"type": "stand", "at": WINDOW}, "why": "the guards want her under the window"}
    return {"action": {"type": "listen"}, "why": "under the window, until the Emperor has come in"}
