"""Where a survey option lies, and whether she died there.

vanilla_new_evil died among the ogres of Pillaged Mine. Ten minutes later the nearest mushroom was offered as
"Cairn Bolete in Tamriel, 1311 m away": that is where the first door on the way leads, and the mushroom grew
in that mine. She went in and died there again. Her plan said to stay out of it, and could not know."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from vibqa.play import protocol as P


def mark(session: Any, hits: Iterable[dict[str, Any]]) -> None:
    """Name the room or cave that each of these lies in, and say what she met there when she died."""
    world = getattr(session, "world", None)
    if not hasattr(world, "site") or not hasattr(world, "space_of"):
        return
    here = P.parse_hex_id((session.cur or {}).get("cell_id"))
    places = _places(session, world)
    for hit in hits:
        cell = P.fmt_id(P.parse_hex_id(hit["cell"])) if hit.get("static") and hit.get("cell") else None
        if cell and (space := world.space_of(cell)) and not space[0] and P.parse_hex_id(cell) != here and (
                name := world.place(cell)):
            hit["place"] = name
        beyond = world.door_destination(hit["ref"]) if hit.get("type") == "DOOR" and hit.get("ref") else None
        spaces = {world.space_of(c) for c in (cell, beyond) if c}
        if note := next((note for site, note in places if spaces & site), None):
            hit["danger"] = note


def _places(session: Any, world: Any) -> list[tuple[frozenset[Any], str]]:
    """The caves and houses that killed her, that she has not outgrown and is not in, each with what there is
    to say."""
    from vibqa.play import career

    losses = (getattr(getattr(session, "opt", None), "career", None) or {}).get("losses") or ()
    level, by_site = (getattr(session, "saved_stats", None) or {}).get("level"), {}
    here = world.space_of((session.cur or {}).get("cell_id"))
    for row in losses:
        if row.get("cell") and here not in (site := world.site(row["cell"])) and site:
            by_site.setdefault(site, []).append(row)
    return [(site, notes[0]) for site, rows in by_site.items() if (notes := career.deadly(rows, level))]
