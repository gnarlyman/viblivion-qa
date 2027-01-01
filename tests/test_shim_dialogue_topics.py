"""Exercise the actual tile walker and JSON output on a small synthetic DialogMenu."""

import json
import runpy
import subprocess
from pathlib import Path

import pytest

SHIM = Path(__file__).resolve().parents[1] / "tools" / "vib_shim"

# Mirror the pane, row and Goodbye IDs in vanilla_new_knight_055 obs_023247/023249.
# Supply only the fields the walker reads, with offsets into these test structures.
PROBE = r"""
#include <stddef.h>
#include <math.h>
#include "vib_sdl2_shim.cpp"

struct Link { Link* next; void* item; };
struct Trait { unsigned short id; float value; const char* text; };
struct Node {
    const char* name;
    Link *traits, *children;
    void add(unsigned short id, float value) {
        traits = new Link{traits, new Trait{id, value, nullptr}};
    }
    void child(Node& node) { children = new Link{children, &node}; }
};
struct Menus { Node** base; unsigned short count; };

int main() {
    Node root{"root"}, pane{"dialog_topics_scroll_pane"}, bye{"dialog_goodbye"};
    Node row{"Vampire"}, other{"Other"};
    Node* menus[10] = {};
    menus[8] = menus[9] = &root;
    Menus list{menus, 10};
    g_pdb = {};
    g_pdb.rvaMenuList = (uintptr_t)&list - (uintptr_t)GetModuleHandleA(nullptr);
    g_pdb.offArrMax = offsetof(Menus, count);
    g_pdb.offTileTraits = offsetof(Node, traits);
    g_pdb.offTileChildren = offsetof(Node, children);
    g_pdb.offItemElem = offsetof(Link, item);
    g_pdb.offTvValue = offsetof(Trait, value);
    g_pdb.offTvString = offsetof(Trait, text);
    g_turnVision = true;
    TurnSample t = {};
    t.im.hasIm = true;
    t.im.mode = 2;
    root.child(bye);
    root.child(pane);
    root.child(other);
    pane.child(row);
    pane.add(4008, 1);
    pane.add(4021, 80);
    pane.add(4022, 90);
    bye.add(4008, 3);
    other.add(4008, 101);
    other.add(4010, 0);
    other.add(4016, 0);
    enum Case { Bright, Dim, Partial, Read, Invalid, Fresh, Choice, BadId, BadColor,
                Hidden, OtherMenu, PartialPane, Count };
    for (int i = 0; i < Count; ++i) {
        t.im.top = i == OtherMenu ? 1010 : 1009;
        if (i != PartialPane) pane.add(4023, 100);
        row.traits = nullptr;
        row.add(4008, i == BadId ? 104 : 103);
        row.add(4010, 2);
        row.add(4041, 2);
        row.add(4044, 80);
        row.add(4045, 90);
        if (i != Partial) row.add(4046, i == Dim ? 100 : i == BadColor ? NAN : 180);
        if (i == Read || i == Invalid) row.add(4016, i == Read ? 0 : NAN);
        if (i == Fresh) row.add(4016, 2);
        if (i == Choice) bye.add(4001, 1);
        if (i == Hidden) row.add(4001, 1);
        g_turnObsLen = 0;
        TurnAddMenu(t);
        printf("{\"test\":%d%.*s}\n", i, g_turnObsLen, g_turnObsBuf);
        if (i == Choice) bye.traits = bye.traits->next;
        if (i != PartialPane) pane.traits = pane.traits->next;
    }
}
"""


def test_dialogue_topic_telemetry(tmp_path):
    try:
        vcvars = runpy.run_path(str(SHIM / "build_shim.py"))["find_vcvars64"]()
    except FileNotFoundError:
        pytest.skip("MSVC build tools unavailable")
    # No SDL forwarding or game process needed in the test executable.
    (tmp_path / "vib_sdl2_forwards.inc").touch()
    (tmp_path / "probe.cpp").write_text(PROBE, encoding="ascii")
    build = tmp_path / "build.cmd"
    build.write_text(
        f'@call "{vcvars}" >nul || exit /b 1\n'
        f'cl /nologo /EHsc /I"{SHIM}" probe.cpp /link kernel32.lib user32.lib\n',
        encoding="ascii",
    )
    subprocess.run(["cmd.exe", "/c", str(build)], cwd=tmp_path, check=True, timeout=90)
    output = subprocess.check_output([str(tmp_path / "probe.exe")], cwd=tmp_path, timeout=10)
    expected = [True, False, None, False, None, True, None, None, None, None, None, None]
    for line, flag in zip(output.splitlines(), expected, strict=True):
        obs = json.loads(line)
        assert obs["menu_tiles_ok"]
        tiles = obs["menu_tiles"]
        assert any(t["n"] == "Vampire" for t in tiles) == (obs["test"] != 9)
        if flag is not None:
            topic = next(t for t in tiles if t["n"] == "Vampire")
            assert topic.pop("topic_is_new") is flag
        assert all("topic_is_new" not in t for t in tiles)
