**Classification:** AI Play / Harness Issue (`AI-*`). Not a `viblivion` game bug.

## Observed
- **Mograsha (`vanilla_new_knight_055`, Roland Jenseric `mt=543..616`, Order of the Virtuous Blood):** Selected exhausted/no-new-info topics (`"Rumors"`, `"Seridur"`) while skipping bright-gold `"Vampire"` (which held new information) and auto-closing with `"Goodbye"` at `mt=553`, `558`, `583` until `stalled` let Decision 2 pick `"Vampire"` at `mt=615`.
- **Related (`batch1_knight_228`/`229`, Eridor `000039A7`, Information at a Price stage 30):** Repeatedly cycling ordinary questions and `"Nevermind"` under vanilla `MG13Information` `tipoff == 1` script behavior.

## Root Cause
1. `Oblivion64.exe` `DialogMenu.cpp:927-932` sets `Tile::eUser2 = 0.0f` and dimmed RGB on read topics (`!bTopicIsNew`) while keeping `eUser2 != 0` (bright gold) on topics with new info. `tools/vib_shim/vib_sdl2_shim.cpp:6313-6342` (`SampleMenuTiles` on `menuClass == 1009`) omits `kTrUser2` / RGB so bright `"Vampire"` and dimmed `"Seridur"`/`"Rumors"` arrive byte-identical (`turn=23814`).
2. `src/vibqa/play/talk.py:287-335` & `src/vibqa/play/curiosity.py:352-357`: when `"Vampire"` -> `"Why didn't you tell someone?"` sets a dialogue variable unlocking new `"Vampire"` lines without incrementing a quest stage, and `"Seridur"` also enters `curiosity.choices`, `talk.topics()` sorts `"Seridur"` ahead of `"Vampire"` (interrupting on `outcome="choice"` every time) and treats `"Vampire"` as exhausted within `AGAIN = 1.0` game hour.
3. `src/vibqa/play/talk.py:253-266, 322-330`: `spoken()` never updates `asked_moves` when `ask` stops on `"choice"`, re-admitting `"Rumors"` despite `heard_from_this_npc == True`.
4. `src/vibqa/play/onward.py:551-569`: `onward._goodbye()` auto-clicks `"Goodbye"` whenever `talk.topics()` returns `[]`, blocking Decision 2 from selecting `"Vampire"` until `stalled` fires 30 turns later.

## 3-Lead Brainstorm Questions (`@agy-lead`, `@claude-lead`, `@codex-lead`)
- **Q1 (Engine ground-truth `bTopicIsNew` vs live handover):** Export `Tile::eUser2` (`topic_is_new` / `is_new`) from `SampleMenuTiles` (`vib_sdl2_shim.cpp`, active on next process rollover) + `v3.menu_of`, paired with pure-Python fallback for live running processes?
- **Q2 (Choice-tree & non-stage variable unlocks in `talk.py` / `curiosity.py`):** How should `curiosity` track `(npc, topic, chosen_option_path)` vs unread sibling/follow-up branches, and distinguish real new info from cycling terminal prompts (e.g. Eridor `"Nevermind"` / `"Seridur"` repeat)?
- **Q3 (`onward._goodbye()` gate & Decision 2):** What invariant must hold before `onward._goodbye()` auto-closes dialogue without hiding unread/bright topics from Decision 2?
