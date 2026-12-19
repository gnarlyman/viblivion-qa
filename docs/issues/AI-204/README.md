# AI-204 · Find possible supplies in loaded containers

_Formerly H-398._

**Harness / QA Runner, build 135.** `L5_terra_116_t00135` exhausted both repair hammers. The character had 70 gold and no healing potions. A name search for a tool or potion could find a loose item but could not identify containers worth checking.

Self-directed sessions index base-game container contents by level threshold. `survey supplies healing`, `survey supplies magicka` and `survey supplies repair` report up to three loaded containers. Favor fixed entries over possible rolls, then shorter distances. Omit recently opened containers, remembered or current crime warnings and unresolved mapped owners. A live permission check can supersede a prior warning. Keep recorded faction matches advisory and recheck before taking anything. Neither merchant linkage nor contents are established by the map. No automatic opening, transfer or ranking credit.

The catalog excluded scripted and recognizable merchant or test containers. A level 2 search matched 145 base types for healing, 40 for magicka and 108 for repair. The recorded guild entrance at `L5_terra_116` decision 50 has nine potential repair sources. The first three returned were `000390EF`, `0005AF20` and `0003904D`. All were barrels with possible leveled rolls. No healing lead there. On `L5_terra_117` decision 0 the driver received a zero hammer count and the optional survey alongside 85% estimated Armorer progress. It pursued the journal lead instead. This verifies delivery only.

The initial integration control fell through to name search. Tests cover nested thresholds, empty chances, malformed or cyclic lists, exact restorative effects, ownership, changing crosshair evidence, remembered openings, unknown levels and suppression of the repair search hint when carrying a hammer. No supplied item contributes to reserves until confirmed in inventory.

**Live follow-up.** `L5_terra_119` used `survey supplies repair` at decision 50 and opened two containers with no live crime warning. The [first](first.png) showed a doublet and a bowl, the [second](second.png) gold and a torch. Neither showed a hammer. The leveled roll was correctly left unconfirmed.
