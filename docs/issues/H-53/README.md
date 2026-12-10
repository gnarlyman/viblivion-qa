# ~~H-53: Service Tasks — A Console Window Flashed on the Desktop Every Minute~~

| Field | Value |
|---|---|
| **ID** | `H-53` |
| **Domain** | Harness / QA |
| **Category / Title** | Service Tasks — A Console Window Flashed on the Desktop Every Minute |
| **Status** | ~~**FIXED (harness) — the repeating trigger is removed**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Reported as "what is launching cmd prompts". The scheduled tasks `\viblivion-qa-web` and `\viblivion-qa-worker` ([install-service.ps1](../../../service/install-service.ps1)) repeat every minute and run `powershell.exe -WindowStyle Hidden -File start-*.ps1 -Wait`; Windows shows the console before PowerShell hides it. While the task's own instance holds the process, `MultipleInstances IgnoreNew` refuses the repeats (`0x800710E0`) and nothing flashes. But the 8770 server had been started outside the task (2026-12-07 15:03), so the web task sat in `Ready` and launched a PowerShell every minute that found the port busy and exited. 2026-12-07 20:39: restarted with `service\start-web.ps1 -Restart` (task `Running`, server pid `28612`, `/api/overview` `0.85 s`); no task-launched console in the next 75 s. Still open: the flash returns whenever the server or worker is started outside its task or is down. Fix candidate: launch the action windowless (for example `conhost.exe --headless powershell.exe ...`); that needs the tasks re-registered, a host change for the user to approve.

## Evidence & References

task info `LastTaskResult` before/after; process list **Fixed (2026-12-08):** the cause was the every-minute repeating trigger itself, which runs a fresh `powershell.exe` each minute whenever the task isn't holding its own instance (the WebUI was later started outside the task again, so the flashes came back). The repeating trigger is removed from both live tasks (`Set-ScheduledTask`, logon trigger only) and from `service/install-service.ps1`, with a comment that it must never come back. Restart on failure (`RestartCount`) is unchanged. Rule: nothing in viblivion-qa may start a process on a timer on the user's desktop.
