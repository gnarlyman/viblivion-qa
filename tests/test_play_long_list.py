"""AI-846: a row of a long list is brought into view in one move, or known to be missing without any."""

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.play import breadcrumb_audit, care, checkpoints, combat_magic, field_repair, loot, skills, v3
from vibqa.play.ui import menus

PANE, ROW = 6, 81.0


class Pack:
    """A list of the game: six rows in view, one row a notch of the wheel, clamped at both ends."""

    def __init__(self, names, whole=True):
        self.names, self.top, self.whole, self.turns = names, 0, whole, []
        self.opt = SimpleNamespace(width=1280, height=720)
        self.new_game, self.seq, self.magic = True, 1, None
        self.cur = self.obs()

    def obs(self):
        out = {"cursor": [300.0, 300.0], "frames_run": 9, "top": self.top, "mode": 2, "top_menu": 1,
               "menu_class": 1002}
        if self.whole:
            out.update(menu_rows=[[i, 1000 + i, n] for i, n in enumerate(self.names)], menu_rows_all=True)
        return out

    def step(self, turn, kind):
        self.turns.append(kind)
        for line in turn.lines:
            if m := re.fullmatch(r"\d+ mouse_wheel (-?\d+)", line):
                self.top = max(0, min(max(0, len(self.names) - PANE), self.top - int(m[1])))
        self.cur = self.obs()
        return self.cur


def menu_of(pack):
    def read(obs, **kw):
        top = obs["top"]
        rows = [{"label": n, "_place": top + k, "_px": [300.0, 200.0 + 50 * k],
                 "stats": {}, "category": "Misc", "_tile": k}
                for k, n in enumerate(pack.names[top:top + PANE])]
        rows += [{"label": label, "_scroll_only": True, "_scroll_px": [500.0, 200.0, 300.0],
                  "_px": [500.0, 200.0]}
                 for label, on in (("Scroll up", top), ("Scroll down", top + PANE < len(pack.names))) if on]
        for i, o in enumerate(rows):
            o["i"] = i
        out = {"kind": "inventory", "text": [], "options": rows}
        if obs.get("menu_rows_all"):
            out["_rows"] = [(li, n) for li, _, n in obs["menu_rows"]]
        return out
    return read


def pack(monkeypatch, names, whole=True):
    p = Pack(names, whole)
    monkeypatch.setattr(v3, "menu_of", menu_of(p))
    return p


NAMES = [f"Book {i:02}" for i in range(80)] + ["Repair Hammer", "Yarn", "Yarn 2", "Zinc"]


@pytest.mark.parametrize("whole", [True, False])
@pytest.mark.parametrize("top", [0, 21, 60])
def test_a_healing_potion_is_found_wherever_the_pack_was_left(monkeypatch, whole, top):
    """AI-882: it stood just above the pane, and she closed the pack three times without it."""
    names = [f"Potion {i:02}" for i in range(20)] + ["Restore Health"] + [f"Root {i:02}" for i in range(60)]
    p = pack(monkeypatch, names, whole)
    p.top, stock, real = top, [30], skills.menu_select
    p.cur = p.obs()

    def select(session, i, **kw):
        row = v3.menu_of(session.cur)["options"][i]
        if row.get("_scroll_only"):
            if whole:
                return real(session, i, **kw)
            session.top = max(0, min(len(names) - PANE, session.top + (5 if "down" in row["label"] else -5)))
            session.cur = session.obs()
            return {"outcome": "scrolled", "steps": 1, "frames": 1}
        assert row["label"] == "Restore Health"
        stock[0] -= 1
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    monkeypatch.setattr(skills, "menu_select", select)
    monkeypatch.setattr(care, "annotate", lambda *a: None)
    drunk, _, _ = combat_magic.drink(p, "Restore Health", stock=lambda: stock[0], names={"restore health"},
                                     fits=lambda row: row["label"] == "Restore Health")
    assert drunk == "Restore Health" and stock == [29]
    if whole:
        assert p.turns.count("wheel") <= 1


def test_a_row_far_down_comes_into_view_in_one_move(monkeypatch):
    p = pack(monkeypatch, NAMES)
    out = skills.bring_up(p, "Repair Hammer")
    assert out["outcome"] == "shown" and p.turns == ["wheel"]
    assert "Repair Hammer" in [o["label"] for o in v3.menu_of(p.cur)["options"]]
    assert skills.bring_up(p, "Book 00")["outcome"] == "shown" and p.top == 0 and len(p.turns) == 2


