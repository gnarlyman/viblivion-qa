"""Internal-consistency scan of one Oblivion .ess (read-only), reusing vibqa.compare.ess_diff.

scan_save(path) -> dict with stats, per-check findings and parser-gap counts.
"""
from __future__ import annotations

import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, r"C:\Users\mschon\repos\viblivion-qa\src")
sys.path.insert(0, str(Path(__file__).parent))
from vibqa.compare import ess_diff as E  # noqa: E402
import esm_index  # noqa: E402

DYN = 0xFF000000
REF_TYPES = (49, 50, 51)
ID_TAGS = {0x11: "PersistentCell(world)", 0x22: "ReferencePointer", 0x27: "Ownership", 0x28: "Global",
           0x41: "ItemDropper", 0x48: "Poison", 0x4F: "HeadTrackTarget", 0x53: "StartingWorldOrCell"}


def _pkg_ids(pkg):
    """ids inside a _parse_package_prefix tuple (flags, loc, targ, proc)."""
    out = []
    if not pkg:
        return out
    _, loc, targ, _ = pkg
    if loc and loc[0] in (0, 1, 4) and isinstance(loc[2], int):
        out.append(("pkg.loc", loc[2]))
    if targ and targ[0] in (0, 1) and isinstance(targ[2], int):
        out.append(("pkg.targ", targ[2]))
    return out


def _extra_refs(extras, prefix, created_pkgs, holder):
    out = []
    for tag, v in extras:
        if tag in ID_TAGS:
            out.append((f"{prefix}x{tag:02X}", v))
        elif tag == 0x31:
            out.append((f"{prefix}lock.key", v[1]))
        elif tag == 0x12:
            out.append((f"{prefix}script", v[0]))
            for vid, (kind, val) in v[1]["vars"].items():
                if kind == "ref":
                    out.append((f"{prefix}script.var{vid}", val))
        elif tag == 0x32:
            out.append((f"{prefix}teleport.door", v[1]))
        elif tag == 0x39:
            out += [(f"{prefix}caster.{i}", x) for i, x in enumerate(v)]
        elif tag == 0x3A:
            out.append((f"{prefix}magictarget", v[0]))
        elif tag == 0x1E:
            out.append((f"{prefix}pkgstartloc", v[0]))
        elif tag == 0x1F:
            pid, idx, tid, b1, b2, cpkg = v
            out.append((f"{prefix}ExtraPackage.pack", pid))
            out.append((f"{prefix}ExtraPackage.targ", tid))
            if cpkg is not None:
                created_pkgs.append(("ExtraPackage", pid, holder, cpkg[0]))
                out += [(f"{prefix}ExtraPackage.{n}", x) for n, x in _pkg_ids(cpkg[1])]
        elif tag == 0x20:
            pid, pkg = v
            out.append((f"{prefix}Trespass.pack", pid))
            if pkg is not None and pid >= DYN:
                created_pkgs.append(("Trespass", pid, holder, None))
            out += [(f"{prefix}Trespass.{n}", x) for n, x in _pkg_ids(pkg)]
        elif tag == 0x21:
            out += [(f"{prefix}RunOnce.pack", p) for p, _ in v]
        elif tag == 0x23:
            out += [(f"{prefix}follower", x) for x in v]
        elif tag == 0x3E:
            out.append((f"{prefix}oblivionentry", v[0]))
        elif tag == 0x4E:
            out += [(f"{prefix}friendhit", h) for h, _ in v]
        elif tag == 0x59:
            out += [(f"{prefix}infogen.{i}", x) for i, x in enumerate(v[1:])]
    return out


def _raw_dyn_ids(data: bytes):
    """4-byte little-endian values FF00xxxx at any offset (fallback for undecoded records; inferred)."""
    out = set()
    i = data.find(b"\x00\xff")
    while i != -1:
        if i >= 2:
            (v,) = struct.unpack_from("<I", data, i - 2)
            out.add(v)
        i = data.find(b"\x00\xff", i + 1)
    return out


