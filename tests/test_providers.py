import pytest
from pydantic import ValidationError

from refactor_dashboard.config import Settings
from refactor_dashboard.providers import is_local_url


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:11434",
        "http://127.0.0.1:1234/v1",
        "http://[::1]:8080/v1",
        "http://192.168.1.20:11434",
        "http://10.0.0.5:8080/v1",
        "http://100.101.102.103:11434",  # Tailscale
        "http://gpu-box.tail1234.ts.net:11434",
        "http://ollama:11434",  # Docker service name
        "http://host.docker.internal:11434",
        "http://studio.local:1234/v1",
    ],
)
def test_local_urls(url):
    assert is_local_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://openrouter.ai/api/v1",
        "https://api.groq.com/openai/v1",
        "http://8.8.8.8:11434",
        "",
        "not a url",
    ],
)
def test_remote_urls(url):
    assert not is_local_url(url)


def test_provider_defaults():
    s = Settings(_env_file=None, provider="lmstudio")
    assert s.base_url == "http://localhost:1234/v1"
    assert s.default_model == ""  # use whatever LM Studio has loaded
    assert s.is_local

    s = Settings(_env_file=None, provider="openrouter")
    assert s.base_url == "https://openrouter.ai/api/v1"
    assert not s.is_local
    assert s.provider_info.needs_key


def test_provider_aliases_and_validation():
    assert Settings(_env_file=None, provider="LM-Studio").provider == "lmstudio"
    assert Settings(_env_file=None, provider="llama.cpp").provider == "llamacpp"
    with pytest.raises(ValidationError):
        Settings(_env_file=None, provider="nope")


def test_model_overrides_ollama_model(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "a:1b")
    monkeypatch.setenv("MODEL", "b:3b")
    assert Settings(_env_file=None).default_model == "b:3b"


def test_api_base_url_and_key_from_env(monkeypatch):
    monkeypatch.setenv("PROVIDER", "openai")
    monkeypatch.setenv("API_BASE_URL", "http://192.168.1.9:8000/v1/")
    monkeypatch.setenv("API_KEY", "sk-test")
    s = Settings(_env_file=None)
    assert s.base_url == "http://192.168.1.9:8000/v1"
    assert s.api_key_value == "sk-test"
    assert "sk-test" not in repr(s)
