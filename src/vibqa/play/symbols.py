"""Symbol preflight for AI play: EXE/PDB identity check, required RVAs and struct offsets.

`_resolve_pdb_rvas_for_exe` (viblivion_runner) resolves symbol RVAs but never checks that the PDB belongs
to the EXE and returns `{}` on any failure. Play reads game memory at fixed struct offsets, so a stale or
foreign PDB would make every observation wrong without an error. This module:

* reads the EXE's CodeView (RSDS) record and the PDB's info stream (MSF stream 1) and compares GUID + age;
* resolves the symbol RVAs through the existing resolver;
* resolves the struct member offsets play depends on through dbghelp type info, from the same PDB;
* returns a capability manifest that names every value and where it came from.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import struct
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vibqa.runners.viblivion_runner import _resolve_pdb_rvas_for_exe

# Symbol RVAs the turn gate cannot run without (spec 5.1).
REQUIRED_RVAS = ("pPlayer", "im", "harness_tick", "harness_tick_size", "thread_proc_bstask")

# (shim key, type, member path) -> resolved from the PDB and passed to the shim as VIBQA_PDB_RVAS keys.
# A dotted path walks into a nested UDT member (TESObjectREFR::data.Location).
OFFSET_SPECS: tuple[tuple[str, str, str], ...] = (
    ("off_im_mode", "InterfaceManager", "cMenuMode"),
    ("off_im_fade", "InterfaceManager", "bLockMenuModeForFade"),
    ("off_im_activate_ref", "InterfaceManager", "pActivateRef"),
    ("off_im_enter_stack", "InterfaceManager", "iEnterStack"),
    ("off_form_type", "TESForm", "cFormType"),
    ("off_form_id", "TESForm", "iFormID"),
    ("off_ref_base", "TESObjectREFR", "data.pObjectReference"),
    ("off_angle", "TESObjectREFR", "data.Angle"),
    ("off_pos", "TESObjectREFR", "data.Location"),
    ("off_cell", "TESObjectREFR", "pParentCell"),
    ("off_cell_flags", "TESObjectCELL", "cCellFlags"),
)

# The values the spec (section 3) recorded from three other EXE/PDB pairs; compared, never used.
SPEC_OFFSETS = {
    "off_im_mode": 0x10,
    "off_im_fade": 0x11,
    "off_im_activate_ref": 0x150,
    "off_im_enter_stack": 0x170,
}

# The shim's compiled-in defaults (PdbTelemetryConfig in vib_sdl2_shim.cpp); compared, never used.
SHIM_DEFAULT_OFFSETS = {
    "off_im_mode": 0x10,
    "off_form_type": 0x08,
    "off_form_id": 0x10,
    "off_ref_base": 0x30,
    "off_angle": 0x38,
    "off_pos": 0x44,
    "off_cell": 0x60,
    "off_cell_flags": 0x40,
}

REQUIRED_OFFSETS = tuple(k for k, _, _ in OFFSET_SPECS)

# Senses v2 (spec section 14.2): `nearby`, compass markers and health. A path part `^Name` steps into the
# base class `Name` (searched through the whole base tree); `@size` is the size of the type reached.
# The `hp` offsets replace the shim's compiled-in defaults with the build's own PDB values.
VITALS_OFFSET_SPECS: tuple[tuple[str, str, str], ...] = (
    ("off_actor_life", "Actor", "eLifeState"),
    ("off_pc_magic_mod", "PlayerCharacter", "MagicActorValueModifiers"),
    ("off_pc_script_mod", "PlayerCharacter", "ScriptActorValueModifiers"),
    ("off_pc_health_mod", "PlayerCharacter", "fHealthModifier"),
    ("off_pc_magicka_mod", "PlayerCharacter", "fMagickaModifier"),
    ("off_pc_fatigue_mod", "PlayerCharacter", "fFatigueModifier"),
    ("off_pc_game_mod", "PlayerCharacter", "GameActorValueModifiers"),
    ("off_npc_spell_pts", "TESNPC", "^TESActorBaseData.actorData.usSpellPoints"),
    ("off_npc_fatigue", "TESNPC", "^TESActorBaseData.actorData.usFatigue"),
    ("off_npc_health", "TESNPC", "^TESHealthForm.iHealth"),
    ("off_npc_attr", "TESNPC", "^TESAttributes.cAttribute"),
)
SENSES_OFFSET_SPECS: tuple[tuple[str, str, str], ...] = (
    *VITALS_OFFSET_SPECS,
    ("off_tes_grid", "TES", "pGridCellA"),
    ("off_grid_dim", "GridCellArray", "^GridArray.iDimension"),
    ("off_grid_cells", "GridCellArray", "pGridCellA"),
    ("size_grid_cell", "GridCell", "@size"),
    ("off_cell_refs", "TESObjectCELL", "listReferences"),
    ("off_form_flags", "TESForm", "iFormFlags"),
    ("off_pc_combat_list", "PlayerCharacter", "pPlayerCombatList"),
    ("off_pc_quest_targets", "PlayerCharacter", "listQuestTargets"),
    ("off_pc_active_quest", "PlayerCharacter", "pActiveQuest"),
    ("off_qt_target_ref", "TESQuestTarget", "m_pTargetRef"),
    ("off_qt_load_door", "TESQuestTarget", "m_pClosestLoadDoor"),
)
# Global data symbols for senses v2 (key -> PDB names tried in order). The GMSTs are
# SettingT<GameSettingCollection> globals whose float value is the first 4 bytes (Setting.h:62).
VITALS_MULTIPLIERS = {
    "fPCBaseHealthMult": ("fPCBaseHealthMult",),
    "fPCBaseMagickaMult": ("fPCBaseMagickaMult",),
}
SENSES_SYMBOLS = {"tes": ("tes",), **VITALS_MULTIPLIERS}


# Senses v3 (spec section 16): menu tiles and cursor, body state (water, breath, weapon), quest stage and
# the watch list. `NiTList` / `NiTListItem` / `NiTArray` layouts are the same for every element type.
SENSES3_OFFSET_SPECS: tuple[tuple[str, str, str], ...] = (
    ("off_arr_base", "NiTArray<Tile *>", "m_pBase"),
    ("off_arr_max", "NiTArray<Tile *>", "m_usMaxSize"),
    ("off_im_cursor_real", "InterfaceManager", "sRealCursorPos"),
    ("off_tile_name", "Tile", "xName"),
    ("off_tile_traits", "Tile", "xTraits"),
    ("off_tile_children", "Tile", "xChildren"),
    ("off_list_head", "NiTListBase<DFALL<Tile *>,Tile *>", "m_pkHead"),
    ("off_item_next", "NiTListItem<Tile *>", "m_pkNext"),
    ("off_item_elem", "NiTListItem<Tile *>", "m_element"),
    ("off_tv_index", "Tile::Value", "iIndex"),
    ("off_tv_value", "Tile::Value", "fValue"),
    ("off_tv_string", "Tile::Value", "xString"),
    ("off_actor_in_water", "Actor", "bInWater"),
    ("off_actor_under_water", "Actor", "bHasEnteredUnderWater"),
    ("off_actor_process", "Actor", "^MobileObject.pCurrentProcess"),
    ("off_proc_move_mode", "HighProcess", "sMoveMode"),
    ("off_proc_breath", "HighProcess", "fBreathTimer"),
    ("off_proc_weapon_drawn", "HighProcess", "^MiddleHighProcess.bWeaponDrawn"),
    ("off_quest_stage", "TESQuest", "cCurrentStage"),
)
SENSES3_SYMBOLS: dict[str, tuple[str, ...]] = {
    "menu_list": ("Menu::xMenuList",),
    "item_count_fn": ("Script::GetItemCountConditionFunction",),
    "quest_stage_done_fn": ("TESQuest::IsStageDone",),
    "get_form": ("TESForm::GetFormByNumericID",),
    "av_cond_fn": ("Script::GetActorValueConditionFunction",),
    "base_av_cond_fn": ("Script::GetBaseActorValueConditionFunction",),
    "open_state_cond_fn": ("Script::GetOpenStateConditionFunction",),
}

# Optional, read-only view of the four wedges owned by the active persuasion menu.
PERSUASION_OFFSET_SPECS: tuple[tuple[str, str, str], ...] = (
    ("pers_tile_menu", "TileMenu", "pMenu"),
    ("pers_menu_root", "Menu", "pMenu"),
    ("pers_menu_class", "Menu", "iClass"),
    ("pers_menu_size", "PersuasionMenu", "@size"),
    ("pers_state", "PersuasionMenu", "ePersuasionState"),
    ("pers_disposition", "PersuasionMenu", "iNPCDisposition"),
    ("pers_disposition_tile", "PersuasionMenu", "pDispositionNumber"),
    ("pers_wedges", "PersuasionMenu", "Persuasion.Wedges"),
    ("pers_wedges_end", "PersuasionMenu", "Persuasion.Wedges.@size"),
    ("pers_wedge_size", "PersuasionMenu::Wedge", "@size"),
    ("pers_reaction", "PersuasionMenu::Wedge", "eReaction"),
    ("pers_action", "PersuasionMenu::Wedge", "ePersuade"),
    ("pers_size_pct", "PersuasionMenu::Wedge", "iPointPercentage"),
    ("pers_picked", "PersuasionMenu::Wedge", "bPicked"),
    ("pers_dimmer", "PersuasionMenu::Wedge", "pDimmer"),
)


# Read-only possessions are optional for older PDBs. Incomplete metadata is reported by the shim.
POSSESSIONS_OFFSET_SPECS: tuple[tuple[str, str, str], ...] = (
    ("pos_container", "TESNPC", "^TESContainer.objectList"),
    ("pos_spells", "TESNPC", "^TESSpellList.spellList"),
    ("pos_extra_head", "TESObjectREFR", "m_Extra.^BaseExtraList.pHead"),
    ("pos_selected", "PlayerCharacter", "pSelectedSpell"),
    ("pos_magic", "SpellItem", "^MagicItem"),
    ("pos_base_count", "ContainerObject", "i_count"),
    ("pos_base_form", "ContainerObject", "pObj"),
    ("pos_changes", "ExtraContainerChanges", "pChanges"),
    ("pos_change_list", "InventoryChanges", "pListofChanges"),
    ("pos_weight", "InventoryChanges", "fcontainerweight"),
    ("pos_delta", "ItemChange", "iNumber"),
    ("pos_change_form", "ItemChange", "pContainerObj"),
    ("pos_stack_list", "ItemChange", "pExtraObjectList"),
    ("pos_extra_type", "BSExtraData", "cEtype"),
    ("pos_extra_next", "BSExtraData", "pNext"),
    ("pos_list_next", "BSSimpleList<ItemChange *>", "m_pkNext"),
    ("pos_list_item", "BSSimpleList<ItemChange *>", "m_item"),
    ("pos_worn_flags", "ExtraDataList", "^BaseExtraList.iFlags"),
    ("pos_followers", "ExtraFollower", "pActorlist"),  # AI-511: who follows the player
    ("pos_controls_off", "PlayerCharacter", "bControlsDisabled"),  # AI-512: a scene holds the player
    ("ae_list", "PlayerCharacter", "pActiveEffectList"),
    ("ae_next", "BSSimpleList<ActiveEffect *>", "m_pkNext"),
    ("ae_item", "BSSimpleList<ActiveEffect *>", "m_item"),
    ("ae_elapsed", "ActiveEffect", "fElapsedSeconds"),
    ("ae_spell", "ActiveEffect", "pSpell"),
    ("ae_effect", "ActiveEffect", "pEffect"),
    ("ae_started", "ActiveEffect", "bStarted"),
    ("ae_finished", "ActiveEffect", "bFinished"),
    ("ae_done", "ActiveEffect", "bDone"),
    ("ae_magnitude", "ActiveEffect", "fMagnitude"),
    ("ae_duration", "ActiveEffect", "fDuration"),
    ("ae_type", "ActiveEffect", "eSpellType"),
    ("ae_source", "ActiveEffect", "pSource"),
    ("ae_code", "EffectItem", "data.iEffectID"),
)
VITALS_SYMBOLS = {"pos_base_av_fn": ("Actor::GetBaseActorValue",)}
POSSESSIONS_SYMBOLS: dict[str, tuple[str, ...]] = {
    "pos_default_spell": ("MagicSystem::pDefaultPlayerSpell",),
    "pos_capacity_fn": ("Actor::GetMaxEncumbrance",),
    "ae_form_id_fn": ("MagicItem::GetMagicItemFormID",),
}

# AI-294: an NPC's sit/sleep state (optional). The byte exists only in a middle-high or high process, so
# the shim compares the process vtable with these two before reading it.
SLEEP_OFFSET_SPECS: tuple[tuple[str, str, str], ...] = (
    ("off_proc_sit_sleep", "MiddleHighProcess", "cSitSleepState"),
    # AI-352: the actor's current action (ANIMATION_ACTION: 2-3 attack, 6 block, 7 recoil, 8 stagger), read
    # only from a HighProcess and only when VIBQA_OBS_EXT=1.
    ("off_proc_anim_action", "HighProcess", "sAnimAction"),
    # AI-352: a foe's combat package (the running package when it is a CombatController): whether it
    # sees its target (cached raycast, 0.1 s) and its strategy (1 melee weapon, 4 ranged magic, 7 flee...).
    ("off_proc_cur_package", "BaseProcess", "pCurrentPackage"),
    ("off_cc_target_los", "CombatController", "bTargetLineOfSight"),
    ("off_cc_strategy", "CombatController", "eCurrentStrategy"),
    # AI-364: whom it is after, whether it has a way to them (CombatController::CanReachTarget), and what it
    # is doing (4 advance, 5 withdraw, 6 take cover, 11 on station, 14 stand off...).
    ("off_cc_target_list", "CombatController", "pTargetList"),
    ("off_cc_can_reach", "CombatController", "bCanReachTarget"),
    ("off_cc_maneuver", "CombatController", "eManeuverState"),
    # AI-370: the centre and radius of what is drawn. A fallen body lies away from its reference's position.
    ("off_ref_3d", "TESObjectREFR", "m_spData3D"),
    ("off_av_bound", "NiAVObject", "m_kWorldBound"),
    # The RHI worker has shown every frame when the last one it executed is the last one handed over.
    ("off_ren_device", "NiDX9Renderer", "m_pkD3DDevice9"),
    ("off_vk_api_frame", "rhi::vk::VulkanDevice", "m_uiApiFrame"),
    ("off_vk_exec_frame", "rhi::vk::VulkanDevice", "m_aExecutedApiFrame"),
)
SLEEP_SYMBOLS: dict[str, tuple[str, ...]] = {
    "vt_mid_high_proc": ("MiddleHighProcess::`vftable'",),
    "vt_high_proc": ("HighProcess::`vftable'",),
    "vt_combat_ctrl": ("CombatController::`vftable'",),
    # AI-553: what the sneak eye shows, 0 lost, 1 unseen, 2 noticed, 3 seen. Kept only while she sneaks.
    "sneak_level": ("HUDReticle::iDetectionLevel",),
    "rt_busy": ("g_bRtBusy", "`anonymous namespace'::g_bRtBusy"),
    "rhi_renderer": ("BSShaderManager::pRenderer",),
    "vt_vk_device": ("rhi::vk::VulkanDevice::`vftable'",),
}

# Optional read-only runtime ground-truth fields for inventory stacks, physics, locks, teleports, and quests.
GROUND_TRUTH_OFFSET_SPECS: tuple[tuple[str, str, str], ...] = (
    ("gt_edl_phead", "ExtraDataList", "^BaseExtraList.pHead"),
    ("gt_ex_count", "ExtraCount", "iCount"),
    ("gt_ex_health", "ExtraHealth", "fHealth"),
    ("gt_ex_charge", "ExtraCharge", "fCharge"),
    ("gt_ex_soul", "ExtraSoul", "cSoul"),
    ("gt_ex_poison", "ExtraPoison", "pPoison"),
    ("gt_ex_lock", "ExtraLock", "pLock"),
    ("gt_lock_base_level", "REFR_LOCK", "cBaseLevel"),
    ("gt_lock_key", "REFR_LOCK", "pKey"),
    ("gt_lock_flags", "REFR_LOCK", "cFlags"),
    ("gt_ex_teleport", "ExtraTeleport", "pTeleportData"),
    ("gt_tp_linked_door", "DoorTeleportData", "pLinkedDoor"),
    ("gt_tp_pos", "DoorTeleportData", "position"),
    ("gt_proc_char_ctrl", "MiddleHighProcess", "spCharController.m_pObject"),
    ("gt_cc_ctx_state", "bhkCharacterController", "^hkCharacterContext.m_currentState"),
    ("gt_cc_surf_state", "bhkCharacterController", "^hkSurfaceInfo.m_supportedState"),
    ("gt_cc_surf_norm", "bhkCharacterController", "^hkSurfaceInfo.m_surfaceNormal"),
    ("gt_cc_fall_time", "bhkCharacterController", "fFallTime"),
    ("gt_dh_quests", "TESDataHandler", "listQuests"),
    ("gt_quest_flags", "TESQuest", "data.ucFlags"),
    ("gt_quest_stages", "TESQuest", "m_listStages"),
    ("gt_qstage_idx", "TESQuestStage", "m_Data.ucIndex"),
    ("gt_qstage_done", "TESQuestStage", "m_Data.bIsDone"),
)
GROUND_TRUTH_SYMBOLS: dict[str, tuple[str, ...]] = {
    "gt_data_handler": ("pDataHandler", "TESDataHandler::pDataHandler"),
    "gt_lock_get_level_fn": ("REFR_LOCK::GetLevel",),
    "gt_lock_is_locked_fn": ("REFR_LOCK::IsLocked",),
}


class SymbolCheckError(RuntimeError):
    """Preflight refused to start; `reason` is a short machine-readable tag."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


