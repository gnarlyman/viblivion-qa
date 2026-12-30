"""A new character: decided once, clicked by the harness (AI-758)."""

from __future__ import annotations

import threading
from types import SimpleNamespace

import pytest

from vibqa.play import creation as C
from vibqa.play import drivers, onward

SHEET = {"name": "Ghorza gra-Mol", "race": "orc", "sex": "Female", "birthsign": "Lady",
         "class": "Custom Class", "specialization": "Combat", "attributes": ["Strength", "Endurance"],
         "major_skills": ["Blade", "Heavy Armor", "Security", "Speechcraft", "Illusion", "Conjuration",
                          "Mysticism"], "why": "A knight."}
LISTED = {**SHEET, "class": "Spellsword", "specialization": "Magic", "attributes": [], "major_skills": []}


class Model:
    """A driver that answers the one question."""

    name, planner = "rt-play", None

    def __init__(self, *replies):
        self.replies, self.asked, self.planner = list(replies), 0, self

    def once(self, rules, schema, request):
        self.asked += 1
        reply = self.replies.pop(0)
        return drivers.Decision(reply=reply, error=None if reply else "driver_timeout")


class Life:
    """The menus of the game, as life_01_001 went through them. `loses` names clicks that only move the
    pointer, the first time."""

    RACES = ["Imperial", "Khajiit", "Nord", "Orc", "Redguard", "Wood Elf", "Argonian", "Breton", "Dark Elf",
             "High Elf"]

    def __init__(self, *replies, fresh=True, loses=()):
        self.driver, self.fresh, self.node, self.new_game = Model(*replies), fresh, None, True
        self.goal = {"goal_text": "Female Orc knight."}
        self.at, self.loses, self.records, self.cur = "title", list(loses), [], {}
        self.race, self.sex, self.title = 0, "Male", "Enter character name."
        self.sign = self.kind = None
        self.made, self.chosen, self.clicks = None, [], []
        self._cancelled = lambda: False

    def _honour_control(self): ...
    def _check_wall(self): ...
    def _check_shim_end(self): ...
    def _account(self, d): ...

    def _append(self, name, row):
        self.records.append((name, row))

    def menu(self):
        rows, detail, text, kind = [], {}, "", self.at
        race = self.RACES[self.race]
        if self.at == "title":
            rows = ["New", "Load", "Exit"]
        elif self.at == "start?":
            kind, text, rows = "message", "Start new game?", ["Yes", "No"]
        elif self.at == "looks":
            kind, detail = "character_creation", {race: "Race"}
            rows = [self.title, race, "Face", "Age", "Done"]
        elif self.at == "race":
            kind, rows = "character_creation", [self.title, self.sex, race, "Return"]
            detail = {self.sex: "Gender", race: "Race"}
        elif self.at == "race?":
            kind, text, rows = "message", f"Are you sure you want to be an {race}?", ["No", "Yes"]
        elif self.at == "sign":
            kind, rows = "birthsign", [*C.SIGNS, "Done"]
        elif self.at == "sign?":
            kind, rows = "message", ["No", "Yes"]
            text = f"Are you sure you want to be born under the sign of {self.sign or 'The Apprentice'}?"
        elif self.at == "class":
            kind, rows = "class", [*C.CLASSES, *([self.made] if self.made else []), C.CUSTOM, "Done"]
        elif self.at == "class?":
            kind, rows = "message", ["No", "Yes"]
            text = f"Are you sure you want to be a {self.kind or 'Acrobat'}?"
        elif self.at in ("field", "attributes", "skills"):
            names, need = {"field": (tuple(C.SKILLS), 1), "attributes": (C.ATTRIBUTES, 2),
                           "skills": (C.EVERY, 7)}[self.at]
            kind, rows = "birthsign", [*names, "Back", *(["Ok"] if len(self.chosen) == need else [])]
        elif self.at == "named":
            kind, rows = "text_entry", ["Back", "Ok"]
            text = "Enter a name for your custom class:"
        elif self.at == "create?":
            kind, text, rows = "message", "Create Adventurer class?", ["Yes", "No"]
        elif self.at == "leave?":
            kind, text = "message", "Before exiting the sewers, you may revise your character."
            rows = ["Edit Race", "Edit Birthsign", "Edit Class", "Finished - Exit Sewers"]
        options = [{"i": i, "label": n, **({"detail": detail[n]} if n in detail else {})}
                   for i, n in enumerate(rows)]
        return {"kind": kind, "text": [text], "options": options}

    def do(self, action):
        if action["type"] == "wait":
            return
        if action["type"] == "name_character":
            self.title = action["name"]
            return
        label = self.menu()["options"][action["option"]]["label"]
        self.clicks.append(label)
        if label in self.loses:
            self.loses.remove(label)
            return
        at, yes = self.at, label == "Yes"
        if at == "title":
            self.at = "start?"
        elif at == "start?":
            self.at = "looks"
        elif at == "looks":
            self.at = "race?" if label == "Done" else "race"
        elif at == "race":
            if label == "Return":
                self.at = "looks"
            elif label in ("Male", "Female"):
                self.sex = "Female" if label == "Male" else "Male"
            else:
                self.race = (self.race + 1) % 10
        elif at == "race?":
            self.at = "sign" if yes else "looks"
        elif at == "sign":
            self.at, self.sign = ("sign?", self.sign) if label == "Done" else ("sign", label)
        elif at == "sign?":
            self.at = "class" if yes else "sign"
        elif at == "class":
            if label == "Done":
                self.at = "class?"
            elif label == C.CUSTOM:
                self.at, self.chosen = "field", []
            else:
                self.kind = label
        elif at == "class?":
            self.at = "leave?" if yes else "class"
        elif at in ("field", "attributes", "skills"):
            if label == "Ok":
                self.made_of = [*getattr(self, "made_of", []), sorted(self.chosen)]
                self.at = {"field": "attributes", "attributes": "skills", "skills": "named"}[at]
                self.chosen = []
            elif label in self.chosen:
                self.chosen.remove(label)
            elif at == "field":
                self.chosen = [label]
            else:
                self.chosen.append(label)
        elif at == "named":
            self.at = "create?"
        elif at == "create?":
            self.at, self.made = "class", "Adventurer"
        elif at == "leave?":
            self.at = "out"


