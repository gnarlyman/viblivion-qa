# ~~AI-258: Bribe advice said bribes add no topics; a needed bribe was declined~~

_Formerly H-454._

**Classification:** Harness / QA Runner & Scripts / AI play persuasion. This regression came from [AI-256](../AI-256/README.md).
**Status:** ~~Fixed in harness (uncommitted, 2026-12-18).~~

## What happened

DeepSeek v15s (`20261218_103431_8797`, model turn 107) was persuading Orgnolf Hairy-Legs for his Canvas the Castle account:

- Free persuasion was maxed at disposition 59.
- `same_reply_after_gain` showed "Investigation" still refused after 54 to 59 ("you'll not find it by gawking at me").
- A bribe offered 21 gold for +6, to 65.

The model declined: "Free persuasion is maxed and bribe adds no topics". That phrase came from the AI-256 `BRIBE_WORTH` text, "A bribe only raises disposition; it adds no topics by itself". The answer is locked behind a disposition threshold (about 60), so a bribe past it is exactly what unlocks it. The user spotted this live.

## Fix

- `v3.BRIBE_WORTH` now explains thresholds (often 60, 70 or 80). It says when to pay (the same refusal after free persuasion, persuasion maxed, gold to spare) and when not to (already answered, or nothing needed is held back).
- Both bribe offers carry `disposition_if_paid`.
- `curiosity.Memory.annotate`: on a maxed persuasion screen whose disposition matches a topic's `same_reply_after_gain`, the bribe gets `likely_worth_it`. It names the topic, the gain that did not unlock it, the disposition if paid, and asks the model to ask the topic again at once.
- `driver_clean.txt`: `same_reply_after_gain` now reads "the threshold is higher still, so raise disposition further (a bribe when persuasion is maxed) or try later", where before it read as a signal to give up.

Tests: `tests/test_play_curiosity.py` (maxed refusal gets `likely_worth_it`, a free round does not) and the updated `tests/test_play_persuasion.py` assertions.

## Real thresholds from the game data (follow-up, same day)

The game data showed why Orgnolf kept refusing. He refused "Investigation" (DIAL `0x314F0`), but his account is on a different topic, "Gather Clues" (DIAL `0x314F1`), whose account response needs `GetIsID Orgnolf` and `GetDisposition >= 60`.

*Correction:* an earlier note here said the topic is hidden below 60. The run's menus show "Gather Clues" listed the whole time. Below 60 it gives a refusal response instead.

What went wrong in v15t (`20261218_104149_5cc1`):
- DeepSeek bribed Orgnolf to 65 (turn 74) and to 69 (turn 111), but asked "Investigation" again each time and never chose "Gather Clues".
- It then opened "Accuse" and chose "Yes, I accuse you of the crime." with no clues (turns 120/125). It did so again in v15u (`20261218_104744_d704`, turn 12).
- Disposition fell from 69 to 59 (turn 151) and later to 55. The bribes were wasted.
- In the game data, replies to "Yes, I accuse you of the crime." run `ModDisposition player -10 / -20 / -30`. One variant also sets `MS51Mistake` and `SetStage MS51 70`, the botched branch with a reduced reward. The user spotted the accusation live.

New module `src/vibqa/play/dialogue_gates.py`:

- **`catalog(esm)`** walks DIAL topics and their INFO children (topic-children groups, type 7). It keeps responses that have a direct `GetIsID <npc> == 1` and `GetDisposition > / >= N`, and no OR'd conditions. Names shared by several NPC records are dropped. The result is `{speaker: {topic: lowest N}}`.
  - In `Oblivion.esm` that is 105 speakers and 178 gated topics, in 0.2 s.
  - Common thresholds: 30-31, 50, 60 and 70.
  - Orgnolf, Chanel and Orok each need 60 for Gather Clues, and Chanel needs 70 for the accusation.
