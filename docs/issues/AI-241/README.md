# AI-241 · Reconsider a repeatedly read journal entry on this branch

_Formerly H-436._

**Harness / QA Runner, build 135.** A short goal could keep its original rationale indefinitely, including after the named witness had already supplied information. A brief development review did not say how often the current journal entry had been read.

Count exact, single-title readings of the first page of the leading short quest since the last plan. Once four matching readings span at least 24 decisions, compare the text against the current saved entry. Exclude pending updates, subsequent pages and ambiguous results. During quiet gameplay show the elapsed decisions, read count and another short goal the model ranked. Preserve its original rationale in the full plan. A journal entry can remain unchanged during useful work.

Reconstructing `L5_terra_132_t00764` found 15 reads over 145 decisions. `L5_terra_135_t00063` had a new saved statement and suppressed the reminder. `135_t00540` had just three matching new reads. From `135_t00602`, `L5_terra_136` saw five reads spanning 60 decisions. It chose to search for physical evidence at decision 27, after another [attempt at the painting](painting.png). The reminder by itself did not end the repetition.

A planning turn now asks for a zero-frame plan before more gameplay. The model can retain, revise or drop any goal and can still end the run. Decisions and repairs are checked during playback and audit. After ten reads spanning 120 decisions, `L5_terra_137` chose to prioritize income and healing at decision 0, leaving the investigation second. [Job search](../AI-243/README.md) subsequently drew it back. This establishes a change in its expressed priorities only.

The controls failed before the review and planning checks were added. `tests/test_play_agenda.py` covers a new plan, short bursts, pagination, danger, pending and newer entries and a non-planning action. No game defect.
