# AI-584: She ran into the same shut gates again and again

**AI Play** · fixed in code and tests · seen in `rt_life_04`, `rt_life_05`

Two gates in Xedilian stopped her for minutes, and each new plan named what lay behind them.

**Causes and fixes**

| Cause | Fix |
|---|---|
| The path grid does not name one of the gates | The two ends of the path link it stands across count as its points |
| Gates opened by a trigger zone had no known switch | Trigger zones are read too |
| A wrong "shut" note stayed for ever | A gate without a switch is looked at again after 3 hours, then after twice as long each time |
| Routes left the path to avoid a gate that every way leads through | Such a gate has no price |
| Each new plan sent her back | Two failed walks from one place are enough while the journal says the same |
| "Sheogorath" behind a gate led to the book "Myths of Sheogorath" | When the one she named is shut off, nothing else of that name will do |

Tests: `tests/test_play_levers.py`, `tests/test_rt_play_life.py`.
