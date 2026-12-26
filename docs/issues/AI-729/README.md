# AI-729: Into a gate with three hammers, and a shop she cannot enter

**Type:** AI Play / Goals. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_56`.

**Seen:** Shara went into the Oblivion Gate of Skingrad with 6,900 gold, three repair hammers and worn armor. After three fights her greaves were at 1% and the hammers were gone. She left the gate again, took the map to a smith in Cheydinhal, and had to come back. That cost about eight minutes.

**Causes:**

1. The card said: "buy hammers from M'raaj-Dar in Cheydinhal, when the skills are done. Do not search for them". M'raaj-Dar trades in the hideout of the Dark Brotherhood, which lets in its members only. And the advice to wait was meant for the time before Kvatch.
2. In Oblivion the nearest smith was the one of Cheydinhal, whichever gate she had used. All the planes share one gate for the way back, and in the game's data it is linked to a gate near Cheydinhal.

**Fix, for every character:**

- Merchants in a hall that belongs to an evil guild are left out, unless she is a member. The game's data marks such guilds (`affiliations.evil`).
- She remembers the gate by which she goes into Oblivion, also over a save. Ways out of a plane end there (`World.gate_in`).
- After the main quest's siege the card says: "buy them from X before you go into a gate, a cave or a ruin, not in there".

**Checked with the recorded way of `rt_shara_56`:** at every step in the plane and the tower the nearest smith is now Agnete the Pickled in Skingrad, 18,000 to 24,000 units away.

**Tests:** `tests/test_play_planes.py::test_the_way_back_from_a_plane_ends_at_the_gate_she_went_in_by`, `::test_a_merchant_of_an_evil_guild_serves_its_members_only`.
