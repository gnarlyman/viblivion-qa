/** Live video of one AI session: H.264 over a WebSocket into a <video> element (Media Source Extensions,
 * which also work on plain-http LAN addresses, unlike WebCodecs).
 *
 * The player stays close to the newest frame. What counts is the reserve: how much was left to play when the next
 * frame came, at the worst moment of the last seconds. The game stops now and then, and a phone gets its data in
 * bursts, so a full buffer right after a burst says nothing. Only a reserve that stayed too large is played off, a
 * little faster, or skipped in one jump. After a stall the player keeps more. Many phones' decoders also hold some
 * pictures back: what is still there when the video stalls is their share, and it cannot be played off. The player
 * keeps no connection while the tab is hidden, and the server stops encoding when nobody watches.
 *
 * Sound is optional and comes as plain samples, scheduled a moment ahead with Web Audio: decoding it inside the
 * <video> element would make the picture wait for it. */

import { showToast } from "../api.js";
import { whenGone } from "./ai_shared.js";

const RESERVE_S = 0.03; // wanted at the worst moment, on top of what the decoder holds
const MOST_S = 0.6; // and at most, after stalls
const STALL_S = 0.1; // more after a stall: as long as it was, up to this
const SEEN_S = 0.1; // shorter ones hardly show: the game itself stops that long
const LOOK_S = 8; // the worst moment of this long
const JUMP_S = 0.5; // too much by this: jump, once, rather than run visibly fast
const FAR_S = 1.5; // and by this: do not wait for LOOK_S
const START_S = 2; // in the first moments a jump goes unnoticed
const RETRY_MS = 1000;
const SOUND_RATE = 48000;
const LEAD_S = 0.05; // how far ahead sound is scheduled, at least
const MOST_LEAD_S = 1;
const REPORT_MS = 10000;
const SOUND_KEY = "vibqa.video.sound";
const Source = window.MediaSource || window.ManagedMediaSource;

class Speaker {
  constructor() {
    this.context = new AudioContext({ sampleRate: SOUND_RATE, latencyHint: "interactive" });
    this.next = 0;
    this.goal = LEAD_S;
  }

