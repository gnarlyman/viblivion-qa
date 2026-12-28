# Gear is not mended: too few hammers, enchanted pieces left out, worn-out ones preferred

**Classification:** AI Play Issue. Not a game issue. From ticket #8 ("agent not repairing"). Build 398.

## What was seen
`batch1_good_083` (Elara) mended often, 25 times in 808 decisions. It went into a gate with 11 hammers, used the last one at decision 713 and died at 807 with helmet at 0 %, cuirass at 41 % and greaves at 45 %. `batch1_knight_073`-`078` and `batch1_neutral_081`-`087` had no hammer for six sessions and more, with the worst piece at 0 to 67 %.

## Causes
1. **The stock did not go by the purse.** The rule was "10 hammers". With 7,221 gold and 9 hammers, the last shop before the gate sold it one.
2. **Enchanted gear was never mended.** The game lets hammers mend it from Armorer 50 (`sNoRepairMagic`). Elara has 91. The harness left every enchanted piece out and told the planner that field repairs could not mend it.
3. **Condition did not count in what goes on.** Armor protects in proportion to its condition (`fArmorRatingConditionBase` 0, `Mult` 1). The Helm of Ferocity at 5 % and later 0 % was put on again and again in the place of an Orcish Helmet at 73 %, because its rating is higher. The planner changed it back five times.
4. **Without hammers nothing was changed either**, though a better piece lay in the pack.

The game allows no repairs while enemies are after her, so none can happen in the fight itself.
