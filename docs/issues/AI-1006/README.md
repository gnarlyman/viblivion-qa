# A menu opened by asking for a service was shut as an interruption, and the spell shop could not be left

**Class:** AI Play Issue (harness). **Seen:** `vanilla_new_evil_008`, 2026-12-30, Mages Guild of Bruma, model turns 105-111.

## What happened
1. The plan asked Volanaro for "Buy spells" by name (`ask`, topic "Buy spells"). The shop opened.
2. The talk code took the shop for an interruption and pressed Escape, which put the pause menu on top.
3. "Return" led back to the shop. The arbiter did not know that screen (1037) and pressed Tab five times. Tab does nothing there.
4. The session ended as `stalled` after 11 minutes.

The same first step hit "Barter": in the sessions read so far, 17 of 22 asks for Barter by name ended as `interrupted`, with the shop shut again (5 more: Barter was not on the list).

## Root causes
- `talk._guard` treats every menu but the talk as an interruption, also the one that was asked for.
- The table of known screens lacks 1037.
- An unknown menu was always left with Tab, also when it has an Exit button.

## Fix
- `ask` with the name of a service ends as `opened` and leaves the menu open.
- `v3.SCREENS` names the spell shop.
- `DialogueOwner.refusal` picks the menu's own Exit or Close button first, never on the title screen.
