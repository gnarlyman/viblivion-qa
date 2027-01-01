# `vibqa crashes` gives a broken heap the wrong issue

| Field | Value |
| --- | --- |
| **Domain** | Harness |
| **Seen** | Crash of `vanilla_new_good_059`, 2027-01-01 10:09 MST: listed as G-208, is G-226 |

- The list looked for the issue by the place of the crash. Every heap failure (`0xC0000374`) ends at the same place, `ntdll.dll+0x117eb5`, so each one got the first issue that names it.
- Now the page that names the dump comes first. A place in a file of Windows names no issue any more, only a place in the game does.