@dataclass(slots=True)
class DebugIdentity:
    guid: str
    age: int
    pdb_name: str = ""

    def key(self) -> str:
        return f"{self.guid}:{self.age}"


@dataclass(slots=True)
class SymbolManifest:
    exe_path: str
    exe_sha256: str
    pdb_path: str
    pdb_sha256: str
    exe_identity: dict[str, Any]
    pdb_identity: dict[str, Any]
    rvas: dict[str, int]
    offsets: dict[str, int]
    offset_checks: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "exe_path": self.exe_path,
            "exe_sha256": self.exe_sha256,
            "pdb_path": self.pdb_path,
            "pdb_sha256": self.pdb_sha256,
            "exe_identity": self.exe_identity,
            "pdb_identity": self.pdb_identity,
            "rvas": {k: hex(v) for k, v in sorted(self.rvas.items())},
            "offsets": {k: hex(v) for k, v in sorted(self.offsets.items())},
            "offset_checks": self.offset_checks,
        }

    def shim_rvas(self) -> dict[str, int]:
        """Everything the shim needs in VIBQA_PDB_RVAS: RVAs (with thread procs) and PDB offsets."""
        return {**self.rvas, **self.offsets}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_exe_codeview(exe_path: Path) -> DebugIdentity | None:
    """The RSDS CodeView record of a PE32+ image: PDB GUID, age and name. None when absent."""
    data = Path(exe_path).read_bytes()
    if data[:2] != b"MZ" or len(data) < 0x40:
        return None
    (pe_off,) = struct.unpack_from("<I", data, 0x3C)
    if data[pe_off : pe_off + 4] != b"PE\0\0":
        return None
    coff = pe_off + 4
    n_sections = struct.unpack_from("<H", data, coff + 2)[0]
    opt_size = struct.unpack_from("<H", data, coff + 16)[0]
    opt = coff + 20
    magic = struct.unpack_from("<H", data, opt)[0]
    if magic == 0x20B:
        dd_off = opt + 112
    elif magic == 0x10B:
        dd_off = opt + 96
    else:
        return None
    dbg_rva, dbg_size = struct.unpack_from("<II", data, dd_off + 6 * 8)
    if not dbg_rva or not dbg_size:
        return None
    sec = opt + opt_size

    def rva_to_off(rva: int) -> int | None:
        for i in range(n_sections):
            s = sec + i * 40
            vsize, vaddr, rsize, raddr = struct.unpack_from("<IIII", data, s + 8)
            if vaddr <= rva < vaddr + max(vsize, rsize):
                return raddr + (rva - vaddr)
        return None

    base = rva_to_off(dbg_rva)
    if base is None:
        return None
    for i in range(dbg_size // 28):
        ent = base + i * 28
        _ch, _ts, _maj, _min, typ, size, _addr, ptr = struct.unpack_from("<IIHHIIII", data, ent)
        if typ != 2 or size < 24:  # IMAGE_DEBUG_TYPE_CODEVIEW
            continue
        rec = data[ptr : ptr + size]
        if rec[:4] != b"RSDS":
            continue
        guid = str(uuid.UUID(bytes_le=bytes(rec[4:20]))).upper()
        (age,) = struct.unpack_from("<I", rec, 20)
        name = rec[24:].split(b"\0", 1)[0].decode("latin-1", errors="replace")
        return DebugIdentity(guid=guid, age=int(age), pdb_name=name)
    return None


_MSF_MAGIC = b"Microsoft C/C++ MSF 7.00\r\n\x1aDS\0\0\0"


def read_pdb_identity(pdb_path: Path) -> DebugIdentity | None:
    """GUID and age from a PDB 7.0 (MSF) file's PDB info stream (stream 1). None when unreadable.

    The age in the info stream is the one the linker writes into the EXE's RSDS record.
    """
    with Path(pdb_path).open("rb") as fh:
        head = fh.read(56)
        if len(head) < 56 or head[:32] != _MSF_MAGIC:
            return None
        block_size, _fpm, _n_blocks, dir_bytes, _unk, map_addr = struct.unpack_from("<6I", head, 32)
        if block_size not in (512, 1024, 2048, 4096) or dir_bytes <= 0:
            return None

        def read_block(idx: int) -> bytes:
            fh.seek(idx * block_size)
            return fh.read(block_size)

        n_dir_blocks = (dir_bytes + block_size - 1) // block_size
        map_block = read_block(map_addr)
        dir_block_ids = struct.unpack_from(f"<{n_dir_blocks}I", map_block, 0)
        directory = b"".join(read_block(b) for b in dir_block_ids)[:dir_bytes]
        (n_streams,) = struct.unpack_from("<I", directory, 0)
        if n_streams < 2:
            return None
        sizes = struct.unpack_from(f"<{n_streams}I", directory, 4)
        pos = 4 + 4 * n_streams
        blocks_of: list[tuple[int, ...]] = []
        for sz in sizes:
            n = 0 if sz == 0xFFFFFFFF else (sz + block_size - 1) // block_size
            blocks_of.append(struct.unpack_from(f"<{n}I", directory, pos))
            pos += 4 * n
        info = b"".join(read_block(b) for b in blocks_of[1])[: sizes[1]]
        if len(info) < 28:
            return None
        _ver, _sig, age = struct.unpack_from("<III", info, 0)
        guid = str(uuid.UUID(bytes_le=bytes(info[12:28]))).upper()
        return DebugIdentity(guid=guid, age=int(age))


def find_pdb(exe_path: Path) -> Path | None:
    """The PDB the existing resolver would use (sibling `<stem>.pdb`, else `Oblivion.pdb`)."""
    exe_p = Path(exe_path)
    cands = [exe_p.with_suffix(".pdb")]
    if exe_p.stem.lower() != "oblivion":
        cands.append(exe_p.parent / "Oblivion.pdb")
    return next((p for p in cands if p.is_file()), None)


# ---- dbghelp type info (struct member offsets) ----

_TI_GET_SYMNAME = 1
_TI_GET_TYPE = 3
_TI_GET_TYPEID = 4
_TI_FINDCHILDREN = 7
_TI_GET_OFFSET = 10
_TI_GET_CHILDRENCOUNT = 13
_SYMTAG_DATA = 7
_SYMTAG_BASECLASS = 18
_TI_GET_LENGTH = 2
_TI_GET_SYMTAG = 0

_DBGHELP_LOCK = threading.Lock()
_DBGHELP_SEQ = 0x5A17_0000


def resolve_member_offsets(pdb_path: Path, specs: tuple[tuple[str, str, str], ...]) -> dict[str, int]:
    """Member offsets (bytes from the start of the UDT) for each (key, type, dotted member path).

    Missing types or members are left out of the result; callers decide what is required.
    """
    if os.name != "nt":
        return {}
    from ctypes import wintypes

    dbghelp = ctypes.WinDLL("dbghelp")
    kernel32 = ctypes.WinDLL("kernel32")

    class _SymInfoW(ctypes.Structure):
        _fields_ = [
            ("SizeOfStruct", wintypes.ULONG),
            ("TypeIndex", wintypes.ULONG),
            ("Reserved", ctypes.c_uint64 * 2),
            ("Index", wintypes.ULONG),
            ("Size", wintypes.ULONG),
            ("ModBase", ctypes.c_uint64),
            ("Flags", wintypes.ULONG),
            ("Value", ctypes.c_uint64),
            ("Address", ctypes.c_uint64),
            ("Register", wintypes.ULONG),
            ("Scope", wintypes.ULONG),
            ("Tag", wintypes.ULONG),
            ("NameLen", wintypes.ULONG),
            ("MaxNameLen", wintypes.ULONG),
            ("Name", ctypes.c_wchar * 1024),
        ]

    header_size = _SymInfoW.Name.offset + ctypes.sizeof(ctypes.c_wchar)
    dbghelp.SymInitializeW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.BOOL]
    dbghelp.SymInitializeW.restype = wintypes.BOOL
    dbghelp.SymLoadModuleExW.argtypes = [
        wintypes.HANDLE,
        wintypes.HANDLE,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        ctypes.c_uint64,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    dbghelp.SymLoadModuleExW.restype = ctypes.c_uint64
    dbghelp.SymGetTypeFromNameW.argtypes = [
        wintypes.HANDLE,
        ctypes.c_uint64,
        wintypes.LPCWSTR,
        ctypes.POINTER(_SymInfoW),
    ]
    dbghelp.SymGetTypeFromNameW.restype = wintypes.BOOL
    dbghelp.SymGetTypeInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.c_uint64,
        wintypes.ULONG,
        ctypes.c_int,
        ctypes.c_void_p,
    ]
    dbghelp.SymGetTypeInfo.restype = wintypes.BOOL
    dbghelp.SymCleanup.argtypes = [wintypes.HANDLE]
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]

    global _DBGHELP_SEQ
    out: dict[str, int] = {}
    with _DBGHELP_LOCK:
        _DBGHELP_SEQ += 1
        h = wintypes.HANDLE(_DBGHELP_SEQ)
        if not dbghelp.SymInitializeW(h, str(Path(pdb_path).parent), False):
            return {}
        try:
            base = int(dbghelp.SymLoadModuleExW(h, None, str(pdb_path), None, 0x140000000, 0, None, 0))
            if not base:
                return {}

            def info_ulong(type_id: int, what: int) -> int | None:
                v = wintypes.DWORD(0)
                if dbghelp.SymGetTypeInfo(h, base, type_id, what, ctypes.byref(v)):
                    return int(v.value)
                return None

            def name_of(type_id: int) -> str | None:
                p = ctypes.c_void_p(0)
                if not dbghelp.SymGetTypeInfo(h, base, type_id, _TI_GET_SYMNAME, ctypes.byref(p)) or not p:
                    return None
                try:
                    return ctypes.wstring_at(p.value)
                finally:
                    kernel32.LocalFree(p)

            def children(type_id: int) -> list[int]:
                n = info_ulong(type_id, _TI_GET_CHILDRENCOUNT) or 0
                if n <= 0:
                    return []

                class _Find(ctypes.Structure):
                    _fields_ = [
                        ("Count", wintypes.ULONG),
                        ("Start", wintypes.ULONG),
                        ("ChildId", wintypes.ULONG * n),
                    ]

                fp = _Find(Count=n, Start=0)
                if not dbghelp.SymGetTypeInfo(h, base, type_id, _TI_FINDCHILDREN, ctypes.byref(fp)):
                    return []
                return [int(x) for x in fp.ChildId]

            def base_class(type_id: int, name: str, depth: int = 0) -> tuple[int, int] | None:
                if depth > 12:
                    return None
                for c in children(type_id):
                    if info_ulong(c, _TI_GET_SYMTAG) != _SYMTAG_BASECLASS:
                        continue
                    off = info_ulong(c, _TI_GET_OFFSET) or 0
                    typ = info_ulong(c, _TI_GET_TYPEID)
                    if typ is None:
                        continue
                    if name_of(typ) == name:
                        return off, typ
                    deeper = base_class(typ, name, depth + 1)
                    if deeper is not None:
                        return off + deeper[0], deeper[1]
                return None

            def type_size(type_id: int) -> int | None:
                v = ctypes.c_uint64(0)
                if dbghelp.SymGetTypeInfo(h, base, type_id, _TI_GET_LENGTH, ctypes.byref(v)):
                    return int(v.value)
                return None

            def member(type_id: int, name: str) -> tuple[int, int] | None:
                if name.startswith("^"):
                    return base_class(type_id, name[1:])
                for c in children(type_id):
                    if info_ulong(c, _TI_GET_SYMTAG) != _SYMTAG_DATA or name_of(c) != name:
                        continue
                    off = info_ulong(c, _TI_GET_OFFSET)
                    typ = info_ulong(c, _TI_GET_TYPEID)
                    if off is None:
                        return None
                    return off, (typ if typ is not None else 0)
                return None

            type_ids: dict[str, int | None] = {}
            for key, tname, path in specs:
                if tname not in type_ids:
                    si = _SymInfoW()
                    si.SizeOfStruct = header_size
                    si.MaxNameLen = 1024
                    type_ids[tname] = (
                        int(si.TypeIndex)
                        if dbghelp.SymGetTypeFromNameW(h, base, tname, ctypes.byref(si))
                        else None
                    )
                tid = type_ids[tname]
                if tid is None:
                    continue
                total = 0
                cur = tid
                ok = True
                for part in path.split("."):
                    if part == "@size":
                        sz = type_size(cur)
                        if sz is None:
                            ok = False
                            break
                        total += sz
                        continue
                    hit = member(cur, part)
                    if hit is None:
                        ok = False
                        break
                    total += hit[0]
                    cur = hit[1]
                if ok:
                    out[key] = total
        finally:
            dbghelp.SymCleanup(h)
    return out


