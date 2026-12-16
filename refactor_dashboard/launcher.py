"""`local-refactor-dashboard`: check the setup, offer to download the model, then start the dashboard.

uvx local-refactor-dashboard                    # Ollama with the default small model
uvx local-refactor-dashboard --provider lmstudio
uvx local-refactor-dashboard --check            # only test the setup
"""

import argparse
import asyncio
import os
import socket
import sys
import threading
import webbrowser

from . import __version__
from .checks import FAIL, format_report, run_checks
from .config import get_settings
from .llm import LLMError, create_client
from .ollama import OllamaClient
from .providers import PROVIDERS


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="local-refactor-dashboard",
        description="Start the Local AI Refactor Dashboard in your browser.",
    )
    p.add_argument(
        "--host", default="127.0.0.1", help="address to listen on (default: 127.0.0.1, this machine only)"
    )
    p.add_argument(
        "--port", type=int, default=8000, help="port to listen on; the next free one is used if taken"
    )
    p.add_argument("--no-browser", action="store_true", help="don't open the dashboard in a browser")
    p.add_argument("--check", action="store_true", help="test the setup (including a tiny request) and exit")
    p.add_argument("--provider", choices=list(PROVIDERS), help="model server to use (default: ollama)")
    p.add_argument("--model", help="model name (default for Ollama: qwen2.5-coder:7b)")
    p.add_argument(
        "--base-url", help="API base URL for OpenAI-compatible providers, e.g. http://localhost:1234/v1"
    )
    p.add_argument(
        "--allow-cloud",
        action="store_true",
        help="allow sending code to a hosted (not local) API, e.g. OpenRouter",
    )
    p.add_argument("-y", "--yes", action="store_true", help="download a missing Ollama model without asking")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def _apply_overrides(args: argparse.Namespace) -> None:
    """Command-line options win over the environment and .env; settings read them from os.environ."""
    for env, value in (
        ("PROVIDER", args.provider),
        ("MODEL", args.model),
        ("API_BASE_URL", args.base_url),
        ("ALLOW_CLOUD", "true" if args.allow_cloud else None),
    ):
        if value:
            os.environ[env] = value
    get_settings.cache_clear()


def _free_port(host: str, start: int) -> int:
    for port in range(start, start + 20):
        with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
            except OSError:
                continue
            return port
    raise SystemExit(f"No free port between {start} and {start + 19}; pick one with --port.")


def _confirm(question: str) -> bool:
    if not sys.stdin.isatty():
        return False
    try:
        return input(f"{question} [Y/n] ").strip().lower() in ("", "y", "yes")
    except EOFError:
        return False


async def _pull(client: OllamaClient, model: str) -> bool:
    print(f"Downloading {model}. This only happens once.")
    last = ""
    try:
        async for update in client.pull(model):
            status = update.get("status", "")
            total, done = update.get("total"), update.get("completed")
            if total and done:
                line = f"\r  {status}: {done / 1e9:.2f} / {total / 1e9:.2f} GB ({done * 100 // total}%)"
            else:
                line = f"\r  {status}"
            if line != last:
                print(line.ljust(len(last)), end="", flush=True)
                last = line
    except LLMError as e:
        print(f"\nDownload failed: {e}")
        return False
    print("\nDone.")
    return True


def _preflight(args: argparse.Namespace) -> bool:
    """Quick check before starting; returns True if refactors should work."""
    client = create_client(get_settings())
    report = asyncio.run(run_checks(client, try_generate=args.check))
    failed = next((c for c in report.checks if c.status == FAIL), None)

    if (
        failed
        and failed.name == "Model available"
        and isinstance(client, OllamaClient)
        and (args.yes or _confirm(f"{report.model} isn't downloaded yet. Download it now (about 1-5 GB)?"))
        and asyncio.run(_pull(client, report.model))
    ):
        report = asyncio.run(run_checks(client, try_generate=args.check))

    print(format_report(report))
    return report.ok


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    _apply_overrides(args)
    try:
        get_settings()
    except Exception as e:  # invalid PROVIDER and similar
        print(f"local-refactor-dashboard: {e}", file=sys.stderr)
        return 2

    ready = _preflight(args)
    if args.check:
        return 0 if ready else 1
    if not ready:
        print("Starting anyway: fix the above, then use Test my setup in the dashboard.\n")

    import uvicorn

    port = _free_port(args.host, args.port)
    shown_host = "localhost" if args.host in ("127.0.0.1", "0.0.0.0", "::", "::1") else args.host
    url = f"http://{shown_host}:{port}"
    print(f"Dashboard running at {url}  (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run("refactor_dashboard.main:app", host=args.host, port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
