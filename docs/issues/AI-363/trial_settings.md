# Group 23 settings

The settings behind group 23 (`consistent_23`, hash `8c5a19e0ae7f`: c81 and c82 closed the gate, c80 fell). Group 22 is the same without `VIBQA_DUEL_PRESSURED_RETURN`.

**Most of these tactics are off by default. A plain `vibqa play` run does not use them.**

```powershell
$env:VIBQA_HEADLESS='1'
$env:VIBQA_OBS_EXT='1'
$env:VIBQA_DUEL_TRACE='1'
$env:PYTHONUTF8='1'
$env:VIBQA_DUEL_ENGAGEMENT='1'
$env:VIBQA_DUEL_RECOVER='1'
$env:VIBQA_DUEL_REPAIR='1'
$env:VIBQA_DUEL_FLARE_PULL='1'
$env:VIBQA_DUEL_FLARE_RETURN='0'
$env:VIBQA_DUEL_KITE='1'
$env:VIBQA_DUEL_LURE='0'
$env:VIBQA_DUEL_PULL_SUMMONER='0'
$env:VIBQA_DUEL_KITE_CHASED='0'
$env:VIBQA_DUEL_FRONTIER='0'
$env:VIBQA_DUEL_KITE_CONTACT='1'
$env:VIBQA_DUEL_WAIT_SUMMON='1'
$env:VIBQA_DUEL_FLARE_CORRIDOR='1'
$env:VIBQA_DUEL_HOLD_UNSEEN='1'
$env:VIBQA_DUEL_HIDE_TRAIL='0'
$env:VIBQA_DUEL_MEND_CLOSING='1'
$env:VIBQA_DUEL_EARLY_SUMMONER='1'
$env:VIBQA_DUEL_SILENCE='1'
$env:VIBQA_DUEL_SAME_CELL_ENTRY='1'
$env:VIBQA_DUEL_SUMMON_WAIT='1'
$env:VIBQA_DUEL_CASTER_FIRST='1'
$env:VIBQA_DUEL_RETURN_ATTACKER='1'
$env:VIBQA_DUEL_VETO_HOLD='1'
$env:VIBQA_DUEL_KITE_FUTILE='1'
$env:VIBQA_DUEL_MEND_RACE='1'
$env:VIBQA_DUEL_FINISH_WEAK='1'
$env:VIBQA_DUEL_HOLD_PELTED='1'
$env:VIBQA_DUEL_LAST_LANDED='1'
$env:VIBQA_DUEL_GUARD_HYST='1'
$env:VIBQA_DUEL_SUMMON_SHED='1'
$env:VIBQA_DUEL_SHAFT_GUARD='1'
$env:VIBQA_DUEL_LAST_DIRE='1'
$env:VIBQA_DUEL_KITE_STUCK='1'
$env:VIBQA_DUEL_RIM_GUARD='1'
$env:VIBQA_DUEL_ARROW_RESERVE='1'
$env:VIBQA_DUEL_RING_ENTRY='1'
$env:VIBQA_DUEL_CROSS_PELTED='1'
$env:VIBQA_DUEL_DRAW_FRESH='1'
$env:VIBQA_DUEL_VETO_STICKY='1'
$env:VIBQA_DUEL_KITE_CARRY='1'
$env:VIBQA_DUEL_PRESSURED_RETURN='1'
```

Command:

```powershell
.\.venv\Scripts\python.exe -m vibqa play start --build-id 323 --goal kvatch_sigil --from-node kvatch_pregate_steel_clean_t00060 --cross-build --senses 3 --decision-mode situation-v1 --recoveries 0 --no-checkpoints --driver codex-cli --model gpt-6.2-sol --reasoning-effort low --limit-mode combined --max-turns 600 --wall-limit-s 7200 --max-active-ms 4000000 --skip-idle-check --driver-images --archetype <trial.archetype>
```

Archetype:

> Steel Crusader. Recruit Ilend Vonius after the first fight if alive. Fight every attacker with tactical attack immediately, after a timeout, heal above 60% health before reattacking, and ignore distant idle foes on separate levels. Draw one away before a second joins. Wait one hour after each fight when safe. If waiting is blocked, heal and recover magicka in cover before advancing. Heal before advancing into a fresh fight when clear. During door pursuit, try healing before waiting. If pressed with no safe exit, defend and punish openings. Survey Blood Feast and travel the mapped route. Resume travel after hazard notices, staying on the path. Use the guide to get the Sigil Keep Key. Cross the high bridge back to Corridors of Dark Salvation on the same level. Ascend to the Sigil Stone. Let the closing sequence finish. No grinding, console, or difficulty changes.

Not in the repository, so a run from this page alone is not an exact repeat:

- the shim build (`VIBQA_SHIM_DLL`, `play_duel2`) and the starting save node `kvatch_pregate_steel_clean_t00060`;
- the frozen fight memory, knowledge files and strike ledger (`VIBQA_DUEL_LEDGER_SEED`) under `var/agent-chat/consistent_23`.

Built after group 23 and not yet tried live: `VIBQA_DUEL_EDGE_GUARD` (Part S) and `VIBQA_DUEL_KITE_OWN_SUMMON` (Part T).
