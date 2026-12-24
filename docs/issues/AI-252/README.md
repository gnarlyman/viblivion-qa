# AI-252: review findings in the uncommitted AI play and WebUI changes

_Formerly H-447._

**Harness / QA Runner & Scripts / AI play and WebUI.** Found in a read-only review of the uncommitted work on `codex/ai-timing-and-previews` (base `28d79c1`).

| Finding | Status |
| --- | --- |
| `console` / `tcl` was accepted and executed without `--allow-console`. The validator (`v3.py`) never checked the option, and `skills.console_tcl` pressed the console key anyway. The recorded `key_down 0x29` then makes `checkpoints._verify_turn` reject the New Game lineage. | **Fixed locally.** `console_tcl` returns `console_not_allowed` before any input, matching `console_set_pos`. Test added in `test_play_v3.py`. |
| The AI start, stop and key endpoints (`web/ai_start.py::_require_action`) were open to DNS rebinding. The custom header and `Sec-Fetch-Site` checks pass for a rebound same-origin name. | **Fixed, then removed on 2026-12-24 by the owner's decision:** the check refused the dashboard under its reverse proxy name (AI-393). It was: the Host header must be an IP literal, `localhost` or this machine's name. Test added in `test_ai_start.py`. The tests now use a `127.0.0.1` base URL. |
| A CLI `--session-id` starting with `_` (for example `_nodes`) was accepted, but `store.session_dirs` skips such names, so the session never counted toward slots. | **Fixed locally.** `play start` refuses these IDs. |
| `api_key_env` can name any environment variable for any HTTPS host. Only `OPENAI_API_KEY` and `DEEPSEEK_API_KEY` are reserved. On Windows, `os.chmod(0o600)` on saved keys only sets read-only. | **Open, by design for now.** Only the config owner or CLI user can set these. Restrict if the dashboard is ever exposed beyond trusted operators. |
| `tests/test_weather_sync.py::test_scenarios_index_checkpoints_quest_stages_fix_and_draft_scenarios` fails with `Missing qa_end for s_tree_canopy_shadow_reset`. The untracked scenario sets `disable_end_save` in `scenarios/index.json` but is not listed in `scenarios/save_checkpoints.json` `disable_end_save_scenarios`. | **Open.** Belongs to the in-progress scenario work, not the play harness. |

Not reviewed: `vib_sdl2_shim.cpp` changes, most new play heuristic modules, most of the `skills.py` diff, and the JS views.