def _arrow_tail(d: bytes, nfids: int):
    """ArrowProjectile::SaveGame tail (ver >= 0x55): returns (shooter_ir, ench_ir, poison_ir, collidee_ir|None).

    Layout from the end: [shooter enchant poison][bsave][collision 56 (+8 if stuck)][2 flag bytes].
    """
    n = len(d)

    def ok_ir(v):
        return v == 0 or v >= DYN or v < nfids

    for bpos, stuck in ((n - 67, True), (n - 59, False), (n - 3, None)):
        if bpos < 12 + 0x24:
            continue
        if d[bpos] != (0 if stuck is None else 1):
            continue
        sh, en, po = struct.unpack_from("<III", d, bpos - 12)
        col = struct.unpack_from("<I", d, n - 10)[0] if stuck else None
        if all(ok_ir(v) for v in (sh, en, po)) and (col is None or ok_ir(col)):
            return sh, en, po, col
    return None


def scan_save(path: str | Path) -> dict:
    path = Path(path)
    res: dict = {"path": str(path), "size": path.stat().st_size}
    try:
        e = E.parse_ess(path)
    except Exception as ex:  # noqa: BLE001
        res["fatal"] = f"{type(ex).__name__}: {ex}"
        return res
    ix = esm_index.load(e.plugins)
    F = defaultdict(list)  # check -> list of finding dicts
    gaps = Counter()
    res.update(header_version=e.header_version, save_number=e.save_number, records=len(e.change_records),
               created_forms=len(e.created_forms), form_ids=len(e.form_ids), worldspaces=len(e.worldspaces),
               next_object_id=e.next_object_id, parse_complete=e.parse_complete, pc_location=e.pc_location,
               game_days=round(e.game_days, 3), pc_level=e.pc_level, plugins=len(e.plugins))
    if not e.parse_complete:
        F["header.parse_incomplete"].append({"bytes_parsed": e.bytes_parsed, "size": e.size_bytes,
                                             "fid_off": e.form_ids_offset,
                                             "off_at_fid": e.raw_extras.get("offset_at_fid_table")})

    # --- header / tables
    nplug = len(e.plugins)
    fid_counts = Counter(e.form_ids)
    for fid, n in fid_counts.items():
        if n > 1:
            F["table.formid_duplicate"].append({"fid": f"{fid:08X}", "count": n})
    for i, fid in enumerate(e.form_ids):
        if fid == 0 or fid >= DYN:
            if fid >= DYN:
                F["table.dynamic_in_formid_table"].append({"index": i, "fid": f"{fid:08X}"})
            continue
        if fid not in ix.forms and fid >= 0x800:
            F["table.formid_not_in_masters"].append({"index": i, "fid": f"{fid:08X}",
                                                     "plugin_idx": fid >> 24})
    ws_counts = Counter(e.worldspaces)
    for w, n in ws_counts.items():
        if n > 1:
            F["table.worldspace_duplicate"].append({"fid": f"{w:08X}", "count": n})
    for w in e.worldspaces:
        if w and w < DYN and ix.forms.get(w) not in ("WRLD", None):
            F["table.worldspace_not_wrld"].append({"fid": f"{w:08X}", "type": ix.forms.get(w)})

    # created forms
    cf_ids = Counter(c[1] for c in e.created_forms)
    cf_type = {c[1]: c[0] for c in e.created_forms}
    for fid, n in cf_ids.items():
        if n > 1:
            F["created.duplicate_id"].append({"fid": f"{fid:08X}", "count": n})
        if fid < DYN:
            F["created.not_dynamic_id"].append({"fid": f"{fid:08X}"})
        if fid >= e.next_object_id:
            F["created.id_ge_next_object_id"].append({"fid": f"{fid:08X}", "next": f"{e.next_object_id:08X}"})
    res["created_types"] = dict(Counter(c[0] for c in e.created_forms))

    # change records
    rec_ids = Counter(r.form_id for r in e.change_records)
    rec_by_id = {}
    for r in e.change_records:
        rec_by_id.setdefault(r.form_id, r)
    for fid, n in rec_ids.items():
        if n > 1:
            F["records.duplicate_form_id"].append({"fid": f"{fid:08X}", "count": n})
    dyn_recs = [r for r in e.change_records if r.form_id >= DYN and r.form_id != 0xFEFFFFFF]
    res["dynamic_records"] = len(dyn_recs)
    res["dynamic_record_types"] = dict(Counter(E.FORM_TYPE_NAMES.get(r.form_type, str(r.form_type)) for r in dyn_recs))
    for r in dyn_recs:
        if r.form_id >= e.next_object_id and r.form_id < 0xFF800000:
            F["records.dyn_id_ge_next_object_id"].append({"fid": f"{r.form_id:08X}", "type": r.form_type,
                                                          "next": f"{e.next_object_id:08X}"})
    for r in e.change_records:
        if r.form_id < DYN and r.form_id >= 0x800 and r.form_id not in ix.forms and r.form_id != 0xFEFFFFFF:
            F["records.static_id_not_in_masters"].append({"fid": f"{r.form_id:08X}", "type": r.form_type,
                                                          "flags": f"{r.flags:08X}", "size": r.data_size})
        if r.form_id < DYN and (r.form_id >> 24) >= nplug and r.form_id != 0xFEFFFFFF:
            F["records.bad_mod_index"].append({"fid": f"{r.form_id:08X}"})
        # created (0x2) flag only valid on dynamic refs
        if r.form_type in REF_TYPES and (r.flags & 2) and r.form_id < DYN:
            F["records.created_flag_on_static_ref"].append({"fid": f"{r.form_id:08X}", "flags": f"{r.flags:08X}"})
        if r.form_type in REF_TYPES and r.form_id >= DYN and r.form_id != 0xFEFFFFFF and not (r.flags & 2) \
                and not (r.flags & 0x0C) and r.data_size > 0:
            gaps["dyn_ref_without_created_flag"] += 1  # e.g. deleted/disabled created refs; informational

    # cell records vs ESM grid
    for r in e.change_records:
        if r.form_type != 48:
            continue
        p = E._parse_cell_change_record(r, e)
        if p is None:
            gaps["CELL_undecoded"] += 1
            continue
        if "exterior_coord" in p:
            wi, cx, cy = p["exterior_coord"]
            if wi >= len(e.worldspaces):
                F["cell.world_index_out_of_range"].append({"fid": f"{r.form_id:08X}", "ws_idx": wi})
                continue
            w = e.worldspaces[wi]
            esm = ix.cells.get(r.form_id)
            if esm and esm[1] is not None and (esm[0] != w or esm[1] != cx or esm[2] != cy):
                F["cell.coord_mismatch_vs_esm"].append({"fid": f"{r.form_id:08X}", "save": [f"{w:08X}", cx, cy],
                                                        "esm": [f"{(esm[0] or 0):08X}", esm[1], esm[2]]})

    # --- decode refs / actors, collect references
    created_pkgs: list[tuple] = []  # (kind, pid, holder, packtype)
    proc_pkg: list[tuple] = []  # (holder, pid, inline)
    refs_out: list[tuple] = []  # (holder, field, id)
    pers_rows = []
    decoded = Counter()
    undecoded_ids: dict[int, set] = {}
    for r in e.change_records:
        if r.form_type not in REF_TYPES:
            continue
        tname = E.FORM_TYPE_NAMES[r.form_type]
        if r.form_type == 49 and (r.flags & 2) and r.data_size > 0x24 + 40:
            etype = struct.unpack_from("<I", r.data, 0)[0]
            if etype == 1:
                at = _arrow_tail(r.data, len(e.form_ids))
                if at is None:
                    gaps["arrow_tail_undecoded"] += 1
                else:
                    gaps["arrow_decoded"] += 1
                    names = ("arrow.shooter", "arrow.enchant", "arrow.poison", "arrow.collidee")
                    for nm, ir in zip(names, at):
                        if ir:
                            refs_out.append((r.form_id, nm, E.resolve_iref(ir, e.form_ids)))
        p = E._parse_world_actor_or_refr(r, e)
        if p is None and r.form_type == 49 and (r.flags & 0x800) and not (r.flags & 0x8):
            # Parser gap: CHANGEFLAG_REFR_HAD_HAVOK_MOVE_FLAG (0x800) also writes the u16 havok block.
            tail = 4 if (e.header_version >= 0x43 and r.flags & 0x10) else 0
            d = r.data
            for o in range(len(d) - 2 - tail, -1, -1):
                (hs,) = struct.unpack_from("<H", d, o)
                if o + 2 + hs != len(d) - tail:
                    continue
                body = d[:o] + d[len(d) - tail:]
                p = E._parse_world_actor_or_refr(
                    E.ChangeRecord(r.form_id, r.form_type, r.flags, r.version, len(body), body), e)
                if p is not None:
                    p["havok_size"] = hs
                    gaps["REFR_decoded_via_0x800_havok_fix"] += 1
                    break
        if p is None:
            gaps[f"{tname}_undecoded"] += 1
            gaps[f"{tname}_undecoded_flags_{r.flags:08X}"] += 1
            undecoded_ids[r.form_id] = {v for v in _raw_dyn_ids(r.data) if DYN <= v < e.next_object_id}
            continue
        decoded[tname] += 1
        h = r.form_id
        if "created_ref_data" in p:
            cd = p["created_ref_data"]
            etype, bound_ir, loc_ir = struct.unpack_from("<III", cd, 0)
            if etype == 0:
                refs_out.append((h, "created.base", E.resolve_iref(bound_ir, e.form_ids) if bound_ir else 0))
            refs_out.append((h, "created.loc", E._resolve_nullable_iref(loc_ir, e.form_ids)))
        for k in ("cell", "obliv_loc"):
            if k in p:
                refs_out.append((h, k, p[k]))
        if "moved_orig" in p:
            refs_out.append((h, "moved_orig", p["moved_orig"][0]))
        if "extras" in p:
            refs_out += [(h, f, v) for f, v in _extra_refs(p["extras"], "", created_pkgs, h)]
        for item_id, cnt, xls in p.get("inv", []):
            refs_out.append((h, "inv.item", item_id))
            for xl in xls:
                refs_out += [(h, f, v) for f, v in _extra_refs(xl, "inv.", created_pkgs, h)]
        if "base_pkg" in p:
            pid = p["base_pkg"][0]
            refs_out.append((h, "process.pkg", pid))
            if pid >= DYN:
                proc_pkg.append((h, pid, bool((r.flags & 0x20000) and not (r.flags & 0x10000))))
        if "low_state" in p:
            ls = p["low_state"]
            refs_out += [(h, "low.item_used", ls[5]), (h, "low.target", ls[7]), (h, "low.loc", ls[8])]
        if "midhigh_state" in p:
            m = p["midhigh_state"]
            ro = m[2]
            if ro and ro[0]:
                refs_out.append((h, "mh.runonce", ro[0]))
                if ro[0] >= DYN:
                    created_pkgs.append(("RunOnceProc", ro[0], h, ro[1]))
                refs_out += [(h, f"mh.runonce.{n}", x) for n, x in _pkg_ids(ro[2])]
            refs_out += [(h, "mh.cmd_actor", m[3]), (h, "mh.furniture", m[9]), (h, "mh.cur_spell", m[11]),
                         (h, "mh.des_targ", m[12])]
            refs_out += [(h, "mh.dead_detect", x) for x in p.get("dead_detect_list", ())]
            if "pkg_spell" in p:
                refs_out.append((h, "mh.pkg_spell", p["pkg_spell"]))
            for eff in p.get("midhigh_effects", ()):
                refs_out += [(h, "mh.effect.spell", eff["spell_id"]), (h, "mh.effect.caster", eff["caster_id"]),
                             (h, "mh.effect.target", eff["target_id"])]
        if "high_state" in p:
            hs = p["high_state"]
            refs_out += [(h, "hi.greet", hs[13]), (h, "hi.last_det", hs[14]), (h, "hi.tp_fade", hs[15])]
            refs_out += [(h, "hi.detected", d[0]) for d in hs[16]]
        at = p.get("actor_tail")
        if isinstance(at, dict):
            for k in ("rider", "killer", "template", "add_mv_blk", "dlg_item_targ"):
                if at.get(k):
                    refs_out.append((h, f"tail.{k}", at[k]))
            for da, _ in at.get("disp") or ():
                refs_out.append((h, "tail.disp", da))
            for cp in at.get("cast_powers") or ():
                refs_out.append((h, "tail.power", cp))
        # persistent cell world vs location (actors)
        if r.form_type in (50, 51) and "extras" in p:
            pw = [v for t, v in p["extras"] if t == 0x11]
            if pw:
                loc = p.get("cell")
                pers_rows.append((h, pw[0], loc))
    res["decoded"] = dict(decoded)

    # existence index
    dyn_known = set(rec_ids) | set(cf_ids)
    inline_pkgs = Counter(pid for _, pid, _, _ in created_pkgs if pid >= DYN)
    inline_pkgs.update(pid for _, pid, inline in proc_pkg if inline)
    dyn_known |= set(inline_pkgs)
    res["created_packages"] = len(inline_pkgs)
    res["created_package_kinds"] = dict(Counter(k for k, *_ in created_pkgs))

    def exists(fid: int) -> str | None:
        if fid == 0:
            return "null"
        if fid >= DYN:
            return "dyn" if fid in dyn_known else None
        if fid in ix.forms:
            return ix.forms[fid]
        if fid < 0x800:
            return "hardcoded"
        return None

    missing = defaultdict(list)
    for h, f, v in refs_out:
        if not isinstance(v, int):
            continue
        if exists(v) is None:
            missing[f].append({"holder": f"{h:08X}", "fid": f"{v:08X}"})
    for f, rows in missing.items():
        for x in rows:
            x["field"] = f
            F["missing.dynamic" if int(x["fid"], 16) >= DYN else "missing.static"].append(x)
    # undecoded records: raw FF00xxxx values that resolve nowhere (inferred, noisy)
    for h, ids in undecoded_ids.items():
        for v in ids:
            if v not in dyn_known and v != h and v > 0xFF0000FF:
                F["missing.dynamic_raw_in_undecoded" + ("_player" if h == 0x14 else "")].append({"holder": f"{h:08X}", "fid": f"{v:08X}",
                                                              "type": rec_by_id[h].form_type})

    # created packages: sharing, collisions
    holders = defaultdict(set)
    for kind, pid, h, _ in created_pkgs:
        if pid >= DYN:
            holders[pid].add(h)
    for pid, hs in holders.items():
        if len(hs) > 1:
            F["pkg.created_shared_by_holders"].append({"fid": f"{pid:08X}", "holders": sorted(f"{x:08X}" for x in hs)})
        if pid in rec_ids:
            F["pkg.created_id_collides_change_record"].append({"fid": f"{pid:08X}",
                                                               "rec_type": rec_by_id[pid].form_type})
        if pid in cf_ids:
            F["pkg.created_id_collides_created_form"].append({"fid": f"{pid:08X}", "type": cf_type[pid]})
        if pid >= e.next_object_id:
            F["pkg.created_id_ge_next_object_id"].append({"fid": f"{pid:08X}"})
    for h, pid, inline in proc_pkg:
        if not inline and pid not in inline_pkgs:
            F["pkg.process_created_pkg_not_serialized"].append({"holder": f"{h:08X}", "fid": f"{pid:08X}"})
    res["created_pkg_ids"] = sorted(f"{x:08X}" for x in inline_pkgs)
    res["created_pkg_holders"] = {f"{pid:08X}": sorted(f"{x:08X}" for x in hs) for pid, hs in holders.items()}

    # persistent-cell world vs location
    for h, pw, loc in pers_rows:
        loc_t = ix.forms.get(loc) if loc else None
        row = {"holder": f"{h:08X}", "pers_world": f"{pw:08X}", "loc": f"{(loc or 0):08X}", "loc_type": loc_t}
        esm = ix.refs.get(h)
        if esm:
            row["esm_world"] = f"{(esm[3] or 0):08X}"
            row["esm_persistent"] = esm[1]
        if loc_t == "WRLD":
            if pw != loc:
                F["pers.world_mismatch_exterior"].append(row)
        elif loc_t == "CELL":
            if pw != 0:
                F["pers.interior_but_world_persistent"].append(row)
        elif loc and loc >= DYN:
            pass
    res["pers_rows"] = len(pers_rows)
    res["gaps"] = dict(gaps)
    res["findings"] = {k: v for k, v in F.items()}
    res["counts"] = {k: len(v) for k, v in F.items()}
    return res


if __name__ == "__main__":
    import json
    for a in sys.argv[1:]:
        r = scan_save(a)
        fs = r.pop("findings", {})
        print(json.dumps(r, indent=1)[:4000])
        for k, v in fs.items():
            print(k, len(v), v[:5])
