/** Per-tab diagnostics. Keep only small numeric samples, never bodies or query parameters. */
const MAX_SAMPLES = 160;

function ring() {
  const samples = [];
  let next = 0;
  return {
    push(sample) {
      samples[next] = sample;
      next = (next + 1) % MAX_SAMPLES;
    },
    snapshot: () => samples.slice(next).concat(samples.slice(0, next)).map(s => ({ ...s })),
    reset() { samples.length = next = 0; },
  };
}

const buffers = { api: ring(), resources: ring(), longtasks: ring(), interactions: ring(), video: ring() };
const observers = [];

function observe(type, buffer) {
  try {
    const observer = new PerformanceObserver(list => {
      for (const entry of list.getEntries()) {
        if (type === "resource") {
          // Include conditional AI polls, which use fetch directly and can return 304.
          if (entry.initiatorType !== "fetch" || !entry.name.startsWith(location.origin + "/api/")) continue;
          const path = entry.name.slice(location.origin.length).split("?", 1)[0];
          buffer.push({ path: path.slice(0, 256), status: entry.responseStatus, bytes: entry.encodedBodySize });
          continue;
        }
        if (entry.duration < 50) continue;
        if (type === "event" && !/^(click|pointer\w+|keydown)$/.test(entry.name)) continue;
        buffer.push({ name: entry.name, duration_ms: entry.duration, at: entry.startTime });
      }
    });
    observer.observe(type === "event" ? { type, durationThreshold: 50 } : { type });
    observers.push(observer);
  } catch { /* Event timing and long tasks are optional browser features. */ }
}

observe("resource", buffers.resources);
observe("longtask", buffers.longtasks);
observe("event", buffers.interactions);

export function recordApiMetric({ url, method, status, bytes, total_ms, headers_ms, server_ms, json_parse_ms }) {
  buffers.api.push({
    at: performance.now(), url: String(url).split("?", 1)[0].slice(0, 256), method, status, bytes,
    total_ms, headers_ms, server_ms, json_parse_ms,
    stall_or_queue_ms: server_ms == null ? null : Math.max(0, headers_ms - server_ms),
  });
}

export function recordVideoMetric(eventName, { latency_ms, target_ms } = {}) {
  buffers.video.push({ at: performance.now(), event: eventName, latency_ms, target_ms });
}

export function getPerfSnapshot() {
  return Object.fromEntries(Object.entries(buffers).map(([key, buffer]) => [key, buffer.snapshot()]));
}

export function resetPerfTelemetry() {
  for (const observer of observers) observer.takeRecords();
  for (const buffer of Object.values(buffers)) buffer.reset();
}

window.__vibqaPerf = { snapshot: getPerfSnapshot, reset: resetPerfTelemetry };
