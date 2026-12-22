"""Generate Wave 6 Stage-4 minimal plugin fixtures under E:\\ViblivionQA\\mods\\static_audit_w6_*\\Data\\
and @repro scripts under docs/static_audit/runs/tier1_wave6/repro/.

NEVER modifies Steam Data\\, host Plugins.txt, Oblivion.ini, or c:\\Users\\mschon\\repos\\viblivion.
"""
from __future__ import annotations

import struct
from pathlib import Path

MODS = Path(r"E:\ViblivionQA\mods")
REPRO_DIR = Path(r"c:\Users\mschon\repos\viblivion-qa\docs\static_audit\runs\tier1_wave6\repro")
REPRO_DIR.mkdir(parents=True, exist_ok=True)


def rec(rtype: bytes, fid: int, payload: bytes, flags: int = 0) -> bytes:
    return rtype + struct.pack("<IIII", len(payload), flags, fid, 0) + payload


def sub(stype: bytes, payload: bytes) -> bytes:
    return stype + struct.pack("<H", len(payload)) + payload


def grup(label: bytes, gtype: int, content: bytes) -> bytes:
    return b"GRUP" + struct.pack("<I", 20 + len(content)) + label + struct.pack("<iI", gtype, 0) + content


def make_tes4(flags: int = 0, extra_subs: bytes = b"", masters: list[str] | None = None, num_recs: int = 0) -> bytes:
    parts = [sub(b"HEDR", struct.pack("<fiI", 1.0, num_recs, 0x801)), sub(b"CNAM", b"static_audit\0")]
    for m in masters or []:
        parts.append(sub(b"MAST", m.encode("ascii") + b"\0"))
        parts.append(sub(b"DATA", struct.pack("<Q", 0)))
    parts.append(extra_subs)
    return rec(b"TES4", 0, b"".join(parts), flags=flags)


# 1. S-76 (PKT-au1a2-03): Unchecked .esp with 256-byte 'XXXX' subrecord in TES4 -> 0xC0000409 in ReadChunkHeader
s76_dir = MODS / "static_audit_w6_s76" / "Data"
s76_dir.mkdir(parents=True, exist_ok=True)
s76_esp = make_tes4(extra_subs=sub(b"XXXX", b"A" * 0x100))
(s76_dir / "W6S76Xxxx.esp").write_bytes(s76_esp)
print(f"wrote W6S76Xxxx.esp ({len(s76_esp)} bytes) [UNCHECKED overlay]")

# 2. S-75 (PKT-au1a2-02): Checked .esp with compressed MISC record, length = 0xFFFFFFFF + 64 bytes -> 0xC0000005
s75_dir = MODS / "static_audit_w6_s75" / "Data"
s75_dir.mkdir(parents=True, exist_ok=True)
bad_misc_hdr = b"MISC" + struct.pack("<IIII", 0xFFFFFFFF, 0x00040000, 0x01000800, 0) + (b"A" * 64)
bad_misc_grup = grup(b"MISC", 0, bad_misc_hdr)
s75_esp = make_tes4(masters=["Oblivion.esm"], num_recs=1) + bad_misc_grup
(s75_dir / "W6S75Decomp.esp").write_bytes(s75_esp)
print(f"wrote W6S75Decomp.esp ({len(s75_esp)} bytes) [CHECKED overlay]")

# 3. S-80 (PKT-au1a2-07): Checked 60-byte .esp with GRUP length=0, groupType=9 -> startup infinite loop
s80_dir = MODS / "static_audit_w6_s80" / "Data"
s80_dir.mkdir(parents=True, exist_ok=True)
zero_grup = b"GRUP" + struct.pack("<I", 0) + b"MISC" + struct.pack("<iI", 9, 0)
s80_esp = make_tes4(masters=["Oblivion.esm"], num_recs=0) + zero_grup
(s80_dir / "W6S80ZeroGrup.esp").write_bytes(s80_esp)
print(f"wrote W6S80ZeroGrup.esp ({len(s80_esp)} bytes) [CHECKED overlay]")

# 4. S-81 (PKT-au1a2-08): Unchecked .esm listing itself as master -> BuildFileList startup infinite loop
s81_dir = MODS / "static_audit_w6_s81" / "Data"
s81_dir.mkdir(parents=True, exist_ok=True)
s81_esm = make_tes4(flags=0x01, masters=["W6S81SelfMaster.esm"], num_recs=0)
(s81_dir / "W6S81SelfMaster.esm").write_bytes(s81_esm)
print(f"wrote W6S81SelfMaster.esm ({len(s81_esm)} bytes) [UNCHECKED overlay]")

