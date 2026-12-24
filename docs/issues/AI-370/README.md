# AI-370: she could not aim at the body she had just killed

**Status: FIXED, live check passed (`shara_kv_p3`).**

- **Seen:** `shara_kv_p2`. The Sigil Keeper died in 8 swings. Then 80 steps went into searching its body, without a hit.
- **Cause:** she aimed at the reference's position. For a fallen body that is a point near its feet. The body lay 11
  degrees to the left, and was sliding down a ramp: 330 units since it died. The aim code had grown a dozen guessed
  offsets and sweeps for cases like this.
- **Fix:** the shim reports `mid` and `rad`, the centre and radius of what is drawn (`TESObjectREFR::m_spData3D`,
  `NiAVObject::m_kWorldBound`). A body is where it is drawn, for walking and for aiming. Anything with a radius up to 150
  is aimed at its middle. The old sweeps are the fallback. DLL: `E:\ViblivionQA\shims\play_target_07158a98`.
- **Live check:** the same Keeper, killed again and searched in 4 steps. The key was in hand.
