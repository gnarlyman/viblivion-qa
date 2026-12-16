import re
from pathlib import Path

import pytest

from vibqa.script_paste import FRAMES_PER_CHAR, expand_paste

ROOT = Path(__file__).resolve().parents[1]


def test_scripts_without_paste_are_untouched():
    s = "# c\n100 key_down 0x29\n104 key_up 0x29\n"
    assert expand_paste(s) is s


def test_paste_types_each_command_then_presses_enter():
    out = expand_paste("1000 paste tgm\\nplayer.setpos x 5\n2000 key_down 0x29\n").splitlines()
    assert out == [
        "1000 text tgm",
        "1008 key_down 0x1C",  # 3 chars x 2 frames + 2
        "1012 key_up 0x1C",
        "1016 text player.setpos x 5",
        "1052 key_down 0x1C",  # 17 chars x 2 frames + 2
        "1056 key_up 0x1C",
        "2000 key_down 0x29",
    ]


def test_paste_that_overlaps_the_next_event_is_rejected():
    with pytest.raises(ValueError, match=r"types until frame 1012.*event at frame 1010"):
        expand_paste("1000 paste tgm\n1010 key_down 0x29\n", name="s_x")


def test_comments_mentioning_paste_are_kept():
    s = "# 5 paste is a verb\n1000 paste tgm\n"
    assert expand_paste(s).splitlines()[0] == "# 5 paste is a verb"


def test_empty_paste_is_rejected():
    with pytest.raises(ValueError, match="no command"):
        expand_paste("1000 paste \\n\n")


@pytest.mark.parametrize(
    "path", ["tools/vib_shim/vib_sdl2_shim.cpp", "tools/retail_standins/dinput8.cpp"]
)
def test_typing_rate_matches_both_input_layers(path):
    # Both engines type one character per `at += 2`; the expansion relies on it.
    src = (ROOT / path).read_text(encoding="utf-8", errors="replace")
    assert re.search(rf"at \+= {FRAMES_PER_CHAR};", src)