def resolve_symbol_rvas(pdb_path: Path, specs: dict[str, tuple[str, ...]]) -> dict[str, int]:
    """RVAs of global symbols (key -> names tried in order) from the PDB; missing ones are left out."""
    if os.name != "nt":
        return {}
    from ctypes import wintypes

    dbghelp = ctypes.WinDLL("dbghelp")

    class _SymInfoW(ctypes.Structure):
        _fields_ = [
            ("SizeOfStruct", wintypes.ULONG),
            ("TypeIndex", wintypes.ULONG),
            ("Reserved", ctypes.c_uint64 * 2),
            ("Index", wintypes.ULONG),
            ("Size", wintypes.ULONG),
            ("ModBase", ctypes.c_uint64),
            ("Flags", wintypes.ULONG),
            ("Value", ctypes.c_uint64),
            ("Address", ctypes.c_uint64),
            ("Register", wintypes.ULONG),
            ("Scope", wintypes.ULONG),
            ("Tag", wintypes.ULONG),
            ("NameLen", wintypes.ULONG),
            ("MaxNameLen", wintypes.ULONG),
            ("Name", ctypes.c_wchar * 1024),
        ]

    header_size = _SymInfoW.Name.offset + ctypes.sizeof(ctypes.c_wchar)
    dbghelp.SymInitializeW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.BOOL]
    dbghelp.SymInitializeW.restype = wintypes.BOOL
    dbghelp.SymLoadModuleExW.argtypes = [
        wintypes.HANDLE,
        wintypes.HANDLE,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        ctypes.c_uint64,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    dbghelp.SymLoadModuleExW.restype = ctypes.c_uint64
    dbghelp.SymFromNameW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, ctypes.POINTER(_SymInfoW)]
    dbghelp.SymFromNameW.restype = wintypes.BOOL
    dbghelp.SymCleanup.argtypes = [wintypes.HANDLE]

    global _DBGHELP_SEQ
    out: dict[str, int] = {}
    with _DBGHELP_LOCK:
        _DBGHELP_SEQ += 1
        h = wintypes.HANDLE(_DBGHELP_SEQ)
        if not dbghelp.SymInitializeW(h, str(Path(pdb_path).parent), False):
            return {}
        try:
            base = int(dbghelp.SymLoadModuleExW(h, None, str(pdb_path), None, 0x140000000, 0, None, 0))
            if not base:
                return {}
            for key, names in specs.items():
                for name in names:
                    si = _SymInfoW()
                    si.SizeOfStruct = header_size
                    si.MaxNameLen = 1024
                    if dbghelp.SymFromNameW(h, name, ctypes.byref(si)) and int(si.Address) > base:
                        out[key] = int(si.Address) - base
                        break
        finally:
            dbghelp.SymCleanup(h)
    return out


