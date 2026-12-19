# AI-271: Field leads send the agent to a job against foes that already beat it

_Formerly H-467._

- **Domain:** Harness / QA Runner & Scripts / AI play opportunities
- **Status:** Harness fix in place; live check pending.
- **Sessions:** Haiku v17ac `20261218_181043_5547` (dead, t25); DeepSeek v15aq `20261218_160217_8aed` and
  v15aw `20261218_174911_ece1` (dead).

Legacy Lost is a quest to clear ogres out of Weatherleah, near Chorrol. Its job card already says
"Several ogres can overwhelm an inexperienced adventurer. Consider postponing the fight". But
`field_leads` listed it first as a held job and suggested walking there. Both agents went at level
5 with no healing potion. Each lost its first exchange (Haiku: 45 HP for 26% of an Ogre
Groundling), fled into the house, was followed in, and died.

## Change

`opportunities._beat_you` takes the words (4 letters or more) of each foe name in `too_strong`. In
`field_leads`, a held job whose title, saved journal entry or card risk matches one of them gets
`deferred` ("Leave it until you are stronger, carry healing potions, or bring a better way to
fight"). It is sorted last and is not offered as `walk_the_road`. `too_strong` comes from this
session and from the replayed lineage (AI-266).

Test: `tests/test_play_lesson_reserve.py::test_a_held_job_against_foes_that_already_beat_you_is_deferred_and_listed_last`.
