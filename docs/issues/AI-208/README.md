# AI-208 · Use a disclosed survey door for the requested approach

_Formerly H-402._

**Harness / QA Runner, build 135.** From [Leyawiin](outside.png), the first request at `L5_terra_119` decision 37 chose `go_to` for `00033E32`. Its survey listed that reference under `via_ref` on option 1, the door to The Dividing Line. The harness rejected it as outside nearby. The repaired request chose option 0 to a different building and reached a repair provider without Barter.

New clean campaigns record `survey_door_refs` in the manifest. A well-formed approach to a disclosed entrance outside nearby uses the current survey's corresponding travel option. This only approaches the first leg. It does not establish a live destination or open a load door. A nearby target retains its ordinary action. Attack and follow still require a live reference.

The audit reproduced the original rejection before the change. Replaying the real first request against the new rule returned `travel option=1`. Controls cover old sessions, live targets, missing or stale surveys, unavailable routes, menu mode, malformed fields, attack and follow across all three driver formats. The 204 focused checks passed. The full suite exposed a driver test that constructed a session without any manifest. It now receives the original behavior.