def play(life, most=120):
    for n in range(most):
        if life.at == "out" or (out := C.step(life, {"menu": life.menu()})) is None:
            return n
        life.do(out["action"])
    raise AssertionError(f"still at {life.at} after {most} steps: {life.clicks[-12:]}")


def test_one_question_makes_the_whole_character():
    life = Life(SHEET)
    play(life)
    assert life.at == "out" and life.driver.asked == 1
    assert (life.title, life.RACES[life.race], life.sex, life.sign) == (
        "GhorzagraMol", "Orc", "Female", "The Lady")
    assert life.made_of == [["Combat"], ["Endurance", "Strength"], sorted(SHEET["major_skills"])]
    assert life.kind == "Adventurer"
    assert C.sheet(life)["major_skills"] == SHEET["major_skills"]
    assert [r["valid"] for name, r in life.records if name == "driver_io.jsonl"] == [True]


def test_a_class_from_the_list():
    life = Life(LISTED)
    play(life)
    assert life.at == "out" and life.kind == "Spellsword" and C.CUSTOM not in life.clicks


@pytest.mark.parametrize("lost", [("The Lady",), ("Strength",), ("Endurance",), ("Blade",), ("Illusion",),
                                  ("Mysticism",), ("Combat",), ("Adventurer",), ("The Lady", "Security")])
def test_a_click_that_only_moved_the_pointer_is_made_up_for(lost):
    """The Lady was clicked at turn 3284 of life_01_001, and she would have been The Apprentice. The first
    click on Strength was lost too, and nothing on the page shows that."""
    life = Life(SHEET, loses=lost)
    play(life)
    assert life.at == "out" and life.sign == "The Lady" and life.kind == "Adventurer"
    assert life.made_of == [["Combat"], ["Endurance", "Strength"], sorted(SHEET["major_skills"])]


def test_the_question_is_asked_again_and_then_left_to_the_model():
    life = Life(None, {"name": "Ada", "race": "Gnome"}, SHEET)
    play(life)
    assert life.at == "out" and life.driver.asked == 3
    life = Life(None, None, None)
    play(life)
    assert life.at == "looks" and life.driver.asked == 3  # the model picks from the rows itself
    assert C.step(life, {"menu": life.menu()}) is None and life.driver.asked == 3


