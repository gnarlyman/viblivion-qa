# tools/symbolize_dmp.py gives up on dumps whose symbols load: "Fault symbol unavailable"

| Field | Value |
| --- | --- |
| **Domain** | Harness / QA Issue (tool) |
| **Status** | Open, low |
| **Seen** | 2026-12-28, five of five dumps (`V#15369`, `15302`, `15264`, `15255`, `15169`) with the matching PDB of builds 393 and 394 |

- `SymFromAddrW` finds no name, so `describe` raises for the address of the crash.
- The PDB is the right one (its GUID is the one in the EXE), and `SymGetLineFromAddrW64` gives file and line for the same address.
- With the `raise` left out, the tool prints the whole stack with files and lines. That is enough to find a crash.

## Fix

Raise only when there is neither a name nor a line, and find out why names are missing (perhaps the PDB has no public symbols).
