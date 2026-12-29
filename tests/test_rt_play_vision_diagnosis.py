import base64
import io
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from PIL import Image

from vibqa.play.brain import Failure, PlannerRequest
from vibqa.play.results import ActionCause, ActionStatus
from vibqa.play.state import WorldSnapshot
from vibqa.rt_play import minds, providers
from vibqa.rt_play.intents import IntentCandidate


def jpeg(color):
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buffer, format="JPEG")
    return buffer.getvalue()


FRAMES = (jpeg("blue"), jpeg("green"), jpeg("red"))
REQUEST = PlannerRequest(
    2,
    WorldSnapshot.from_obs({"pos": [1, 2, 3]}),
    "Reach mine",
    FRAMES,
    "stuck on rock",
    Failure("walk", "mine", None, 2, ActionStatus.FAILED, ActionCause.NO_ROUTE, "flank_left"),
)
ANSWER = json.dumps(
    dict(
        obstacle="rock",
        tactic="shore_side",
        avoid_spot=[1, 2, 3],
        steps=[dict(action="walk", owner="nav", target="mine")],
    )
)


def decoded(blocks):
    for b in blocks:
        if b["type"] in ("text", "input_text"):
            continue
        if "image_url" in b:
            url = b["image_url"]
            if isinstance(url, dict):
                url = url["url"]
            assert url.startswith("data:image/jpeg;base64,")
            yield base64.b64decode(url.split(",")[1])
        else:
            src = b.get("source", b)
            assert (src.get("mime_type") or src.get("mimeType") or src.get("media_type")) == "image/jpeg"
            yield base64.b64decode(src["data"])


@pytest.fixture()
def executor(tmp_path, monkeypatch):
    monkeypatch.setattr(providers, "resolve_api_key", lambda *_: "test")
    monkeypatch.setattr(providers, "load_custom_urls", lambda *_: {"openai-compatible": "http://local"})
    item = providers.ProviderExecutor(SimpleNamespace(artifacts_root=tmp_path))
    item.close()
    yield item
    item.close()


@pytest.mark.parametrize("provider", ["gemini-api", "anthropic-api", "openai-compatible", "openrouter"])
@pytest.mark.parametrize("frames", [FRAMES[:1], FRAMES])
def test_diagnosis_and_decision_http(provider, frames, executor):
    calls = []

    def endpoint(req):
        body = json.loads(req.content)
        calls.append(body)
        text = ANSWER if len(calls) == 1 else '{"intent_id":"b"}'
        if provider == "gemini-api":
            parts = body["contents"][0]["parts"]
            blocks = [{"type": "image", **p["inline_data"]} for p in parts if "inline_data" in p]
            response = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
        else:
            blocks = body["messages"][-1]["content"]
            response = (
                {"content": [{"type": "text", "text": text}]}
                if provider == "anthropic-api"
                else {"choices": [{"message": {"content": text}}]}
            )
        assert tuple(decoded(blocks)) == frames
        return httpx.Response(200, json=response)

    executor._http = httpx.Client(transport=httpx.MockTransport(endpoint))
    decision = minds.DecisionMind(minds.OFFLINE, "off", http=executor._http)
    planner = minds.PlannerMind(provider, "m", write=executor._generate_json_text)
    driver = minds.Minds(decision, planner)
    diagnosis, steps = driver.diagnose_visually(replace(REQUEST, frames=frames))
    assert diagnosis and diagnosis.steps == steps and steps[0].approach == "shore_side"
    assert steps[0].avoid == ((1, 2, 3),)
    assert "stuck on rock" in json.dumps(calls[0])
    out = executor.decide(
        provider=provider,
        model="m",
        goal_text="test",
        state_summary={},
        blackboard_hints={},
        candidates=[IntentCandidate(k, "walk", k, 0.5) for k in "ab"],
        frames=frames[:-1],
        jpeg_frame=frames[-1],
    )
    assert out.chosen_id == "b" and not out.error and len(calls) == 2


@pytest.mark.parametrize("provider", ["gemini-decision", "openai-decision"])
def test_native_selector_can_change_tactic_without_claiming_a_diagnosis(provider):
    calls = []

    def endpoint(req):
        body = json.loads(req.content)
        calls.append(body)
        return httpx.Response(200, json={"answers": {"next": {"choice": "shore_side"}}})

    with httpx.Client(transport=httpx.MockTransport(endpoint)) as client:
        mind = minds.DecisionMind(provider, "m", http=client)
        diagnosis, steps = minds.RtMinds(mind, None).diagnose_visually(REQUEST)
    assert diagnosis is None and steps[0].approach == "shore_side"
    assert tuple(decoded(calls[0]["input"])) == FRAMES
    assert "flank_left" not in calls[0]["questions"]["next"]["criteria"]