  /** Interleaved stereo that came `late` seconds later than the fastest did. Returns how far ahead it was
   * scheduled, in seconds. */
  play(samples, late) {
    const { context } = this;
    if (context.state !== "running") return 0; // the browser waits for a click: do not pile up old sound
    const count = samples.length / 2;
    const buffer = context.createBuffer(2, count, SOUND_RATE);
    let lead = this.next - context.currentTime;
    const wanted = Math.max(0.01, this.goal - late); // in a burst the oldest sound is due first
    if (lead > wanted + 0.3) return lead; // far behind the picture: skip
    const restart = lead < 0.003; // the game was held, or the network was late
    if (restart) { lead = wanted; this.next = context.currentTime + lead; }
    for (let c = 0; c < 2; c++) {
      const out = buffer.getChannelData(c);
      for (let i = 0; i < count; i++) out[i] = samples[i * 2 + c] / 32768;
      if (restart) for (let i = 0; i < Math.min(96, count); i++) out[i] *= i / 96;
    }
    const node = context.createBufferSource();
    node.buffer = buffer;
    node.playbackRate.value = lead > wanted + 0.15 ? 1.03 : lead > wanted + 0.04 ? 1.01 : 1;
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
    this.onStall = ({ type }) => this.stalled(type === "waiting");
    for (const type of ["waiting", "playing"]) video.addEventListener(type, this.onStall);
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
    document.removeEventListener("visibilitychange", this.onVisibility);
    for (const type of ["waiting", "playing"]) this.video.removeEventListener(type, this.onStall);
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
    this.soonest = { F: Infinity, S: Infinity };
    this.late = 0;
    this.lows = [];
    this.held ??= Infinity; // seconds the decoder holds, once known: not learned anew after each connection
    this.reserve ||= RESERVE_S;
    this.settled = this.waits = 0;
    this.count = { stalls: 0, jumps: 0, since: performance.now() };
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
        const late = this.lateness("S", new DataView(data).getFloat64(1, true));
        this.late = Math.max(late, this.late * 0.9995); // forgets half of it in 25 s
        this.speaker.goal = Math.min(MOST_LEAD_S, Math.max(LEAD_S, this.late + 0.02 + this.holds));
        const lead = this.speaker.play(new Int16Array(data.slice(9)), late);
        this.video.dataset.soundLeadMs = Math.round(lead * 1000);
      }
      return;
    }
    this.measure();
    if (document.hidden) return; // only listening; the picture starts afresh when the page is shown
    if (this.queue.length > 90) { this.socket?.close(); return; } // the tab cannot keep up: start afresh
    this.newest = { captured: new DataView(data).getFloat64(2, true) };
    this.queue.push(new Uint8Array(data, 10));
    this.pump();
  }

  /** Seconds this came later than the fastest did. The clocks of both machines may differ: only the change counts. */
  lateness(kind, made) {
    const age = Date.now() - made;
    this.soonest[kind] = Math.min(this.soonest[kind] + 0.05, age);
    return (age - this.soonest[kind]) / 1000;
  }

  /** Seconds the decoder keeps for itself, as far as known. */
  get holds() { return this.held < MOST_S ? this.held : 0; }

  left() {
    const { buffered } = this.buffer;
    return buffered.length ? Math.max(0, buffered.end(buffered.length - 1) - this.video.currentTime) : 0;
  }

  /** A frame has come: how much was left to play? */
  measure() {
    const { buffer, queue } = this;
    if (!this.shown || !buffer || buffer.updating || queue.length || !buffer.buffered.length) return;
    const left = this.left();
    const second = Math.floor(performance.now() / 1000);
    const { lows } = this;
    if (lows.at(-1)?.second === second) lows.at(-1).left = Math.min(lows.at(-1).left, left);
    else lows.push({ second, left });
    while (lows[0].second < second - LOOK_S) lows.shift();
    const least = RESERVE_S + this.holds;
    this.reserve = least + Math.max(0, this.reserve - least) * 0.9992; // forgets half of a stall in 30 s
  }

  /** The least that was left in the last `seconds`, once there are that many. */
  low(seconds) {
    const { lows } = this;
    return lows.length <= seconds ? 0 : Math.min(...lows.slice(-seconds - 1).map((l) => l.left));
  }

  /** Nothing left to play, or going on after that. */
  stalled(waits) {
    const now = performance.now();
    if (waits) {
      // Right after the start or a jump it waits for itself.
      this.waits = this.shown && this.buffer && !document.hidden && now > this.settled ? now : 0;
      if (this.waits) this.held = Math.min(this.held, this.left());
      return;
    }
    if (!this.waits) return;
    const seconds = (now - this.waits) / 1000;
    this.waits = 0;
    if (seconds < SEEN_S) return;
    this.count.stalls += 1;
    this.reserve = Math.min(MOST_S, this.reserve + Math.min(STALL_S, seconds));
  }

  jump(to) {
    this.video.currentTime = to;
    this.lows = [];
    this.count.jumps += 1;
    this.settled = performance.now() + 250;
  }

  open() {
    const source = new Source();
    this.captured.clear();
    if (this.url) URL.revokeObjectURL(this.url);
    this.url = URL.createObjectURL(source);
    this.shown = 0;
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
    // Frames the server had to leave out for this viewer make a hole: go on behind it.
    const start = buffer.buffered.start(buffer.buffered.length - 1);
    const end = buffer.buffered.end(buffer.buffered.length - 1);
    if (this.newest) {
      this.captured.set(Math.round(end * 1000), this.newest.captured);
      if (this.captured.size > 240) this.captured.delete(this.captured.keys().next().value);
    }
    const { reserve } = this;
    const starting = this.shown && performance.now() - this.shown < START_S * 1000;
    const spare = this.low(LOOK_S) - reserve;
    const soon = this.low(1) - reserve;
    if (video.currentTime < start) this.jump(start);
    else if (soon > (starting ? 0.05 : FAR_S)) this.jump(video.currentTime + soon);
    else if (spare > JUMP_S) this.jump(video.currentTime + spare);
    else {
      const fast = spare > (video.playbackRate > 1 ? 0.01 : 0.05);
      const rate = fast ? 1.03 : 1;
      if (video.playbackRate !== rate) video.playbackRate = rate;
    }
    video.dataset.reserveMs = Math.round(reserve * 1000);
    video.dataset.heldMs = Math.round(this.holds * 1000);
    this.report();
    if (video.paused) video.play().catch(() => {});
    if (!buffer.updating && end - start > 20) buffer.remove(start, end - 8);
  }

  /** An uneven stream is written to the server's log: phones cannot be looked into. */
  report() {
    const { count, video, socket } = this;
    const now = performance.now();
    if (now - count.since < REPORT_MS) return;
    if ((count.stalls || count.jumps) && socket?.readyState === WebSocket.OPEN) {
      const { totalVideoFrames: shown, droppedVideoFrames: dropped } = video.getVideoPlaybackQuality();
      socket.send(JSON.stringify({ report: {
        seconds: Math.round((now - count.since) / 1000), stalls: count.stalls, jumps: count.jumps, shown, dropped,
        held_ms: Math.round(this.holds * 1000),
        reserve_ms: Math.round(this.reserve * 1000), latency_ms: +video.dataset.latencyMs || 0,
        phone: +matchMedia("(pointer: coarse)").matches,
      } }));
    }
    this.count = { stalls: 0, jumps: 0, since: now };
  }

  watchFrames() {
    const { video, url } = { video: this.video, url: this.url };
    if (!video.requestVideoFrameCallback) {
      video.addEventListener("playing", () => { this.shown = performance.now(); if (this.wanted) this.onState("live"); }, { once: true });
      return;
    }
    const seen = (now, frame) => {
      if (this.url !== url) return;
      if (!this.shown) { this.shown = performance.now(); this.onState("live"); }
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