# 5. S-101 (PKT-au1b3-03): SetCellFullName TestingHall "<260 'A's>" + save s101_cell_fullname
(REPRO_DIR / "s101_cell_fullname.txt").write_text(
    "@repro S-101 TESObjectCELL::GetSaveSize vs SaveGame CHANGE_CELL_FULLNAME UInt8 truncation\n"
    "@fps 60\n"
    "@keep\n"
    "coc TestingHall\n"
    "@wait 0.5s\n"
    f'SetCellFullName TestingHall "{"A" * 260}"\n'
    "@wait 0.2s\n"
    "save s101_cell_fullname\n"
    "@wait 1.0s\n"
    "@echo Done: S-101 saved s101_cell_fullname\n",
    encoding="utf-8",
)

# 6. S-107 (PKT-au1c1d-04): Zero-mod ExtraAction::pActionRef UAF via temp ref + Activate + pcb + GetActionRef
# Uses Vilverin01 pressure plate 00008EC5 (and Aelwin 00185FE1 fallback variant if needed)
(REPRO_DIR / "s107_extraaction_uaf.txt").write_text(
    "@repro S-107 ExtraAction::pActionRef UAF after temp ref teardown\n"
    "@fps 60\n"
    "@keep\n"
    "stopquest Tutorials\n"
    "stopquest MQ01\n"
    "coc Vilverin01\n"
    "@wait 1.0s\n"
    "@ref tmp = player.PlaceAtMe 00033568 1 0 0\n"
    "@wait 0.2s\n"
    "prid 00008EC5\n"
    "Activate $tmp 1\n"
    "GetActionRef\n"
    "prid $tmp\n"
    "Disable\n"
    "coc TestingHall\n"
    "pcb\n"
    "@wait 0.5s\n"
    "prid 00008EC5\n"
    "GetActionRef\n"
    "@wait 0.5s\n"
    "@echo Done: S-107 did not crash.\n",
    encoding="utf-8",
)

# 7. S-106 (PKT-au1c1d-03): Zero-mod ExtraTravelHorse::pHorse UAF via Aelwin 00185FE1 + temp ref + pcb
(REPRO_DIR / "s106_travelhorse_uaf.txt").write_text(
    "@repro S-106 ExtraTravelHorse::pHorse UAF after temp ref teardown\n"
    "@fps 60\n"
    "@keep\n"
    "stopquest Tutorials\n"
    "stopquest MQ01\n"
    "player.moveto 00185FE1\n"
    "@wait 0.5s\n"
    "@ref dyn = player.PlaceAtMe 00033568 1 0 0\n"
    "@wait 0.2s\n"
    "00185FE1.SetTravelHorse $dyn\n"
    "00185FE1.GetTravelHorse\n"
    "prid $dyn\n"
    "Disable\n"
    "coc TestingHall\n"
    "pcb\n"
    "@wait 0.5s\n"
    "00185FE1.GetTravelHorse\n"
    "@wait 0.5s\n"
    "@echo Done: S-106 did not crash.\n",
    encoding="utf-8",
)

# 8. Startup-crash dummy repro script (game crashes before reaching world / console)
(REPRO_DIR / "s_noop.txt").write_text(
    "@repro Wave 6 startup plugin probe\n"
    "@fps 60\n"
    "@keep\n"
    "@wait 1.0s\n"
    "@echo Reached world without startup crash.\n",
    encoding="utf-8",
)

# 9. S-61 (PKT-au1a1a-05): Zero-mod RetrieveSaveGameData negative iLevelLength strncpy stack smash
# Create "Save 1 - A, B,Playing Time" via console, then open Pause/Load menu (Wait: check if @tap esc works)
(REPRO_DIR / "s61_saves_menu.txt").write_text(
    "@repro S-61 RetrieveSaveGameData negative iLevelLength strncpy stack smash\n"
    "@fps 60\n"
    "@keep\n"
    "coc TestingHall\n"
    "@wait 0.5s\n"
    'save "Save 1 - A, B,Playing Time"\n'
    "@wait 0.5s\n"
    "@tap esc\n"
    "@wait 1.0s\n"
    "@echo Done: S-61 created save and tapped esc.\n",
    encoding="utf-8",
)

# 10. S-87 (PKT-au1b1-04): Zero-mod TestAllCells 5 (tac 5) null pextra dereference
(REPRO_DIR / "s87_tac5_null.txt").write_text(
    "@repro S-87 InventoryChanges::RemoveAllItems Loop 1 null pextra deref on tac 5\n"
    "@fps 60\n"
    "@keep\n"
    "stopquest Tutorials\n"
    "stopquest MQ01\n"
    "coc AnvilMorvaynsPeacemakers\n"
    "@wait 1.0s\n"
    "tac 5\n"
    "@wait 1.0s\n"
    "@echo Done: S-87 tac 5 did not crash.\n",
    encoding="utf-8",
)

print("wrote all Wave 6 repro scripts to", REPRO_DIR)