def check_symbols(exe_path: Path, *, pdb_path: Path | None = None, senses: int = 1) -> SymbolManifest:
    """Refuse (SymbolCheckError) unless a PDB matching the EXE supplies every required value."""
    exe_p = Path(exe_path)
    if not exe_p.is_file():
        raise SymbolCheckError("exe_missing", str(exe_p))
    exe_id = read_exe_codeview(exe_p)
    if exe_id is None:
        raise SymbolCheckError("exe_no_codeview", f"{exe_p} has no RSDS CodeView record")
    pdb_p = Path(pdb_path) if pdb_path is not None else find_pdb(exe_p)
    if pdb_p is None or not pdb_p.is_file():
        raise SymbolCheckError("pdb_missing", f"no PDB next to {exe_p}")
    pdb_id = read_pdb_identity(pdb_p)
    if pdb_id is None:
        raise SymbolCheckError("pdb_unreadable", f"{pdb_p} is not a readable PDB 7.0 file")
    if pdb_id.guid != exe_id.guid or pdb_id.age != exe_id.age:
        raise SymbolCheckError(
            "pdb_mismatch",
            f"{pdb_p} is {pdb_id.key()} but {exe_p.name} expects {exe_id.key()}",
        )
    if pdb_path is not None and find_pdb(exe_p) != pdb_p:
        # The RVA resolver only reads the sibling PDB; an explicit other path cannot be used for RVAs.
        raise SymbolCheckError("pdb_not_sibling", f"{pdb_p} is not the PDB next to {exe_p}")
    rvas = _resolve_pdb_rvas_for_exe(exe_p)
    missing = [k for k in REQUIRED_RVAS if k not in rvas]
    if missing:
        raise SymbolCheckError("symbol_missing", f"PDB lacks {missing}")
    offsets = resolve_member_offsets(pdb_p, OFFSET_SPECS)
    missing_off = [k for k in REQUIRED_OFFSETS if k not in offsets]
    if missing_off:
        raise SymbolCheckError("offset_missing", f"PDB type info lacks {missing_off}")
    if senses == 1:
        # The spectator HUD is independent of the driver's senses. Keep its symbols optional.
        offsets.update(resolve_member_offsets(pdb_p, VITALS_OFFSET_SPECS))
        rvas.update(resolve_symbol_rvas(pdb_p, {**VITALS_MULTIPLIERS, **VITALS_SYMBOLS}))
    if senses >= 2:
        off_specs = SENSES_OFFSET_SPECS + (SENSES3_OFFSET_SPECS if senses >= 3 else ())
        sym_specs = {**SENSES_SYMBOLS, **(SENSES3_SYMBOLS if senses >= 3 else {})}
        optional_off = (
            (
                *POSSESSIONS_OFFSET_SPECS,
                *PERSUASION_OFFSET_SPECS,
                ("off_im_reticle", "InterfaceManager", "pTargetReticle"),
                *SLEEP_OFFSET_SPECS,
                *GROUND_TRUTH_OFFSET_SPECS,
            )
            if senses >= 3 else ()
        )
        extra_off = resolve_member_offsets(pdb_p, off_specs + optional_off)
        missing_off = [k for k, _, _ in off_specs if k not in extra_off]
        optional_symbols = (
            {**POSSESSIONS_SYMBOLS, **SLEEP_SYMBOLS, **GROUND_TRUTH_SYMBOLS}
            if senses >= 3 else {}
        )
        extra_rva = resolve_symbol_rvas(pdb_p, {**sym_specs, **optional_symbols, **VITALS_SYMBOLS})
        missing_rva = [k for k in sym_specs if k not in extra_rva]
        if missing_off or missing_rva:
            raise SymbolCheckError("senses_symbol_missing", f"PDB lacks {missing_off + missing_rva}")
        persuasion_keys = {key for key, _, _ in PERSUASION_OFFSET_SPECS}
        if not persuasion_keys <= extra_off.keys() or (
            extra_off["pers_wedges_end"] - extra_off["pers_wedges"] != 4 * extra_off["pers_wedge_size"]
        ):
            extra_off = {key: val for key, val in extra_off.items() if key not in persuasion_keys}
        offsets = {**offsets, **extra_off}
        rvas = {**rvas, **extra_rva}
    checks: dict[str, Any] = {}
    for k, v in SPEC_OFFSETS.items():
        checks[k] = {"pdb": hex(offsets[k]), "spec": hex(v), "match": offsets[k] == v}
    for k, v in SHIM_DEFAULT_OFFSETS.items():
        checks.setdefault(k, {"pdb": hex(offsets[k])})
        checks[k]["shim_default"] = hex(v)
        checks[k]["shim_default_match"] = offsets[k] == v
    return SymbolManifest(
        exe_path=str(exe_p),
        exe_sha256=_sha256(exe_p),
        pdb_path=str(pdb_p),
        pdb_sha256=_sha256(pdb_p),
        exe_identity={"guid": exe_id.guid, "age": exe_id.age, "pdb_name": exe_id.pdb_name},
        pdb_identity={"guid": pdb_id.guid, "age": pdb_id.age},
        rvas=rvas,
        offsets=offsets,
        offset_checks=checks,
    )