- **`annotate(menu, gates)`**: on a persuasion screen (Start/Done or wheel) for a known speaker, `opens_at_higher_disposition` lists up to three topics above the current disposition, each with `needs_disposition` and `bribe_reaches_it`.
- **Costs**: `catalog` also reads each response's result script (`SCTX`) for `ModDisposition player -N` (149 such responses in `Oblivion.esm`) and notes whether the script also calls `SetStage`. Costs are kept per speaker and for any speaker, and `Gates.cost` takes the worst of both. There are 86 non-GREETING cost keys.
- **Dialogue menus**:
  - Each option with a speaker gate gets `disposition_gate {needs_disposition, last_seen_disposition, met}`. The last disposition comes from this speaker's most recent persuasion screen (`session.dispositions_seen`).
  - Each costly choice gets `lowers_disposition {up_to, note}`. The note warns about a stage change when the script has one, and says to choose it only when the guide and journal evidence support it.
- **Persuasion screens**: when the bribe would reach a gate, `bribe.likely_worth_it` names the gated topic ("pay, then choose Gather Clues itself, not the topic that was refused"). If it would not reach the gate, it says so.
- **Session wiring**: `session.dialogue_gates` loads with the quest catalog and annotates after `progress.annotate_answers`.

Tests: `tests/test_play_dialogue_gates.py`.

## Live check, v15v and v16y

- **DeepSeek v15v** (`20261218_105814_8e94`):
  - The journal's `findings_set` (AI-257) listed Orok, Chanel and Bittneld as done, and it went straight to Orgnolf for the missing account (turn 65).
  - At Orgnolf, "Gather Clues" carried `disposition_gate {needs_disposition: 60}` but no current score, because `dispositions_seen` is empty after a restart.
  - "Investigation" showed `disposition_since_reply [56, 62]`, so 62 already met the gate. The model asked "Investigation" again, then gave up on the quest. "Gather Clues" was also marked `already_heard` from Countess Valga.
  - **Fix:** when no persuasion screen is remembered, the dialogue gate takes the speaker's score from another topic's `disposition_since_reply` / `same_reply_after_gain`. A met gate adds a hint: "Ask Gather Clues now. Hearing it from someone else is not this person's answer."
- **Haiku v16y** (`20261218_105816_ada6`): at 10:42 it got `not_scheduled_now` for Bittneld and Orok (next window 00:00). It stopped searching and opened `wait_menu` (AI-257 working as intended).

Restarted on the fix as v15w DeepSeek `20261218_110954_bb60` and v16z Haiku `20261218_110955_0035`.

## Verified live

DeepSeek v15w (`20261218_110954_bb60`), record 1238, at Orgnolf:
- "Gather Clues" carried `disposition_gate {needs_disposition: 60, last_seen_disposition: 62, met: true, hint: "...Ask Gather Clues now..."}`.
- The model chose Gather Clues ("Disposition 62 now meets the 60 gate for Gather Clues; ask it for Orgnolf's account").
- Orgnolf gave his account ("The night of the theft, I was in the Great Hall, having an argument with a delivery boy from Bravil...").
- A quest update followed (record 1259).

Over three earlier runs, DeepSeek had never chosen this topic.

## Follow-up: the speaker was read as "Bribe" (v17e `20261218_122304_bf2a`, turn 200)

The real persuasion screen text starts with the wheel's labels: `['Bribe', 'Orok gro-Ghoth', 'bonus.', '4', 'gp for', '17', ':', 'Disposition Maxed', '59']`. `_speaker` took the first entry, so Orok at 59 (Gather Clues needs 60) got no `opens_at_higher_disposition` and no bribe advice. Haiku left, saying "one point short". In this case it also could not pay: the bribe was 17 gold and it carried 12, and its Charm power was spent for the day. `_speaker` now prefers a name the dialogue data knows and skips wheel labels. Test: `test_the_real_persuasion_screen_starts_with_wheel_labels_not_the_name`.
