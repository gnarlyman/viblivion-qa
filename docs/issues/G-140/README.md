# G-140: water-entry fall-time check is `>=` where Retail uses `>`

- **Domain:** Game Issue (`viblivion`) / Vanilla Byte-Match. Not player-visible.
- **Status** — **Merged** [#124](https://github.com/new-coke/viblivion/pull/124) (`d76c90c`). Use the Retail water-entry splash threshold of strictly more than 0.5 s. The control and fix scored 82.97% each.
- **What differs:**
  - `Actor::Update` (`src/Oblivion/AI/Actor.cpp:16033`) tests `fFallTime >= 0.5f` for the hard water-entry branch.
  - Retail `0x0060496C` uses `fld 0.5; fcomp fFallTime; fnstsw; test ah,5; jp skip`, which is a strict `fFallTime > 0.5f`.
  - The two differ only at exactly 0.5.
- **How it was found:** a whole-tree static check of x87 comparisons against constants: 12,338 functions, 4,634 comparisons, 51 flagged, all reviewed by hand. This is the only remaining mismatch besides [G-84](../G-84/README.md). Notes: `E:\ViblivionQA\scratch\x87audit\` (local).
- **Verification:**
  - Build 221 runs `s_phys_water_plunge_bob_arrow` identically to `main` 164 (V#10831 vs V#10830, same scores vs R#9425).
  - Retail disassembly checked by hand.