# AI-639: What the game knows of its enemies, every character knows

**AI Play** · fixed, not yet seen in the game · asked for by the user on 2026-12-25

> We need general knowledge for different enemy types. Ghosts only attack with cold and shields don't block it, better to attack than block. Other enemy types as well.

> Killing a summoned creature doesn't always work out (it just gets resummoned). Going after the one casting it is more beneficial.

This replaces the earlier decision that each character learns alone (AI-627).

**What was wrong:** in `rt_life_15` Mazgra stood behind the shield against ghosts for 403 ticks, dealt nothing and lost 120 health. In the game a shield is never asked when a touch spell lands. Of 23,044 recorded hits, those of ghosts and wisps did the same harm with the shield up or down.

**Now (`bestiary.py`):** the harness reads from the game data, for all 3,396 creatures and people at the character's own level:
- what their blows do, whether they carry weapons, and what they cast by touch or from afar
- what they are weak to and what they do not feel
- whom they can summon, and how long each summoned creature stays
- whether wounds close by themselves, and how much of a blow comes back

**What follows from it in a fight:**
- No shield, no bash and no waiting against somebody whose only attack is magic. She strikes, also when tired.
- Whoever summoned a creature comes first, while they are in sight within 1,500 units and on her floor. If she does not get to them within ten seconds, she fights the creature.
- Of her spells and staffs she takes the one that hurts this kind the most, and none that it does not feel.
- The list of what is near tells both drivers, once for each kind, how it fights.

**Learned in fights:** which blows are worth it against a kind, how far it reaches, whether a sidestep helps. Everybody now reads what everybody has learned (`kinds.py`). The strikes measured in the lab are the common start again.

**Also:** friends kept Mazgra from 932 blows. A blow hits one body only, the one nearest to where the attacker looks. She now holds back only for a friend in that line, steps to one side only, and strikes after a second and a half (AI-614).

The tables with typed-in creatures are gone from `duel.py`, `navguide.py` and `engagement.py` (AI-628).

Tests: `tests/test_play_bestiary.py`, `tests/test_duel_kinds.py`, `tests/test_play_kinds.py`.
