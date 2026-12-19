# AI-173 · Require the right attribute and statistics from a skill book

_Formerly H-367._

**Harness / QA Comparator · fixed locally.** A skill book could pass with a missing or duplicate increase to general records. Mismatched starting counters were also invisible when both engines gained one rank. The earlier test passed after a fabricated second increase. The comparison accepted two runs with starting book totals one apart.

The probe now requires one additional Books Read, Skill Books Read and Skill Increases entry, with exactly one gain for the attribute governing the observed skill. Sum credit across the open and pending windows. Omission preserves every measured value. Missing evidence blocks promotion. Compare all starting values across trials. Reopened the [Armorer](../AI-101/README.md) investigation's twelve archived saves and remeasured them without changing any archive. Endurance 4 → 5, each reading counter 0 → 1, Skill Increases 14 → 15. All six controls preserved the original counts. A false increase inserted into each result in memory was rejected.

[New scenario](../../../scenarios/scripts/s_probe_skill_book_00159879_0002cdbd.txt) from [the shelf approach](../AI-172/README.md) with the [earned fixture](../../../scenarios/fixtures/2aacfc90c0a12b46a018257467612f77fa4980a96594e7d20aa46005d4fa9686.ess). Private investigation `682b10ed45e64794b8a75bf1a529e3d4` matched *Daughter of the Niben* on build 135 (`5a9f1a04`), Retail and build 151 (`30628bd6`) with the same Retail captures pinned. Frame 850 shows each reading and [one omission](omit.png). Trial IDs below are local to this investigation.

| Engine | Read | Omit |
| --- | --- | --- |
| [Retail](retail.png) | 1, 4 | 2, 3 |
| [135](build135.png) | 8, 7 | 6, 5 |
| [151](build151.png) | 10, 11 | 9, 12 |

Every reading produced Alteration 5 → 6, Willpower credit 2 → 3, Books Read and Skill Books Read 3 → 4, and Skill Increases 56 → 57. The book remained in place. All omissions preserved those values. Independently opened and hashed all twelve saved results and rechecked their manifests. One deliberate counter change per result failed. All runs finished, both comparisons were verified, and the framework promoted the scenario. No game defect observed.
