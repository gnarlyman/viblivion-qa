# Data Race on Function-Local Static Cache in `TESForm::GetFormTypeFromFormString`

- **Classification:** Game Issue — Multi-threaded concurrency data race (`PB-008` / `CONCURRENCY_LOCKFREE`)
- **Severity:** HIGH | **PR Relation:** NONE
- **Location:** `src/TESShared/TESForm.cpp:1537-1552` (`TESForm::GetFormTypeFromFormString`)

## Root Cause
`TESForm::GetFormTypeFromFormString` caches `(lasttype, ilastformstring)` in two unsynchronized, non-atomic function-local `static` variables and writes `lasttype` before `ilastformstring`. `IOManager` background cell streaming (`ExteriorCellLoaderTask::Run` -> `LoadCell` / `LoadVertices` / `LoadGrid`) calls this function concurrently with Main Thread `TESFile` readers (`TESTopicInfo::GetResponseText`, `TESQuestStage::GetLogEntry`, `TESDescription::GetDescription`). Even under sequential consistency on x86-64, a concurrent reader matching the old `ilastformstring` after `lasttype` is overwritten receives the wrong `ENUM_FORM_ID`, causing `TESObjectCELL::LoadTempDataFromFile` (`TESObjectCELL.cpp:5105-5107`) to prematurely abort loading cell children or `TESFile` (`TESFile.cpp:1362, 1420`) to corrupt `apForm->cFormType`.

## Standalone Reproduction (`Oblivion64.exe`)
1. Run `Oblivion64.exe` (instrumented with TSan or postcondition check `formEnumString[ret].iFormString == aiFormString`) from any save or new game and run `coc WeynonPrioryExterior` + `player.setav speed 255`.
2. Move rapidly across exterior cell borders at uncapped FPS while opening Quest Log / Inventory descriptions.
3. Observe concurrent unsynchronized read/write race on `lasttype` and `ilastformstring`.

- **Audit Unit / Packet:** `AU-1B-4-2` / `PKT-w71b42-03` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
