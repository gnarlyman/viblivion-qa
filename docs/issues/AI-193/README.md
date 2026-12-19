# AI-193 · Look up development opportunities by skill

_Formerly H-387._

**Harness / QA Runner · fixed locally.** In `L5_terra_109` on build 135, decision 104 requested opportunities for Alteration. The tool rejected it. Decision 105 had to retry with Willpower. An exact skill name now returns its governing attribute, remaining gains, major or minor status, earned rank and the same applicable resources or leads as the broader query. Unrelated skills do not consume the response budget.

The change is read only. Existing attribute, focus and comparison queries remain available. `test_play_opportunities.py` first failed because no opportunities came back. The new cases cover exact names, case and surrounding whitespace, one major, one minor, rejecting a partial name, unchanged focus and zero frames. The opportunities and focus suites passed 38 checks.