def test_what_is_not_in_the_list_is_not_looked_for(monkeypatch):
    p = pack(monkeypatch, NAMES)
    assert skills.bring_up(p, "Lockpick") == {"outcome": "absent", "steps": 0, "frames": 0} and not p.turns


def test_a_shim_that_does_not_tell_leaves_it_to_the_pages(monkeypatch):
    p = pack(monkeypatch, NAMES, whole=False)
    assert skills.bring_up(p, "Repair Hammer")["outcome"] == "unknown" and not p.turns


def test_further_down_means_below_what_is_in_view(monkeypatch):
    p = pack(monkeypatch, NAMES)
    test = lambda name: name in ("Book 02", "Book 40", "Zinc")  # noqa: E731
    seen = []
    while skills.bring_up(p, test, below=True)["outcome"] == "shown":
        seen.append(p.top)
    assert seen == [39, 78]


def test_a_page_keeps_one_row_in_view(monkeypatch):
    p = pack(monkeypatch, NAMES)
    down = next(o["i"] for o in v3.menu_of(p.cur)["options"] if o["label"] == "Scroll down")
    assert skills.menu_select(p, down)["outcome"] == "scrolled" and p.top == PANE - 1


def test_a_pack_without_a_hammer_is_known_at_a_glance(monkeypatch):
    p = pack(monkeypatch, [n for n in NAMES if n != "Repair Hammer"])
    job = object.__new__(next(c for c in vars(field_repair).values()
                              if isinstance(c, type) and hasattr(c, "open_hammer")))
    job.session, job.result, job.cell = p, {"steps": 0, "frames": 0}, None
    monkeypatch.setattr(job, "press", lambda key: None)
    monkeypatch.setattr(job, "menu", lambda: v3.menu_of(p.cur))
    assert job.open_hammer() == "hammer_unavailable" and not p.turns


def test_a_piece_of_her_gear_is_found_whatever_its_place(monkeypatch):
    p = pack(monkeypatch, NAMES)
    row = loot._Search(p).show("Yarn", "Miscellaneous tab")
    assert row["label"] == "Yarn" and p.turns == ["wheel"]
    assert loot._Search(p).show("Lockpick", "Miscellaneous tab") is None and p.turns == ["wheel"]


def test_a_turn_of_the_wheel_is_a_players_input(monkeypatch):
    """Veyra's career halted: a save made after the first turn of the wheel was refused (AI-849)."""
    p, turns = pack(monkeypatch, NAMES), []
    monkeypatch.setattr(p, "step", lambda turn, kind="", step=p.step: turns.append(turn) or step(turn, kind))
    skills.bring_up(p, lambda name: name == "Zinc")
    text = turns[0].text()
    assert any(" mouse_wheel " in line for line in text.splitlines())
    row = {"actor": "skill", "action": {"type": "skill_step", "kind": "wheel"}, "attempt": 0, "seq": 5,
           "compiled": text, "before": {"seq": 5}, "after": {"seq": 6}}
    assert checkpoints._verify_turn(row, 5) == (6, False)
    events = [line for line in text.splitlines() if line[:1].isdecimal()]
    assert all(breadcrumb_audit._INPUT_LINE.fullmatch(line) for line in events)


def test_all_copies_of_a_thing_come_into_view(monkeypatch):
    """The replay for AI-850 put on three sound copies. Of the fourth only the broken one was in view."""
    names = [f"Book {i:02}" for i in range(5)] + ["Cuirass", "Cuirass"] + [f"Rope {i}" for i in range(9)]
    p = pack(monkeypatch, names)
    assert "Cuirass" in [o["label"] for o in v3.menu_of(p.cur)["options"]]  # the first one, at the edge
    assert skills.bring_up(p, "Cuirass")["outcome"] == "shown" and p.turns == ["wheel"]
    assert [o["label"] for o in v3.menu_of(p.cur)["options"]].count("Cuirass") == 2
    assert skills.bring_up(p, "Cuirass")["outcome"] == "shown" and p.turns == ["wheel"]


