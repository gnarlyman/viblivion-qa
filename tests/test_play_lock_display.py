from types import SimpleNamespace

import pytest

from vibqa.play import skills, v3


def _lock():
    tiles = [
        dict(i=i, p=0 if i else -1, id=ident, n="lockpick_" + name, s=text, tg=1,
             v=1, a=255, x=60 * i, y=100, w=50, h=40)
        for i, (name, ident, text) in enumerate([
            ("background", 1, ""), ("playerlevel", -1, "5"), ("picks_left", -1, "5"),
            ("level_levelText", -1, "Easy"), ("auto_attempt", 5, "Auto Attempt"), ("exit", 2, "Close"),
        ])
    ]
    return {"mode": 2, "menu_class": 1014, "menu_tiles": tiles}


def test_lock_values_are_distinct_from_buttons_even_when_numbers_match():
    raw = _lock()
    view = v3.public_menu(v3.menu_of(raw, clean=True))
    assert view["lock"] == {"difficulty": "Easy", "picks_left": 5, "skill_shown": 5}
    assert [o["label"] for o in view["options"]] == ["Auto Attempt", "Close"]
    assert not view["text"]
    assert "lock" not in v3.public_menu(v3.menu_of(raw))
    raw["menu_tiles"][2]["s"] = "unknown"
    raw["menu_tiles"][1]["a"] = 0
    raw["menu_tiles"][4]["tg"] = 0
    view = v3.public_menu(v3.menu_of(raw, clean=True))
    assert view["lock"] == {"difficulty": "Easy"}
    assert [o["label"] for o in view["options"]] == ["Close"]


@pytest.mark.parametrize("fault", ["reset", "same", "delayed", "changed", "hidden", "zero", "left"])
def test_lock_cursor_is_resolved_without_consuming_a_second_pick(fault):
    s = SimpleNamespace(opt=SimpleNamespace(width=640, height=480), new_game=True, seq=0,
                        cur=dict(_lock(), cursor=[474, 416]))
    clicks = []

    def step(tf, kind):
        s.cur["frames_run"] = tf.frames
        if kind == "hover_lock_button":
            assert tf.lines and all("mouse_move" in line for line in tf.lines)
            s.cur["cursor"] = [0, 0] if fault == "zero" else [-1, 0]
            if fault == "hidden":
                s.cur["menu_tiles"][4]["tg"] = 0
            elif fault == "changed":
                s.cur["menu_tiles"][2]["s"] = "3"
            elif fault == "left":
                s.cur["mode"] = 1
        elif kind == "settle_lock":
            assert not tf.lines and fault in ("same", "delayed")
            if fault == "delayed":
                s.cur.update(mode=1, menu_class=None, menu_tiles=[])
        else:
            assert kind == "click"
            clicks.extend(line for line in tf.lines if "mouse_button" in line and "down" in line)
            assert sum(int(line.split()[2]) for line in tf.lines if "mouse_move" in line) > 0
            if fault == "reset":
                s.cur["menu_tiles"][2]["s"] = "4"
        return s.cur

    s.step = step
    out = skills.menu_select(s, 0)
    if fault in ("reset", "same", "delayed"):
        assert out["steps"] == (2 if fault == "reset" else 3) and len(clicks) == 1
        assert out["outcome"] == ("unconfirmed" if fault == "same" else "clicked")
    else:
        assert not clicks and out["outcome"] in ("no_cursor", "recheck_list")
