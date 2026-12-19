# AI-247 · Start and stop a play session from AI Sessions

_Formerly H-442._

**Harness / QA Runner & Scripts / WebUI.** The monitoring page formerly required a terminal to start any session. [Start run](start.png) now invokes the play CLI on explicit submission. [Continue from save](continue.png) pins an exact same-build checkpoint. The run gets its own session ID. Server configuration supplies paths and credentials. Normal admission, ancestry checks and shutdown apply. No model was called during the WebUI controls.

**Checks.** New backend and Chromium tests failed before implementation. Replacing the immediate start response with a pending response also exposed a lost redirect. The page now tracks the specific process until the first journal entry. Tests cover a newer checkpoint arriving, changing driver and clearing the parent on a fresh start, bad inputs, incompatible builds, missing credentials, early child failure, a pending launch and stop. The complete suite passed 2,405 tests with one existing deprecation warning. Ruff and JavaScript syntax checks passed. Chromium and `tools/ui_check.py` checked the list, details and launch forms on a separate no-worker server. The approved WebUI restart reported a readiness timeout. The new listener and the dashboard on port 8770 were subsequently verified, including search, the unconfigured API notice and the link to `L5_terra_142_t01567`.

**Controls on build 135.** All three runs used the isolated `play_wheel2` shim and `L5_terra_138_t00475` (`584cd3eae3ba`). The first loaded observation matched the saved cell. Each removed its sandbox and recorded no surviving game processes.

- `20261216_164432_4bf3` loaded [the tower](tower.png) and reached a mandatory planning turn. The wait-only mock could not answer and stopped with `driver_invalid`. The form now warns about this limitation.
- `20261216_164611_c718` switched the goal to `find_heir` and executed two waits before `max_turns`. An initial UI version returned to the list while the long branch was being verified.
- `20261216_164917_0116` received a pending response, opened the correct live detail page, and acknowledged **Stop run** during gameplay. The recorded stop reason was `stopped`.

These are launch and teardown checks. None counts toward campaign qualification.
