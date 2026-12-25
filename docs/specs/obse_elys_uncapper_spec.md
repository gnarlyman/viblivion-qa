# Oblivion -Elys- Uncapper v0.96 modder contract and public interface

This contract covers the 32-bit release in `Oblivion -Elys- Uncapper-13841.zip` for classic Oblivion 1.2.0.416. The evidence is the bundled `ReadMe ( Oblivion -Elys- Uncapper ).txt`, the shipped DLL and the corresponding retail gameplay and formula mappings. The archive DLL and the supplied package copy are identical (11,776 bytes, SHA-256 `9b532e337220449bb08bf4fa02adb8de6782baea7729bd4ee6aae8cbf86acfac`). This is a static inspection. There are no live game test results.

**200 is the ceiling for player skill use and level-up attribute gains.** The three shared formulas in §5 also change for actors other than the player. There is no general 200 ceiling on actor values. The ReadMe also lists Athletics and Acrobatics. Their advancement changes, while their movement formulas stay the same.

## 1. OBSE plugin identity

Install one file at `Data\OBSE\Plugins\OBSE_Elys_Uncapper.dll`. The release label and the version returned to scripts differ.

| Release | `PluginInfo.infoVersion` | Exact `name` | Hex `version` | Decimal `version` |
| --- | ---: | --- | --- | ---: |
| 0.96 | 1 | `OBSE_Elys_Uncapper` | `0x5E` | 94 |

The query supplies all three fields even when it rejects the host. Acceptance requires the game runtime, OBSE version **0012 or later**, and **exactly** Oblivion **1.2.0.416** (1.2.0416 in the ReadMe). The Construction Set is rejected regardless of editor version. A later game version does not satisfy the equality test. Load attempts the full set of changes and reports success without a second version check or per-change failure report.

| Public interface | Contract |
| --- | --- |
| `IsPluginInstalled` with `OBSE_Elys_Uncapper` | `1` when installed and loaded, `0` when absent. |
| `GetPluginVersion` with the same name | `94` when loaded, `-1` when absent. A check for at least `96` fails with this release. |
| Script interface | No opcode base, commands, aliases, events or messaging listeners. |
| Save interface | No serialization, load, new-game or revert callbacks. No plugin records in the OBSE co-save. |

## 2. Configuration and lifetime

v0.96 makes **zero INI reads**. It neither reads nor creates `OBSE_Elys_Uncapper.ini`, another plugin INI or a section in `Oblivion.ini`. There are no sections, keys, configurable defaults, per-skill switches or reload commands. The ceilings and scaling breakpoints are fixed. The formulas still use the active game settings, so changes to those settings can affect results.

Installation enables the complete behavior for the game process. Removal before the next launch restores retail rules. Starting a new game and loading a save leave the rules in effect. Ordinary saved attributes, skills and progress belong to Oblivion. The plugin performs no save conversion, normalization or rollback. The ReadMe recommends backing up saves and flags possible conflicts with scripted workarounds for the original level-100 limits.

**Host convention.** A host offering built-in compatibility can expose one opt-in switch in its own configuration. Off or absent gives retail behavior and no emulated plugin identity. On gives the identity in §1 and all rules below together. Apply the choice at startup. This is a host convention only. The shipped DLL has no such setting.

## 3. Level Up screen and permanent attribute gains

All eight attributes participate, including Luck. Use the player’s **base** attribute `A`, before Fortify, Drain or Damage effects, and the ordinary level-up bonus `B`. The number of governed skill increases still determines the bonus. With the usual settings, 0 increases gives +1, 1–4 give +2, 5–7 give +3, 8–9 give +4 and 10 or more give +5. Luck normally gets +1.

The table covers base values from 0 through 255. The checks below are separate. Selecting an attribute previews a future value without changing its base.

| Step | Retail | v0.96 |
| --- | --- | --- |
| Open the list | Count attributes with `A < 100`. | Count attributes with `A < 200`. |
| Allocate selection tokens | Up to three, limited by that count. | Same rule using the new count. |
| Show the bonus beside a row | Limit the bonus to `100 − A`. Show it only for `A < 100` and a resulting bonus greater than 1. | Limit it to `200 − A`. Show it only for `A < 200` and a resulting bonus greater than 1. |
| Place a token | Preview `min(A + B, 100)`. | Preview `min(A + B, 200)`. |
| Remove a token | Restore the unraised base value and return one token. | Same. |
| Refresh after a click | With tokens left, enable rows below 100. With none left, only selected rows allow removal. | With tokens left, enable rows below 200. The removal rule stays the same. |
| Confirm the level | Each selected attribute receives `min(A + B, 100)`. | Each receives `min(A + B, 200)`. Excess points are lost. |

