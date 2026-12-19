# AI-22 Repeated searches for the wrong key after the ambush

_Formerly H-211._

**Harness / QA Runner and WebUI. Fixed locally on build 135, game revision 5a9f1a0.**

In `NG_full_02`, the party left through a locked door. The model repeatedly searched the same four bodies. The container menu opened six times for Renault alone. At turn 138, searching for “Renault key sewers door locked” returned page 14, where Baurus gives a different key much later. Sonnet walked back toward a spawn point. At turn 157 the inventory showed two weapons. Neither was equipped. Independent observations show the character entered Imperial Substructure on turn 168.

![The locked door to Imperial Subterrane](door.png)

![Inventory during the failed search in NG_full_02](inventory.png)

## Change

Use the current location to break ties in text search. An automatic lock lookup requires a live locked-door prompt and one paragraph naming both the current place and target with lock context. A standalone room name in speech cannot retrieve a later paragraph about the same room. The tutorial describes the two routes in prose. Requests for other pages or places still work. In the fourth start a room mention had matched the later ambush paragraph on turn 9. This led to the added place-name filter and a regression test using the recorded line.

Count actual container openings by area and live reference over the last 24 openings. Show that count on matching targets without claiming that the search was exhaustive. If a complete inventory reports weapons and none equipped, surface up to three choices. Suppress this reminder for partial inventories or an uncertain equipped state. The driver still chooses what to take and equip.

## Verification

In fresh `NG_open_04` the driver took a Steel Shortsword on turn 47. Decisions 49 and 50 received the reminder. The ordinary inventory click changed the live worn flag of `00047ABF` from false to true on decision 50 and the reminder disappeared. The driver received the lock passage on turn 53 and again after an intervening notification on 55. A subsequent change suppresses duplicate delivery across menus. Decision 56 requested a lookup. Turn 57 received pages 8 and 9, and turn 59 reached the dead Goblin Shaman beyond the breach at 80 HP. The trial ended at its 60-turn cap. It does not prove acquisition of the key.

![Verified inventory change on turn 50](equipped.png)

![Automatic lookup and AI request in the same Chromium view](guide.png)

![At the dead Goblin Shaman with the sword equipped](breach.png)

Playwright Chromium on the separate no-worker server at port 18794 showed the lookup origin, exact passage and turn with no browser errors. Tests in `test_play_walkthrough.py`, `test_play_progress.py` and `test_play_belongings.py` cover the recorded wrong-page query, unmatched and ambiguous locks, partial state, previously equipped gear, failed openings and unrelated references.

## A second equipment case

On turn 33 of `NG_full_03` the model left the container without taking the Steel Shortsword. Its inventory at that point contained only clothing. The carried-gear reminder cannot help with an item still in a container. This is a useful [breadcrumb experiment](../../AI_PLAY_POC_SPEC.md#breadcrumb-experiment) because a similar earlier interaction on `NG_open_04` led to a verified equipment change. The two sessions did not receive learned hints.

![Available equipment before the model closed the container](skipped.png)

A subsequent inventory change now highlights up to three visible weapon options on the loot side when a complete inventory confirms none carried. This uses current state only. Offline replay of `NG_full_03` decision 33 and `NG_open_04` decision 47 highlighted row 0. Replaying the latter run after transfer changed the cue to carried gear, and after equipping cleared it. Controls cover partial inventory, the player's side, unknown sides and broken items. The new loot cue has not been evaluated in a live model run.
