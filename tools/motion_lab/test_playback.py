"""Exercise the offline player with synthetic recordings and a delayed frame."""

import io
import json
from pathlib import Path

import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright


@pytest.fixture
def playback():
    template = Path(__file__).with_name("review.html").read_text(encoding="utf8")
    runs = [
        dict(
            summary=dict(name="s_motion_tp_arc_5", run=run, fps=120),
            frames=[
                dict(label=offset + frame, time=frame / 120, flow=[frame, 0, 30]) for frame in range(1, 25)
            ],
        )
        for run, offset in ((1, 0), (2, 0), (3, 100))
    ]
    html = template.replace("/*RUNS*/[]", json.dumps(runs)).replace(
        "<!--PRESETS-->",
        '<option value="1,2">Playback</option><option value="1,3">Other recording</option>',
    )
    pixel = io.BytesIO()
    Image.new("RGB", (2, 2)).save(pixel, format="PNG")
    png = dict(content_type="image/png", body=pixel.getvalue())
    pending = []
    errors = []
    hold = True

    def reply(route):
        url = route.request.url
        if url.endswith("review.html"):
            route.fulfill(content_type="text/html", body=html)
        elif hold and url.endswith("vib_run_2/vib_f00004.png"):
            pending.append(route)
        else:
            route.fulfill(**png)

    def release():
        nonlocal hold
        assert pending, "The delayed comparison frame must have been requested"
        hold = False
        while pending:
            route = pending.pop()
            if route.request.failure is None:
                route.fulfill(**png)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.route("**/*", reply)
            page.goto("http://localhost/motion/review.html")
            yield page, release
            assert not errors
        finally:
            browser.close()


def _expect_frame(page, number, *, right_label=None):
    expect(page.locator("#num")).to_have_text(f"{number} / 24")
    expect(page.locator("#bar")).to_have_value(str(number - 1))
    screens = page.locator("canvas.screen")
    expect(screens).to_have_count(2)
    expect(screens.nth(0)).to_have_attribute("data-label", str(number))
    expect(screens.nth(1)).to_have_attribute("data-label", str(right_label or number))


def _seek(page, number):
    page.locator("#bar").evaluate(
        "(el, index) => {el.value = index; el.dispatchEvent(new Event('input'));}",
        number - 1,
    )


def test_playback_buffers_entire_comparison_before_advancing(playback):
    page, release = playback
    _expect_frame(page, 1)
    expect(page.locator("#speed")).to_have_value("all")
    assert set(page.locator("#speed option").evaluate_all("options => options.map(o => o.value)")) == {
        "all",
        "real",
        "half",
        "quarter",
        "20",
        "10",
        "5",
    }
    expect(page.locator("#loop")).to_be_checked()
    page.locator("#loop").uncheck()
    page.select_option("#speed", "20")

    page.click("#play")
    expect(page.locator("#buffer")).to_contain_text("Buffering")
    # At 20 FPS a progressive player would have reached the third frame by now.
    page.wait_for_timeout(150)
    _expect_frame(page, 1)
    release()
    _expect_frame(page, 24)
    expect(page.locator("#play")).to_have_text("Play")


def test_buffer_can_be_paused_and_stale_seek_cannot_replace_newer_frame(playback):
    page, release = playback
    _expect_frame(page, 1)
    page.click("#play")
    expect(page.locator("#buffer")).to_contain_text("Buffering")
    page.click("#play")
    expect(page.locator("#play")).to_have_text("Play")

    page.click("#next")
    _expect_frame(page, 2)
    page.click("#back")
    _expect_frame(page, 1)
    _seek(page, 4)
    expect(page.locator("#num")).to_have_text("1 / 24")
    _seek(page, 18)
    _expect_frame(page, 18)

    release()
    page.wait_for_timeout(150)
    _expect_frame(page, 18)
    expect(page.locator("#play")).to_have_text("Play")


def test_switching_comparisons_cancels_old_buffers_and_default_loop_wraps(playback):
    page, release = playback
    _expect_frame(page, 1)
    page.click("#play")
    expect(page.locator("#buffer")).to_contain_text("Buffering")
    page.wait_for_timeout(150)

    page.select_option("#preset", "1,3")
    _expect_frame(page, 1, right_label=101)
    release()
    page.wait_for_timeout(150)
    _expect_frame(page, 1, right_label=101)
    expect(page.locator("#play")).to_have_text("Play")

    page.locator("#num").evaluate(
        """
        number => {
          window.playbackFrames = [];
          new MutationObserver(() => {
            window.playbackFrames.push(parseInt(number.textContent, 10));
          }).observe(number, {childList: true, characterData: true, subtree: true});
        }
        """
    )
    page.click("#play")
    page.wait_for_function(
        "window.playbackFrames.some((frame, i, frames) => frames[i - 1] >= 20 && frame <= 4)",
        timeout=5000,
    )
    page.click("#play")
    expect(page.locator("#play")).to_have_text("Play")
    sequence = page.evaluate("window.playbackFrames")
    assert sequence[:25] == [*range(1, 25), 1]


def test_preload_and_link_to_custom_frame(playback):
    page, _ = playback
    _expect_frame(page, 1)
    assert page.url.endswith("#pair=1,2&frame=1")
    page.select_option("#preset", "1,3")
    expect(page.locator("#buffer")).to_have_text("Ready")
    assert page.url.endswith("#pair=1,3&frame=1")
    _seek(page, 13)
    _expect_frame(page, 13, right_label=113)
    assert page.url.endswith("#pair=1,3&frame=13")
    # Simulate a browser blocking clipboard writes without touching the OS clipboard.
    page.evaluate("document.execCommand = () => false")
    page.click("#copy")
    expect(page.locator("#link")).to_be_visible()
    expect(page.locator("#ref")).to_contain_text("V#1 / V#3")
    link = page.locator("#link").input_value()
    assert link.endswith("#pair=1,3&frame=13")
    assert link == page.url
    page.goto("about:blank")
    page.goto(link)
    _expect_frame(page, 13, right_label=113)
    expect(page.locator("#play")).to_have_text("Play")
    expect(page.locator("#preset")).to_have_value("1,3")


def test_embedded_selection_updates_address_and_survives_reload(playback):
    page, _ = playback
    static = Path(__file__).resolve().parents[2] / "src/vibqa/web/static"
    shell = """<main></main><script type="module">
        import {renderMotion} from '/views/motion.js';
        renderMotion(document.querySelector('main'));
    </script>"""
    lab = dict(id="demo", label="Demo", review_url="/api/motion/demo/review.html")
    page.route("**/app", lambda r: r.fulfill(content_type="text/html", body=shell))
    page.route("**/api/motion", lambda r: r.fulfill(json={"labs": [lab]}))
    for path in ("views/motion.js", "api.js"):
        page.route(
            "**/" + path,
            lambda r, request, file=static / path: r.fulfill(path=file, content_type="text/javascript"),
        )
    base = "http://localhost/app#motion"
    page.goto(base)
    player = page.frame_locator("iframe.motion-player")
    expect(page).to_have_url(base + "?lab=demo&pair=1,2&frame=1")
    player.locator("#preset").select_option("1,3")
    expect(page).to_have_url(base + "?lab=demo&pair=1,3&frame=1")
    _seek(player, 13)
    expect(page).to_have_url(base + "?lab=demo&pair=1,3&frame=13")
    expect(page.locator("[data-open-motion]")).to_have_attribute(
        "href", "http://localhost/api/motion/demo/review.html#pair=1,3&frame=13"
    )
    page.reload()
    _expect_frame(player, 13, right_label=113)
