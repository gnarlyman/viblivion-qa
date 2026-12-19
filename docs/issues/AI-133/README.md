# AI-133 · Compare scouting with longer jobs

_Formerly H-327._

**Harness / QA Runner · fixed locally** in `outings.py`, `opportunities.py`, `practice.py` and `session.py`. Build 135. `L5_terra_43` went from 54 to 104 gold and then spent hundreds of decisions on interviews and access without gaining a major rank. A named job was much easier to find than a practical excursion.

`consult opportunities` with query `explore` shows up to three nearby wilderness destinations with actual two-way entrances, mapped creature placements and containers. A nearby place landmark and dungeon name or interior links help filter out homes. The search excludes recently visited interiors and warned doors. Cost sums straight-line legs from the current position through town and adds a ranking penalty for mapped spawns within 1600 units of the entrance. These advisory estimates cannot establish safety, a live target, a quest, an available item or permission. The model chooses where to go.

On archived `_42_t00195` and `_44_t00075`, Crumbling Mine was 6331 and 5465 estimated units away. No mapped spawns were close to that entrance, though the room had other placements. The six returned searches resolved to doors. Focus comparison, the first unfiltered paid work list with a focus and development reviews can surface one option. Even without repeated lookups, 96 consecutive decisions without a new saved rank now prompt a review. Income and timeout counts cover only the most recent 48. A rank change or history gap resets the window.

`tests/test_play_outings.py` and `tests/test_play_development_review.py` cover route, warning, crowding, missing connection, missing evidence, interruption, rank change and compact presentation. Live effectiveness remains under evaluation.
