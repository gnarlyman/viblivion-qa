# {ID}: symbolize_dmp.py names no function: SYMBOL_INFOW.Value declared 4 bytes instead of 8

**Classification:** Harness / QA Issue (crash tools).

## What happens
`tools/symbolize_dmp.py` stops with `Fault symbol unavailable. Check the matching PDB and EXE.` although EXE, PDB and dump belong together (seen on the G-213 dump, build #406). Lines are found, names are not.

## Cause
`0f97d0af` changed `_SymInfoW.Value` from `c_uint64` to `ULONG`. Windows declares it `ULONG64`. `SizeOfStruct` becomes 80 instead of 88 and `SymFromAddrW` refuses every call with error 87. The two copies in `src/vibqa/play/symbols.py` are right.

## Fix
Put `Value` back to 8 bytes and hold the size (88) in a test.
