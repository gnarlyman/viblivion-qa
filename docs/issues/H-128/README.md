# H-128: The Live Shim DLL Was Rebuilt by a Concurrent (Non-Claude) Session; H-124/H-125 Were Validated on It

| Field | Value |
|---|---|
| **ID** | `H-128` |
| **Domain** | Harness / QA Shim |
| **Category / Title** | The Live Shim DLL Was Rebuilt by a Concurrent (Non-Claude) Session; H-124/H-125 Were Validated on It |
| **Status** | **MITIGATED — H-124/H-125 reproduce on a committed-source shim; ownership of the live DLL still open** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

At 2026-12-08T19:16:47Z another agent session rebuilt `tools\vib_shim\out\vib_sdl2_shim.dll` (sha `1359BA36…` → `D4FF5B0E…`) together with uncommitted shim, runner and scenario edits (`main_menu_only`, `s_startup_main_menu`, about 495 shim lines). The `1359BA36` binary was not kept; it can be rebuilt from committed source. Every default-shim run after that used `D4FF5B0E`, including the H-124/H-125 validation runs V#4290/V#4293 and V#4292/V#4294, and the baselines V#4147/V#4148. Their pass-to-pass agreement still holds, but the before/after numbers are now pending a rerun on a committed-source shim. Run reuse keys on the DLL sha, so no mixed reuse happened. Builds 59–61 and scenarios `s_bruma_quickload_staging_stall` / `s_main_menu_movie_reset_flash` also come from that session. Fix: validate with a DLL built from committed source via `VIBQA_SHIM_DLL`; agree with the user who owns the live DLL. **Update:** on a shim built from committed source (sha `E4549781…`), H-124 and H-125 reproduce exactly (moveto 90.56/88.22/89.87, V#4335/4339; roxey 85.07/77.21/89.89, V#4330/4343). Use `VIBQA_SHIM_DLL` with a committed-source build for validation while the live DLL belongs to the other session. **Correction (2026-12-08, H-152):** the 'run reuse keys on the DLL sha, so no mixed reuse happened' claim holds only for custom DLLs (`VIBQA_SHIM_DLL`); default-DLL runs all match on `""`, so reuse across rebuilt live DLLs was possible.