def test_missing_images_bad_or_repeated_replies_and_provider_failure():
    calls = []

    def write(*args, **kwargs):
        calls.append(kwargs["frames"])
        if len(calls) == 3:
            raise TimeoutError
        return ("bad" if len(calls) == 1 else ANSWER.replace("shore_side", "flank_left")), {}

    with httpx.Client() as client:
        driver = minds.RtMinds(minds.DecisionMind("claude-cli", "m", write=write, http=client), None)
        assert driver.diagnose_visually(replace(REQUEST, frames=())) == (None, ())
        for _ in range(3):
            assert driver.diagnose_visually(REQUEST) == (None, ())
    assert calls == [FRAMES] * 3


def test_claude_uses_stream_blocks_and_only_final_result(executor, monkeypatch):
    def run(cmd, **kw):
        assert cmd[cmd.index("--input-format") + 1] == "stream-json"
        assert cmd[cmd.index("--output-format") + 1] == "stream-json"
        data = json.loads(kw["input"])
        assert tuple(decoded(data["message"]["content"])) == FRAMES
        return SimpleNamespace(stdout=kw["input"] + json.dumps(dict(type="result", result=ANSWER)))

    monkeypatch.setattr(providers, "find_claude_exe", lambda: "claude")
    monkeypatch.setattr(providers.subprocess, "run", run)
    assert executor._generate_json_text("claude-cli", "model", "prompt", frames=FRAMES)[0] == ANSWER


@pytest.mark.parametrize("fail", [False, True])
def test_codex_temp_images_cleaned_up_on_success_and_failure(executor, monkeypatch, fail):
    paths = []

    def run(cmd, **kw):
        paths.extend(Path(cmd[i + 1]) for i, arg in enumerate(cmd) if arg == "--image")
        assert tuple(p.read_bytes() for p in paths) == FRAMES and cmd[-1] == "-"
        if fail:
            raise TimeoutError
        Path(cmd[cmd.index("-o") + 1]).write_text(ANSWER)

    monkeypatch.setattr(providers, "resolve_codex_exe", lambda: "codex")
    monkeypatch.setattr(providers.subprocess, "run", run)
    if fail:
        with pytest.raises(TimeoutError):
            executor._generate_json_text("codex-cli", "model", "prompt", frames=FRAMES)
    else:
        assert executor._generate_json_text("codex-cli", "model", "prompt", frames=FRAMES)[0] == ANSWER
    assert paths and all(not p.exists() for p in paths)


@pytest.mark.parametrize("images", [True, False])
def test_agy_acp_capability_negotiation(executor, monkeypatch, images):
    events = [
        dict(id=1, result=dict(agentCapabilities=dict(promptCapabilities=dict(image=images)))),
        dict(
            id=2,
            result=dict(sessionId="s", models=dict(availableModels=[dict(name="model", modelId="slug")])),
        ),
        dict(id=3, result={}),
        dict(
            method="session/update",
            params=dict(update=dict(sessionUpdate="agent_message_chunk", content=dict(text=ANSWER))),
        ),
        dict(id=4, result=dict(stopReason="end_turn")),
    ]
    sent = []

    class Proc:
        stdin = SimpleNamespace(
            write=lambda line: sent.append(json.loads(line)), flush=lambda: None, close=lambda: None
        )
        stdout = iter(map(json.dumps, events))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def kill(self):
            pytest.fail("timeout")

        def wait(self, timeout):
            pass

    monkeypatch.setattr(providers, "resolve_agy_exe", lambda: "agy")
    monkeypatch.setattr(providers.subprocess, "Popen", lambda *a, **kw: Proc())
    assert executor._generate_json_text("agy-cli", "model", "prompt", frames=FRAMES)[0] == ANSWER
    assert sent[2]["params"]["modelId"] == "slug"
    assert tuple(decoded(sent[3]["params"]["prompt"])) == (FRAMES if images else ())


@pytest.mark.parametrize(
    "status,message,sizes",
    [
        (400, "This model only supports one image", [3, 1]),
        (422, "Model does not support image input", [3, 0]),
        (400, "Invalid image format", [3]),
        (429, "Too many requests", [3]),
    ],
)
def test_fallback_requires_explicit_capability_rejection(status, message, sizes):
    seen = []

    def write(provider, model, prompt, **kw):
        frames = kw["frames"]
        seen.append(frames)
        if len(seen) == 1:
            response = httpx.Response(
                status, text=message, request=httpx.Request("POST", "https://example.invalid")
            )
            response.raise_for_status()
        assert f'"frames":{len(frames)}' in prompt
        return ANSWER, {}

    with httpx.Client() as client:
        driver = minds.Minds(minds.DecisionMind("openai-compatible", "m", write=write, http=client), None)
        diagnosis, steps = driver.diagnose_visually(REQUEST)
        assert bool(steps) == (len(sizes) > 1)
        assert bool(diagnosis) == (sizes[-1] == 1)
    assert [len(f) for f in seen] == sizes
    if sizes[-1] == 1:
        assert seen[-1] == FRAMES[-1:]
