# ~~AI-36 - Combat replay results need independent evidence checks~~

_Formerly H-226._

**Harness / QA Comparator and QA Runner & Scripts. Fixed locally on 15 December 2026.** The comparator treated a surviving actor as a system failure. Conversely, an inconsistent success flag could pass assessment without a matching actor life state. A final save could also mask a gap in the combat record.

The [effect verifier](../../../src/vibqa/probe_effects.py) now requires continuous gameplay telemetry through the scheduled F5 snapshot. The comparator and [investigator](../../../src/vibqa/play/investigation.py) require a distinct snapshot digest, the expected presence or absence of an attack, an initially living actor and a final life state consistent with the stated result. The same checks apply to positive and omission trials. A failed omission, missing evidence or independent system failure continues to block a clean result. Combat input fingerprint version 5 requires fresh checks on future captures. Probe comparison policy version 2 invalidates earlier cached classifications.

The [functional review](../G-123/functional_review.json) used the original captures of actors `00159838` and `00038818` on builds 135 and 151. Each positive pair now shows `DIVERGED` and `probe.passed=false` with a measured life-state difference. All omission pairs verified. Both encounters remain outside the permanent registry. See [G-123](../G-123/README.md) for the original recordings and images.

Reprocessing 140 archived captures from 12 investigations verified nine effects, identified two low-priority variations and left one result inconclusive. The original reports are preserved. The updated local summary is `ai_investigations/functional_parity_review.json`.

[Effect tests](../../../tests/test_probe_effects.py) remove one intermediate frame while retaining the final snapshot. [Comparison tests](../../../tests/test_probe_compare.py) cover inconsistent life states, missing inputs, stale snapshots, failed omissions and a crash after a measured difference. [Investigation tests](../../../tests/test_play_investigation.py) check both directions of survival, independent repeats, priority changes and the promotion boundary.
