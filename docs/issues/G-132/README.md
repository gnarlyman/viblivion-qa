# G-132: `117b555` removed a line where the exe sets the sort type

- **Domain:** Game Issue (`viblivion`) / Vanilla Byte-Match.
- **Reported:** by the user on 2026-12-16 as a review note.
- **Commit:** [`117b555`](https://github.com/new-coke/viblivion/commit/117b5559ca3572b7ddeaa3eeb7ed2fea51d525ff), "UI: remove bogus BOUND_INTERSECT override in console object picking (#76)". It is on `main`.

## Finding
- **What the commit did:** it deleted `activatePick.SetIntersectType((NiPick::IntersectType)0);` from `InterfaceManager::Idle` (`src/Oblivion/Interface/InterfaceManager.cpp`, around line 3218).
- **What the exe does:** the original exe writes 0 at that spot, but into the **sort type**, not the intersect type. The exe-faithful line is `activatePick.SetSortType(NiPick::SORT);`.
- **Why behavior is unchanged:** `NiPick::SortType` is `{ SORT, NO_SORT }`, so `SORT` is 0, and `NiPick`'s constructor already sets `m_eSortType = SORT` (`NiPick.cpp:49`). Restoring the call only changes behavior if something else sets `activatePick` to `NO_SORT`.

## Proposed fix
Put `activatePick.SetSortType(NiPick::SORT);` where the removed line was. This is a source-fidelity fix only and would go to the fork (gnarlyman/viblivion).