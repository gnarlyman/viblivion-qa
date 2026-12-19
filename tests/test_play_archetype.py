"""Per-session character-build preferences are appended, never written into shared goal files."""

from __future__ import annotations

from vibqa.play.session import goal_with_archetype


def test_archetype_is_normalized_and_appended_to_the_model_goal_only() -> None:
    base = "Start a new game, create a character, and play through the tutorial."
    assert goal_with_archetype(base, "  Scout with The Warrior\nbirthsign  ") == (
        base + " Character build preference: Scout with The Warrior birthsign"
    )
    assert goal_with_archetype(base, " \n ") == base
