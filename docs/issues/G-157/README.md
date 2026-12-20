# G-157 · Crash right after entering the world in `hk3AxisSweep::querySingleAabb` (local combo builds)

**Game candidate (`viblivion`) / Havok 64-bit / Camera** · Open · local builds only · found 2026-12-20 by dump triage

## Evidence

- Build 293 (V#12226, 12227) and build 321 `pr115-merged-main-v1` (V#12778-12783) are local exes combining PR16, #113 and #115.
  Every scenario crashed at the same frame right after entering the world.
- Site: `hk3AxisSweep::querySingleAabb+0xe2` (hk3AxisSweep.cpp:1454), rva `0x4f2312` on build 293 and `0x4fab12` on build 321.
- Stack ([`stack.txt`](stack.txt), V#12226): SimInterp camera sphere query `SphereClipDistance` (SimInterp.h:880)
  ← `PresentCamera` → `MobileObject::GetCharController` → `querySingleAabb`.
- Not seen on the upstream-SHA builds 322 (`main` `66e2ce4`) or 323 (#115 `971ad24`).
- Build 321's PDB is gone. Its site was matched by code bytes against a rebuilt exe (inferred).
- V#12778 crashed in the same batch with no WER report at all (see H-508).

## Next

Only matters if PR16 is combined with #115 again. Check whether PR16's camera code calls `GetCharController` on an actor
without a controller.
