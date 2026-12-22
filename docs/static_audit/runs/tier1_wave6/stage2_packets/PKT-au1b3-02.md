## EVIDENCE_PACKET: PKT-au1b3-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b3-02`
- **Merged Stage-1 Leads:** `["AU-1B-3-L02"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectCELL.cpp:6447-6515` (`TESObjectCELL::LoadDistant3DFromExternalFile`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` *(PR `new-coke/viblivion#71` replaces `LoadDistant3DFromExternalFile`'s body with `PluginAssetID::ReadDistantCell(apFile, output)` populating `DISTANT_LOD_DATA::DataMap`, whose `DISTANT_3D_DATA` struct still uses 16-bit `NiTArray<float>` and leaves `LoadDistant3DFromTESFile` untouched in the `#71` diff)*

### Block 2: Defect Claim & Violated Engine Invariant
Heap buffer allocations sized from external `.lod` file counts must match the byte count subsequently passed to `BinaryRead` without integer truncation or multiplication overflow. `DISTANT_3D_DATA::Locations`, `Rotations`, and `Colors` are `NiTArray<float>`, whose `SetSize(unsigned int uiMaxSize)` truncates `uiMaxSize` to a 16-bit `unsigned short m_usMaxSize` before executing `new float[m_usMaxSize]`. `TESObjectCELL::LoadDistant3DFromExternalFile` reads an unchecked 32-bit `UInt32 icount` from `.lod`, passes `icount * 3` to `Locations.SetSize` / `Rotations.SetSize`, and then calls `apFile->BinaryRead(..., icount * 3 * 4, ...)` — causing a massive heap buffer overflow for any `.lod` entry with `icount >= 21,846` (and `UInt32` byte-count / `Seek` wraparound at `icount >= 0x15555556` / `0x0924924A`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. `src/TESShared/DistantLODLoader.h:22-34` (`DISTANT_3D_DATA` uses 16-bit `NiTArray<float>`):
```cpp
struct DISTANT_3D_DATA
{
    // FUNCTION PC1.2.1 0x004CC7C0 XB1.2.1 0x8220FEE0 PC1.2 0x004CC7E0 PC1.1 0x004C5070 PC1.0 0x004C5110 XB1.0 ?.
    DISTANT_3D_DATA();
    // Name src: OR PDB.
    // FUNCTION PC1.2.1 INLINEE XB1.2.1 ? PC1.2 INLINEE PC1.1 INLINEE PC1.0 INLINEE XB1.0 ?.
    ~DISTANT_3D_DATA();

    NiTArray<float> Rotations;        // 00. Name src: OR PDB
    NiTArray<float> Locations;        // 10. Name src: OR PDB
    NiTArray<float> Colors;        // 20. Name src: OR PDB
    UInt32 iCount;                 // 30 entries per table. Name src: OR PDB
};
```

2. `src/Gamebryo2.0/CORELIBS/NiMain/NiTArray.h:67-72` & `src/Gamebryo2.0/CORELIBS/NiMain/NiTArrayImpl.h:37-69` (`m_usMaxSize` 16-bit truncation + explicit instantiation at `src/TESShared/TESObjectCELL.cpp:6934`):
```cpp
    T* m_pBase;                         // 04. Name src: Gamebryo 1.2.2.6
    unsigned short m_usMaxSize;         // 08. Name src: Gamebryo 2.3.0.1
    unsigned short m_usSize;            // 0A. Name src: Gamebryo 2.3.0.1
    unsigned short m_usESize;           // 0C. Name src: Gamebryo 2.3.0.1
    unsigned short m_usGrowBy;       // 0E. Name src: FNV PDB
```
```cpp
template <class T>
void NiTArray<T>::SetSize(unsigned int uiMaxSize)
{
    if (uiMaxSize == m_usMaxSize)
        return;
    unsigned short i;
    if (uiMaxSize < m_usSize)
    {
        for (i = static_cast<unsigned short>(uiMaxSize); i < m_usSize; i++)
        {
            if (m_pBase[i] != T(0))
            {
                m_pBase[i] = T(0);
                m_usESize--;
            }
        }
        m_usSize = static_cast<unsigned short>(uiMaxSize);
    }
    T* pSaveBase = m_pBase;
    m_usMaxSize = static_cast<unsigned short>(uiMaxSize);
    if (uiMaxSize > 0)
    {
        m_pBase = new T[m_usMaxSize];
        for (i = 0; i < m_usSize; i++)
            m_pBase[i] = pSaveBase[i];
        for (i = m_usSize; i < m_usMaxSize; i++)
            m_pBase[i] = T(0);
    }
    else
    {
        m_pBase = 0;
    }
    delete[] pSaveBase;
}
```
```cpp
// src/TESShared/TESObjectCELL.cpp:6934
template void NiTArray<float>::SetSize(unsigned int size);
```

3. `src/TESShared/TESObjectCELL.cpp:6447-6515` (`LoadDistant3DFromExternalFile` — truncated `SetSize` followed by full `BinaryRead` heap overflow):
```cpp
bool TESObjectCELL::LoadDistant3DFromExternalFile(BSFile* apFile, NiTPointerMap<TESBoundObject*, DISTANT_3D_DATA*>* apDataMap, GridDistant::LoadType aiWhatToLoad)
{
	bool bretval = false;
	if (apDataMap && apFile)
	{
		apFile->Open(false, false);
		bool bGood = apFile->m_bGood;
		if (bGood)
		{
			bool bfailed = false;
			UInt32 itotalcount = 0;
			if (apFile->NiBinaryStream::Read(&itotalcount, 4) != 4)
				bfailed = true;
			UInt32 iread = 0;
			{
				for (; !bfailed && iread < itotalcount; iread++)
				{
					UInt32 iformID = 0;
					TESBoundObject* pbaseobject = 0;
					if (apFile->NiBinaryStream::Read(&iformID, 4) != 4 || !iformID
						|| !(pbaseobject = dynamic_cast<TESBoundObject*>(TESForm::GetFormByNumericID(iformID))))
						bfailed = true;
					UInt32 icount = 0;
					if (apFile->NiBinaryStream::Read(&icount, 4) != 4)
						bfailed = true;
					bool bWanted;
					if ((pbaseobject ? pbaseobject->GetFormType() : NO_FORM) == TREE_ID)
						bWanted = aiWhatToLoad == GridDistant::LOAD_BOTH || aiWhatToLoad == GridDistant::LOAD_TREES;
					else
						bWanted = aiWhatToLoad == GridDistant::LOAD_BOTH || aiWhatToLoad == GridDistant::LOAD_OBJECTS;
					if (bWanted && pbaseobject)
					{
						if (icount)
						{
							DISTANT_3D_DATA* pdistantdata = new DISTANT_3D_DATA;
							pdistantdata->iCount = icount;
							pdistantdata->Locations.SetSize(icount * 3);
							pdistantdata->Rotations.SetSize(icount * 3);
							pdistantdata->Colors.SetSize(icount);
							apDataMap->SetAt(pbaseobject, pdistantdata);
							UInt32 uiSize0 = icount * 3 * 4;
							{
								UInt32 uiComponent = 1;
								if (apFile->BinaryRead(pdistantdata->Locations.m_pBase, uiSize0, &uiComponent, 1) != uiSize0)
									bfailed = true;
							}
							UInt32 uiSize1 = icount * 3 * 4;
							{
								UInt32 uiComponent = 1;
								if (apFile->BinaryRead(pdistantdata->Rotations.m_pBase, uiSize1, &uiComponent, 1) != uiSize1)
									bfailed = true;
							}
							UInt32 uiSize2 = icount * 4;
							{
								UInt32 uiComponent = 1;
								if (apFile->BinaryRead(pdistantdata->Colors.m_pBase, uiSize2, &uiComponent, 1) != uiSize2)
									bfailed = true;
							}
						}
					}
					else if (icount)
						apFile->Seek(icount * 28, NiFile::ms_iSeekCur);
				}
				if (!bfailed && itotalcount && iread == itotalcount)
					bretval = true;
			}
		}
		delete apFile;
	}
	return bretval;
}
```

4. `src/TESShared/TESWorldSpace.cpp:2499-2532` (reachable entry point from `DistantLODLoader`):
```cpp
void TESWorldSpace::LoadDistant3DForCell(SInt32 aiX, SInt32 aiY, NiTPointerMap<TESBoundObject*, DISTANT_3D_DATA*>* apDataMap, GridDistant::LoadType aiWhatToLoad, BSFile* apFile)
{
    TESWorldSpace* pWorld = this;
    if (!apDataMap)
        return;
    do
    {
        bool bsuccess = false;
        if (bExternalLODDataFiles.uValue.b)
            bsuccess = TESObjectCELL::LoadDistant3DFromExternalFile(apFile, apDataMap, aiWhatToLoad);
        else
        {
            UInt32 uiCount = pWorld->GetFileList()->ItemsInList();
            for (UInt32 i = 0; i < uiCount; i++)
            {
                TESFile* pfile = pWorld->GetFile(i)->GetThreadSafeFile();
                if (pfile && pWorld->FindCellInFile(pfile, aiX, aiY) && TESObjectCELL::LoadDistant3DFromTESFile(pfile, pWorld, aiX, aiY, apDataMap))
                    bsuccess = true;
            }
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `TESWorldSpace::LoadDistant3DForCell` (`TESWorldSpace.cpp:2514`) | `NO` | Invoked by `DistantLODLoader` for every distant exterior cell with a `DistantLOD\*.lod` file (enabled by default: `bExternalLODDataFiles`). |
| Allocator | `NiTArray<float>::SetSize` (`NiTArrayImpl.h:56-59`) | `NO` | Casts `uiMaxSize` to `unsigned short m_usMaxSize` before `new float[m_usMaxSize]`. |
| Overflow Sink | `TESObjectCELL::LoadDistant3DFromExternalFile` (`TESObjectCELL.cpp:6484-6504`) | `NO` | Allocates `(UInt16)(icount * 3)` floats but reads `icount * 3 * 4` bytes directly into `m_pBase`. Also `icount * 28` wraps in `Seek` at line 6509. |
| Sibling Sink | `TESObjectCELL::LoadDistant3DFromTESFile` (`TESObjectCELL.cpp:6609-6616`) | `NO` | Calls `Locations.Add(...)` 3x per ref on the same 16-bit `NiTArray<float>`, wrapping `m_usSize`/`m_usMaxSize` at `icount == 21,846`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A mod or LOD generator (e.g., TES4LODGen / crafted test `.lod`) provides `Data\DistantLOD\Tamriel_<x>_<y>.lod` with `itotalcount = 1`, a valid `TREE` or `STAT` `iformID`, and `icount = 21846` (`0x5556`) followed by `21846 * 28 = 611,688` bytes of float data.
- **T1:** Player loads into Tamriel exterior; `DistantLODLoader` opens the `.lod` file and calls `TESWorldSpace::LoadDistant3DForCell` -> `TESObjectCELL::LoadDistant3DFromExternalFile` (`TESObjectCELL.cpp:6447`).
- **T2:** Line 6484 calls `pdistantdata->Locations.SetSize(21846 * 3)` (`uiMaxSize = 65538`). Inside `NiTArray<float>::SetSize` (`NiTArrayImpl.h:56-59`), `m_usMaxSize = (unsigned short)65538 = 2`, allocating `new float[2]` (8 bytes).
- **T3:** Line 6488 computes `uiSize0 = 21846 * 3 * 4 = 262,152` bytes and calls `apFile->BinaryRead(pdistantdata->Locations.m_pBase, 262152, ...)`, writing **262,144 bytes past the end of the 8-byte heap allocation** -> immediate `0xC0000005` under `--guard-heap 1` (or catastrophic heap corruption).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectCELL::LoadDistant3DFromTESFile` (`TESObjectCELL.cpp:6546-6620`, reached when `bExternalLODDataFiles=0`) calls `Locations.Add` / `Rotations.Add` 3x per persistent ref on the same 16-bit `NiTArray<float>` (`DISTANT_3D_DATA`), wrapping at 21,846 instances.
- **Sink Call-Site Siblings:** `TESObjectCELL.cpp:6484-6504` is the sole external `.lod` reader on `main`; PR `#71` refactors `LoadDistant3DFromExternalFile` to call `PluginAssetID::ReadDistantCell`, but `DISTANT_3D_DATA` in `DistantLODLoader.h:30-32` still uses 16-bit `NiTArray<float>`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. Vanilla `Oblivion.esm` `.lod` files do not contain > 21,845 instances of a single base form in one cell, so triggering requires a heavy modded/LODGen `.lod` file or crafted `.lod` repro fixture (strictly in-scope under `PB-004` / `MOD_LIMITS`).
2. Because `PluginAssetID.cpp` from open PR `#71` is not in `var/audit_tree`, Stage-3 cannot tell whether `PluginAssetID::ReadDistantCell` clamps `icount <= 21845` before calling `SetSize`; however, on `main` (`81c0ecd`) the heap overflow is 100% present and deterministic, and `DISTANT_3D_DATA` remains 16-bit `NiTArray<float>` in `#71`.

---
