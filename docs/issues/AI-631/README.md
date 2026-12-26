# AI-631: Long lists were scrolled like a seesaw

**AI Play** · fixed, not yet seen in the game · seen in `rt_life_14`, turns 5138 to 5195

To read the 60 books in her pack, Mazgra dragged the list down four pages and three pages back up, 13 times over. That sale took 120 clicks.

**Cause:** the first drag is always a quarter of the scroll bar, which is several pages in a long list. The second one corrects it. The next page began with a quarter again.

**Fix, for every list:** the first drag shows how far the bar has to move for a page. From then on each page takes one drag (`skills.menu_select`).

Test: `tests/test_play_menu_gear.py` (`test_a_long_list_is_read_page_by_page_once_its_length_is_known`).
