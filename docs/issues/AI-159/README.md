# AI-159 · Completed model replies with intermediate CLI notices

_Formerly H-353._

**Harness / QA Runner · fixed locally.** Independent discovery rejected `L5_terra_61`, `_63` and `_64`. At decisions 54 and 168, 33, and 23 respectively the driver rejected a reported sequence with one or more errors between turn start and the final answer. A second call succeeded. The failed parse recorded no raw response or usage, so those old sessions still fail provenance checks. `L5_terra_62` decision 98 has the same gap. Retain the saves for development only.

In `codex_driver.py` keep the position and count of up to five intermediate CLI error notices on an otherwise completed, zero-exit turn. Only plain error and message fields qualify. Discard provider text. Parsing the preserved record still requires one thread, one tool-free final reply and consistent usage. The command log cannot tell us whether the discarded historical errors had this exact structure. This change does not retroactively accept any record.

The four-notice fixture failed before the change. The 34 driver tests include nonzero exit, tool use, malformed or misplaced notices, excessive count, unfinished response, privacy and replay of the normalized record.
