# H-504: the save-record parser fails on dead or fully loaded nearby actors

- **Domain:** Harness / QA Comparator (`ess_diff.py` change-record decoding).
- **Status:** OPEN, found 2026-12-16 during the save-file audit (`E:\ViblivionQA\scratch\essaudit\NOTES.md`, local).
- **Finding:** the parser cannot decode the change records of actors that are dead or fully loaded nearby. Examples: `ff0008fd` and `ff0008fe` in the `s_essaudit_mix` save (R#11183 / V#11184), and `ff000801` in s_offsets_menu_e1817. Those records can only be compared byte by byte, so a real field change can hide among ragdoll-pose differences.
- **Next:** extend the actor change-record decoder to handle the dead-actor and loaded-3D sections (ragdoll bones, process data), then re-diff the audit saves.