At eight 100s, retail has no eligible attribute. v0.96 offers three choices. With only two values below 200 it offers two. With only one it offers one. When all eight are at least 200, it retains the retail message that no attribute can be raised and dismisses the menu on acknowledgement. An unselected 205 stays 205. At 198 with a +5 bonus the row shows +2 and previews 200. At 199 the same bonus gives one point with no bonus label. A base 99 fortified to 210 still qualifies.

**Out-of-range inputs.** The three modified eligibility tests (initial count, bonus-label eligibility and refresh after a click) compare the least nonnegative remainder of `A` modulo 256 with 200. For example, −1 gives 255 and fails, while 256 gives 0 and passes if supplied intact. The bonus limit, selected preview and permanent award compare the full sum with 200. They do not wrap the sum at 256 or introduce a lower bound. These distinctions matter only where the underlying game can supply such values.

## 4. Skill advancement and mastery

### 4.1. Player skill use

Both skill-use checks change for **all 21 player skills**. One checks a specific action before awarding use credit. The other checks incoming use credit before accumulating it, including credit that reaches this step directly. Both use the **base** skill `S`. Retail stops at `S ≥ 100`. v0.96 stops when `(S modulo 256) ≥ 200`, using the same nonnegative remainder as §3.

| Base skill | Retail use credit | v0.96 use credit |
| ---: | --- | --- |
| 0–99 | Eligible | Eligible |
| 100–199 | Blocked | Eligible |
| 200–255 | Blocked | Blocked |
| 256, if supplied intact | Blocked | Eligible at the check, since the remainder is 0 |
| −1, if supplied intact | Passes the signed retail check | Blocked at the check, since the remainder is 255 |

A base 199 fortified above 200 can earn the last point. A base 200 drained to 90 cannot earn more use credit. A blocked use leaves existing progress alone. No action, class or specialization receives a new experience rate.

1. Start with the action’s normal use credit. A nonzero action modifier multiplies it. Zero leaves it unchanged. The action path forwards only positive credit.
2. Increase accumulated use by the supplied amount. Advance only when the new total **exceeds** the required use. Equality leaves the skill unchanged.
3. The retail requirement is `(S × use factor) ^ use exponent × specialization factor × class factor`. Use the active settings, the specialization multiplier for a matching specialization and 1 otherwise, and the major or minor multiplier as appropriate. A calculated zero requirement becomes 1. Use the actual base skill even above 100.
4. One qualifying use awards one base point, subtracts one requirement from accumulated use and recalculates the requirement for the new skill. Excess progress carries over. There is no repeated award in that same use. The usual skill-increase statistics, governing-attribute counts and major-skill progress continue. The normal major-skill requirement for a character level stays in force.

### 4.2. Other routes and ranks

| Mechanic | Behavior in both versions |
| --- | --- |
| NPC training | Compare the player’s **current** skill with the trainer’s teaching limit. At or above that limit training is unavailable. Retain the trainer’s own limit, price, funds check and sessions per level. A trainer capped at 100 cannot train a current 100. A drained current skill can pass even when the base is higher. |
| Skill books | An unread teaching book requires **base skill below 100**. It can take 99 to 100. At 100 or above the teaching reward does not fire and that check does not consume the teaching benefit. |
| Successful training or book award | Grant one point through the ordinary direct award. No subtraction of use progress. Neither route acquires the new skill-use test. |
| Mastery and perks | Usual thresholds are Novice below 25, Apprentice 25–49, Journeyman 50–74, Expert 75–99 and Master from 100 onward. A rise from 100 to 101 or 199 to 200 produces no new rank or second Master reward. |
| Other actors | No new NPC or creature practice, training, automatic leveling or skill-award mechanism. The two modified use checks belong to the player. |

## 5. Shared damage and magicka formulas

### 5.1. Inputs and breakpoints

These three calculations have no player-only restriction. They affect the player, NPCs and any other actor using the same calculation. Use the values supplied for that calculation, including applicable modifiers. The base-value eligibility checks in §§3–4 do not limit the inputs here.

