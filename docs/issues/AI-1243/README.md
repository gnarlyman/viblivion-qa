**AI Play Issue (harness).** A quest thing that comes in versions for each range of levels is not found in the chest it lies in.

- **Seen:** `vanilla_new_knight_057` steps 830-853. Every search for the Ayleid Crown of Lindai gave one row, in "Armor Warehouse", a test room without doors, with "no_route". The crown lies in an Ayleid Cask (`000BE5E4`) in Lindai Inner Tombs.
- **Cause:** the cask holds a leveled list (`MS27LindaiCrown`) of six crowns with the same name, one for each range of levels. `world.py` took everything from a list as chance, though this one always gives that crown.
- **Fix:** a list counts as the thing when it cannot give nothing, holds from level 1 on, and all it gives has one name.
- **On the real data:** seven names gain places: the crown, Pyke's Medallion, Ring of Happiness, Hatred's Heart, Hatred's Soul, Talisman of Abetment, and gold (22 to 2,747 containers, a search for it takes 0.03 to 0.5 s). Nothing is lost.
- **Open:** the test room is still offered as the other row. The near door to the Inner Tombs (`00091ECF`) is not reached from the entrance: the search learns that from a walk that got stuck, not from the floor.
