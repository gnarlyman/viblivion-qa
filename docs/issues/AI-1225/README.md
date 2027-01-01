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

## Converged 3-Lead Design (@agy-lead, @claude-lead, @codex-lead)

1. **Shim `topic_is_new` (`@codex-lead`, `tools/vib_shim/vib_sdl2_shim.cpp`):**
   - Verified in stock `Oblivion - Misc.bsa` (`menus/dialog/dialog_menu.xml` `topic_template`) + `DialogMenu.cpp:354, 916-933` + `MenuTopic.cpp:92-128, 394-441`: `topic_template` defines **no `<user2>` default** (row starts at RGB `254/244/183`; parent `dialog_topics_scroll_pane` holds viewed color `user7/8/9 = 128/128/128`; `DialogMenu.cpp:929` writes `user2 = 0.0f` + pane RGB only when `!bTopicIsNew`). Choice prompts (`bTopicIsChoice`) reuse `topic_template` (`id = 101 + li`) while hiding `dialog_goodbye` (`id == 3`, `vis == 1`).
   - In `SampleMenuTiles` (captured before nonfinite-to-zero coercion), restrict to `menuClass == 1009` normal topic lists where `dialog_goodbye` (`id == 3`) is visible (`vis != 1`) and the row is under `dialog_topics_scroll_pane` (`li >= 0`, `id == 101 + li`):
     - `hasUser2 && user2 == 0.0f` -> `topic_is_new: false`.
     - When `user2` is absent, compare complete row RGB (`kTrRed/Green/Blue`) against parent pane `user7/8/9` (`!=` -> `topic_is_new: true`, `==` -> `topic_is_new: false`; incomplete or legacy shim -> omit field so missing means unknown `None`).
2. **`v3` Passthrough & Single Conversational State Machine (`@claude-lead`, `src/vibqa/play/{v3,talk,onward,dialogue_gates}.py` + `quests/dialogue.py`):**
   - Carry optional boolean `topic_is_new` through `v3.menu_of` and `v3.public_menu` allowlist (excluding choice/service rows), and adapt `quests/dialogue.py:205`.
   - `play/talk.py` remains the sole owner of "worth asking" (`onward`, `moves.py`, and `curiosity` query it).
   - `quest_memory.branches[(ref, root_topic)] = {face -> options_tried}` (`face` = normalized option labels) replaces `curiosity.choices` and the `AGAIN` clock for choice-bearing topics: open while last face has untried viable options or shows an unseen face (with one bounded immediate same-topic probe after a substantive answer); settled when the same face returns with all options tried; reopens when quest stage, quest variables, inventory, disposition, or `topic_is_new` (`False -> True`) changes.
   - `spoken()` records the topic heard on `outcome="choice"` (preventing `"Rumors"` re-entry under `has_news()`) without marking the speaker done.
   - `dialogue_gates.py` annotates choice options that advance vs permanently shut a quest line (e.g. Eridor `"Yes, Bloodcrust Cavern"` setting `tipoff = 1` vs `"They're already dead."`).
   - `onward._goodbye()` only auto-closes when `talk.topics()` is empty **and** no row has `topic_is_new is True` **and** no branch face is open; otherwise stays silent so Decision 2 picks.
3. **Stateful Replay & Sequence Verification:**
   - Replay `vanilla_new_knight_055` (`mt=543..616`, Roland Jenseric) in both legacy missing-trait and `topic_is_new` modes (including shuffled indices and explicit `False` vs absent `None`), verifying `"Vampire"` ranks ahead of `"Seridur"`/`"Rumors"` with no premature `"Goodbye"` through `"I'm not going to kill you."`.
   - Replay `batch1_knight_229` (`t=35..39`, Eridor `"Nevermind"` loop) verifying clean exit, close/reopen + handover re-entry suppression, stage/option-change reopen, and negative controls.

## 2027-01-01: harness half merged (#537), IN SOAK

- `play/quests/branches.py`: for each person and topic, the questions that came of it and the answers she tried, kept with the save. Nothing left to try = heard. `talk.topics`, the menu marks (`already_heard`, `all_answers_given`, `tried_before`) and `talk.ask` use it.
- `talk.ask` answers `nothing_new` at once for somebody who only ever asks the same: every answer given, three talks in a row without a quest moving, for 24 game hours.
- `v3.menu_of` and `public_menu` pass the optional boolean `topic_is_new` on. `true` = worth asking about, once per talk, after work and named topics. `false` and absent = the rules from before.
- Recorded data: 84 sessions replayed, 30 talks held back, all with Eridor, none of which had brought anything.

Open: the shim field itself (`6839da8f`, codex) is not merged; running games get it with their next process start.
