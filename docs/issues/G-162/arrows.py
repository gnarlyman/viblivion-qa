"""List arrow projectiles in a save with decoded shooter / collidee. Usage: arrows.py <save.ess> [...]"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, r"C:\Users\mschon\repos\viblivion-qa\docs\issues\H-509\savescan")
import scan  # noqa: E402

E = scan.E
for a in sys.argv[1:]:
    e = E.parse_ess(Path(a))
    print(a, "plugins", len(e.plugins), "fids", len(e.form_ids), "pc", e.pc_location)
    ids = {r.form_id for r in e.change_records}
    n = 0
    for r in e.change_records:
        if r.form_type != 49 or not (r.flags & 2) or r.data_size <= 0x24 + 40:
            continue
        if struct.unpack_from("<I", r.data, 0)[0] != 1:
            continue
        at = scan._arrow_tail(r.data, len(e.form_ids))
        n += 1
        if at is None:
            print(f"  {r.form_id:08X} tail undecoded size={r.data_size}")
            continue
        res = [E.resolve_iref(x, e.form_ids) if x else 0 for x in at[:1]] + [
            E.resolve_iref(at[3], e.form_ids) if at[3] else None]
        sh = res[0]
        ok = "null" if sh == 0 else ("in-save" if sh in ids or sh < 0xFF000000 and (sh >> 24) < len(e.plugins) else "BAD")
        print(f"  arrow {r.form_id:08X} shooter={sh:08X} [{ok}] collidee={res[1] if res[1] is None else f'{res[1]:08X}'}")
    print("  arrows:", n)
