# {ID}: A Charm that was cast counts as failed, so the question it was for is never asked

**Class:** AI Play Issue (harness).

**Seen by the user:** Veyra "charmed a woman it was talking to, then didn't speak to her again" (Nanette Don, `batch1_neutral_120`, turn 47).

## Cause
`care.charm` could end only as `cast_unconfirmed` for a spell. The pilot counts that as a failed step, so the plan "charm, then ask" was thrown away and a new one gave Nanette up. The spell had been cast: magicka 338 to 317, and Illusion rose.

## Fix
When the magicka it costs is gone, it ends as `cast`, which is a step done. The question follows at once, while the Charm still works.