- `s` is the current skill passed to the calculation, `L` is current Luck and `a` is the governing physical attribute passed for damage. These are integer inputs. Preserve retail conversion of fractional actor values.
- `q = min(100, max(0, s + L × Luck multiplier + Luck offset)) / 100`. With the usual Luck settings this is `min(100, max(0, s + 0.4 × L − 20)) / 100`. Keep fractional results. **The Luck-adjusted skill still stops at 100.**
- `x` is the separate integer used for the extra scaling. For ordinary skill-based calculations take the current skill before Luck as the working input. See the evidence limit below. With `x` interpreted as an unsigned 32-bit number, let `t = min(x, 200)`.
- `D = max(1, t / 100)` scales the weapon or Hand to Hand **skill multiplier**. `M = min(1, (200 − t) / 100)` scales the **constant part** of magicka cost. In retail both factors are always 1.

| Scaling input | Damage factor `D` | Cost factor `M` |
| ---: | ---: | ---: |
| 0–100 | 1 | 1 |
| 101 | 1.01 | 0.99 |
| 150 | 1.50 | 0.50 |
| 199 | 1.99 | 0.01 |
| 200, 201, 255 and larger positive integers | 2 | 0 |
| Negative signed input interpreted as unsigned | 2 | 0 |

The unsigned rule applies only to the extra scaling. A negative skill still participates in the ordinary Luck calculation with its sign. A zero skill can benefit from a positive Luck adjustment. Both physical attribute limits are upper limits only. They introduce no floor at zero. The scaled coefficient is evaluated from the active game setting on each calculation. Above 100 the product of that setting and `t` for damage, or `200 − t` for magic, is divided by 100 and rounded to single precision. Repeated calculations do not compound the factor.

**Evidence limit.** The DLL establishes the three scaling curves and the coefficients they change. The retail mappings identify the skill, Luck and attribute arguments. They do not independently establish that the extra input sampled at each calculation always equals the current pre-Luck skill. The examples below use `x = s`. Exact agreement for every caller, especially when Luck and skill differ, remains unverified.

### 5.2. Weapon damage

Use Blade or Blunt with Strength for the corresponding melee weapon. Bows and ammunition use Marksman with Agility. Apply the change wherever the shared damage calculation is used, including the inventory damage estimate. Keep the caller’s original choices of weapon condition, damage multiplier and fatigue treatment.

| Term | Retail | v0.96 |
| --- | --- | --- |
| Skill | `skill base + q × skill multiplier` | `skill base + q × (skill multiplier × D)` |
| Attribute | `attribute base + min(a, 100) / 100 × attribute multiplier` | `attribute base + min(a, 200) / 100 × attribute multiplier` |
| Condition | `condition base + condition fraction × condition multiplier` | Same. Ammunition uses condition fraction 1. |
| Fatigue | `fatigue base − (1 − fatigue fraction) × fatigue multiplier`, or 1 when ignored | Same. The inventory estimate ignores fatigue. |

Multiply the weapon’s attack damage, weapon damage multiplier, condition term, skill term, attribute term, fatigue term and the supplied damage multiplier. The two increased terms multiply independently. The denominator for the attribute remains 100. Neither total damage nor the additive skill base is doubled automatically. Bow draw, projectile flight, poison, enchantments, sneak bonuses, armor, blocking, difficulty and final rounding retain their retail rules.

For example, with skill base 0.2, skill multiplier 1.8, attribute base 0.5, attribute multiplier 1 and Luck 50, a skill of 150 and a governing attribute of 150 give `2.9 × 2 = 5.8` in place of `2 × 1.5 = 3` before other factors. At 200 each, the product is `3.8 × 2.5 = 9.5`. Increasing either to 255 gives no further benefit in this example.

### 5.3. Hand to Hand damage

Use Hand to Hand for the skill and Strength for the attribute. Apply the same substitutions as in §5.2 with the **separate unarmed** skill and Strength settings. There is no weapon condition term. Keep the ordinary fatigue term and the existing limit on the combined result.

| Quantity | Rule in both versions, using that version’s terms |
| --- | --- |
| Combined fraction | `p = min(1, unarmed skill term × unarmed Strength term × fatigue term)` |
| Health damage | `minimum health damage + (maximum health damage − minimum health damage) × p` |
| Fatigue damage | 0 for an already knocked-out opponent. Otherwise `health damage × fatigue damage multiplier + fatigue damage base`. |

