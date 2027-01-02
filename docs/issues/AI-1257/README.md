# whereabouts._thing reports persistent items held by non-persistent actors as gone for good

**Class:** AI Play / Save Reader Issue (`src/vibqa/play/whereabouts.py`).

**Seen:** `vanilla_new_good_066` (`raw_incident #720`), quest `MS46` ("Goblin Trouble", `0x00007B2E`), Cracked Wood Cave (`0x0002FE34`). Companion engine parity issue: `G-229`.

## Problem
`whereabouts._thing()` (`src/vibqa/play/whereabouts.py:189-196`) only looks for `_HELD_BY` (`0x22`, `EXTRA_REFERENCE_POINTER`) in `more.get("extras")` on the persistent item's own ChangeRecord (`0x0002FEC4`).

When a non-persistent actor (`Bloody Hand Goblin` `0x00084AFB`, ESM flags `0x00000000`) picks up a persistent item (`GoblinHeadCrackedWood` `0x0002FEC4`, ESM flags `0x00000400`), Retail `1.2.0416` and `viblivion` (`ExtraDataList::SetReferencePointer`, `0x0041FA40`) skip writing `0x22` onto `0x0002FEC4`, even though the actor's ChangeRecord (`CR 0x84afb`) **does** store `struct.pack("<BI", 0x22, number)` (`0x22 37 1b 00 00` for `iref 0x1b37 = 0x0002FEC4`).

Because `who` came back `None`, `whereabouts._thing()` returned `Place(0, _NOWHERE, _OFF, False)` (`at.gone == True`). `quest_things.py:846` then told Brienne:
> *"It waits for the Goblin Totem Staff, and nobody has that one any more: it is gone for good. Take another way that its journal names."*

As a result, Brienne killed `0x00084AFB` right beside her at `ev[402]` without ever looting the staff from its corpse.

## Evidence
- `E:\ViblivionQA\ai_sessions\_nodes\vanilla_new_good_066_t19670\save.ess`:
  - `CR 0x2fec4` (`flags=0x4400003d`, `form_flags=0x4042b`): extras `((83, 196149),)` — no `0x22` (`_HELD_BY`) entry.
  - `CR 0x84afb` (`type=51`, `flags=0xe40004c`): contains raw bytes `22 37 1b 00 00` (`_HELD_BY` -> `iref 0x1b37` = `0x0002FEC4`).
- `E:\ViblivionQA\ai_sessions\vanilla_new_good_066\events.jsonl` `ev[402]`: Brienne killed `0x00084AFB` in Cracked Wood Cave while the guidance said the Goblin Totem Staff was gone for good.

## Suggested Fix (`src/vibqa/play/whereabouts.py:189-196`)
In `whereabouts._thing()`, when `who is None` and `number is not None`:
- Build `needle = struct.pack("<BI", _HELD_BY, number)`.
- Scan `people` (and `things` if needed) for a ChangeRecord whose `bytes(rec.data)` contains `needle`, recovering the holder `ref` (`theirs`) before falling back to `Place(0, _NOWHERE, _OFF, False)`.
- Add a regression test covering a persistent item with `FORM_DELETED` (`0x20`) and no `0x22` on itself, whose `0x22 -> iref` appears on a non-persistent actor record (like `0x00084AFB` holding `0x0002FEC4`).
