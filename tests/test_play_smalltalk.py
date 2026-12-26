"""AI-581: the game's own mark for small talk."""

import struct

from vibqa.play import smalltalk


def _rec(kind, fid, *subs):
    body = b"".join(struct.pack("<4sH", name, len(data)) + data for name, data in subs)
    return struct.pack("<4sIII4x", kind, len(body), 0, fid) + body


def _topic(fid, name, kind, *lines):
    infos = b"".join(_rec(b"INFO", fid * 16 + i, (b"NAM1", x.encode() + b"\0")) for i, x in enumerate(lines))
    return _rec(b"DIAL", fid, (b"EDID", name.encode() + b"\0"), (b"DATA", bytes((kind,)))) + struct.pack(
        "<4sIII4x", b"GRUP", 20 + len(infos), fid, 7) + infos


def test_only_what_nobody_says_for_a_quest_is_small_talk(tmp_path):
    body = (_topic(1, "HELLO", 1, "How do you do?") + _topic(2, "BrumaNQDResponses", 1, "Poor Olfand, he is.")
            + _topic(3, "MG06JskarConv", 1, "Where is J'skar today?")
            + _topic(4, "GREETING", 0, "How do you do?", "Go away! You'll ruin everything!")
            + _topic(5, "INFOGENERAL", 1, "The  Altmer have powerful wizards."))
    esm = tmp_path / "a.esm"
    esm.write_bytes(struct.pack("<4sIII4x", b"TES4", 0, 0, 0)
                    + struct.pack("<4sI4sI4x", b"GRUP", 20 + len(body), b"DIAL", 0) + body)
    small = smalltalk.load(esm)
    assert small == {"poor olfand, he is.", "the altmer have powerful wizards."}
    heard = ["Poor Olfand, he is.", "[SNORT]", "Great!", "Where is J'skar today?"]
    assert smalltalk.meant(heard, small) == {"Where is J'skar today?"}
    assert smalltalk.meant(heard, None) == set(heard)  # the lines are not known: all of it counts
