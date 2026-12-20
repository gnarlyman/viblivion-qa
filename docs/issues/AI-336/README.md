# AI-336: the map hint was dropped before the model saw it

- **Domain:** AI Play Issue (`AI-*`), menus (`v3.py` `public_menu`).
- **Session:** Haiku `20261219_195732_cc2f`, build 323. `stop_reason: stalled` at t18.

## What happened

- Haiku meant to fast travel to Chorrol's Great Chapel (AI-335 worked). It pressed map at t8, t11, t13, t15 and t17. Each time the map menu opened on the quest tab; it said "The journal is open" and pressed map again to close it.
- The menu it saw (`model_obs_after.menu`) had `kind`, `text` and `options` only. [AI-330](../AI-330/README.md)'s `hint` ("select the World map tab first, then send fast_travel") was set by `menu_of`, but `public_menu`, which builds the model's copy, keeps a fixed list of keys and `hint` was not on it. AI-330's test read `menu_of` directly.

## Fix (harness)

- `public_menu` passes `hint` through.
- Tests: `tests/test_play_care.py::test_the_map_menu_on_another_tab_says_to_pick_the_world_map_tab` now also checks `public_menu`; `tests/test_play_clean_senses.py::test_clean_menus_report_their_visible_text_and_choices` expects the hint on the map's quest tab.
