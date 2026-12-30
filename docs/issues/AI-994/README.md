**Harness issue (AI play).** Raw incident 156, `batch1_neutral_177`, Knotty Bramble, build 408.

**Seen:** the row of the Twisted Roots (`0007750D`) said `stands_open: true` and its Pull Pod said `used: true`, while three walks to the Hatchery door ended with `shut_gate`. The walks were right: the frames (t2638, t2645) show the roots across the passage, and the pod is on the far side.

**Cause:** a gate counts as open when its drawn middle is not at the height that the mesh file gives for its rest pose. `RootGateDementia01.NIF` bends by geometry morphing, and the game works out the middle of a bent shape anew. The file says -131, the game draws +8 (shut) and -10 (open, session 142). So all 23 placed root gates counted as open, always, and each look overwrote what the walk had just found out.

**Fix:** no height is taken from a mesh with a `NiGeomMorpherController`. Such a gate is known by the save (its script variable) and by the walks that find it shut.

**Checked:** 495 of 518 heights unchanged, exactly the 23 root gates gone. For the ten gate meshes met in 167 recorded files, the file height is one of the two drawn states in nine, the root gate was the only exception.
