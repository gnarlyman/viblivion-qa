# viblivion-qa

Differential QA harness and background WebUI service for comparing **Retail 32-bit Oblivion (1.2.0416)** vs **64-bit `viblivion`**, as well as `viblivion` PR branches vs `main`.

## Quickstart

```powershell
uv sync
uv run vibqa init
uv run vibqa doctor
uv run pytest
uv run ruff check src tests
```

## Background WebUI Service (Interactive Session, Port 8770)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File service\install-service.ps1
```
