"""Client for OpenAI-compatible chat APIs: LM Studio, llama.cpp, vLLM, OpenRouter, Groq and others."""

import json
import time
from collections.abc import AsyncIterator

import httpx

from .llm import LLMError, ModelClient, error_text
from .providers import host_of


class OpenAICompatClient(ModelClient):
    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def _headers(self) -> dict:
        key = self.settings.api_key_value
        return {"Authorization": f"Bearer {key}"} if key else {}

    def _unreachable(self, exc: Exception) -> LLMError:
        return LLMError(f"Could not reach {self.label} at {self.base_url}: {exc}")

    def _payload(self, prompt: str, model: str, stream: bool) -> dict:
        payload: dict = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": stream}
        if stream:
            payload["stream_options"] = {"include_usage": True}
        return payload

    async def generate(self, prompt: str, model: str | None = None, max_tokens: int | None = None) -> str:
        self.ensure_allowed()
        payload = self._payload(prompt, await self.resolve_model(model), stream=False)
        if max_tokens:
            payload["max_tokens"] = max_tokens
        try:
            async with httpx.AsyncClient(transport=self._transport) as client:
                response = await client.post(
                    self._url("/chat/completions"),
                    json=payload,
                    headers=self._headers(),
                    timeout=self.settings.ollama_timeout,
                )
        except httpx.TimeoutException as exc:
            raise LLMError(f"{self.label} didn't answer within {self.settings.ollama_timeout:g}s") from exc
        except httpx.HTTPError as exc:
            raise self._unreachable(exc) from exc
        if response.status_code != 200:
            raise LLMError(error_text(self.label, response.status_code, response.content))
        try:
            return response.json()["choices"][0]["message"].get("content") or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise LLMError(f"{self.label} sent an answer in an unexpected format") from exc

    async def stream_generate(self, prompt: str, model: str | None = None) -> AsyncIterator[dict]:
        """Stream /chat/completions (server-sent events) as chunks in the shared shape."""
        self.ensure_allowed()
        payload = self._payload(prompt, await self.resolve_model(model), stream=True)
        timeout = httpx.Timeout(self.settings.ollama_timeout, connect=10.0)
        started = time.monotonic_ns()
        first_token: int | None = None
        usage: dict = {}
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=timeout) as client:
                async with client.stream(
                    "POST", self._url("/chat/completions"), json=payload, headers=self._headers()
                ) as resp:
                    if resp.status_code != 200:
                        raise LLMError(error_text(self.label, resp.status_code, await resp.aread()))
                    async for line in resp.aiter_lines():
                        line = line.strip()
                        if not line.startswith("data:"):
                            continue  # blank keep-alives and ": comment" lines
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        event = json.loads(data)
                        if event.get("error"):
                            err = event["error"]
                            raise LLMError(
                                err.get("message", str(err)) if isinstance(err, dict) else str(err)
                            )
                        usage = event.get("usage") or usage
                        for choice in event.get("choices") or []:
                            delta = choice.get("delta") or {}
                            # reasoning_content: llama.cpp, LM Studio, DeepSeek; reasoning: OpenRouter, Groq.
                            thinking = delta.get("reasoning_content") or delta.get("reasoning") or ""
                            text = delta.get("content") or ""
                            if text and first_token is None:
                                first_token = time.monotonic_ns()
                            if text or thinking:
                                yield {"response": text, "thinking": thinking, "done": False}
        except httpx.TimeoutException as exc:
            raise LLMError(
                f"{self.label} stopped responding (no output for {self.settings.ollama_timeout:g}s)"
            ) from exc
        except httpx.HTTPError as exc:
            raise self._unreachable(exc) from exc

        ended = time.monotonic_ns()
        yield {
            "response": "",
            "done": True,
            "eval_count": usage.get("completion_tokens"),
            "eval_duration": ended - first_token if first_token else None,
            "total_duration": ended - started,
        }

    async def list_models(self) -> list[dict]:
        self.ensure_allowed()
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=10.0) as client:
                response = await client.get(self._url("/models"), headers=self._headers())
        except httpx.HTTPError as exc:
            raise self._unreachable(exc) from exc
        if response.status_code != 200:
            raise LLMError(error_text(self.label, response.status_code, response.content))
        try:
            data = response.json().get("data", [])
        except ValueError as exc:
            raise LLMError(f"{host_of(self.base_url)} didn't return a model list. Is the URL right?") from exc
        models = [
            {"name": m["id"], "size": None, "parameter_size": None, "family": m.get("owned_by")}
            for m in data
            if m.get("id")
        ]
        # Local servers list what's loaded first; keep that order there. Sort the long hosted lists.
        return models if self.settings.is_local else sorted(models, key=lambda m: m["name"])
