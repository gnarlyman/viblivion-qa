# AI-81 · Skill progress was hard to judge near the tenth major gain

_Formerly H-274._

**Harness / QA Runner. Fixed locally.** At `L5_terra_10_t00677` the Crusader could see the two remaining major gains. The saved Heavy Armor rank was 43 on both sides of the last shop visit. A raw usage value of 22.0042 without a scale did little to convey the risk of another fight. Earlier, `MG_brew_01_t00630` had Heavy Armor 41 with usage 30.53445 against a threshold of 30.57739. That next increase was particularly close.

[Advancement](../../../src/vibqa/play/advancement.py) uses the saved base skill rank and usage plus the master file's class, skill group and settings. The [skill experience formula](https://cs.uesp.net/wiki/FSkillUseExp) raises the scaled base rank to the skill exponent, then applies [major or minor](https://cs.uesp.net/wiki/FSkillUseMajorMult) and [specialization](https://cs.uesp.net/wiki/FSkillUseSpecMult) factors. The copied master gives 0.35 and 1.5 for the scale and exponent. Where absent, multiplier records use classic defaults of 0.75 for majors, 1.25 for minors and a further 0.75 for specialized skills. The estimate assumes no runtime overrides. It is a checkpoint estimate, never proof of a rank increase.

`consult skills` and `consult opportunities` can show whole percentages. With three or fewer major gains left, show at most three majors at least halfway to their next rank. At the outside Skingrad save these were Destruction 74%, Restoration 68% and Heavy Armor 67%. Sneak was a minor at 72%. [Tests](../../../tests/test_play_advancement.py) exclude capped ranks, missing or out-of-range usage, bad settings and non-playable classes. The pre-class tutorial placeholder has nominal majors that disagree with observed usage.

### Archived evidence

Reopened both the named save and its parent from build 135. In each row, the change in usage plus the estimated threshold agrees with a whole multiple of the corresponding skill increment within 0.000004 units. This checks consistency. It does not independently count each action.

| Save | Skill and rank | Usage before → after | Estimated threshold | Reconstructed units |
| --- | --- | --- | ---: | ---: |
| `FG_mine_02_t01192` | Restoration 25 → 26 | 18.600006 → 0.387871 | 19.412136 | 2 × 0.6 |
| `FG_mine_03_t00342` | Heavy Armor 40 → 41 | 20 → 30.534451 | 29.465551 | 32 × 1.25 |
| `FG_mine_03_t00852` | Sneak 7 → 8 | 4.552223 → 2.008652 | 4.793571 | 3 × 0.75 |
| `MG_brew_01_t00630` | Alchemy 5 → 6 | 0 → 2.106209 | 2.893790 | 1 × 5 |
| `L5_terra_04_t00164` | Blade 37 → 38 | 24.224686 → 3.511055 | 26.213630 | 11 × 0.5 |
| `L5_terra_05_t00189` | Athletics 30 → 31 | 19.020021 → 0.151587 | 19.138437 | 9 × 0.03 |
| `L5_guarded_02_t00099` | Block 10 → 11 | 0 → 1.361344 | 6.138656 | 6 × 1.25 |

The Block case was an operator control. The [paid lesson](../AI-77/README.md) moved Alchemy 6 → 7 with usage unchanged at 2.106209. Lessons and quest rewards cannot be credited as ordinary usage. The recorded class examples are Combat specialists. Magic and Stealth specialist forecasts still need gameplay verification.
