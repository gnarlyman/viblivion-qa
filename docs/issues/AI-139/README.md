# AI-139 · Compare work by the skills the character still needs

_Formerly H-333._

**Harness / QA Runner · fixed locally** in `opportunities.py`, `session.py` and the searchable reference. `_47` decision 43 asked for Chorrol jobs to develop Block or Security and received only Canvas the Castle. There was no warning that interviewing residents offered little opportunity for either.

Reviewed jobs carry activity tags. The query intersects possible skills with the character's remaining minor gaps. It can compare one equally or better matched unlisted job elsewhere on area searches. Specific job searches stay scoped. No assignment, kit, safe fight or rank is inferred. Two earlier guild contracts and [Legacy Lost](https://www.supercheats.com/guides/the-elder-scrolls-iv-oblivion/chorrol-quests) are searchable. The guide can show where to inquire when the journal has no entry. Completed assignments are excluded.

`L5_terra_49` saw possible Armorer, Block, Marksman and Sneak practice on the Anvil assignment. Searching Marksman at decision 19 returned an allied mine assignment. The driver chose Cheydinhal and the [membership handoff](../AI-137/README.md) led to a verified new contract. Its Agility query at decision 18 initially gave no results. The follow-up accepts attribute names and distinguishes matching skills from those still needed. `tests/test_play_jobs.py` covers differing plans, a completed contract, no focus, area searches outside town, exact inquiries, unavailable journal and a subject without trainable skills.
