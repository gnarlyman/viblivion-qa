# G-104: Crash While Loading a Save — Shadow Light With No Light in `BSShaderLightingProperty::IsAttachedToLight`

| Field | Value |
|---|---|
| **ID** | `G-104` |
| **Domain** | Game Issue (`viblivion`) / Rendering / Shader |
| **Category / Title** | Crash While Loading a Save — Shadow Light With No Light in `BSShaderLightingProperty::IsAttachedToLight` |
| **Status** | **OPEN — seen once in about 150 loads; not reproduced on demand** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Found 2026-12-11 while running the in-engine repro scripts ([`H-187`](../H-187/README.md)). One plain (no shim) `Oblivion64.exe` crashed with an access violation (`0xC0000005`) while it loaded `weye.ess`, before any script ran. Twelve games were running at once. No other run crashed (about 150 loads that night, same builds).

- **Build:** `feat/console-repro` + `#88` + `#92` (`wt_repro_after`, `817ed84` plus the Repro commits). The crashing function is not touched by any of them.
- **Where:** module offset `0x6152da`, symbolized with `dbghelp` against the staged PDB to `src/BSShader/BSShaderLightingProperty.cpp:311`:

  ```cpp
  ShadowSceneLight* plight = pItem->m_element;
  float fTargetRange = ((NiLight*)apSSLight->GetLight())->GetSpecularColor().r;   // line 311
  ```

  `apSSLight->GetLight()` returned null (or a freed light) for the shadow light being attached. This happens while the save's cell attaches its lights.
- **Evidence:** Windows Application log event 1000 at `2026-12-11 01:07:54` for `E:\ViblivionQA\repro\runs\after_6_g89_60\Oblivion64.exe`. Fault offset `0x6152da`; `Harness.log` stops at `main menu up`; `obse.log` shows the load had started.

## Next Steps

- Check Retail `IsAttachedToLight` (`PC1.2.1 0x007ECC60`) for a null check on the target light that the port dropped.
- Look for a load-order race: a `ShadowSceneLight` attached before its `NiLight` is set, or used after its light is released. The crash happened under 12-way load, so timing may matter.
- Standalone repro: none yet. Loading `weye` repeatedly may show it.