For example, with zero additive skill and Strength terms, multipliers 1 and 0.75 respectively, Luck 50 and fatigue term 1, skill 100 and Strength 100 give `p = 0.75`. Skill 150 and Strength 100 give `p = 1` in v0.96. Higher inputs cannot raise this fraction above 1. The maximum health damage setting itself stays unchanged. The upper limit supplies no lower clamp for negative products.

### 5.4. Spell and effect cost

The applicable schools are Alteration, Conjuration, Destruction, Illusion, Mysticism and Restoration. Let `R` be the unadjusted cost, `K` the caster skill cost multiplier and `B` the caster skill cost base.

| Version | Adjusted cost before the caller’s rounding and minimum |
| --- | --- |
| Retail | `R × ((1 − q) × K + B)` |
| v0.96 | `R × ((1 − q) × K + B × M)` |

Only the additive base falls from its full value at 100 to zero at 200. With `q = 1` and `B = 0.1`, the cost before rounding is 10% of `R` at 100, 5% at 150, 0.1% at 199 and zero at 200. When `q < 1`, the other term still contributes. For example, at skill 110 and Luck 0 with the usual Luck settings, `q = 0.9`. For `K = 1.2` and `B = 0.1`, the factor is `0.12 + 0.09 = 0.21` in place of 0.22.

- **Automatic cost.** Adjust each enabled effect with its own school. Round down and retain a minimum of 1 per effect. Sum the enabled effects. An empty list costs 0. Two enabled effects each reduced to zero before rounding still contribute 2 in total.
- **Explicit spell cost.** Apply the adjustment once to the override using the spell’s associated school when a caster applies. The per-effect minimum does not apply to this calculation.
- **No caster, powers and lesser powers.** Retain the paths that omit caster adjustment. There is no universal free-casting rule at 200. Spell mastery requirements, effect magnitude, duration, range, armor penalties, casting fatigue and Magicka regeneration keep their own retail rules.

## 6. Other actor values, movement and interfaces

The following comparisons assume **identical input values** on both sides. A character who gains further skill or attribute points can see different results in any retail calculation that already uses those higher values.

| Mechanic | Scope of v0.96 |
| --- | --- |
| Base and current actor values | No general getter, setter, modifier, minimum, storage width or maximum changes. Console and script assignments, Fortify, Drain, Damage and Restore retain their original rules. No blanket conversion of 100 to 200, 255 or infinity. A formula limit never writes back to the actor. |
| Strength and encumbrance | Strength can increase further at level-up. Carry capacity, carried weight, Feather, Burden, movement penalties and the over-encumbered check use retail rules. The damage-specific Strength limit does not apply to capacity. |
| Speed and Athletics | Speed can rise through level-up and Athletics through use. Walking, running, swimming, sneaking, movement penalties and fatigue use the existing calculations. No new movement cap or multiplier. |
| Acrobatics | Further practice is possible. Jump height, jump fatigue, falls, dodge and other perks have no separate change. |
| Health, Magicka and Fatigue | No change to starting pools, gains from Endurance, Intelligence or other attributes, regeneration, maximum values or exhaustion checks. Higher inputs can change derived values. The spell-cost and unarmed damage changes in §5 affect expenditure and damage. |
| Other skills | Alchemy, Armorer, Block, Heavy Armor, Light Armor, Mercantile, Security, Sneak and Speechcraft share the use changes. Their effectiveness calculations, independent caps and perk checks remain retail. |
| Menus and character level | Only the Level Up checks in §3 change directly. Stats, skill progress displays, trainer screens, book screens and spell requirements have no new thresholds. Inventory damage and displayed Magicka costs can reflect §5. Character level itself has no new limit of 200. |

## 7. Coverage of the shipped changes

The load sequence requests **28 changes**. The count below groups them by observable purpose. Several cooperate on a single rule.

| Purpose | Count | Accounted for in |
| --- | ---: | --- |
| Level Up selection preview and post-click availability | 4 | §3 |
| Initial bonus limit, bonus label and eligible row count | 4 | §3 |
| Permanent attribute award | 2 | §3 |
| Shared support for the preview, bonus and award comparisons | 4 | §3 |
| Accumulated use and action-specific use eligibility | 3 | §4.1 |
| Caster skill cost base | 3 | §5.4 |
| Weapon skill multiplier and governing attribute limit | 4 | §5.2 |
| Unarmed skill multiplier and Strength limit | 4 | §5.3 |

There is no separate change to a global actor-value limit, Luck adjustment, movement calculation, skill book, trainer, mastery tier or save format.
