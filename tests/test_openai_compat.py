import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from refactor_dashboard.config import Settings
from refactor_dashboard.history import get_history_store
from refactor_dashboard.llm import LLMError, create_client, get_model_client
from refactor_dashboard.main import create_app
from refactor_dashboard.openai_compat import OpenAICompatClient


def sse(*events):
    return "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"


@pytest.fixture
def server():
    """A fake OpenAI-compatible server; tweak its replies through the returned dict."""
    state = {
        "requests": [],
        "models": [{"id": "qwen2.5-coder-7b-instruct"}, {"id": "other"}],
        "stream": sse(
            {"choices": [{"delta": {"reasoning_content": "plan"}}]},
            {"choices": [{"delta": {"content": "```python\n"}}]},
            {"choices": [{"delta": {"content": "x = 1\n```"}}]},
            {"choices": [], "usage": {"completion_tokens": 7}},
        ),
        "status": 200,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        state["requests"].append((request.method, str(request.url), dict(request.headers), body))
        if state["status"] != 200:
            return httpx.Response(state["status"], json={"error": {"message": "bad key"}})
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"object": "list", "data": state["models"]})
        if body.get("stream"):
            return httpx.Response(
                200, content=state["stream"].encode(), headers={"content-type": "text/event-stream"}
            )
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    state["transport"] = httpx.MockTransport(handler)
    return state


def make(server, **kw):
    settings = Settings(_env_file=None, **{"provider": "lmstudio", **kw})
    return create_client(settings, transport=server["transport"])


async def collect(agen):
    return [c async for c in agen]


def test_factory_picks_openai_client(server):
    assert isinstance(make(server), OpenAICompatClient)


def test_stream_normalizes_chunks_and_uses_first_model(server):
    chunks = asyncio.run(collect(make(server).stream_generate("prompt")))
    assert "".join(c["response"] for c in chunks) == "```python\nx = 1\n```"
    assert chunks[0]["thinking"] == "plan"
    assert chunks[-1]["done"] is True and chunks[-1]["eval_count"] == 7

    _, url, _, body = server["requests"][-1]
    assert url == "http://localhost:1234/v1/chat/completions"
    assert body["model"] == "qwen2.5-coder-7b-instruct"  # nothing configured: first listed model
    assert body["messages"] == [{"role": "user", "content": "prompt"}]


def test_generate_sends_key_and_model(server):
    client = make(
        server, provider="openai", api_base_url="http://10.0.0.2:8000/v1", api_key="sk-x", model="m"
    )
    assert asyncio.run(client.generate("hi", max_tokens=5)) == "OK"
    _, url, headers, body = server["requests"][-1]
    assert url == "http://10.0.0.2:8000/v1/chat/completions"
    assert headers["authorization"] == "Bearer sk-x"
    assert body["model"] == "m" and body["max_tokens"] == 5 and body["stream"] is False


def test_error_message_is_readable(server):
    server["status"] = 401
    with pytest.raises(LLMError, match="LM Studio returned 401: bad key"):
        asyncio.run(make(server).list_models())


def test_cloud_is_blocked_without_opt_in(server):
    client = make(server, provider="openrouter", api_key="k", model="m")
    with pytest.raises(LLMError, match="ALLOW_CLOUD=true"):
        asyncio.run(client.generate("secret code"))
    assert server["requests"] == []  # nothing was sent


def test_cloud_needs_key_and_model(server):
    with pytest.raises(LLMError, match="API_KEY"):
        asyncio.run(make(server, provider="groq", allow_cloud=True, model="m").generate("x"))
    with pytest.raises(LLMError, match="Set MODEL"):
        asyncio.run(make(server, provider="groq", allow_cloud=True, api_key="k").generate("x"))
    assert server["requests"] == []


def test_cloud_with_opt_in(server):
    client = make(server, provider="openrouter", allow_cloud=True, api_key="k", model="vendor/model")
    assert asyncio.run(client.generate("x")) == "OK"
    assert server["requests"][-1][1] == "https://openrouter.ai/api/v1/chat/completions"


def test_dashboard_streams_through_openai_provider(server, history):
    app = create_app()
    app.dependency_overrides[get_model_client] = lambda: make(server)
    app.dependency_overrides[get_history_store] = lambda: history
    with TestClient(app) as c:
        lines = c.post("/refactor/stream", json={"code": "x=1", "language": "python"}).text.splitlines()
        evts = [json.loads(line) for line in lines]
        assert evts[0] == {"type": "start", "model": "qwen2.5-coder-7b-instruct"}
        assert {"type": "thinking", "text": "plan"} in evts
        assert evts[-1]["type"] == "done" and evts[-1]["code"] == "x = 1"
        assert evts[-1]["stats"]["eval_count"] == 7

        data = c.get("/api/models").json()
        assert [m["name"] for m in data["models"]] == ["qwen2.5-coder-7b-instruct", "other"]
        assert data["provider"] == {
            "id": "lmstudio",
            "label": "LM Studio",
            "host": "localhost",
            "local": True,
            "allowed": True,
        }
