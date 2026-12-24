# H-514: Retail goldens do not notice changed mod files

**Status:** fixed in [QA #53](https://github.com/gnarlyman/viblivion-qa/pull/53), open. Part of the [Nexus mods design](../../specs/nexus_mods_spec.md).

A golden of a scenario with `mod_overlays` recorded the overlay's folder path, not its files. Replacing the mod in the same folder left the old golden "current", so viblivion with the new files was compared with Retail with the old ones. Stored viblivion runs were reused the same way by `compare-builds`.

## Evidence before the fix

In a temporary artifacts folder, one `.esp` was replaced with different bytes and size and a texture was added. `compute_retail_oracle_fingerprint` and `capture_inputs_fingerprint` for `s_alivewaters_underwater_fish` returned the same values before and after.

- `sandbox.py`, `compute_retail_oracle_fingerprint`: stores `str(path)` for each overlay.
- `retail_oracle.py`, `capture_inputs_fingerprint`: hashes the script, saves and OBSE DLLs, and records only `overlay_link_dates` for overlays.
- `viblivion_runner.py`: the run summary does not record overlays at all.

Affected: `s_alivewaters_underwater_fish`, `s_ocov2_cities_and_racemenu`, `s_ocov2_races_and_ages`. No wrong comparison from this is known.

## Fix

- Both engines record `mod_inputs`: pinned packages with their content hash, a hash of hand-made overlay files, and the plugin list.
- A golden or stored viblivion run is reused only if `mod_inputs` still matches. A Retail reference with other mod files is refused.
- Scenarios without mods record nothing new, so their goldens stay valid. Goldens of the three scenarios above had to be captured again.
- Tests: `tests/test_mods.py`.

## Check with real captures

OCOv2 as a pinned package, build 360. Share of pixels off by more than 24 per shot:

| Scenario | New Retail vs hand-made folder | New Retail vs viblivion |
|---|---|---|
| `s_ocov2_races_and_ages` | 0.00% (`R#14009` vs `R#14032`) | 0.01 to 0.30% (`R#14032` vs `V#14035`) |
| `s_ocov2_cities_and_racemenu` | 0.00% (`R#14012` vs `R#14031`) | 0.01 to 3.22%, race menu 26 to 35% (`R#14031` vs `V#14034`) |

These are the same as in [H-512](../H-512/README.md). The race menu difference is the known G-199.
