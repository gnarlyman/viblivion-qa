# A door that no walk gets to stays "untried" and keeps her in the cave

**Class:** AI play (harness), `play/afoot.py` `open_ways`. Raw incident #398, `batch1_neutral_208`.

In Milchar, Nexus the Mages Guild Portal `000411D1` stands right behind the Root Door `00018D71`, which needs a
key (frames t0149, t0167, t0188). Three walks ended there with `locked_door` (turns 39, 41, 43). `open_ways` went on
telling the portal as untried, so the expedition refused to let Veyra leave at turn 44.

The walks were remembered (`stuck_targets`, `stuck_where`), but `open_ways` did not ask.

**Fix:** a door behind another one that is still locked, or that two walks did not get to, is told as "later" with
the reason. It counts as untried again when the locked door opens or something moves there.
