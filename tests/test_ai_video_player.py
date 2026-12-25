"""The live video player (static/views/ai_video.js) against a simulated network and decoder.

The page's clock is simulated too, so a minute of video takes a moment and always runs the same way.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from vibqa.web import ai as ai_web

STATIC = Path(ai_web.__file__).with_name("static")

# 30 pictures/s, handed over at the times gaps() says; the decoder keeps `held` of them back.
SIMULATION = """async ([gapsSource, held, seconds]) => {
  const { LivePlayer } = await import("/views/ai_video.js");
  const gaps = eval(gapsSource);
  let now = 1000;
  performance.now = () => now;
  Date.now = () => now;
  const FRAME = 1 / 30;
  class Video extends EventTarget {
    dataset = {}; at = 0; end = 0; playbackRate = 1; paused = false; jumps = [];
    getVideoPlaybackQuality() { return { totalVideoFrames: 0, droppedVideoFrames: 0 }; }
    get currentTime() { return this.at; }
    set currentTime(to) { this.jumps.push(now); this.at = to; }
  }
  const video = new Video();
  const player = new LivePlayer(video, "run", { onState() {}, onRecording() {}, onInit() {}, onGame() {} });
  player.disconnect();
  const sent = [];
  player.socket = {
    readyState: 1, send: (text) => sent.push(JSON.parse(text)), close() { throw new Error("closed"); },
  };
  player.buffer = {
    updating: false, remove() {}, buffered: { length: 1, start: () => 0, end: () => video.end },
    appendBuffer(data) { video.end += FRAME * data.length; player.follow(); },
  };
  player.opened = player.shown = now;
  const picture = () => {
    const data = new ArrayBuffer(11);
    new DataView(data).setUint8(0, "F".charCodeAt(0));
    new DataView(data).setFloat64(2, now, true);
    return data;
  };
  let waiting = true, made = 0, arrives = now, network = [];
  let frozen = 0, stalls = 0, behind = [], normal = 0, steps = 0;
  const from = now + 10000, until = now + seconds * 1000; // the first 10 s: it learns
  for (; now < until; now += 5) {
    while (made * FRAME * 1000 <= now - 1000) { network.push(picture()); made += 1; }
    if (now >= arrives) {
      const come = network;
      network = [];
      for (const data of come) player.media(data);
      arrives = now + gaps();
    }
    const can = video.at + 0.005 * video.playbackRate <= video.end - held * FRAME;
    if (can === waiting) {
      waiting = !can;
      if (waiting && now > from) stalls += 1;
      video.dispatchEvent(new Event(waiting ? "waiting" : "playing"));
    }
    if (can) video.at += 0.005 * video.playbackRate;
    if (now <= from) continue;
    steps += 1;
    if (!can) frozen += 0.005;
    if (video.playbackRate === 1) normal += 1;
    behind.push(made * FRAME - video.at);
  }
  behind.sort((a, b) => a - b);
  const jumps = video.jumps.filter((at) => at > from).length;
  return { frozen, stalls, jumps, normal: normal / steps, behind: behind[behind.length >> 1], sent };
}"""

STEADY = "() => 5"
# A phone's radio sleeps between two beacons, and now and then for longer.
BURSTS = "(() => { let n = 0; return () => 100 + (n = (n * 37 + 11) % 150); })()"
GAPS = "(() => { let n = 0; return () => (++n % 9 ? 20 + (n * 53) % 130 : 500 + (n * 97) % 500); })()"


@pytest.fixture(scope="module")
def browser() -> Iterator:
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        if not Path(p.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the video player check")
        yield p.chromium.launch()


def play(browser, gaps: str, held: int = 0, seconds: int = 70) -> dict:
    def serve(route) -> None:
        path = STATIC / route.request.url.removeprefix("http://qa/")
        if path.is_file():
            route.fulfill(content_type="text/javascript", body=path.read_text(encoding="utf-8"))
        else:
            route.fulfill(content_type="text/html", body="<main></main>")

    page = browser.new_page()
    page.route("http://qa/**", serve)
    page.goto("http://qa/")
    try:
        return page.evaluate(SIMULATION, [gaps, held, seconds])
    finally:
        page.close()


@pytest.mark.parametrize(("gaps", "held", "behind"), [
    (STEADY, 0, 0.12), (STEADY, 3, 0.25), (STEADY, 6, 0.35), (BURSTS, 0, 0.35), (BURSTS, 6, 0.6),
    (GAPS, 0, 1.2), (GAPS, 6, 1.5),
], ids=["steady", "steady-held3", "steady-held6", "bursts", "bursts-held6", "gaps", "gaps-held6"])
def test_video_runs_evenly_on_a_phone(browser, gaps: str, held: int, behind: float) -> None:
    """It once took every burst for a delay, jumped, ran dry and jumped again (AI-465)."""
    result = play(browser, gaps, held)
    told = {k: v for k, v in result.items() if k != "sent"}
    assert result["jumps"] == 0 and result["stalls"] <= 3 and result["frozen"] < 0.6, told
    assert result["normal"] > 0.8 and result["behind"] < behind, told


def test_a_long_delay_is_made_up_in_one_jump(browser) -> None:
    once = "(() => { let n = 0; return () => (n++ === 2000 ? 3000 : 5); })()"
    result = play(browser, once)
    assert result["stalls"] == 1 and result["jumps"] == 1 and result["behind"] < 0.3, result
    report = result["sent"][0]["report"]  # the server's log says so
    assert report["stalls"] == 1 and set(report) >= {"jumps", "held_ms", "reserve_ms", "latency_ms", "phone"}
