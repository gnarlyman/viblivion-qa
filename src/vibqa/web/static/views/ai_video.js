/** Live video of one AI session: H.264 over a WebSocket into a <video> element (Media Source Extensions,
 * which also work on plain-http LAN addresses, unlike WebCodecs).
 *
 * The player stays close to the newest frame: just far enough behind to play through the short stops of the game
 * and an uneven connection. It plays a little faster or slower to stay there, and jumps when it is far behind. It keeps no connection while the tab is hidden, and the server stops encoding when nobody
 * watches. Sound is optional and comes as plain samples, scheduled a moment ahead with Web Audio: decoding it
 * inside the <video> element would make the picture wait for it. */

import { showToast } from "../api.js";

const TARGET_S = 0.08; // wanted distance to the newest frame, at least
const MARGIN_S = 0.02; // and this much more than the longest wait for a frame
const MOST_S = 0.4;
const JUMP_S = 0.25; // this much further behind: jump, once, rather than run visibly fast
const START_JUMP_S = 0.06; // and in the first moments, when a jump goes unnoticed
const START_MS = 2000;
const RETRY_MS = 1000;
const SOUND_RATE = 48000;
const LEAD_S = 0.05; // how far ahead sound is scheduled, at least
const SOUND_KEY = "vibqa.video.sound";
const Source = window.MediaSource || window.ManagedMediaSource;

class Speaker {
  constructor() {
    this.context = new AudioContext({ sampleRate: SOUND_RATE, latencyHint: "interactive" });
    this.next = 0;
    this.goal = LEAD_S;
  }

  /** Interleaved stereo. Returns how far ahead it was scheduled, in seconds. */
  play(samples) {
    const { context } = this;
    const count = samples.length / 2;
    const buffer = context.createBuffer(2, count, SOUND_RATE);
    let lead = this.next - context.currentTime;
    if (lead > this.goal + 0.3) return lead; // far behind the picture: skip
    const restart = lead < 0.003; // the game was held, or the network was late
    if (restart) { lead = this.goal; this.next = context.currentTime + lead; }
    for (let c = 0; c < 2; c++) {
      const out = buffer.getChannelData(c);
      for (let i = 0; i < count; i++) out[i] = samples[i * 2 + c] / 32768;
      if (restart) for (let i = 0; i < Math.min(96, count); i++) out[i] *= i / 96;
    }
    const node = context.createBufferSource();
    node.buffer = buffer;
    node.playbackRate.value = lead > this.goal + 0.15 ? 1.03 : lead > this.goal + 0.04 ? 1.01 : 1;
    node.connect(context.destination);
    node.start(this.next);
    this.next += buffer.duration / node.playbackRate.value;
    return lead;
  }
}

export class LivePlayer {
  /** onState(state, info): "connecting" | "live" | "ended" | "unavailable"; onRecording(recording | null);
   * onInit({ width, height, sound }); onGame({ held, speed }). */
  constructor(video, sid, { onState, onRecording, onInit, onGame }) {
    Object.assign(this, { video, sid, onState, onRecording, onInit, onGame });
    this.wanted = false;
    this.sound = false;
    this.failed = 0; // connections in a row that never opened
    this.captured = new Map(); // media time -> capture time, for the latency readout
    video.muted = true;
    video.disableRemotePlayback = true;
    this.onVisibility = () => {
      if (!this.wanted) return;
      if (!document.hidden) this.connect();
      else if (!this.sound) this.disconnect(); // with sound on, keep listening
    };
    document.addEventListener("visibilitychange", this.onVisibility);
  }

  start() {
    this.wanted = true;
    if (!Source?.isTypeSupported('video/mp4; codecs="avc1.64001f"')) {
      this.wanted = false;
      this.onState("unavailable", "This browser cannot play H.264 video.");
      return;
    }
    this.onState("connecting");
    if (!document.hidden) this.connect();
  }

  stop() {
    this.wanted = false;
    this.disconnect();
    this.speaker?.context.close();
    this.speaker = null;
  }

  /** Call it from a click: browsers start sound only then. */
  setSound(on) {
    this.sound = on;
    if (on) {
      this.speaker ||= new Speaker();
      this.speaker.context.resume();
    } else this.speaker?.context.suspend();
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(JSON.stringify({ sound: on }));
  }

  destroy() {
    this.stop();
    document.removeEventListener("visibilitychange", this.onVisibility);
  }

