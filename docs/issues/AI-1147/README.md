# A locked door was forgotten with every line in the journal

**Domain:** Harness / AI play (`play/levers.py`). Not a game bug.

**Seen:** incident #466, `batch1_good_209`. Elara went into the Howling Halls, Narthex five times (turns 226, 271, 308, 529, 842) for pearls and a museum piece. All of it lies behind one door, `00054A25`, lock "needs a key". From outside the survey offered the way each time; inside it dropped it at once.

**Cause:** a door found locked counted as unknown again after 3 hours, or as soon as any quest in the journal changed. All six careers keep such doors (Elara 69, Urzara 28, Veyra 29 or more).

**What the game data says:** of 1,319 doors locked at the start, no script names 1,219. Only a key, a pick or whoever lives there opens those. 40 are opened by a quest, `00054A25` only by stage 50 of "Symbols of Office". 60 by some other script.

**Fix:** `levers.opened_by` reads from the scripts who can open a door. `levers._stale` is the one rule for doors inside a place and doors to another place: look again when that quest moves on, after some hours where somebody lives, at any time where another script opens it. Otherwise only a key, a pick or a spell counts. The survey now says from outside too which door is in the way and which quest opens it.

**Still open:** 13 surveys in a row, one for each museum piece; four waits "for changes at the obstacle" after `no_route`.
