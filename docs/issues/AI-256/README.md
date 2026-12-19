# ~~AI-256: Persuasion-wheel bribe price misread; bribes paid for nothing~~

_Formerly H-452._

**Classification:** Harness / QA Runner & Scripts / AI play persuasion.
**Status:** ~~Fixed in harness (uncommitted, 2026-12-18).~~

## What happened

DeepSeek v15r (`20261218_085010_50fe`, build 135, effort low) was doing the Canvas the Castle interviews in Castle Chorrol:

- **Record 4503, Orgnolf Hairy-Legs, mid-round.** The menu text was `["Done", "Orgnolf Hairy-Legs", "bonus.", "4", "gp for", "21", ":", "Bribe", "65"]`. The wheel view had no parsed bribe terms. The model wrote "bribe costs only 4 gp" and picked Bribe. Gold fell by 21 (+4 disposition).
- **Record 4524, Laythe Wavrick.** On the Start/Done screen the terms were parsed (`bribe: {gold: 23, disposition_bonus: 10}`). Free persuasion was maxed, and the model paid 23 gold, reasoning that it was "likely unlocking more questioning topics". No new topic appeared (record 4527: "Laythe has no new question topics after bribing").

Together that is 44 of 124 gold, with nothing needed gained. This goes against the campaign rule against buying what isn't needed.

## Fix

`src/vibqa/play/v3.py`:

- `_persuasion_wheel`: during a round, the `wheel` view now carries `bribe: {gold, disposition_bonus, worth_it}`. The terms come from the same `persuasion_bribe_amount` / `persuasion_bribe_disposition_amount` tiles as the Start/Done screen, and are shown only when both parse and Bribe is an option.
- Both bribe offers carry `worth_it` (`BRIBE_WORTH`). It says a bribe only raises disposition and adds no topics. Pay only when the person refused or held back something needed because of disposition, free persuasion cannot raise it further, and the gold is not needed elsewhere.
- `progress.annotate_answers` adds `gold_if_paid` to the wheel's bribe as well.

Tests: `tests/test_play_persuasion.py::test_wheel_gives_parsed_bribe_terms_instead_of_loose_text_fragments`, with the existing offer assertions updated.

## Not yet verified

No live session has seen a bribe offer since the fix. v15r was launched before it.
