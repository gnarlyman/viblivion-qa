# S-212: OBSE `IFileStream` calls `CloseHandle(INVALID_HANDLE_VALUE)` on vanilla saves and ignores `ReadBuf`/`WriteBuf` I/O failures

| Field | Value |
|---|---|
| **ID** | `S-212` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`OBSE_RUNTIME`, `SAVELOAD_SYMMETRY`, `BUFFER_ARITHMETIC`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
On `origin/main`, `IFileStream::Open` and `IFileStream::Create` (`src/OBSE/common/IFileStream.cpp:27-68`) store Win32 `CreateFile`'s `INVALID_HANDLE_VALUE` (`(HANDLE)-1`) directly in `theFile`, while `IFileStream::Close` (`lines 71-78`) tests `if (theFile)` (true for `-1`) and calls `CloseHandle(INVALID_HANDLE_VALUE)` on every vanilla `.ess` load without an `.obse` co-save. In addition, `IFileStream::ReadBuf` and `IFileStream::WriteBuf` (`lines 80-103`) declare uninitialized `DWORD bytesRead` / `bytesWritten` and ignore `ReadFile` / `WriteFile` failures and short transfers (`bytes != inLength`). Open PR `#144` fixes `Close` and `WriteBuf`, but leaves `ReadBuf` and `SetOffset` unpatched.

## Chronological Witness (`T0..T3`)
- **T0 (`src/OBSE/Serialization.cpp:61`, `IFileStream.cpp:31`):** Loading a vanilla `.ess` save without a `.obse` file sets `s_currentFile.theFile = INVALID_HANDLE_VALUE`.
- **T1 (`src/OBSE/common/IFileStream.cpp:73-76`):** Subsequent `Open`/`Create`/`Close`/`~IFileStream` runs `CloseHandle(INVALID_HANDLE_VALUE)`, raising `0xC0000008` (`STATUS_INVALID_HANDLE`) under a debugger or strict handle policy.
- **T2 (`src/OBSE/common/IFileStream.cpp:89-103`):** Failed or partial `WriteFile` in `WriteBuf` silently produces a truncated `.obse` co-save.
- **T3 (`src/OBSE/common/IFileStream.cpp:80-87`):** Failed or short `ReadFile` in `ReadBuf` leaves caller buffers uninitialized and adds uninitialized `bytesRead` on invalid-handle failure.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe` under `cdb.exe -g -c "sxe ch; g"` (or Visual Studio debugger), load any vanilla `.ess` lacking a `.obse` file, then run `qqq`.
2. **Confirming Oracle:** `0xC0000008` (`STATUS_INVALID_HANDLE`) at `IFileStream::Close`.
3. **Falsifying Oracle:** Zero invalid-handle exceptions and clean error throw/abort on truncated `.obse` `ReadBuf`.

## Proposed Fix & Ripple Surface
- Guard `INVALID_HANDLE_VALUE` in `IFileStream::Close` (and normalize `theFile = NULL` on failed `Open`/`Create`), initialize `DWORD bytesRead = 0` / `bytesWritten = 0`, validate `ReadFile`/`WriteFile` return values and `bytes == inLength` in both `ReadBuf` and `WriteBuf`, and check `SetFilePointerEx` in `IFileStream::SetOffset` (`IFileStream.cpp:105-113`).

- **Audit Unit / Packet:** `AU-1D-2-2` / `PKT-w81d22-07` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