  connect() {
    this.disconnect();
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    const socket = new WebSocket(`${scheme}://${location.host}/api/ai/sessions/${encodeURIComponent(this.sid)}/video`);
    socket.binaryType = "arraybuffer";
    this.socket = socket;
    const mine = () => this.socket === socket;
    socket.onopen = () => {
      this.failed = 0;
      if (mine() && this.sound) socket.send('{"sound": true}');
    };
    socket.onmessage = ({ data }) => {
      if (!mine()) return;
      if (typeof data === "string") this.control(JSON.parse(data));
      else this.media(data);
    };
    socket.onclose = () => {
      if (!mine() || !this.wanted) return;
      // The server restarted, or this viewer fell too far behind. Say so when it does not come back.
      this.failed += 1;
      this.onState("connecting", this.failed > 3 ? "The dashboard does not accept the video connection. Still trying." : "");
      this.retry = setTimeout(() => this.connect(), RETRY_MS);
    };
  }

  disconnect() {
    clearTimeout(this.retry);
    const socket = this.socket;
    this.socket = null;
    socket?.close();
    this.buffer = null;
    this.queue = [];
    this.soonest = Infinity;
    this.late = this.wait = 0;
    this.arrived = null;
    this.captured.clear();
    if (this.url) { URL.revokeObjectURL(this.url); this.url = null; }
  }

  control(message) {
    if (message.type === "recording") return this.onRecording(message.recording);
    if (message.type === "game") return this.onGame(message);
    if (message.type === "init") {
      this.mime = `video/mp4; codecs="${message.codec}"`;
      this.onInit(message);
      return;
    }
    this.stop(); // ended | unavailable
    this.onState(message.type, message.message || message.error || "");
  }

  media(data) {
    const kind = String.fromCharCode(new Uint8Array(data, 0, 1)[0]);
    if (kind === "I") {
      this.queue = [new Uint8Array(data, 1)];
      if (this.buffer) { // the game changed its resolution
        this.pendingMime = this.mime;
        this.pump();
      } else this.open();
      return;
    }
    if (kind === "S") {
      if (this.sound && this.speaker) {
        const lead = this.speaker.play(new Int16Array(data.slice(9)));
        this.video.dataset.soundLeadMs = Math.round(lead * 1000);
      }
      return;
    }
    this.measure(new DataView(data).getFloat64(2, true));
    if (document.hidden) return; // only listening; the picture starts afresh when the page is shown
    if (this.queue.length > 90) { this.socket?.close(); return; } // the tab cannot keep up: start afresh
    this.newest = { captured: new DataView(data).getFloat64(2, true) };
    this.queue.push(new Uint8Array(data, 10));
    this.pump();
  }

  /** The longest wait for a frame lately decides how far behind the newest one to stay. */
  measure(captured) {
    const age = Date.now() - captured; // the clocks of both machines may differ: only the change counts
    this.soonest = Math.min(this.soonest + 0.05, age);
    this.late = Math.max(age - this.soonest, this.late * 0.997); // forgets half of it in 8 s
    const now = performance.now();
    const wait = now - (this.arrived ?? now);
    this.arrived = now;
    this.wait = Math.max(wait < MOST_S * 1000 ? wait : 0, this.wait * 0.997);
    if (this.speaker) this.speaker.goal = Math.min(MOST_S, Math.max(LEAD_S, this.late / 1000 + 0.02));
  }

  get target() { return Math.min(MOST_S, Math.max(TARGET_S, this.wait / 1000 + MARGIN_S)); }

  open() {
    const source = new Source();
    this.captured.clear();
    if (this.url) URL.revokeObjectURL(this.url);
    this.url = URL.createObjectURL(source);
    this.shown = false;
    this.opened = performance.now();
    source.addEventListener("sourceopen", () => {
      if (!this.socket || source.readyState !== "open") return;
      this.buffer = source.addSourceBuffer(this.mime);
      this.buffer.addEventListener("updateend", () => { this.follow(); this.pump(); });
      this.pump();
    }, { once: true });
    this.video.src = this.url;
    this.watchFrames();
  }

  pump() {
    const buffer = this.buffer;
    if (!buffer || buffer.updating || !this.queue.length) return;
    try {
      if (this.pendingMime) { buffer.changeType(this.pendingMime); this.pendingMime = null; }
      const parts = this.queue.splice(0);
      if (parts.length === 1) { buffer.appendBuffer(parts[0]); return; }
      const all = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
      let at = 0;
      for (const part of parts) { all.set(part, at); at += part.length; }
      buffer.appendBuffer(all);
    } catch {
      this.socket?.close(); // a broken media pipeline: reconnect with a new one
    }
  }

