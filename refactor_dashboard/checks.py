"""\"Test my setup\": check that the model server is reachable, the model is there, and it answers.

Each check says what it found and, when something is wrong, exactly what to do about it. Used by
``local-refactor-dashboard --check``, ``refactor --check`` and the dashboard's Test my setup button.
"""

import time
from dataclasses import asdict, dataclass

from .llm import LLMError, ModelClient
from .ollama import OllamaClient, has_model
from .providers import host_of

OK, WARN, FAIL, SKIP = "ok", "warn", "fail", "skip"


@dataclass
class Check:
    name: str
    status: str
    detail: str
    fix: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Report:
    provider: dict
    model: str
    checks: list[Check]

    @property
    def ok(self) -> bool:
        return all(c.status != FAIL for c in self.checks)

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "provider": self.provider,
            "model": self.model,
            "checks": [c.to_dict() for c in self.checks],
        }


async def run_checks(client: ModelClient, model: str | None = None, try_generate: bool = True) -> Report:
    settings = client.settings
    info = settings.provider_info
    model = model or client.default_model
    checks: list[Check] = []
    report = Report(client.describe(), model, checks)

    def skip_rest(*names: str) -> Report:
        checks.extend(Check(n, SKIP, "Skipped until the step above passes.") for n in names)
        return report

    # 1. Where code goes.
    if not client.base_url:
        checks.append(
            Check(
                "Server address",
                FAIL,
                f"No address set for {info.label}.",
                "Set API_BASE_URL, e.g. http://localhost:8000/v1.",
            )
        )
        return skip_rest("Server reachable", "Model available", "Test generation")
    host = host_of(client.base_url)
    if settings.is_local:
        checks.append(
            Check(
                "Privacy",
                OK,
                f"Local: code goes to {info.label} at {host} and stays on your machine or network.",
            )
        )
    elif settings.allow_cloud:
        checks.append(Check("Privacy", WARN, f"Not local: your code is sent to {host} ({info.label})."))
    else:
        checks.append(
            Check(
                "Privacy",
                FAIL,
                f"{host} is not on your machine or local network, so cloud use is blocked.",
                "Set ALLOW_CLOUD=true if you're fine sending your code to this service.",
            )
        )
        return skip_rest("Server reachable", "Model available", "Test generation")

    if info.needs_key and not settings.api_key_value:
        checks.append(
            Check(
                "API key",
                FAIL,
                f"{info.label} needs an API key.",
                f"Create one at {info.key_url} and set API_KEY.",
            )
        )
        return skip_rest("Server reachable", "Model available", "Test generation")

    # 2. Server reachable.
    try:
        models = await client.list_models()
    except LLMError as e:
        fix = info.start_hint or "Check the address and your internet connection."
        if "401" in str(e) or "403" in str(e):
            fix = "Check that API_KEY is correct."
        checks.append(Check("Server reachable", FAIL, str(e), fix))
        return skip_rest("Model available", "Test generation")
    checks.append(Check("Server reachable", OK, f"{info.label} is running at {client.base_url}."))

    # 3. Model available.
    if isinstance(client, OllamaClient):
        if has_model(models, model):
            checks.append(Check("Model available", OK, f"{model} is installed."))
        else:
            others = ", ".join(m["name"] for m in models[:5])
            detail = f"{model} isn't downloaded yet." + (f" Installed: {others}." if others else "")
            checks.append(
                Check(
                    "Model available",
                    FAIL,
                    detail,
                    f"Run `ollama pull {model}`, or start with `local-refactor-dashboard` and say yes "
                    "when it offers to download it. To use an installed model instead, set MODEL.",
                )
            )
            return skip_rest("Test generation")
    else:
        names = [m["name"] for m in models]
        if not model:
            if not names:
                checks.append(
                    Check(
                        "Model available",
                        FAIL,
                        f"{info.label} has no models loaded.",
                        "Load a model, or set MODEL.",
                    )
                )
                return skip_rest("Test generation")
            model = report.model = names[0]
            checks.append(
                Check("Model available", OK, f"No MODEL set, so using {model}, the first one listed.")
            )
        elif names and model not in names:
            checks.append(
                Check(
                    "Model available",
                    WARN,
                    f"{info.label} doesn't list {model}; it may still work if the server loads it on demand.",
                    "Check the spelling of MODEL against the server's model list.",
                )
            )
        else:
            checks.append(Check("Model available", OK, f"{model} is available."))

    # 4. A tiny real request.
    if not try_generate:
        checks.append(Check("Test generation", SKIP, "Not run; use --check or Test my setup to try one."))
        return report
    started = time.monotonic()
    try:
        answer = await client.generate("Reply with just the word OK.", model=model, max_tokens=16)
    except LLMError as e:
        fix = "If the model is large, it may not fit in memory: try a smaller one (see the README)."
        checks.append(Check("Test generation", FAIL, str(e), fix))
        return report
    seconds = time.monotonic() - started
    note = "" if answer.strip() else " (the reply was empty, which some reasoning models do on tiny prompts)"
    checks.append(Check("Test generation", OK, f"{model} answered in {seconds:.1f}s{note}."))
    return report


ICONS = {OK: "✔", WARN: "!", FAIL: "✘", SKIP: "-"}


def format_report(report: Report) -> str:
    lines = [f"Checking {report.provider['label']} with model {report.model or '(server default)'}:"]
    for c in report.checks:
        lines.append(f"  {ICONS[c.status]} {c.name}: {c.detail}")
        if c.fix:
            lines.append(f"      → {c.fix}")
    lines.append("All set." if report.ok else "Setup isn't ready yet; see the → lines above.")
    return "\n".join(lines)
