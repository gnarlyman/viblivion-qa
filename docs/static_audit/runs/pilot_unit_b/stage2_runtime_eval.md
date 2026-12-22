# Stage-2 Report: `runtime_eval` (`AU-1D-1`)

## Part 1: Disposition Summary (`stage2_decisions.json`)

```json
{
  "cluster_id": "runtime_eval",
  "audit_unit_id": "AU-1D-1",
  "killed_leads": [
    {
      "lead_id": "AU-1D-1-L14",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "InternalFunctionCaller::SetArgs has only 1 internal caller (src/OBSE/Commands_TextInput.cpp:674, integer keyCode) and PluginAPI::CallFunctionScript has 0 internal callers."
    },
    {
      "lead_id": "AU-1D-1-L15",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "OBSEHooks::SoulTrap has only 1 caller (src/Oblivion/Magic/SoulTrapEffect.cpp:126), gated on SetBestSoulGem() returning true after unconditionally invoking OBSEHooks::SoulGemFilled."
    }
  ],
  "survived_packets": [
    "PKT-runtime_eval-01",
    "PKT-runtime_eval-02",
    "PKT-runtime_eval-03",
    "PKT-runtime_eval-04",
    "PKT-runtime_eval-05",
    "PKT-runtime_eval-06"
  ],
  "deferred_leads": []
}
```

## Part 2: Surviving Packet Index
- `PKT-runtime_eval-01` (`AU-1D-1-L06`, `NONE`): `ExpressionEvaluator::ExtractArgs` & `ExpressionParser::ParseArgs` overflow `m_args[20]` / `m_argTypes[20]` (format-string commands have 21..26 params).
- `PKT-runtime_eval-02` (`AU-1D-1-L07`, `NONE`): `ExpressionEvaluator::ConvertDefaultArg` unbounded `strcpy(out, str)` into fixed stack buffers (`char varName[256]`).
- `PKT-runtime_eval-03` (`AU-1D-1-L09`, `NONE`): `InventoryReference::RemoveFromContainer` / `MoveToDestContainerEntry` / `~InventoryReference` UAF & null deref (deduplicated vs `S-2`).
- `PKT-runtime_eval-04` (`AU-1D-1-L05`, `NONE`): `EventManager::Tick` infinite loop, `.end()` erase crash, and `kFlag_InUse` leak.
- `PKT-runtime_eval-05` (`AU-1D-1-L10`, `NONE`): `HandleEventForCallingObject` / `OBSEHooks::GameEvent` unlocked `s_eventInfos` reads racing `SetHandler` & unlocked `RegisterEventNative`.
- `PKT-runtime_eval-06` (`AU-1D-1-L13`, `NONE`): `ExpressionEvaluator::Evaluate` null `curToken->Type()` deref & `ExtractFormatStringArgs` off-by-one `NumArgs() < fmtStringPos`.
