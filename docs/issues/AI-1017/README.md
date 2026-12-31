**AI Play Issue** (gates, guide). Incident #213, `batch1_neutral_186`, turns 415 to 489, quest "Umaril the Unfeathered", stage 40, Garlas Malatar, Carac Abaran (`010023C0`).

**What happened:** Umaril was 3,700 units away on the same floor. The harness said "shut off by the Hidden door, and no switch for it is known". Veyra walked between two walls of the hall and looked for the orb, which Veyra had already destroyed.

**Cause:**
1. The gate is `NDGarlasBossStairsREF` (`010023D3`): the stairs out of the pit before Umaril. They rise when the player comes into the pit: the zone `NDBossRoomTXTrigger02REF` calls them by name. `levers._plates` only knew zones that have the gate as their linked parent.
2. The guide told her at stages 39 and 40 to activate the orb in Carac Abaran. The orb stands in Ceysel, and stage 40 comes only after it is destroyed.

**Fix:** a zone in the same room whose script activates a gate by name as soon as the player steps in counts as its plate. In the whole game data that adds three gates: these stairs and the two in the waiting room of Xedilian. The guide's two steps are corrected.

**Verified live (2026-12-30, `batch1_neutral_187`, turns 2 to 5):** the search for Umaril gave a way through the pit, the stairs rose, and Veyra killed Umaril's physical form about a minute after the session started.