  follow() {
    const { video, buffer } = this;
    if (!buffer || !buffer.buffered.length) return;
    const start = buffer.buffered.start(0);
    const end = buffer.buffered.end(buffer.buffered.length - 1);
    if (this.newest) {
      this.captured.set(Math.round(end * 1000), this.newest.captured);
      if (this.captured.size > 240) this.captured.delete(this.captured.keys().next().value);
    }
    const { target } = this;
    const behind = end - video.currentTime;
    const jump = performance.now() - this.opened < START_MS ? START_JUMP_S : JUMP_S;
    if (video.currentTime < start || behind > target + jump) video.currentTime = Math.max(start, end - target + TARGET_S / 2);
    else video.playbackRate = behind > target + 0.05 ? 1.03 : behind < target - 0.03 ? 0.97 : 1;
    video.dataset.targetMs = Math.round(target * 1000);
    if (video.paused) video.play().catch(() => {});
    if (!buffer.updating && end - start > 20) buffer.remove(start, end - 8);
  }

  watchFrames() {
    const { video, url } = { video: this.video, url: this.url };
    if (!video.requestVideoFrameCallback) {
      video.addEventListener("playing", () => { if (this.wanted) this.onState("live"); }, { once: true });
      return;
    }
    const seen = (now, frame) => {
      if (this.url !== url) return;
      if (!this.shown) { this.shown = true; this.onState("live"); }
      // The frame shown at media time t was captured when the stream reached its end, one duration later.
      for (const [end, captured] of this.captured) {
        if (end > frame.mediaTime * 1000 + 1) { video.dataset.latencyMs = Math.round(Date.now() - captured); break; }
      }
      video.requestVideoFrameCallback(seen);
    };
    video.requestVideoFrameCallback(seen);
  }
}

const prepared = new Map(); // session -> when

/** Starting the streamer takes a moment, so do it when the pointer reaches a watch button. */
export function prepareVideo(sid) {
  if (Date.now() - (prepared.get(sid) || 0) < 15000) return;
  prepared.set(sid, Date.now());
  fetch(`/api/ai/sessions/${encodeURIComponent(sid)}/video`, { method: "POST", headers: { "X-Vibqa-Action": "play" } })
    .catch(() => {});
}

function clock(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  const mm = String(Math.floor(s / 60) % 60).padStart(2, "0");
  return `${s >= 3600 ? Math.floor(s / 3600) + ":" : ""}${mm}:${String(s % 60).padStart(2, "0")}`;
}

function size(bytes) {
  const mb = (bytes || 0) / 1e6;
  return mb >= 1000 ? `${(mb / 1000).toFixed(2)} GB` : `${mb < 10 ? mb.toFixed(1) : Math.round(mb)} MB`;
}

