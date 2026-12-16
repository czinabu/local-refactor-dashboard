"""Application settings, read from environment variables or a local .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .providers import DEFAULT_OLLAMA_MODEL, PROVIDERS, ProviderInfo, is_local_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Which backend to use: ollama, lmstudio, llamacpp, openai (any compatible server), openrouter, groq.
    provider: str = "ollama"
    # Model to use. Overrides OLLAMA_MODEL; for OpenAI-compatible servers, empty means
    # "the first model the server lists" (handy for LM Studio and llama.cpp).
    model: str = ""
    # Base URL of an OpenAI-compatible API, including /v1. Defaults to the provider's usual address.
    api_base_url: str = ""
    # API key for OpenAI-compatible providers (required for OpenRouter and Groq).
    api_key: SecretStr | None = None
    # Hosted endpoints are opt-in: set to true to allow sending code off your machine and network.
    allow_cloud: bool = False

    # Base URL of the Ollama server, without a path (e.g. http://localhost:11434).
    ollama_base_url: str = "http://localhost:11434"
    # Ollama model used when MODEL isn't set.
    ollama_model: str = DEFAULT_OLLAMA_MODEL
    # Seconds to wait for the model server (for streaming, the longest gap between tokens).
    # Applies to every provider; the name is kept for compatibility.
    ollama_timeout: float = 60.0
    # Folder for local data such as the refactor history database.
    data_dir: Path = Path.home() / ".local-refactor-dashboard"
    # Set to false to stop saving refactors to the local history.
    history_enabled: bool = True

    @field_validator("provider")
    @classmethod
    def _known_provider(cls, v: str) -> str:
        v = v.strip().lower().replace("-", "").replace("_", "").replace(".", "")
        aliases = {"lms": "lmstudio", "llamacppserver": "llamacpp", "llamaserver": "llamacpp"}
        v = aliases.get(v, v)
        if v not in PROVIDERS:
            raise ValueError(f"unknown provider {v!r}; choose one of: {', '.join(PROVIDERS)}")
        return v

    @property
    def provider_info(self) -> ProviderInfo:
        return PROVIDERS[self.provider]

    @property
    def base_url(self) -> str:
        """The API base URL for the selected provider ('' if it must be configured)."""
        if self.provider_info.kind == "ollama":
            return self.ollama_base_url.rstrip("/")
        return (self.api_base_url or self.provider_info.default_base_url or "").rstrip("/")

    @property
    def default_model(self) -> str:
        if self.model:
            return self.model
        return self.ollama_model if self.provider_info.kind == "ollama" else ""

    @property
    def is_local(self) -> bool:
        return bool(self.base_url) and is_local_url(self.base_url)

    @property
    def api_key_value(self) -> str:
        return self.api_key.get_secret_value() if self.api_key else ""

    @property
    def ollama_generate_url(self) -> str:
        return f"{self.ollama_base_url.rstrip('/')}/api/generate"

    @property
    def history_db_path(self) -> Path:
        return self.data_dir.expanduser() / "history.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