def test_the_decision_goes_on_with_the_save():
    life = Life(fresh=False)
    life.node, life.at = {"character_sheet": C.tidy(SHEET)}, "class"
    play(life)
    assert life.at == "out" and life.kind == "Adventurer" and life.driver.asked == 0


def test_a_question_that_is_none_of_ours_is_left_alone():
    life = Life(SHEET)
    menu = {"kind": "message", "text": ["Lock the door?"], "options": [{"i": 0, "label": "Yes"},
                                                                     {"i": 1, "label": "No"}]}
    assert C.step(life, {"menu": menu}) is None
    assert C.step(life, {"menu": {"kind": "inventory", "options": []}}) is None
    assert C.step(life, {}) is None and life.driver.asked == 0


def test_lists_that_do_not_fit_are_put_right():
    out = C.tidy({**SHEET, "attributes": ["Luck", "Luck", "Grit"], "major_skills": ["Sneak", "blade"]})
    assert out["attributes"] == ["Luck", "Endurance"] and len(set(out["major_skills"])) == 7
    assert out["major_skills"][:2] == ["Sneak", "Blade"]
    assert C.tidy({**SHEET, "name": "123"}) is None and C.tidy("no") is None and C.tidy(None) is None


def test_once_she_is_made_the_goal_says_who_she_is():
    life = Life(SHEET)
    life.goal = {"goal_text": "Make a character of your own."}
    C.of(life).sheet = who = C.tidy(SHEET)
    C.settle(life)
    C.settle(life)  # once
    text = life.goal["goal_text"]
    assert text.startswith("Make a character of your own. The character is made already")
    assert text.count(C.MADE) == 1
    assert all(str(who[k]) in text for k in ("name", "race", "sex", "birthsign"))
    nobody = Life()
    C.settle(nobody)
    assert nobody.goal["goal_text"] == "Female Orc knight."


# --- the prison cell ---

NEARBY = [{"ref": C.GATE, "dist": 226}]


def room(pos, **more):
    return {"mode": "game", "menu": None, "nearby": NEARBY, "_pos": pos, **more}


def ask(life, seen):
    life.cur = {"cell_id": "0x0001FBB9", "pos": seen["_pos"]}
    return (C.first_room(life, seen) or {}).get("action")


def test_to_the_gate_and_then_under_the_window():
    life = Life()
    assert ask(life, room([568, -54, -108])) == {"type": "go_to", "ref": C.GATE}
    at_gate = [{"ref": C.GATE, "dist": 87}]
    waits, seen = {"type": "wait", "ms": 1000.0}, room([428, -22, -65], nearby=at_gate)
    assert ask(life, seen) == ask(life, {**seen, "heard": ["Quicksaving..."]}) == waits
    walk = {**seen, "menu": {"kind": "generic", "text": "To move forward, push W",
                             "options": [{"i": 0, "label": "Continue"}]}}
    life._onward_told, life._onward = {}, None
    assert onward.step(life, walk)["why"].startswith("A notice")  # read before the room is asked about
    assert ask(life, seen) == ask(life, seen) == waits  # by now the prisoner has begun
    assert ask(life, seen) == {"type": "stand", "at": C.WINDOW}
    assert ask(life, room([822, 101, -105])) == {"type": "stand", "at": C.WINDOW}  # beside the box
    assert ask(life, room([795, -12, -112])) == {"type": "listen"}
    talk = room([795, -12, -112], menu={"kind": "dialogue", "options": []})
    assert ask(life, talk) is None and ask(life, room([795, -12, -112])) is None  # the Emperor is there


def test_what_the_prisoner_says_is_enough_to_go():
    seen = room([428, -22, -65], nearby=[], heard=["You're going to die in here, Orc!"])
    assert ask(Life(), seen) == {"type": "stand", "at": C.WINDOW}


def test_a_line_that_began_under_the_lesson_counts_too():
    """start_02_001: he spoke behind the lesson on walking. It was on the screen and not among the new lines,
    so she waited on, and seven waits in a row ended the run as stalled."""
    life, seen = Life(), room([428, -22, -65], nearby=[])
    life.cur = {"cell_id": "0x0001FBB9", "pos": seen["_pos"], "hud": ["You're nothing but a stuck-up fool."]}
    assert C.first_room(life, seen)["action"] == {"type": "stand", "at": C.WINDOW}
    waits = Life()
    assert sum((ask(waits, seen) or {}).get("type") == "wait" for _ in range(20)) == C.AT_GATE < 7


