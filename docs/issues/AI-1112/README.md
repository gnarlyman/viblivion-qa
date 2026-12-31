# To a deck or roof she took only the first of several doors

**Domain:** AI Play / Harness. **Seen in:** `batch1_knight_204`, turns 39-81 (raw incident #376), Anvil Lighthouse; also `batch1_knight_203`, turns 224-231.

**What happened.** Ulfgar Fog-Eye stands on the deck of the lighthouse, and the trap door 00035DBE is up there too. `go_to` and `ask` said `wrong_floor`, "Go in by 00035D3C". She went into the house. Then `onward` tried to walk to the thing on the deck from inside the house: `lost`. This repeated 7 times.

**Cause.** `World.no_walk` works out the whole way by the doors but hands on only the first. `onward` takes the next door from `ask.pending`, which knows a goal only when `ask.by_doors` or a search set it. For a deck nobody did.

**Status.** Diagnosed, fix in work.

## 2026-12-31: merged (#416), lab
Lab `lab_deck1` from Urzara's save `batch1_knight_204_t00306` with the real planner: house, lighthouse, tower, ladder, deck, then `travel` arrived at Ulfgar. Not yet seen in a career.