@pytest.mark.parametrize("whole", [True, False])
@pytest.mark.parametrize("edge", ["_clipped", "_scroll_px"])
def test_a_row_at_the_edge_is_brought_in_before_it_is_clicked(monkeypatch, whole, edge):
    """Two wares stood half hidden at the end of the page. `buy` was given the row as it was, could not click
    it and said "not_bought", with 15,340 gold in hand (batch1_knight_210, AI-1140)."""
    p = pack(monkeypatch, [f"Book {i:02}" for i in range(20)], whole)
    plain = v3.menu_of

    def read(obs, **kw):
        out = plain(obs, **kw)
        last = [o for o in out["options"] if "_place" in o][-1]
        if last["_place"] + 1 < len(p.names):
            last[edge] = True
        return out

    monkeypatch.setattr(v3, "menu_of", read)
    found = menus.rows(menus.Clicks(p), "inventory", "Book 05")
    assert [o["label"] for o in found] == ["Book 05"]
    assert p.turns == (["wheel"] if whole else [])  # an older shim does not tell where the row is
    assert bool(found[0].get(edge)) is not whole


def chest(rows, whole=True):
    """The player's side of a chest, as `batch1_neutral_100` saw it on turn 15037: each row has the id 51."""
    def tile(i, p, n, id=-1, li=-1, s=None, y=300.0, tg=0):
        return dict(i=i, p=p, n=n, id=id, li=li, x=200.0, y=y, w=400.0, h=81.0, v=1, vt=2, tg=tg, a=255,
                    **({"s": s} if s else {}))

    tiles = [tile(4, -1, "cont_icon_cont_off", 43, y=787.0, tg=1), tile(5, -1, "cont_list_contents", 13)]
    for k, name in enumerate(("Iron Dagger", "Lesser Staff of Dispel")):
        i = 10 * (k + 1)
        tiles += [tile(i, 5, name.replace(" ", "_"), 51, 9 + k, y=300.0 + 81 * k, tg=1),
                  tile(i + 1, i, "cont_item_name", s=name, y=300.0 + 81 * k)]
    return {"mode": 2, "top_menu": 1008, "menu_class": 1008, "menu_tiles_ok": 1, "menu_tiles": tiles,
            "cursor": [204.0, 412.0], "menu_rows": rows, "menu_rows_all": whole}


def test_an_empty_list_next_to_rows_in_view_is_not_the_whole_list():
    """AI-881: the shim named no row of a chest and called that the whole list, so nothing was ever stored."""
    def read(obs):
        return v3.menu_of(obs, width=640, height=480, clean=True)

    assert {"Iron Dagger", "Lesser Staff of Dispel"} <= {o["label"] for o in read(chest([]))["options"]}
    assert "_rows" not in read(chest([]))
    told = [[10, 51, "Lesser Staff of Dispel"], [9, 51, "Iron Dagger"], [30, 51, "Apron of Adroitness"]]
    assert read(chest(told))["_rows"][-1] == (30, "Apron of Adroitness")
    empty = chest([])
    empty["menu_tiles"] = empty["menu_tiles"][:2]
    assert read(empty)["_rows"] == []  # an empty pack is one


def test_the_shim_holds_every_row_of_a_large_pack_and_tells_when_it_does_not():
    """From 257 things on the first rows of every tab were gone, and "all" was told: Urzara never found the
    one blade that hurts a wisp (AI-884). The tiles had such a limit before (AI-797)."""
    shim = Path(__file__).parents[1] / "tools" / "vib_shim" / "vib_sdl2_shim.cpp"
    text = shim.read_text(encoding="utf-8")
    size = {name: int(re.search(rf"\b{name} = (\d+);", text)[1])
            for name in ("kMenuKids", "kMenuStack", "kMenuVisits", "kMenuRowsOut", "kPossessionsRows")}
    assert min(size.values()) >= 2048 and size["kMenuStack"] > size["kMenuKids"]
    body = text[text.index("static bool SampleMenuTiles("):text.index("static void TurnAddJsonStr(")]
    body = body.replace("guard < 512", "")
    assert not re.search(r"(kids|Kids)\[\d+\]|< (256|512|1024|4000)\b", body)
    assert body.count("g_menuRowsAll = false") >= 3 and "menu_cut" in text
