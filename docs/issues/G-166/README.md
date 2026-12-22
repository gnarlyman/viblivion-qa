# G-166: `MagicShaderHitEffect` unbounded `sprintf` into `char path[260]` causes `/GS` stack buffer overrun (`0xC0000409`)

| Field | Value |
| --- | --- |
| **ID** | `G-166` (promoted from [`S-14`](../S-14/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Buffer Overflow & Plugin Loading (Vanilla defect) |
| **Status** | **OPEN — Runtime-confirmed on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/Oblivion/Magic/MagicShaderHitEffect.cpp:202-211, 288-289, 341-342`; `src/TESShared/TESTexture.cpp:145-157` |

## Evidence

- **Run:** `vib_run_13793` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 0`, frame `212`, `24.14 s`)
- **Crash:** `exit_code = 0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`, `params=['0x2']`)
- **Dump:** `E:\ViblivionQA\dumps\Oblivion64.exe.26268.dmp` (`983.4 MB`)
- **Symbolized Stack (`var/symbolize_dmp.py`):**
  - `rva+0x810dc5` `gs_report.c:220`
  - `rva+0x304bf5` `MagicShaderHitEffect.cpp:290`
  - `rva+0x303d9a` `MagicShaderHitEffect.cpp:78`
  - `rva+0x1a2ad6` `TESScriptFunctions.cpp:8082`

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Generate the minimal test plugin using [`repro/build_s14_esp.py`](repro/build_s14_esp.py) against `Oblivion.esm` (defines one `EFSH` record `xx000800` with a 259-byte `ICON`/`ICO2` texture path).
2. Enable `S14EfshOverflow.esp` in `Data\` / `Plugins.txt` and launch `Oblivion64.exe`.
3. Load any save, open the console (`` ` ``), and run:
   ```
   player.pms <modIdx>000800
   ```
   (where `<modIdx>` is `S14EfshOverflow.esp`'s 2-hex-digit load-order index, e.g. `0B000800` with the 10 official DLCs enabled).
4. **Actual result:** Immediate `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) crash in `MagicShaderHitEffect::Init`.

## Proposed Fix

Replace all 4 unbounded `sprintf(path, "%s\\%s", "Textures", name)` calls in `MagicShaderHitEffect.cpp` with `snprintf` truncation checks, and cap/heap-allocate & NUL-terminate in `TESTexture::LoadTextureChunk`.
