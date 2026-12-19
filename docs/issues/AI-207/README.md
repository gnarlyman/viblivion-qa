# AI-207 · Turn an NPC topic into a journal regression check

_Formerly H-401._

**Harness / QA Runner and Comparator.** [The agreement](../AI-206/README.md) in `L5_terra_118` was a good source for a replay. Existing dialogue checks proved that a speaker appeared. The journal check expected an object and Continue button. Neither tested whether asking the question added the correct entry.

`play investigate --build-id 135 --compare-build-id 151 --kind journal_update L5_terra_118` isolated the [registered scenario](../../../scenarios/scripts/s_probe_journal_update_000359bf_0003052b_0008596c_30_8.txt). It starts after the disposition change, using `L5_terra_118_t00020` (`e84d2a0140de`). The original decision 12 activated `000359BF`, decision 13 selected a topic and dialogue closed without further input. The next earned save `t00083` had exactly one additional journal entry and unchanged inventory. It followed a map glance and walking. Replay excludes that departure and tests whether the topic alone after greeting is sufficient.

Require a verified living speaker, an unchanged aim from the checkpoint, a cursor click reaching the selected topic, a new quest notice and automatic closure with no further input. The source gives the wait before the click and observed duration. The replay saves after closure. Require the matching speaker before the click, a return to gameplay, unchanged inventory and the precise addition at the front of the full saved journal. Check both complete omission and greeting followed by Goodbye. The latter uses the separately verified Goodbye coordinates from the same live menu.

Initial trial `6fa03d66c3364043bb3d6404683fe244` blocked two Viblivion launches. Its mapped input check assumed that every control omitted Activate. The new failing test reproduces that refusal. The fix keeps that check for full omissions and records actual activation for the Goodbye control. Other tests reject a changed cursor, movement during dialogue, unexpected commands before saving, missing speaker, additional entry, altered inventory and invalid timing. No promotion from the failed batch.

Final investigation `6442a617b9994081950f546ea7fd7803` used fresh Retail captures and pinned them for the second build. Run numbers are local to the investigation.

| Engine and pre-click frame | Ask | Goodbye | Omit |
|---|---|---|---|
| [Retail](r6.png) | 5, 6 | 2, 3 | 4, 1 |
| [135, 5a9f1a04](v10.png) | 12, 10 | 8, 11 | 9, 7 |
| [151, 30628bd6](v14.png) | 17, 14 | 15, 16 | 13, 18 |

Reopened all 18 saved snapshots, checked digests against manifests and compared their full ordered journals and inventories to the fixture. All six topic runs advanced `0008596C` from stage 25 entry 7 to stage 30 entry 8. All twelve controls kept stage 25. Tampering with the reported entry or isolation flag failed verification. Viblivion ran headless. All captures reported HDR on, Bloom off and multisampling 0. Small image differences on full omissions did not affect behavior. All rows closed. No game defect observed. The check covers an already persuaded speaker, excluding the previous minigame and bribe.
