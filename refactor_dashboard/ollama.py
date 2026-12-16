"""Client for Ollama's native HTTP API."""

import json
from collections.abc import AsyncIterator

import httpx

from .llm import LLMError, ModelClient, error_text

# Kept for code that imported it before the model layer was generalized.
OllamaError = LLMError


class OllamaClient(ModelClient):
    def _url(self, path: str) -> str:
        return f"{self.settings.ollama_base_url.rstrip('/')}{path}"

    def _unreachable(self, exc: Exception) -> LLMError:
        return LLMError(f"Could not reach Ollama at {self.settings.ollama_base_url}: {exc}")

    async def generate(self, prompt: str, model: str | None = None, max_tokens: int | None = None) -> str:
        """Run a single non-streaming generation and return the response text."""
        self.ensure_allowed()
        payload: dict = {"model": model or self.default_model, "prompt": prompt, "stream": False}
        if max_tokens:
            payload["options"] = {"num_predict": max_tokens}
        try:
            async with httpx.AsyncClient(transport=self._transport) as client:
                response = await client.post(
                    self.settings.ollama_generate_url, json=payload, timeout=self.settings.ollama_timeout
                )
        except httpx.TimeoutException as exc:
            raise LLMError(f"Ollama didn't answer within {self.settings.ollama_timeout:g}s") from exc
        except httpx.HTTPError as exc:
            raise self._unreachable(exc) from exc
        if response.status_code != 200:
            raise LLMError(error_text("Ollama", response.status_code, response.content))
        return response.json().get("response", "")

    async def stream_generate(self, prompt: str, model: str | None = None) -> AsyncIterator[dict]:
        """Yield Ollama's streamed /api/generate chunks as dicts.

        Each chunk carries a ``response`` text fragment (and ``thinking`` on Ollama
        versions that separate reasoning); the last one has ``done: true`` plus
        timing stats. ``ollama_timeout`` applies to the wait between chunks, so a
        long generation is fine as long as tokens keep arriving.
        """
        self.ensure_allowed()
        payload = {"model": model or self.default_model, "prompt": prompt, "stream": True}
        timeout = httpx.Timeout(self.settings.ollama_timeout, connect=10.0)
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=timeout) as client:
                async with client.stream("POST", self.settings.ollama_generate_url, json=payload) as resp:
                    if resp.status_code != 200:
                        raise LLMError(error_text("Ollama", resp.status_code, await resp.aread()))
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        chunk = json.loads(line)
                        if chunk.get("error"):
                            raise LLMError(chunk["error"])
                        yield chunk
        except httpx.TimeoutException as exc:
            raise LLMError(
                f"Ollama stopped responding (no output for {self.settings.ollama_timeout:g}s)"
            ) from exc
        except httpx.HTTPError as exc:
            raise self._unreachable(exc) from exc

    async def list_models(self) -> list[dict]:
        """Return the models installed in Ollama (from /api/tags), sorted by name."""
        self.ensure_allowed()
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=5.0) as client:
                response = await client.get(self._url("/api/tags"))
        except httpx.HTTPError as exc:
            raise self._unreachable(exc) from exc
        if response.status_code != 200:
            raise LLMError(error_text("Ollama", response.status_code, response.content))

        models = []
        for m in response.json().get("models", []):
            details = m.get("details") or {}
            models.append(
                {
                    "name": m.get("name") or m.get("model"),
                    "size": m.get("size"),
                    "parameter_size": details.get("parameter_size"),
                    "family": details.get("family"),
                    "quantization": details.get("quantization_level"),
                }
            )
        return sorted(models, key=lambda m: m["name"] or "")

    async def pull(self, model: str | None = None) -> AsyncIterator[dict]:
        """Download a model, yielding Ollama's progress updates (``status``, ``total``, ``completed``)."""
        self.ensure_allowed()
        payload = {"model": model or self.default_model, "stream": True}
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=httpx.Timeout(300.0)) as client:
                async with client.stream("POST", self._url("/api/pull"), json=payload) as resp:
                    if resp.status_code != 200:
                        raise LLMError(error_text("Ollama", resp.status_code, await resp.aread()))
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        update = json.loads(line)
                        if update.get("error"):
                            raise LLMError(update["error"])
                        yield update
        except httpx.HTTPError as exc:
            raise self._unreachable(exc) from exc


def has_model(installed: list[dict], model: str) -> bool:
    """Whether ``model`` is in Ollama's list, treating a missing tag as ``:latest``."""
    names = {m["name"] for m in installed}
    return model in names or (":" not in model and f"{model}:latest" in names)
