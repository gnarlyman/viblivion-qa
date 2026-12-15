# H-189 Shim telemetry never reports health or magicka

**Harness / QA Shim and QA Runner. Open. Found by the AI play proof of concept (session 1).**

The shim only computes `hp` and `mp` when `VIBQA_PDB_RVAS` carries the RVAs of the game settings `fPCBaseHealthMult` and `fPCBaseMagickaMult` (`rva_pc_base_health_mult`, `rva_pc_base_magicka_mult`), or of `GetActorFloatValue`. The PDB resolver (`_resolve_pdb_rvas_for_exe` in `viblivion_runner.py`) resolves none of them, so neither scripted runs nor `vibqa play` sessions get these fields. `fatigue` is present because it needs only struct offsets.

**Evidence.** Build 135 (`main-5a9f1a0-play`). Every `obs_*.json` of session `T2_a` (`E:\ViblivionQA\ai_sessions\T2_a\mailbox`) has `"fatigue":150.000` and no `hp` or `mp`. The manifest's resolved RVAs are `get_form, harness_shots, harness_tick, harness_tick_size, im, pPlayer, sky, thread_proc_*`.

**Effect.** The play observation omits `hp`, as spec section 5.5 allows when a value cannot be read. The Weye exit goal does not need it. Combat goals in later sessions would.

**Fix direction.** Resolve the two GMST globals (or `GetActorFloatValue`) from the PDB in the resolver and pass them through `pdb_rvas_env_value`. Check the scripted state comparator before enabling them for scripted runs, since new fields change telemetry.

**Update 14 December 2026 (AI play session 2).** Play sessions run with `--senses 2` now resolve `fPCBaseHealthMult` and `fPCBaseMagickaMult` (plus every `hp` struct offset) from the build's PDB in their own preflight (`vibqa.play.symbols.SENSES_SYMBOLS`). Their observations carry `hp` 60 and `mp` 150 on `weye.ess` (`S2_proof_none`). The shared runner resolver is unchanged, so scripted runs still omit both. Before enabling them there, check the state comparator as noted above.