/** The controls under the picture of a session. `sync(session, recordings)` follows the polled state. */
export function videoControls(root, sid, autoplay) {
  const media = root.querySelector(".ai-view-media");
  const video = media.querySelector("video");
  const bar = root.querySelector(".ai-video-bar");
  bar.innerHTML = `<button type="button" class="btn btn-primary btn-sm" data-do="watch">Watch live</button>
    <button type="button" class="btn btn-sm" data-do="record"><span class="ai-rec-dot"></span><span>Record</span></button>
    <button type="button" class="btn btn-sm btn-ghost" data-do="sound" hidden></button>
    <button type="button" class="btn btn-sm btn-ghost" data-do="full" hidden>Full screen</button>
    <span class="ai-video-note mono"></span>
    <a class="ai-video-settings" href="#settings">Recording settings</a>`;
  const [watch, record, sound, full] = ["watch", "record", "sound", "full"].map((n) => bar.querySelector(`[data-do=${n}]`));
  const note = bar.querySelector(".ai-video-note");
  let state = "off", message = "", recording = null, saved = null, busy = false, session = null, since = 0;
  let hasSound = false, slow = 0, game = null;
  const why = document.createElement("span");
  why.className = "live-why";
  media.append(why);

  const paint = () => {
    const can = !!session?.active && !!session.video;
    const on = state === "live" || state === "connecting";
    media.classList.toggle("is-live", state === "live");
    why.textContent = state !== "live" || !game ? "" : game.held ? "AI is thinking" : game.speed > 1 ? `${game.speed}× speed` : "";
    why.title = game?.held ? "The game waits for the model's next decision." : "The game's clock runs faster during chores.";
    watch.textContent = state === "connecting" ? "Connecting…" : on ? "Stop live" : "Watch live";
    watch.classList.toggle("btn-primary", !on);
    watch.disabled = !on && !can;
    full.hidden = state !== "live";
    sound.hidden = state !== "live" || !hasSound;
    sound.textContent = player.sound ? "Mute" : "Unmute";
    record.disabled = busy || (!recording && !can);
    record.classList.toggle("is-recording", !!recording);
    record.lastElementChild.textContent = recording ? "Stop recording" : "Record";
    bar.hidden = !!session && !session.active && !saved;
    watch.hidden = record.hidden = !!session && !session.active;
    let text = message;
    if (recording) {
      const seconds = recording.seconds ?? (Date.now() - since) / 1000;
      text = `Recording ${clock(seconds)}${recording.bytes ? ` · ${size(recording.bytes)}` : ""}`;
    } else if (!text && saved) {
      text = saved.state === "error" ? `Recording stopped: ${saved.error}`
        : `Saved ${clock(saved.seconds)} · ${size(saved.bytes)} · ${saved.path}`;
    } else if (!text && session?.active && !session.video) {
      text = session.state === "playing" ? "This run started before live video was available. New runs have it."
        : "Live video starts with the game.";
    }
    if (note.textContent !== text) { note.textContent = text; note.title = text; }
  };
  const setRecording = (rec) => {
    const running = rec && ["starting", "recording", "finishing"].includes(rec.state || "recording");
    if (rec && !running) saved = rec;
    recording = running ? rec : null;
    if (running && rec.started_at) since = Date.parse(rec.started_at);
    paint();
  };
  const player = new LivePlayer(video, sid, {
    onState: (next, info = "") => {
      state = next === "ended" || next === "unavailable" ? "off" : next;
      message = next === "ended" ? (info ? `Live video ended: ${info}` : "Live video ended.") : info;
      clearTimeout(slow);
      if (state === "connecting") slow = setTimeout(() => {
        message = "Waiting for the game's next picture. It stands still while the model thinks.";
        paint();
      }, 2000);
      paint();
    },
    onRecording: setRecording,
    onGame: (next) => { game = next; paint(); },
    onInit: (init) => {
      media.style.aspectRatio = `${init.width} / ${init.height}`;
      hasSound = !!init.sound;
      paint();
    },
  });

  const begin = () => {
    message = "";
    if (localStorage.getItem(SOUND_KEY) === "1") player.setSound(true);
    player.start();
  };
  sound.addEventListener("click", () => {
    player.setSound(!player.sound);
    localStorage.setItem(SOUND_KEY, player.sound ? "1" : "0");
    paint();
  });
  for (const button of [watch, record]) {
    button.addEventListener("pointerenter", () => { if (state === "off" && !button.disabled) prepareVideo(sid); });
  }
  watch.addEventListener("click", () => {
    if (state === "off") begin();
    else { clearTimeout(slow); player.stop(); state = "off"; message = ""; paint(); }
  });
  const fullScreen = () => (document.fullscreenElement ? document.exitFullscreen() : video.requestFullscreen?.());
  full.addEventListener("click", fullScreen);
  video.addEventListener("dblclick", fullScreen);
  record.addEventListener("click", async () => {
    busy = true;
    paint();
    try {
      const { playRequest } = await import("./ai_start.js");
      const answer = await playRequest(`/api/ai/sessions/${encodeURIComponent(sid)}/recording`, { on: !recording });
      message = "";
      setRecording(answer.recording);
    } catch (err) {
      showToast(err.message, "error");
    }
    busy = false;
    paint();
  });

  const gone = new MutationObserver(() => {
    if (root.isConnected) return;
    gone.disconnect();
    player.destroy();
  });
  gone.observe(root.parentNode, { childList: true });
  if (autoplay) begin();
  paint();
  return {
    live: () => state === "live",
    sync(next, recordings) {
      session = next;
      saved = recordings?.at(-1) || saved;
      // While watching, the stream itself reports the recording, and sooner.
      if (state !== "live") setRecording(next.recording ? { ...recording, ...next.recording } : null);
      else paint();
    },
  };
}
