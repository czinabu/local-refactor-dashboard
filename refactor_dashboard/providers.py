"""Model providers the dashboard can talk to, and whether an endpoint counts as local.

Two kinds of backend are supported:

* ``ollama``: Ollama's native API (``/api/generate``, ``/api/tags``, ``/api/pull``).
* ``openai``: any OpenAI-compatible server (``/chat/completions``, ``/models``). That covers
  LM Studio, llama.cpp's ``llama-server``, vLLM, and hosted services like OpenRouter and Groq.

Hosted (cloud) endpoints are opt-in: code is only sent to a server that isn't on this machine or
the local network when ``ALLOW_CLOUD=true``.
"""

import ipaddress
from dataclasses import dataclass
from urllib.parse import urlparse

# Small coder model: a ~4.7 GB download that runs on most laptops with 8 GB+ of RAM.
DEFAULT_OLLAMA_MODEL = "qwen2.5-coder:7b"


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    label: str
    # "ollama" (native API) or "openai" (OpenAI-compatible API).
    kind: str
    # Default API base URL; None means API_BASE_URL must be set.
    default_base_url: str | None
    needs_key: bool = False
    # Where to get an API key, for hosted providers.
    key_url: str | None = None
    # One line on how to start the server, shown when it can't be reached.
    start_hint: str = ""


PROVIDERS: dict[str, ProviderInfo] = {
    p.id: p
    for p in (
        ProviderInfo(
            "ollama",
            "Ollama",
            "ollama",
            "http://localhost:11434",
            start_hint="Install Ollama from https://ollama.com/download, then open it or run `ollama serve`.",
        ),
        ProviderInfo(
            "lmstudio",
            "LM Studio",
            "openai",
            "http://localhost:1234/v1",
            start_hint="Open LM Studio, download and load a model, then start the local server "
            "(Developer tab, or `lms server start`).",
        ),
        ProviderInfo(
            "llamacpp",
            "llama.cpp server",
            "openai",
            "http://localhost:8080/v1",
            start_hint="Start the server with `llama-server -m your-model.gguf --port 8080`.",
        ),
        ProviderInfo(
            "openai",
            "OpenAI-compatible server",
            "openai",
            None,
            start_hint="Check that API_BASE_URL points at the server's /v1 address and that it is running.",
        ),
        ProviderInfo(
            "openrouter",
            "OpenRouter",
            "openai",
            "https://openrouter.ai/api/v1",
            needs_key=True,
            key_url="https://openrouter.ai/keys",
        ),
        ProviderInfo(
            "groq",
            "Groq",
            "openai",
            "https://api.groq.com/openai/v1",
            needs_key=True,
            key_url="https://console.groq.com/keys",
        ),
    )
}

# Tailscale's 100.64.0.0/10 range (carrier-grade NAT) counts as your own network.
_CGNAT = ipaddress.ip_network("100.64.0.0/10")
_LOCAL_SUFFIXES = (".local", ".lan", ".home", ".internal", ".localhost", ".ts.net", ".home.arpa")


def is_local_url(url: str) -> bool:
    """True when ``url`` points at this machine or a private/LAN/Tailscale address.

    Decided from the URL alone (no DNS lookup): loopback and private IPs, single-label hostnames
    such as Docker service names, and local-only suffixes like ``.local`` or ``.ts.net``.
    """
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    if not host:
        return False
    if host == "localhost" or host.endswith(_LOCAL_SUFFIXES):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "." not in host  # "ollama", "host.docker.internal" is caught by .internal above
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_loopback or ip.is_private or ip.is_link_local or (ip.version == 4 and ip in _CGNAT)


def host_of(url: str) -> str:
    return urlparse(url).hostname or url
