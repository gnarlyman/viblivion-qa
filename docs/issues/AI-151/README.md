# AI-151 · Examining owned containers during an investigation

_Formerly H-345._

**Harness / QA Runner · fixed locally** in `play/belongings.py` and `play/session.py`. `L5_terra_57` reached an [owned lectern](warning.png) repeatedly but tried to resolve an investigation by asking for permission again and again. The [original PC manual](https://assets.ctfassets.net/rporu91m20dc/35hpuLKJ2wsgsaWgKmsqaW/1ba5c2c99d147348094c06d0c8649b79/manual_oblivion-goty_pc_en-us.pdf#page=25) distinguishes viewing contents from taking property.

Separate manual control `QA_L5_inspect_01` from `L5_terra_57_t00729` (`1c03c3ce13f1`) showed [four items](items.png) and the [quest notice](notice.png) after choosing Exit. `t00019` confirmed the clue in the saved journal. All 27 player inventory rows were unchanged at 44 gold. This test neither measured bounty nor establishes general permission to enter private areas or open locked containers.

A live container with an ownership warning and no displayed lock now distinguishes looking inside during a permitted investigation from removing property. The warning follows into the open menu, including subsequent observations, with no loot suggestion. It clears on exit. No clicks or decisions are automated. `test_owned_container_preserves_inspection_context_until_exit` failed before the change. The focused suite passed 74 tests.

Autonomous `L5_terra_61` from the same parent chose Activate at decision 6, saw the warning and chose Exit at decision 7. The [third clue](retry.png) appeared and `t00032` (`81665540bce0`) confirmed it. Complete inventories before activation and after acknowledgement matched on all 27 entries. The owned target did not qualify for automatic sampling under current interaction rules. No Retail claim.
