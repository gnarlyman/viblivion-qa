**AI Play Issue.** Characters fight with a quick dagger without charge while a better sword with its magic is in the pack.

The user asked why Urzara does not use Dusk/Dawnfang. Since `batch1_knight_172` they hold Mehrunes' Razor with 101 of 8,000 charge.

- The worth of a weapon was damage times speed. Razor 19 x 1.4 = 26.6, Dawnfang 21 x 0.9 = 18.9. Even with its magic counted Dawnfang stayed behind (42.5 to 48.7).
- Measured over 233 sessions of the six careers (about 4 hours of blows, within each career): damage a second goes with speed to the power **0.2**. The fighter waits for openings. Razor without charge 13.6 a second, Duskfang 17.5, Dawnfang 19.5; for Elara Daedric Dagger 9.7, Dawnfang 18.4.
- The planner's `carried_better` compared the same numbers without the charge at all.

**Fix:** one owner of the formula, `state.catalog.blow_rate` (damage x speed^0.2), and `carried_better` comes from `holdings.arms`, which counts charge, condition and skill.

Seen live: batch1_knight_187 (2026-12-31 00:02-00:09) drew Duskfang by itself at the start of the first fight of the session and kept it (charge 1819 to 1549), with Mehrunes' Razor (charge 101) left in the pack. In 186, on the old code, the attack had put the Razor back after the planner drew Dawnfang.
