# AI-706: "On foot" across the whole province

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_shara_52`

A plan said to walk to the Cursed Mine, meant from Skingrad. By then Shara stood near Bravil ([AI-707](../AI-707/README.md)), and set out on foot, about 200,000 units. It took six minutes until a new plan used the map.

**Fix**, for every character: "on foot" is obeyed when the map would spare less than 45,000 units, about the way from one town to the next. From farther away she takes the map first and walks the rest.

Test: `tests/test_play_market.py`.
