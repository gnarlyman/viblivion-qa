# G-107: Audit & Validate Non-Fixed / Continuous / Modifier-Scaled Skill XP Gain vs Retail and Across Frame Rates

| Field | Value |
|---|---|
| **ID** | `G-107` |
| **Domain** | Game Issue (audit / candidate) / Progression & High-FPS Parity (`UseSkill`) |
| **Category / Title** | Audit & Validate Non-Fixed / Continuous / Modifier-Scaled Skill XP Gain vs Retail and Across Frame Rates |
| **Status** | **OPEN — needs systematic Retail `1.2.0416` & multi-FPS (`60` / `240 Hz`) XP validation** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Scope

Requested 2026-12-12: systematically validate skill XP gain (`PlayerCharacter::UseSkill` / `Actor::UseSkill`) across **all cases where XP gain is not a simple fixed per-discrete-action constant** — comparing `viblivion` (`60 Hz` and high-FPS `240 Hz+`) against Retail `1.2.0416` machine code and live differential runs.

### Candidate Non-Fixed / Continuous / Condition- or Modifier-Driven XP Paths to Audit

1. **Continuous Time-Accumulated Skills (`PlayerCharacter::Update`, `PlayerCharacter.cpp:4943-4988`):**
   - **Athletics (`SA_SECOND_OF_RUNNING`, `SA_SECOND_OF_SWIMMING`):** Verify `AdvanceSecondSkillTimer` ([PR #49](https://github.com/new-coke/viblivion/pull/49) / `G-16`) parity against Retail `1.2.0416` (`1.000s` carry vs Retail 60 Hz `> 1.0f` reset cadence), plus interaction with `IsMoving()`, `IsSwimming()`, and high-FPS character-controller stillness/water states (`G-87`, `G-89`).
   - **Sneak (`SA_AVOID_NOTICE`):** Continuous timer gated by `IsSneaking() && !pHorse && IsMoving()`, `HUDReticle::iDetectionLevel < 3`, and `bActorinSneakRange` — verify detection-range / detection-level update frequency and total XP accrued over identical sneak movement paths on Retail vs `viblivion` (`60 Hz` & `240 Hz`).
2. **Modifier-Scaled Barter / Purchase XP (`PlayerCharacter.cpp:1247-1258`, `ContainerMenu.cpp:773`, `SpellPurchaseMenu.cpp:408`):**
   - **Mercantile (`SA_BARGAIN`):** Passes `afModifier = (float)(pPlayer->ibuypercent / 100)` into `PlayerCharacter::UseSkill(..., afModifier)`. Verify against Retail `1.2.0416` disassembly (`0x00668C30` and menu call sites) whether `ibuypercent / 100` is intentional integer division or a decompilation bug where Retail performs floating-point division (`* 0.01f` / `/ 100.0f`), and whether stack quantity (`iNumberItemschoose`) affects XP per transaction.
3. **Physics / Threshold-Triggered & Weighted Combat XP:**
   - **Acrobatics (`SA_FALL`, `Actor.cpp:10670-10693`):** Triggered whenever fall `damage > 0` (including mounted rider multiplier `fJumpFallRiderMult`); validate fall-time / fall-damage trigger thresholds across `60 Hz` vs `240 Hz` (`G-93`) and vs Retail.
   - **Heavy Armor / Light Armor (`SA_HIT_BY_OPPONENT`, `Actor.cpp:7103`):** Driven by worn armor slot selection/weight on opponent hits — verify slot selection/probability and per-hit XP parity vs Retail.
   - **Delayed / Queued Attack & Magic Hit XP (`Actor.cpp:4012, 15173`, `MagicCaster.cpp:1043, 1289, 1362`):** Verify continuous/channeled or multi-effect `SA_SPELLHIT` and `GetSkillAdvanceDelayed()` `SA_ATTACK` behavior.
4. **Core XP Scaling Curve (`PlayerCharacter::UseSkill(ActorValue::Index, float afUsage, ...)`, `PlayerCharacter.cpp:3949`):**
   - Verify specialization (`fSkillUseSpecMult`), major/minor (`fSkillUseMajorMult` / `fSkillUseMinorMult`), and level-curve exponent (`fSkillUseFactor` / `fSkillUseExp`) float precision against Retail `1.2.0416`.

## Evidence & References

Related prior items: [G-16](../G-16/README.md) ([PR #49](https://github.com/new-coke/viblivion/pull/49)), [G-63](../G-63/README.md).
