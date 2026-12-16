"""The model layer: one small interface every provider implements.

Routes, the CLI and the setup check only talk to :class:`ModelClient`, so adding a backend (or
running the same prompts somewhere else, like in the browser) means adding a client, not touching
the app.

Streamed chunks use one shape for every provider::

    {"response": "answer text", "thinking": "reasoning text (optional)", "done": False}
    {"response": "", "done": True, "eval_count": 120, "eval_duration": ns, "total_duration": ns}

The timing fields on the last chunk are optional.
"""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

import httpx

from .config import Settings, get_settings
from .providers import host_of


class LLMError(RuntimeError):
    """Raised when the model server is unreachable, refuses the request or returns an error."""


class ModelClient(ABC):
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self._transport = transport

    # ----- what every provider implements -----

    @abstractmethod
    async def generate(self, prompt: str, model: str | None = None, max_tokens: int | None = None) -> str:
        """Run one non-streaming generation and return the answer text."""

    @abstractmethod
    def stream_generate(self, prompt: str, model: str | None = None) -> AsyncIterator[dict]:
        """Yield chunks in the shape described in the module docstring."""

    @abstractmethod
    async def list_models(self) -> list[dict]:
        """Models the server offers, as dicts with at least ``name``, sorted by name."""

    # ----- shared helpers -----

    @property
    def label(self) -> str:
        return self.settings.provider_info.label

    @property
    def base_url(self) -> str:
        return self.settings.base_url

    @property
    def default_model(self) -> str:
        return self.settings.default_model

    def ensure_allowed(self) -> None:
        """Refuse to send code anywhere unexpected: no URL, or a hosted one without opt-in."""
        if not self.base_url:
            raise LLMError(f"Set API_BASE_URL to use the {self.label} provider.")
        if not self.settings.is_local and not self.settings.allow_cloud:
            raise LLMError(
                f"{host_of(self.base_url)} is not on this machine or your local network, so your code "
                "would leave it. Set ALLOW_CLOUD=true to allow that."
            )
        if self.settings.provider_info.needs_key and not self.settings.api_key_value:
            hint = (
                f" Get one at {self.settings.provider_info.key_url}."
                if self.settings.provider_info.key_url
                else ""
            )
            raise LLMError(f"{self.label} needs an API key: set API_KEY.{hint}")

    async def resolve_model(self, model: str | None = None) -> str:
        """The model to use: the requested one, the configured default, or the server's first model."""
        if model or self.default_model:
            return model or self.default_model
        if not self.settings.is_local:
            raise LLMError(f"Set MODEL to the {self.label} model you want to use.")
        models = await self.list_models()
        if not models:
            raise LLMError(f"{self.label} has no models loaded. Load one, or set MODEL.")
        return models[0]["name"]

    def describe(self) -> dict:
        """Provider details for the UI: what we talk to, and whether it's local."""
        return {
            "id": self.settings.provider,
            "label": self.label,
            "host": host_of(self.base_url) if self.base_url else "",
            "local": self.settings.is_local,
            "allowed": self.settings.is_local or self.settings.allow_cloud,
        }


def create_client(settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> ModelClient:
    """Build the client for the configured provider."""
    from .ollama import OllamaClient
    from .openai_compat import OpenAICompatClient

    if settings.provider_info.kind == "ollama":
        return OllamaClient(settings, transport=transport)
    return OpenAICompatClient(settings, transport=transport)


def get_model_client() -> ModelClient:
    """FastAPI dependency; override in tests to inject a fake transport."""
    return create_client(get_settings())


def error_text(prefix: str, status: int, body: bytes) -> str:
    """A readable message from an error response, pulling out JSON ``error`` fields."""
    import json

    text = body.decode(errors="replace").strip()
    try:
        err = json.loads(text).get("error", text)
        text = err.get("message", str(err)) if isinstance(err, dict) else str(err)
    except (ValueError, AttributeError):
        pass
    return f"{prefix} returned {status}: {text}" if text else f"{prefix} returned {status}"
