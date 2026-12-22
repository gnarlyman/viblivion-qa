"""Generate Wave 7 Stage-4 minimal plugin fixtures under D:\\StaticAudit\\mods\\static_audit_w7_*\\Data\\
and @repro scripts under docs/static_audit/runs/tier1_wave7/repro/.

NEVER modifies Steam Data\\, host Plugins.txt, Oblivion.ini, or c:\\Users\\mschon\\repos\\viblivion.
"""
from __future__ import annotations

import struct
from pathlib import Path

MODS = Path(r"D:\StaticAudit\mods")
REPRO_DIR = Path(r"c:\Users\mschon\repos\viblivion-qa\docs\static_audit\runs\tier1_wave7\repro")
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


# 1. S-117 (PKT-w71b42-01): TESForm::LoadData UInt16 wrap -> _alloca(0) + 64KB stack smash
s117_dir = MODS / "static_audit_w7_s117" / "Data"
s117_dir.mkdir(parents=True, exist_ok=True)
misc_payload = (
    sub(b"EDID", b"W7S117Overflow\0")
    + sub(b"XXXX", struct.pack("<I", 0x00010000))
    + b"DATA" + struct.pack("<H", 0) + (b"A" * 0x10000)
)
s117_esp = make_tes4(masters=["Oblivion.esm"], num_recs=1) + grup(b"MISC", 0, rec(b"MISC", 0x01000800, misc_payload))
(s117_dir / "W7S117LoadData.esp").write_bytes(s117_esp)
print(f"wrote W7S117LoadData.esp ({len(s117_esp)} bytes)")

# 2. S-113 (PKT-w71b41-05): TESPackage::Load 'DIDE' _alloca(0x01000000) -> 0xC00000FD stack overflow
s113_dir = MODS / "static_audit_w7_s113" / "Data"
s113_dir.mkdir(parents=True, exist_ok=True)
pack_payload = (
    sub(b"XXXX", struct.pack("<I", 0x01000000))
    + b"EDID" + struct.pack("<H", 0)
)
s113_esp = make_tes4(masters=["Oblivion.esm"], num_recs=1) + grup(b"PACK", 0, rec(b"PACK", 0x01000800, pack_payload))
(s113_dir / "W7S113PackEdid.esp").write_bytes(s113_esp)
print(f"wrote W7S113PackEdid.esp ({len(s113_esp)} bytes)")

# 3. Zero-mod repro scripts
(REPRO_DIR / "s112_saveworld.txt").write_text(
    "@repro S-112 TES::SaveWorld char[0x104] strcpy/strcat stack buffer overrun\n"
    "@fps 60\n"
    "@keep\n"
    "coc TestingHall\n"
    "@wait 0.3s\n"
    f"SaveWorld {'A' * 300}\n"
    "@wait 0.5s\n"
    "@echo Done: S-112 did not crash.\n",
    encoding="utf-8",
)

(REPRO_DIR / "s130_printactorinfo.txt").write_text(
    "@repro S-130 PrintActorInfo sdt 9 char[200] sprintf stack buffer overrun\n"
    "@fps 60\n"
    "@keep\n"
    "coc TestingHall\n"
    "@wait 0.3s\n"
    f'player.SetActorFullName "{"A" * 220}"\n'
    "prid 14\n"
    "sdt 9\n"
    "tdt\n"
    "@wait 0.5s\n"
    "@echo Done: S-130 did not crash.\n",
    encoding="utf-8",
)

(REPRO_DIR / "s128_resurrect.txt").write_text(
    "@repro S-128 Actor::Resurrect abGetupResurect null GetCharController deref\n"
    "@fps 60\n"
    "@keep\n"
    "stopquest Tutorials\n"
    "stopquest MQ01\n"
    "player.moveto 00185FE1\n"
    "@wait 0.5s\n"
    "prid 00185FE1\n"
    "resurrect\n"
    "resurrect 1\n"
    "@wait 0.5s\n"
    "@echo Done: S-128 did not crash.\n",
    encoding="utf-8",
)

(REPRO_DIR / "s131_dropaddons.txt").write_text(
    "@repro S-131 Actor::DropAddOnObjects null GetShieldBone deref on unarmed Creature\n"
    "@fps 60\n"
    "@keep\n"
    "stopquest Tutorials\n"
    "stopquest MQ01\n"
    "coc TestingHall\n"
    "@wait 0.5s\n"
    "setgs iDeathDropWeaponChance 100\n"
    "@ref rat = player.PlaceAtMe 0002370E 1 0 0\n"
    "@wait 0.3s\n"
    "prid $rat\n"
    "additem 0001C60B 1\n"
    "equipitem 0001C60B\n"
    "kill\n"
    "@wait 0.5s\n"
    "@echo Done: S-131 did not crash.\n",
    encoding="utf-8",
)

(REPRO_DIR / "s115_mainmenu_tll.txt").write_text(
    "@repro S-115 TES::UpdateCellLOD null pCell deref on Main Menu tll\n"
    "@fps 60\n"
    "@keep\n"
    "tll\n"
    "@wait 0.2s\n"
    "tll\n"
    "@wait 0.5s\n"
    "@echo Done: S-115 did not crash.\n",
    encoding="utf-8",
)

(REPRO_DIR / "s149_mainmenu_save.txt").write_text(
    "@repro S-149 PlayerCharacter::UpdateCamera null p1stPersonCamera deref on Main Menu save\n"
    "@fps 60\n"
    "@keep\n"
    "save w7_s149_mainmenu\n"
    "@wait 0.5s\n"
    "@echo Done: S-149 did not crash.\n",
    encoding="utf-8",
)

(REPRO_DIR / "s_noop.txt").write_text(
    "@repro Wave 7 startup plugin probe\n"
    "@fps 60\n"
    "@keep\n"
    "@wait 1.0s\n"
    "@echo Reached world without startup crash.\n",
    encoding="utf-8",
)

# Clean baseline save generator (for S-120 cFormType=0xFF and S-137 pchargenskilluses ccount=0xFF)
(REPRO_DIR / "s_make_baseline_save.txt").write_text(
    "@repro Wave 7 baseline save for S-120 and S-137\n"
    "@fps 60\n"
    "@keep\n"
    "coc TestingHall\n"
    "@wait 0.3s\n"
    "save w7_baseline\n"
    "@wait 0.5s\n"
    "@echo Done: saved w7_baseline\n",
    encoding="utf-8",
)

print("wrote Wave 7 repro scripts to", REPRO_DIR)
