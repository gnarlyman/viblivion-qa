# AI-239 · Use distinct resumed sessions in the parent verification test

_Formerly H-434._

**Harness / QA Runner, test only.** `test_only_verified_parent_can_supply_a_resumed_character` returned no character for the verified case during the full run, then passed in isolation. Three scenarios had rewritten one child manifest immediately. The reader caches by modification time and length. Same-length writes can share a timestamp. This is consistent with the observed flake, though the failing run did not log the timestamp.

Use a separate child per case, as in real write-once sessions. Keep the negative path and digest controls and require the verified parent to supply the original character. No runtime or WebUI changes. The full suite completed with 2,389 passing tests and one dependency deprecation warning.
