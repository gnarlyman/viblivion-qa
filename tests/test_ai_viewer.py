"""The AI session viewer in a real browser, without a server or a game: what it says about a turn, going back
to an earlier one, the panels, and the requests its buttons send (docs/AI_PLAY_DESIGN.md)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from vibqa.web import ai as ai_web

STATIC = Path(ai_web.__file__).with_name("static")
PIXEL = '<svg xmlns="http://www.w3.org/2000/svg" width="4" height="3"/>'


@pytest.fixture(scope="module")
def browser():
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        if not Path(p.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the AI viewer checks")
        chromium = p.chromium.launch()
        yield chromium
        chromium.close()


@pytest.fixture
def page(browser):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.set_default_timeout(3000)
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body="<main></main>"))
    page.route("http://qa/views/*.js", lambda r: r.fulfill(path=STATIC / r.request.url[10:]))
    page.route("http://qa/*.js", lambda r: r.fulfill(path=STATIC / r.request.url[10:]))
    page.route("http://qa/*.css", lambda r: r.fulfill(path=STATIC / r.request.url[10:]))
    page.route("**/frames/*", lambda r: r.fulfill(content_type="image/svg+xml", body=PIXEL))
    yield page
    page.close()
    assert errors == []


def _open(page: Any, route: str, bodies: dict[str, Any], watched: str = "") -> None:
    """Shows `route`. `bodies` answers requests by the start of their path; polls run only by `tick()`."""
    page.goto("http://qa/")
    page.add_style_tag(path=STATIC / "styles.css")
    page.evaluate(
        """async ([route, bodies, watched]) => {
            if (watched) localStorage.setItem('vibqa.ai.watched', watched);
            window.setTimeout = fn => { window.tick = fn; };
            window.EventSource = class { close() {} };
            window.bodies = bodies;
            window.sent = [];
            window.fetch = async (url, options = {}) => {
                if (options.method === 'POST') window.sent.push([url, JSON.parse(options.body || 'null')]);
                const key = Object.keys(window.bodies).find(start => url.startsWith(start));
                if (!key) return Response.json({detail: 'not found'}, {status: 404, statusText: 'Not Found'});
                return Response.json(window.bodies[key]);
            };
            history.replaceState(null, '', route);
            await (await import('/views/ai.js')).renderAi(document.querySelector('main'));
        }""",
        [route, bodies, watched],
    )


WOLF = {"name": "Wolf", "type": "CREA", "ref": "FF000F5C"}
SESSION = {
    "session_id": "a", "active": True, "state": "playing", "level": 5, "gold": 1633, "location": "Near Weye",
    "max_turns": 900, "frame": "/api/ai/sessions/a/frames/t0003.png", "driver": "codex-cli",
    "vitals": {"hp": 50, "max_hp": 200, "mp": 20, "max_mp": 80, "fatigue": 60, "max_fatigue": 100},
    "now": {
        "turn": 3, "source": "model", "action": {"type": "attack", "ref": "FF000F5C"}, "target": WOLF,
        "why": "The wolf blocks the road", "note": "Expect to win without a potion",
    },
}  # fmt: skip
EVENTS = [
    {"model_turn": 1, "action": {"type": "travel", "query": "Chorrol"}, "outcome": "hostile_near",
     "why": "Go to the guild", "frame_url": "/api/ai/sessions/a/frames/t0001.png?w=160"},
    {"model_turn": 2, "action": {"type": "heal"}, "outcome": "restored",
     "frame_url": "/api/ai/sessions/a/frames/t0002.png?w=160"},
]  # fmt: skip


def _bodies(session: dict[str, Any] | None = None, **more: Any) -> dict[str, Any]:
    s = {**SESSION, **(session or {})}
    listed = {"active": [s, {**s, "session_id": "b"}] if s["active"] else [], "recent": []}
    detail = {"session": s, "events": EVENTS, **more}
    return {"/api/ai/sessions?": listed, "/api/ai/sessions/a": detail, "/api/ai/sessions/b": detail}


def test_plain_words_for_actions_and_outcomes(page) -> None:
    page.goto("http://qa/")
    wolf = {"type": "attack", "ref": WOLF["ref"], "style": "tactical"}
    argonian = {"name": "Weebam-Na", "type": "NPC_", "ref": "00028FB6"}
    outside = {"name": "Wood Door", "type": "DOOR", "leads_to": "Tamriel"}
    cave = {"name": "Wood Door", "type": "DOOR", "leads_to": "Broken Promises Cave"}
    coast = {"name": "Door to The Gold Coast", "type": "DOOR"}
    cases = [
        (wolf, WOLF, "Fighting a wolf"),
        (wolf, None, "Fighting an enemy"),  # an older server does not name it
        ({"type": "activate"}, argonian, "Talking to Weebam-Na"),
        ({"type": "activate"}, {**WOLF, "dead": True}, "Searching a wolf"),
        ({"type": "activate"}, outside, "Going outside"),
        ({"type": "activate"}, cave, "Going through the door to Broken Promises Cave"),
        ({"type": "go_to", "ref": "1"}, {"name": "Chest", "type": "CONT"}, "Walking to the Chest"),
        ({"type": "travel"}, coast, "Travelling to The Gold Coast"),
        ({"type": "travel"}, {"name": "Weye", "type": "MARK"}, "Travelling to Weye"),
        ({"type": "travel", "query": "path to Wood Door to Fanacasecul"}, None, "Travelling to Fanacasecul"),
        ({"type": "juggle_apples"}, None, "Juggle apples"),
        ({"type": "constructor"}, None, "Constructor"),
        (None, None, ""),
    ]
    got = page.evaluate(
        """async cases => {
            const { actionWords } = await import('/views/ai_words.js');
            return cases.map(([action, target]) => actionWords(action, target).now);
        }""",
        [[action, target] for action, target, _ in cases],
    )
    assert got == [words for _, _, words in cases]
    assert page.evaluate("""async () => {
        const { outcomeWords } = await import('/views/ai_words.js');
        const outside = {leads_to: 'Tamriel'};
        return [['timeout', 'attack'], ['timeout', 'heal'], ['cell_changed', 'activate', outside],
                ['brand_new_code', 'heal'], ['toString', 'heal'], ['', 'heal'],
        ].map(a => outcomeWords(...a).text);
    }""") == ["Still fighting", "Ran out of time", "Outside", "Brand new code", "ToString", ""]


def test_the_page_opens_on_a_live_session(page) -> None:
    _open(page, "/#ai", _bodies())
    assert page.evaluate("location.hash") == "#ai?s=a"
    assert page.locator(".aiw-tabs a").count() == 2
    _open(page, "/#ai", _bodies(), watched="b")  # the one watched last
    assert page.evaluate("location.hash") == "#ai?s=b"
    _open(page, "/#ai", _bodies(), watched="gone")
    assert page.evaluate("location.hash") == "#ai?s=a"
    _open(page, "/#ai", {"/api/ai/sessions?": {"active": [], "recent": []}})
    assert page.evaluate("location.hash") == "#ai"
    assert "No AI session is running" in page.locator(".ai-all").inner_text()


def test_a_picture_that_did_not_come_is_asked_for_again(page) -> None:
    """AI-640: shots of rt_life_15 stayed black in the list of turns until the page was loaded anew."""
    asked = []

    def answer(route):
        asked.append(route.request.url)
        if len(asked) == 1:
            route.fulfill(status=404, content_type="application/json", body="{}")
        else:
            route.fulfill(content_type="image/svg+xml", body=PIXEL)

    page.route("**/frames/t0002.png*", answer)
    _open(page, "/#ai?s=a", _bodies())
    page.wait_for_function("document.querySelector('.aiw-turn img[data-again]')")
    page.evaluate("window.tick()")
    page.wait_for_function("document.querySelector('.aiw-turn img[data-again]').naturalWidth > 0")
    assert [url.split("?")[1] for url in asked] == ["w=160", "w=160&again=1"]


def test_unknown_session_is_said_and_not_run_as_html(page) -> None:
    _open(page, "/#ai?s=%3Cimg%20src%3Dx%20onerror%3Dalert(1)%3E", {})
    assert "There is no session called <img src=x" in page.locator("main").inner_text()
    assert page.locator("main img").count() == 0
    assert page.locator("main a").get_attribute("href") == "#ai?all=1"


def test_now_an_earlier_turn_and_back(page) -> None:
    _open(page, "/#ai?s=a", _bodies())
    now = page.locator(".aiw-now")
    assert now.locator("h1").inner_text() == "Fighting a wolf"
    assert now.locator(".aiw-why").inner_text() == "The wolf blocks the road."
    assert now.locator(".aiw-extra").inner_text() == "Expects to win without a potion."
    assert now.locator(".aiw-state span").nth(1).inner_text() == "Turn 3 of 900"
    rows = page.locator(".aiw-turn")
    assert [t.split("\n") for t in rows.all_inner_texts()] == [
        ["Heal", "Healed", "2"], ["Travel to Chorrol", "Stopped, enemy near", "1"]
    ]  # fmt: skip

    rows.nth(1).click()
    assert now.locator("h1").inner_text() == "Travelling to Chorrol"
    assert now.locator(".aiw-why").inner_text() == "Go to the guild."
    assert page.locator(".aiw-pic .ai-chip").inner_text() == "After turn 1"
    assert page.locator(".aiw-past").is_visible()
    # Health and place are of this moment, not of that turn.
    assert now.locator(".ai-vitals").is_hidden() and now.locator(".aiw-facts").is_hidden()

    # A new turn arrives meanwhile: the earlier one stays on show.
    page.evaluate("""() => {
        bodies['/api/ai/sessions/a'].events = [{model_turn: 3, action: {type: 'attack'}, outcome: 'killed'}];
        bodies['/api/ai/sessions/a'].session.now = {turn: 4, thinking: true};
        return tick();
    }""")
    assert rows.count() == 3
    assert now.locator("h1").inner_text() == "Travelling to Chorrol"
    page.get_by_role("button", name="Back to live").click()
    assert now.locator("h1").inner_text() == "Choosing the next move"
    assert now.locator(".aiw-extra").inner_text() == "Last turn: Fight an enemy: killed it."
    assert page.locator(".aiw-past").is_hidden() and now.locator(".ai-vitals").is_visible()


def test_the_character_stands_at_the_top_and_long_words_move_nothing(page) -> None:
    """The words at the top change with every move. What did not fit pushed health, place and turns
    down, and the next move pulled them up again (AI-583)."""
    who = {"name": "Mazgra", "race": "Orc", "class_name": "Knight", "level": 6}
    long = "The third crystal is on a shaman further down, so the way there comes first. " * 12
    turn = {**SESSION["now"], "why": long, "note": long}
    _open(page, "/#ai?s=a", _bodies({"alignment": "lawful good", "now": turn}, character=who))
    top = page.locator(".aiw-who")
    assert top.locator("i").inner_text() == "6" and top.locator("b").inner_text() == "Mazgra"
    assert "Orc, Knight" in top.inner_text() and top.locator("em").inner_text() == "Lawful Good"

    places = """() => ['.ai-vitals', '.aiw-facts', '.aiw-turns'].map(
        s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.top, r.height]; })"""
    first, words = page.evaluate(places), page.locator(".aiw-text")
    page.get_by_role("button", name="More").click()
    assert page.evaluate(places) == first
    assert words.evaluate("e => e.scrollHeight > e.clientHeight && getComputedStyle(e).overflowY") == "auto"
    page.keyboard.press("Escape")
    assert page.get_by_role("button", name="More").is_visible()
    page.evaluate("""() => {
        bodies['/api/ai/sessions/a'].session.now = {turn: 4, thinking: true};
        bodies['/api/ai/sessions/a'].character = null;
        return tick();
    }""")
    assert page.locator(".aiw-now h1").inner_text() == "Choosing the next move"
    assert page.evaluate(places) == first


def test_turns_count_from_zero_and_the_first_one_has_no_past(page) -> None:
    _open(page, "/#ai?s=a", _bodies({"now": {"turn": 0, "thinking": True}}, events=[]))
    assert page.locator(".aiw-now h1").inner_text() == "Choosing the next move"
    assert page.locator(".aiw-state span").nth(1).inner_text() == "Turn 0 of 900"
    assert page.locator(".aiw-turns").inner_text() == "The turns appear here."


def test_a_server_without_the_current_turn_still_works(page) -> None:
    """The dashboard serves new pages at once, but its own new code only after a restart."""
    decision = {"turn": 3, "source": "model", "action": {"type": "attack", "ref": "FF000F5C"}}
    old = _bodies({"now": None}, situation={"decision": decision})
    _open(page, "/#ai?s=a", old)
    assert page.locator(".aiw-now h1").inner_text() == "Fighting an enemy"
    old["/api/ai/sessions/a"].pop("situation")
    _open(page, "/#ai?s=a", old)
    assert page.locator(".aiw-state").inner_text().split("\n")[0] == "Last finished turn"
    assert page.locator(".aiw-now h1").inner_text() == "Healing"


def test_a_finished_session_tells_how_it_went(page) -> None:
    _open(page, "/#ai?s=a", _bodies({
        "active": False, "now": None, "outcome": "progressed", "stop_reason": "max_turns", "model_turns": 195,
        "outcome_headline": "Progressed · 1 quest advanced · 13 foes killed",
    }))  # fmt: skip
    assert page.locator(".aiw-now h1").inner_text() == "Progressed"
    assert page.locator(".aiw-why").inner_text() == "1 quest advanced, 13 foes killed."
    assert page.locator(".aiw-extra").inner_text() == "Why it stopped: The limit of turns."
    for name in ("Pause live picture", "Record"):
        assert page.get_by_role("button", name=name).count() == 0
    page.get_by_role("button", name="Run", exact=True).click()
    assert page.get_by_role("button", name="Stop run").count() == 0


def test_panels_take_the_place_of_the_turns_and_are_remembered(page) -> None:
    _open(page, "/#ai?s=a", _bodies())
    assert page.locator('[data-panel="Guide"]').count() == 0
    for name in ("Goals", "Character", "Gear", "Tactics", "Run"):
        page.locator(f'[data-panel="{name}"]').click()
        assert page.locator(".aiw-panel h2").inner_text() == name
        assert page.locator(".aiw-panel-body").inner_text().strip()
    assert page.locator(".aiw-turns").is_hidden()
    goals = [{"goal": "Quests", "horizon": "now", "why": "Many words. " * 40}]
    _open(page, "/#ai?s=a", _bodies(plan={"tracked": True, "goals": goals}))
    page.locator('[data-panel="Goals"]').click()
    long = page.locator(".aip-fold summary span")
    short = long.bounding_box()["height"]
    long.click()  # a click inside a panel is not one on its button: the panel stays
    assert long.bounding_box()["height"] > 2 * short
    page.evaluate("bodies['/api/ai/sessions/a'].plan.goals[0].why += 'New.'; tick()")
    page.wait_for_function("document.querySelector('.aip-fold').textContent.endsWith('New.')")
    assert long.bounding_box()["height"] > 2 * short  # still open after a change
    page.locator('[data-panel="Run"]').click()
    _open(page, "/#ai?s=b", _bodies())
    assert page.locator(".aiw-panel h2").inner_text() == "Run"
    page.get_by_role("button", name="Close and show turns").click()
    assert page.locator(".aiw-panel").is_hidden() and page.locator(".aiw-turns").is_visible()


def test_stopping_a_run_needs_a_second_click(page) -> None:
    _open(page, "/#ai?s=a", _bodies())
    page.locator('[data-panel="Run"]').click()
    page.get_by_role("button", name="Stop run…").click()
    assert page.evaluate("document.activeElement.textContent") == "Keep running"
    page.keyboard.press("Enter")
    assert page.evaluate("sent") == []
    page.get_by_role("button", name="Stop run…").click()
    page.get_by_role("button", name="Stop run", exact=True).click()
    page.wait_for_function("sent.length > 0")
    assert page.evaluate("sent") == [["/api/ai/sessions/a/stop", {}]]


def test_record_starts_and_stops(page) -> None:
    bodies = _bodies({"video": True})
    bodies = {"/api/ai/sessions/a/recording": {"recording": {"state": "recording", "seconds": 0}}, **bodies}
    _open(page, "/#ai?s=a", bodies)
    page.get_by_role("button", name="Record").click()
    on = page.get_by_role("button", name="Stop recording 0:00")
    on.wait_for()
    page.evaluate("""() => { bodies['/api/ai/sessions/a/recording'].recording =
        {state: 'done', seconds: 65, bytes: 2500000, path: 'E:/r.mp4'}; }""")
    on.click()
    page.get_by_role("button", name="Record", exact=True).wait_for()
    assert [body for _, body in page.evaluate("sent")] == [{"on": True}, {"on": False}]


def test_tactics_name_every_enemy_nearby(page) -> None:
    foe = {"ref": "FF000DC0", "type": "NPC_", "name": "Bandit", "dist": 44, "bearing_deg": -1.5, "dz": 33,
           "hp": 11.6, "intent": "in_reach"}
    belief = {"hostiles": [foe, {**foe, "name": "NPC_", "bearing_deg": 170}], "combat_geometry": {
        "live_hostiles": 3, "in_reach_now": 2}, "tactical_spots": [{"id": "P1", "label": "Door", "score": 1}]}
    waiting = {"type": "CREA", "name": "Mud Crab", "dist": 1963, "bearing_deg": 63, "health_pct": 100}
    seen = {"mode": "game", "cell": "00003156", "recent_areas": ["Weye", "00003156", "000031B1"]}
    bodies = _bodies(situation={"mode": None, "belief": belief, "unaware": [waiting], "forecast": {}},
                     observation=seen, equipment={"weapons": [{"name": "Rusty Iron War Axe"}]})
    _open(page, "/#ai?s=a", bodies)
    page.locator('[data-panel="Tactics"]').click()
    text = page.locator(".aiw-panel-body").inner_text()
    for words in ("Enemies nearby", "Bandit\n12 health\n44 units away, straight ahead, in reach",
                  "Someone\n", "And 1 more",
                  "Mud Crab\n100%\n1963 units away, 63° to the right, has not noticed the character",
                  "Places to fight from", "Near Weye", "Weye → open country", "In hand: Rusty Iron War Axe"):
        assert words in text, text
    assert "None nearby" not in text and "Situation model" not in text
    belief["hostiles"], belief["combat_geometry"] = [], {}
    _open(page, "/#ai?s=a", _bodies(situation={"mode": "rt-play", "belief": belief, "forecast": {}}))
    page.locator('[data-panel="Tactics"]').click()
    text = page.locator(".aiw-panel-body").inner_text()
    assert "None nearby." in text and "Places to fight from" not in text


def test_live_tabs_use_character_names_and_cards_keep_run_names(page) -> None:
    bodies = _bodies({"character_name": "Elara", "label": "Gate run"})
    other = bodies["/api/ai/sessions?"]["active"][1]
    other.update(character_name="Veyra", label=None)
    _open(page, "/#ai?s=a", bodies)
    assert page.locator(".aiw-tabs b").all_inner_texts() == ["Elara", "Veyra"]
    assert page.locator(".aiw-tabs a").nth(1).get_attribute("href") == "#ai?s=b"
    assert page.locator(".aiw-switch b").text_content() == "Switch to Veyra"
    assert page.title().startswith("Elara")
    _open(page, "/#ai?all=1", bodies)
    assert page.locator(".ai-card .ai-location").first.inner_text().startswith("Gate run,")
    assert page.locator(".ai-card .ai-location").last.inner_text().startswith("b,")


def test_all_sessions_show_level_in_gold_then_name_and_alignment(page) -> None:
    bodies = _bodies({"character_name": "Elara", "alignment": "chaotic_good"})
    done = {**SESSION, "session_id": "z", "active": False, "outcome": "died"}
    bodies["/api/ai/sessions?"]["recent"] = [{**done, "character_name": "Veyra", "level": 4,
                                              "alignment": "true_neutral"},
                                             {**done, "session_id": "y", "level": None}]
    _open(page, "/#ai?all=1", bodies)
    who = page.locator(".ai-card .ai-character").first
    assert who.inner_text().split() == ["5", "Elara", "Chaotic", "Good"]
    level, name = who.locator("i"), who.locator("b")
    assert level.bounding_box()["x"] < name.bounding_box()["x"]
    color = "e => getComputedStyle(e).color"
    assert level.evaluate(color) != name.evaluate(color)
    listed = page.locator("td.ai-character").all_inner_texts()
    assert [cell.split() for cell in listed] == [["4", "Veyra", "True", "Neutral"], ["–"]]
    _open(page, "/#ai?s=a", bodies)
    assert page.locator(".aiw-who .ai-compass").inner_text() == "Chaotic Good"


def test_all_sessions_says_what_they_were_doing(page) -> None:
    def calls(n: int, **more: Any) -> dict[str, Any]:
        return {"calls": n, "tokens": 1000 * n, "usd": 0.0001 * n, **more}

    doing = {"explore": calls(40, played_s=80_000), "fight": calls(20, played_s=30_000),
             "talk": calls(10, played_s=50), "gather": calls(5, played_s=1200),
             "work": calls(6, played_s=25_000), "stand_by": calls(9, played_s=9)}
    usage = {"minute": calls(1), "hour": calls(2), "today": calls(3), "all": calls(100), "sessions": [],
             "for": {"choice": calls(90), "test": calls(10)}}
    _open(page, "/#ai?all=1", {"/api/ai/usage": {**usage, "doing": doing},
                               "/api/ai/sessions?": {"active": [], "recent": []}})
    table = page.locator(".ai-usage table").nth(1)
    assert table.locator("tbody th").all_inner_texts() == [
        "Travelling and exploring", "Fighting and healing", "Training, crafting, trading",
        "Looting and gathering", "Talking to people"]  # the most time first
    first = table.locator("tbody tr").first.locator("td").all_inner_texts()
    assert first == ["40", "40,000", "22h 13m", "$0.004"]
    hint = table.locator("thead th").first.get_attribute("title")
    assert "9 calls that chose to stand by, 10 tests" in hint
