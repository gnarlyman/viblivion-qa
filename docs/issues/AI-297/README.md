# AI-297: plan replies with a long goal reason or a stray `page` key ended the run

- **Domain:** AI Play / driver protocol (`src/vibqa/play/agenda.py`, `src/vibqa/play/v3.py`)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** DeepSeek v15cv, `20261219_080919_b9ab`, model turn 193 (build 135, goal `kvatch_gear`). The run ended `driver_invalid` with "3 consecutive invalid replies: plan reason needs 1 to 120 printable characters".

## What happened

In Fallen Rock Cave, after a rut warning, DeepSeek restated its goals three times. Two replies had a goal `reason` just over the 120-character limit. The other copied `page` from `consult goals` into the plan action. Each was rejected, and three in a row end the session.

## Fix

- `agenda.check_planning_action`: each text field is whitespace-collapsed, and one over its limit is trimmed at a word boundary instead of rejected. Empty or non-printable text is still rejected.
- `v3._HARMLESS_ACTION_KEYS["plan"] = ("page",)`: dropped, not rejected.

## Verification

- `tests/test_play_agenda.py::test_a_long_plan_reason_is_trimmed_at_a_word_and_a_stray_page_key_is_dropped`. The existing rejection cases (empty reason, bad choices, too many goals) still raise.
