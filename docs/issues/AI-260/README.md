# AI-260: AI play treats paid lessons as the only way to raise a skill

_Formerly H-456._

- **Domain:** Harness / QA Runner & Scripts / AI play development
- **Status:** Fixed in harness (uncommitted); live check pending.

## Problem

When a skill rank was needed, both drivers bought lessons. Once a lesson was too expensive, they
went looking for money in town. They never chose the free route: use the skill in the field.
Blocked hits raise Block, hits taken in armor raise that armor skill, and travel on foot raises
Athletics. A job outside town does this and pays as well.

DeepSeek v15ad (`20261218_130023_a974`) is an example. At level 4 it needed six Endurance ranks
and carried 107 of the 210 gold for Lum gro-Baroth's Block lesson. It looped in the Chorrol
Fighters Guild asking for paid work. It already held a contract, and the job list showed
Legacy Lost (ogres south of Chorrol). Either job would have exercised Block, Heavy Armor and
Armorer at no cost.

The leads only said "Compare practical use, paid work or consult trade" and "earn gold or
practice instead". They named no practice and no job to do it on.

## Fix

`opportunities.free_practice(session, skill)` returns:

- `how`: what raises the skill with use (`FREE_USES`, one line per skill);
- `costs_gold: 0`;
- `your_jobs`: up to two reference jobs in the saved journal whose activities exercise the skill,
  or else `jobs_to_take`: one unstarted job and how to start it (completed jobs are skipped);
- `outdoors`: for combat and movement skills, travel outside town on foot, on a job or to a
  mapped site (`opportunities query explore`);
- `check`: a lesson buys one rank, while practice keeps counting and the work pays. For combat
  skills it adds: carry healing first.

It is attached to:

- `opportunities query lessons`: on a `funding_gap` and next to affordable lessons;
- a refused `go_to` to a trainer whose price is above the gold carried;
- `known_lesson_prices` entries in a survey (`practice_free`);
- an open trainer menu (`free_practice`, with `lesson_cost` and `gold_after_lesson`).

The driver prompt now says every skill also rises with use. When gold is short, the driver
should do the job that exercises the skill instead of searching town for money for one rank.

Tests: `tests/test_play_free_practice.py`.

## Live check

1. DeepSeek v15ae (`20261218_133237_27b1`): `free_practice` for Block named the held
   Legacy Lost at t99 and t151. At t157 the plan became "Earn useful Endurance and combat
   practice through paid guild work" ("Legacy Lost is a known Chorrol guild job"). It also
   planned to stock healing first. Haiku v17h (`20261218_133237_8105`) t29 and t46: a refused
   walk to an unaffordable Athletics trainer carried the free practice.
2. Gap: by t304 DeepSeek was hopping between Fighters Guild halls again. `opportunities query
   lessons` answered `no_match`, because no lesson was in reach, so no free practice was shown.
   A lessons query with no lesson lead now lists `free_practice` for up to three skills the
   focus needs.

Still pending: Look for a driver that is short of a lesson's price and takes a held or listed job
outside town instead of looping in town, then for ranks gained during that job at the next save.
