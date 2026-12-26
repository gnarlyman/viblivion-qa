# AI-530: A quest's thing counted as spare once the quest had moved on

**AI Play / Inventory** · fixed in code and tests

In `rt_shara_02` she took the Ring of Burden for Falcar. That moved the quest on, its old journal entry no longer counted, and the ring was
dropped as spare jewelry six seconds later.

Fixed: what her errand or any open quest names is never sold or dropped, also when the quest has moved on (`errands.at_stake`).

Tests: `tests/test_play_shed.py`.
