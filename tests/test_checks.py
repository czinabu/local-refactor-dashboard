import asyncio

import httpx

from refactor_dashboard import launcher
from refactor_dashboard.checks import format_report, run_checks
from refactor_dashboard.config import Settings
from refactor_dashboard.ollama import OllamaClient


def statuses(report):
    return {c.name: c.status for c in report.checks}


def test_api_check_all_good(client, ollama_reply):
    ollama_reply["body"] = {"response": "OK"}
    data = client.get("/api/check").json()
    assert data["ok"] is True
    assert data["model"] == "test-model"
    assert [(c["name"], c["status"]) for c in data["checks"]] == [
        ("Privacy", "ok"),
        ("Server reachable", "ok"),
        ("Model available", "ok"),
        ("Test generation", "ok"),
    ]


def test_api_check_missing_model_says_how_to_pull(client):
    data = client.get("/api/check", params={"model": "qwen2.5-coder:7b"}).json()
    assert data["ok"] is False
    missing = next(c for c in data["checks"] if c["name"] == "Model available")
    assert missing["status"] == "fail"
    assert "ollama pull qwen2.5-coder:7b" in missing["fix"]
    assert data["checks"][-1]["status"] == "skip"


def test_api_check_without_generation(client, ollama_calls):
    data = client.get("/api/check", params={"generate": "false"}).json()
    assert data["ok"] is True and data["checks"][-1]["status"] == "skip"
    assert all(url.endswith("/api/tags") for url, _ in ollama_calls)


def test_ollama_not_running():
    def refuse(request):
        raise httpx.ConnectError("connection refused")

    client = OllamaClient(Settings(_env_file=None), transport=httpx.MockTransport(refuse))
    report = asyncio.run(run_checks(client))
    assert not report.ok
    down = report.checks[1]
    assert down.name == "Server reachable" and down.status == "fail"
    assert "ollama.com/download" in down.fix
    text = format_report(report)
    assert "✘ Server reachable" in text and "Setup isn't ready" in text


def test_cloud_blocked_check_sends_nothing():
    def explode(request):  # pragma: no cover - must not be called
        raise AssertionError("request sent")

    settings = Settings(_env_file=None, provider="openrouter", api_key="k", model="m")
    from refactor_dashboard.llm import create_client

    report = asyncio.run(run_checks(create_client(settings, transport=httpx.MockTransport(explode))))
    assert statuses(report)["Privacy"] == "fail"
    assert "ALLOW_CLOUD=true" in report.checks[0].fix


def test_launcher_check_exit_code(monkeypatch, capsys):
    def refuse(request):
        raise httpx.ConnectError("connection refused")

    real = launcher.create_client
    monkeypatch.setattr(launcher, "create_client", lambda s: real(s, transport=httpx.MockTransport(refuse)))
    monkeypatch.chdir("/")  # no stray .env
    monkeypatch.setenv("MODEL", "unset")  # main() overwrites it; monkeypatch removes it afterwards
    assert launcher.main(["--check", "--model", "tiny:1b"]) == 1
    out = capsys.readouterr().out
    assert "model tiny:1b" in out and "Server reachable" in out
    launcher.get_settings.cache_clear()


def test_launcher_rejects_unknown_provider(monkeypatch, capsys):
    monkeypatch.setenv("PROVIDER", "nope")
    launcher.get_settings.cache_clear()
    assert launcher.main(["--check"]) == 2
    assert "unknown provider" in capsys.readouterr().err
    launcher.get_settings.cache_clear()


def test_free_port_skips_taken_port():
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        taken = s.getsockname()[1]
        assert launcher._free_port("127.0.0.1", taken) != taken
