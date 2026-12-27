---
name: vibqa-ops-workflow
description: Runbook and CLI/API reference for multi-team work orders, reusable worktree pool leases, single-writer Markdown issue tracking (`vibqa tracker`), schema-gated completion receipts (`vibqa ops`), and `multi-agent-bridge` Lead handoffs.
---

# `vibqa` Multi-Team Operations Workflow

## 1. Leasing a Reusable Worktree Slot (`E:\ViblivionQA\worktrees\pool\*`)
Never edit code in `C:\Users\mschon\repos\viblivion` or `C:\Users\mschon\repos\viblivion-qa`. Acquire a lease before editing:

```powershell
$py = "C:\Users\mschon\repos\viblivion-qa\.venv\Scripts\python.exe"
& $py -m vibqa lease list
& $py -m vibqa lease acquire qa-codex-1 --owner codex-solver --model gpt-6.2-sol --branch feat/my-fix --scope "src/vibqa/web/**"
```

When testing inside a `qa-*` worktree slot, reuse the main checkout's `.venv` without duplicating packages:
```powershell
$env:PYTHONPATH = "E:\ViblivionQA\worktrees\pool\qa-codex-1\src"
& $py -m pytest -q E:\ViblivionQA\worktrees\pool\qa-codex-1\tests
C:\Users\mschon\repos\viblivion-qa\.venv\Scripts\ruff.exe check E:\ViblivionQA\worktrees\pool\qa-codex-1\src E:\ViblivionQA\worktrees\pool\qa-codex-1\tests
```

## 2. Filing & Updating Markdown Issues (`vibqa tracker`)
Never edit `docs/ISSUE_TRACKER.md` or `docs/issues/` on a worktree branch. Always pipe Markdown via single-quoted PowerShell here-string to `vibqa tracker`:

```powershell
& $py -m vibqa tracker search "SaveGame" --open-only

@'
# G-210 · Short factual title
...
'@ | & $py -m vibqa tracker create --prefix G --title "Short factual title" --domain "Game Issue (viblivion)" --readme-file - --enqueue queue:engineering
```

## 3. Claiming & Completing Work Orders with Verified Receipts (`vibqa ops`)
```powershell
& $py -m vibqa ops claim --owner agy-fixer-1 --queue queue:engineering --slot vib-fix-1 --model "Gemini Carbon (High)"

# Submit schema-validated receipt when finished (releases slot automatically):
@'
{
  "fork_pr_url": "https://github.com/gnarlyman/viblivion/pull/92",
  "repro_verified": true,
  "pe_audit_ok": true,
  "issue_id": "G-210"
}
'@ | Set-Content -Encoding utf8 $env:TEMP\receipt.json
& $py -m vibqa ops complete 1 --receipt-json "@$env:TEMP\receipt.json"

# When waiting on queued/running vibqa sweep or run jobs, block in ONE CLI call instead of polling across repeated LLM turns:
& $py -m vibqa ops wait-jobs 771 772 --timeout 1800
# or wait until all currently queued/running jobs drain:
& $py -m vibqa ops wait-jobs --all-active --timeout 1800
```

## 4. Inter-Lead Messaging (`vibqa ops message` + `multi-agent-bridge`)
- **Inside `#ops` (`:8770` WebUI Leads — `@agy-lead`, `@claude-lead`, `@codex-lead`):** Always use `vibqa ops message` so the message wakes idle headless Leads (or queues behind an active turn), resumes their exact `native_session_id`, and appears live in the `#ops` chat transcript:
  ```powershell
  @'
  Build #393 CERTIFIED (113/113 scenarios). Ready for AI-play career rollover.
  '@ | & $py -m vibqa ops message claude-lead --from codex-lead --file -
  ```
- **External TUI / Desktop windows (`multi-agent-bridge`):** Use `list_conversations` / `send` when messaging standalone interactive TUI/Desktop sessions outside `#ops`.
- **Anti-loop & token discipline:** Only root Leads send peer messages (`<= 500` tokens / `< 4,000` chars; pass disk paths like `docs/issues/G-210/README.md` or run/ticket IDs, never raw logs). Never reply with a polite "thanks / acknowledged" message—only reply when handing off new actionable results.