def test_the_first_room_is_not_waited_in_for_ever_or_after_a_load():
    life = Life()
    seen = room([795, -12, -112], heard=["You're going to die in here, Orc!"])
    assert sum(ask(life, seen) is not None for _ in range(60)) == C.AT_WINDOW
    assert ask(Life(fresh=False), room([568, -54, -108])) is None
    assert ask(Life(), room([1200, 2600, -868])) is None


def test_the_spot_is_in_the_box_that_the_guards_wait_for():
    from vibqa.play import zones

    box = zones.zone("TrigZone02.NIF", (811.4, -270.0, -88.0), 1.3, 1.5708)
    assert box.crossed(C.WINDOW, C.WINDOW)
    beside = [C.WINDOW[0], 101.0, C.WINDOW[2]]
    assert not box.crossed(beside, beside)


def test_every_driver_gets_it(monkeypatch):
    life = Life(SHEET)
    life._onward_told, life._onward = {}, None
    out, dec = onward.decide(life, {"menu": life.menu()}, "")
    assert out["action"] == {"type": "menu_select", "option": 0} and dec["source"] == "onward"


def test_once_makes_a_second_driver_of_the_same_kind(tmp_path):
    made = []

    class Cli:
        name = "claude-cli"

        def __init__(self, model, rules, *, timeout_s, workdir, exe, effort, schema):
            made.append((model, rules, workdir, schema))
            self.model, self.timeout_s, self.workdir, self.exe, self.effort = (
                model, timeout_s, workdir, exe, effort)

        def decide(self, request):
            return drivers.Decision(reply={"ok": request.goal_text})

    first = Cli("m", "play", timeout_s=9, workdir=tmp_path / "cwd", exe="x", effort="low", schema={})
    request = SimpleNamespace(goal_text="who")
    assert drivers.once(first, "decide", {"type": "object"}, request).reply == {"ok": "who"}
    assert made[1][:2] == ("m", "decide") and made[1][2].parent == tmp_path / "cwd"


def test_the_thread_ends():
    life = Life(SHEET)
    play(life)
    assert not [t for t in threading.enumerate() if t.name == "creation" and t.is_alive()]


def test_existing_career_names_and_close_prefixes_are_rejected_and_retried(tmp_path):
    import json

    good_dir = tmp_path / "_careers" / "batch1_good"
    good_dir.mkdir(parents=True)
    (good_dir / "career.jsonl").write_text(
        json.dumps({"node": "batch1_good_001_t00100", "sessions": [{"session": "batch1_good_001"}]}) + "\n",
        encoding="utf-8",
    )
    node_dir = tmp_path / "_nodes" / "batch1_good_001_t00100"
    node_dir.mkdir(parents=True)
    (node_dir / "node.json").write_text(
        json.dumps({"character_sheet": {"name": "Elara"}}),
        encoding="utf-8",
    )
    neutral_dir = tmp_path / "_careers" / "batch1_neutral"
    neutral_dir.mkdir(parents=True)
    (neutral_dir / "career.jsonl").write_text(
        json.dumps({"node": "", "sessions": [{"session": "batch1_neutral_001"}]}) + "\n",
        encoding="utf-8",
    )
    nsess = tmp_path / "batch1_neutral_001"
    nsess.mkdir(parents=True)
    (nsess / "events.jsonl").write_text(
        json.dumps({"actor": "harness", "character_sheet": {"name": "Veyra"}}) + "\n",
        encoding="utf-8",
    )

    life = Life({**SHEET, "name": "Elara"}, {**SHEET, "name": "Veyrala"}, {**SHEET, "name": "Seraphina"})
    life.dir = tmp_path / "vanilla_new_good_001"
    life.id = "vanilla_new_good_001"
    play(life)
    assert life.at == "out" and life.driver.asked == 3 and life.title == "Seraphina"
    valids = [r["valid"] for name, r in life.records if name == "driver_io.jsonl"]
    assert valids == [False, False, True]

    explicit = Life({**SHEET, "name": "Elara"})
    explicit.dir = tmp_path / "vanilla_explicit_001"
    explicit.id = "vanilla_explicit_001"
    explicit.goal = {"goal_text": "Play as Elara, a Female Orc knight."}
    play(explicit)
    assert explicit.at == "out" and explicit.driver.asked == 1 and explicit.title == "Elara"
