# AI-143 · Offer scouting while it can still change the approach

_Formerly H-337._

**Harness / QA Runner · fixed locally** in `play/opportunities.py` and `practice.py`. In `L5_terra_47` decision 209, Terra approached a rat in Crumbling Mine while standing despite eight missing Agility gains. There was no offer at that decision. The older hint required a partially filled skill bar.

The alternative uses a loaded interior creature with known alive and non-hostile state at scouting distance. It requires standing on land, a genuine minor skill gap and the usual planning checks. It defers to a current target or close conversation. Offers are bounded by cell and decision history. It never toggles the stance or presumes the creature will attack. See `tests/test_play_opportunities.py` for positive and negative cases.

Build 135, `L5_terra_53`, Terra from `L5_terra_47_t02014` (`e9991bbc314a`). On decision 1 it chose Sneak, then surveyed the route and approached. [The encounter](scout.png) interrupted movement after 641 units when the rat became hostile at 430. The raw observation still had Sneak on. The next save `t00050` (`a2d33cedaf65`) confirmed usage 0 → 0.75, without a rank. This checks a new behavior on one branch. It does not establish a dependable rate of skill gains.
