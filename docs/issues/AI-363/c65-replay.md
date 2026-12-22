# AI-363 · Group 18 · Replay of the final c65 duel

**AI Play / combat tactics. The first Part F implementation did not produce a new strike on the recorded observations.** This checks the candidate code before group 19, SHA-256 prefix `5c95bb8d0d00` for `duel.py`. The [original tests](README.md#group-18-results) exercise different inputs. Both switches were off in the actual run.

The replay used `sig_c65/turns.jsonl` and `duel_trace.jsonl` on build 323 with the group 18 strike seed. It evaluated the controller's landed-hit accounting, `_finishable`, and the guard and approach branches on the logged observations. After a decision differs, the remaining observations describe the original fight. They cannot establish the live outcome.

## Timeline

| Sequence | What happened |
|---|---|
| 3430–3443 | Power attack against Caitiff `FF002093`. HP went 20.9 → 17.1 at 3433, then 17.1 → 6.8 at 3443. [Frame 3423](c65_t3423.png) |
| 3466–3467 | The first tap opportunity if the threshold passed was 3466, during an incoming swing at 168 units. The controller blocked, then attempted a [recoil tap](c65_t3447.png) that dealt zero. |
| 3506 | Scamp `FF002092` entered 300 units at 299. |
| 3541 | First changed guard decision. The Scamp was already 69 units away. |
| 3636 | The Caitiff dropped to 2.7 HP. It stayed at 6.8 for 193 recorded decisions, sequences 3443–3635 inclusive. |

## Why the finisher stayed off

The controller stores the HP change on the first exit from `ACT_ATTACK`, then clears `swing_hp`. Some power attacks have two such exits. At 3433 the code counted 3.8 damage and missed the later 10.3. Through 3443 the six counted changes were **4.1, 9.6, 10.8, 3.5, 4.1, 3.8**. All seven hit distances across the duel reproduced the saved reach record (108, 54, 134, 162, 153, 97, 151).

The new cutoff was 0.8 × 3.5 = **2.8 HP**. The existing cutoff stayed under 3.5 HP across the relevant strike ledger updates. Neither reached 6.8. The test supplies 9.6, 10.8, 10.6, 10.2 and 10.3 directly, which bypasses this accounting. Damage samples share a reach record per base within a duel. These two foes had different bases.

## Why a longer guard still did not produce a strike

In the 6.8 HP interval, 22 recorded approaches changed to guard. Accumulated idle time reached 116 frames. The Caitiff had already shown 40 block ticks by 3443, above the three-tick threshold. The largest facing error on the changed decisions was 5.41°, far below the 24° flank requirement. That kept power attacks disabled. The seeded bash exchange was 0.56, below the required 1.3, with six trials already counted. [Frame during the stall](c65_t3600_dither.png)

For the next test, feed the two attack transitions through hit accounting and retain the real blocker history and seed. Check the first actual strike decision before the Scamp joins. Keep damage estimates specific to the intended strike type. A completed power attack's total damage does not establish that a quick tap can kill.
