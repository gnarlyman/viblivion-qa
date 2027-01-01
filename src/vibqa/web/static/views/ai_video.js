/** Live video of one AI session: H.264 over a WebSocket into a <video> element (Media Source Extensions,
 * which also work on plain-http LAN addresses, unlike WebCodecs).
 *
 * The player stays close to the newest frame: just far enough behind to play through the short stops of the game
 * and an uneven connection. It plays a little faster or slower to stay there, and jumps when it is far behind. It keeps no connection while the tab is hidden, and the server stops encoding when nobody
 * watches. Sound is optional and comes as plain samples, scheduled a moment ahead with Web Audio: decoding it
 * inside the <video> element would make the picture wait for it. */

import { recordVideoMetric } from "../perf_telemetry.js";
import { showToast } from "../api.js";
import { whenGone } from "./ai_shared.js";

const TARGET_S = 0.08; // wanted distance to the newest frame, at least
const MARGIN_S = 0.02; // and this much more than the longest wait for a frame
const MOST_S = 0.4;
const JUMP_S = 0.25; // this much further behind: jump, once, rather than run visibly fast
const START_JUMP_S = 0.06; // and in the first moments, when a jump goes unnoticed
const START_MS = 2000;
const RETRY_MS = 1000;
const STALL_MS = 4500;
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
    if (context.state !== "running") return 0; // the browser waits for a click: do not pile up old sound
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
    this.onMediaError = () => {
      if (this.wanted && this.socket) this.socket.close();
    };
    video.addEventListener("error", this.onMediaError);
    this.onVisibility = () => {
      if (!this.wanted) return;
      if (!document.hidden) this.connect();
      else if (!this.sound) this.disconnect(); // with sound on, keep listening
    };
    document.addEventListener("visibilitychange", this.onVisibility);
  }

  static get supported() { return !!Source?.isTypeSupported('video/mp4; codecs="avc1.64001f"'); }

  start() {
    this.wanted = true;
    if (!LivePlayer.supported) {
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

  /** Browsers start sound only after a click somewhere on the page. Until then it is not `audible`. */
  setSound(on) {
    this.sound = on;
    if (on) {
      if (!this.speaker) {
        this.speaker = new Speaker();
        this.speaker.context.onstatechange = () => this.onSound?.();
      }
      this.speaker.context.resume();
    } else this.speaker?.context.suspend();
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(JSON.stringify({ sound: on }));
  }

  get audible() { return this.sound && this.speaker?.context.state === "running"; }

  destroy() {
    this.stop();
    this.video.removeEventListener("error", this.onMediaError);
    document.removeEventListener("visibilitychange", this.onVisibility);
  }

  armStall() {
    clearTimeout(this.stallTimer);
    if (!this.wanted || !this.socket || document.hidden) return;
    this.stallTimer = setTimeout(() => {
      if (this.wanted && this.socket && !document.hidden) {
        recordVideoMetric("reconnect");
        this.onState("connecting", "Video stalled. Reconnecting.");
        this.socket.close();
      }
    }, STALL_MS);
  }

  connect() {
    this.disconnect();
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    const socket = new WebSocket(`${scheme}://${location.host}/api/ai/sessions/${encodeURIComponent(this.sid)}/video`);
    socket.binaryType = "arraybuffer";
    this.socket = socket;
    const mine = () => this.socket === socket;
    socket.onopen = () => {
      if (mine() && this.sound) socket.send('{"sound": true}');
    };
    socket.onmessage = ({ data }) => {
      if (!mine()) return;
      if (this.mime) this.armStall();
      if (typeof data === "string") this.control(JSON.parse(data));
      else this.media(data);
    };
    socket.onclose = () => {
      if (!mine() || !this.wanted) return;
      clearTimeout(this.stallTimer);
      // The server restarted, or this viewer fell too far behind. Say so when it does not come back.
      this.failed += 1;
      recordVideoMetric("reconnect");
      this.onState("connecting", this.failed > 3 ? "The dashboard does not accept the video connection. Still trying." : "");
      this.retry = setTimeout(() => this.connect(), RETRY_MS);
    };
  }

  disconnect() {
    clearTimeout(this.retry);
    clearTimeout(this.stallTimer);
    const socket = this.socket;
    this.socket = null;
    socket?.close();
    this.buffer = null;
    this.mime = null;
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
      this.failed = 0;
      this.mime = `video/mp4; codecs="${message.codec}"`;
      this.armStall();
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
    if (this.queue.length > 90) { // the tab cannot keep up: start afresh
      if (this.socket?.readyState === WebSocket.OPEN) recordVideoMetric("queue_drop");
      this.socket?.close();
      return;
    }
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
    if (video.currentTime < start || behind > target + jump) {
      video.currentTime = Math.max(start, end - target + TARGET_S / 2);
      recordVideoMetric("seek");
    } else video.playbackRate = behind > target + 0.05 ? 1.03 : behind < target - 0.03 ? 0.97 : 1;
    video.dataset.targetMs = Math.round(target * 1000);
    if (video.paused) video.play().catch(() => {});
    if (!buffer.updating && end - start > 20) buffer.remove(start, end - 8);
  }

  watchFrames() {
    const { video, url } = { video: this.video, url: this.url };
    if (!video.requestVideoFrameCallback) {
      video.addEventListener("playing", () => {
        if (this.wanted) {
          this.failed = 0;
          this.onState("live");
        }
      }, { once: true });
      return;
    }
    let sampledAt = -Infinity;
    const seen = (now, frame) => {
      if (this.url !== url) return;
      if (!this.shown) {
        this.shown = true;
        this.failed = 0;
        this.onState("live");
      }
      // The frame shown at media time t was captured when the stream reached its end, one duration later.
      for (const [end, captured] of this.captured) {
        if (end <= frame.mediaTime * 1000 + 1) continue;
        const latency = Math.round(Date.now() - captured);
        video.dataset.latencyMs = latency;
        if (now - sampledAt >= 500) {
          sampledAt = now;
          recordVideoMetric("sample", { latency_ms: latency, target_ms: Math.round(this.target * 1000) });
        }
        break;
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

export function clock(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  const mm = String(Math.floor(s / 60) % 60).padStart(s >= 3600 ? 2 : 1, "0");
  return `${s >= 3600 ? Math.floor(s / 3600) + ":" : ""}${mm}:${String(s % 60).padStart(2, "0")}`;
}

export function size(bytes) {
  const mb = (bytes || 0) / 1e6;
  return mb >= 1000 ? `${(mb / 1000).toFixed(2)} GB` : `${mb < 10 ? mb.toFixed(1) : Math.round(mb)} MB`;
}

const AGAIN_MS = 3000; // after the stream ended: a restarted game has a new one
const REFUSED_MS = 15000;

/** Live video of one session in `media` (an element with a <video>). It starts by itself as soon as the session
 * has video, and again after the game was restarted. `changed()` runs whenever something to show changes.
 * `sync(session, recordings)` follows the polled state; call it on every poll. */
export function liveView(root, media, sid, changed, { quiet = false } = {}) {
  const video = media.querySelector("video");
  let session = null, since = 0, slow = 0, retryAt = 0;
  const view = {
    state: "off", // off | connecting | live | paused
    message: "", game: null, recording: null, saved: null, hasSound: false, busy: false, wanted: true,
    get can() { return !!session?.active && !!session.video; },
    get sound() { return player.audible; },
    get recorded() { return view.recording ? view.recording.seconds ?? (Date.now() - since) / 1000 : 0; },
  };
  const show = () => {
    // The still stays underneath until the first video frame is on screen. A paused video keeps its last one.
    if (view.state !== "paused") media.classList.toggle("is-live", view.state === "live");
    changed();
  };
  const setRecording = (rec) => {
    const running = rec && ["starting", "recording", "finishing"].includes(rec.state || "recording");
    if (rec && !running) {
      if (view.recording && !quiet) {
        if (rec.state === "error") showToast(`Recording stopped: ${rec.error}`, "error");
        else showToast(`Saved ${clock(rec.seconds)}, ${size(rec.bytes)}: ${rec.path}`, "success");
      }
      view.saved = rec;
    }
    view.recording = running ? rec : null;
    if (running && rec.started_at) since = Date.parse(rec.started_at);
  };
  const player = new LivePlayer(video, sid, {
    onState: (next, info = "") => {
      clearTimeout(slow);
      view.state = next === "ended" || next === "unavailable" ? "off" : next;
      view.message = info;
      if (view.state === "off") {
        view.game = null;
        retryAt = !LivePlayer.supported ? Infinity : Date.now() + (next === "ended" ? AGAIN_MS : REFUSED_MS);
      }
      if (next === "connecting") slow = setTimeout(() => {
        view.message = "Waiting for the game's next picture.";
        show();
      }, 2000);
      show();
    },
    onRecording: (rec) => { setRecording(rec); show(); },
    onGame: (next) => { view.game = next; show(); },
    onInit: (init) => {
      view.hasSound = !!init.sound;
      view.ratio = init.width / init.height;
      show();
    },
  });
  player.onSound = show;
  // Sound was on last time, but the browser wants a click first: any click will do.
  const wake = () => { if (player.sound) player.speaker?.context.resume(); };
  if (!quiet) document.addEventListener("pointerdown", wake);
  whenGone(root, () => {
    clearTimeout(slow);
    document.removeEventListener("pointerdown", wake);
    player.destroy();
  });

  const start = () => {
    if (!quiet && localStorage.getItem(SOUND_KEY) === "1") player.setSound(true);
    player.start();
  };
  return Object.assign(view, {
    sync(next, recordings) {
      session = next;
      view.saved = recordings?.at(-1) || view.saved;
      // While watching, the stream itself reports the recording, and sooner.
      if (view.state !== "live") setRecording(next.recording ? { ...view.recording, ...next.recording } : null);
      if (view.state === "off" && view.wanted && view.can && Date.now() >= retryAt) start();
    },
    /** Watch or leave without the viewer having asked for a pause: tiles that scroll out of sight. */
    want(on) {
      if (view.wanted === on) return;
      view.wanted = on;
      if (!on && view.state !== "off") { clearTimeout(slow); player.stop(); view.state = "off"; view.game = null; show(); }
    },
    pause() {
      clearTimeout(slow);
      video.pause();
      player.stop();
      view.state = "paused";
      view.message = "";
      show();
    },
    resume() {
      view.state = "off";
      retryAt = 0;
      if (view.can) start();
      else show();
    },
    toggleSound() {
      player.setSound(!player.audible);
      localStorage.setItem(SOUND_KEY, player.sound ? "1" : "0");
      show();
    },
    async record() {
      view.busy = true;
      show();
      try {
        const { playRequest } = await import("./ai_start.js");
        const answer = await playRequest(`/api/ai/sessions/${encodeURIComponent(sid)}/recording`, { on: !view.recording });
        setRecording(answer.recording);
      } catch (err) {
        showToast(err.message, "error");
      }
      view.busy = false;
      show();
    },
  });
}
