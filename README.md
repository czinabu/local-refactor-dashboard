# Local AI Code Refactorer

[![CI](https://github.com/czinabu/local-refactor-dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/czinabu/local-refactor-dashboard/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

Paste in some code, pick a language, say what you want, and a large language model running **on your own machine** rewrites it to be cleaner, faster and easier to read. Nothing leaves your network: the app talks to a local model server ([Ollama](https://ollama.com/), [LM Studio](https://lmstudio.ai/) or llama.cpp), so it works offline and your code stays private.

```bash
uvx local-refactor-dashboard
```

That one command installs and starts the dashboard, checks your setup, offers to download the model, and opens it in your browser. See [Quick start](#quick-start).

<!--
  DEMO PLACEHOLDER: record a short GIF (paste code -> Refactor -> result) and save it as docs/demo.gif,
  then uncomment the line below.
  <p align="center"><img src="docs/demo.gif" alt="Refactoring a Python function in the dashboard" width="800"></p>
-->

## Features

- **Local-first refactoring.** Uses a small coder model by default (`qwen2.5-coder:7b`, about 4.7 GB), so no API keys, no cloud and no per-token cost.
- **Bring your own model server.** Ollama, LM Studio, llama.cpp, vLLM or any OpenAI-compatible API. Hosted services like OpenRouter and Groq work too, but only when you opt in, and the dashboard labels them clearly as not local.
- **Test my setup.** One click (or `--check`) tells you whether the server is running, the model is downloaded and it answers, and exactly what to do if not.
- **Live streaming.** Watch the refactor appear as the model writes it, with token count and speed. Reasoning from thinking models (like qwen3) is tucked into a collapsible section, and you can stop a run at any time.
- **Side-by-side diff.** Original and refactored code next to each other with line numbers, change highlighting and syntax highlighting, plus a one-click copy button.
- **Model picker.** Choose from the models your server offers; your choice is remembered.
- **"What changed" summary.** Every refactor comes with a short list of what the model changed and why.
- **Open, drop and download files.** Open a file or drag it onto the page (the language is detected from the extension), then download the result with the same name.
- **Local history.** Past refactors are saved to a small SQLite database on your machine. Browse, reopen or delete them from the History panel.
- **Command-line tool.** `refactor app.py --diff` refactors a file straight from your terminal or editor, sharing the same presets and history.
- **Instruction presets.** Simplify, Optimize performance, Add types/docs, or write a Custom instruction.
- **Language aware.** Python, JavaScript, TypeScript, Go, Rust, Java, C#, C/C++, Ruby, PHP, Kotlin, Swift, SQL and shell.
- **Clean output.** Strips the model's reasoning and markdown fences so you get code you can paste straight back in.
- **Works offline.** The front-end libraries (jsdiff, highlight.js) are bundled, so nothing is fetched from a CDN.
- **Configurable.** Point it at a model server on localhost, your LAN or Tailscale with command-line flags, environment variables or a `.env` file.
- **One-command setup.** `uvx local-refactor-dashboard`, or Docker Compose to run the app and Ollama together.

<!--
  SCREENSHOT PLACEHOLDER: save a full-page screenshot as docs/screenshot.png, then uncomment.
  <p align="center"><img src="docs/screenshot.png" alt="Dashboard showing original and refactored code" width="800"></p>
-->

## Quick start

1. **Install a model server.** The easiest is [Ollama](https://ollama.com/download): install it and open it. (Already use LM Studio or llama.cpp? Skip ahead to [Other model servers](#other-model-servers).)
2. **Install [uv](https://docs.astral.sh/uv/getting-started/installation/)** if you don't have it. It runs Python apps without you managing Python:
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh      # macOS / Linux
   powershell -c "irm https://astral.sh/uv/install.ps1 | iex"   # Windows
   ```
3. **Start the dashboard:**
   ```bash
   uvx local-refactor-dashboard
   ```

It checks your setup and, if the model isn't downloaded yet, offers to fetch it (about 4.7 GB, once). Then it opens **http://localhost:8000** in your browser. If anything is missing, it says what and how to fix it; you can re-run the check any time with the **Test my setup** button or `uvx local-refactor-dashboard --check`.

Useful options: `--model qwen2.5-coder:1.5b` for a smaller, faster model; `--port 9000`; `--no-browser`; `--provider lmstudio`. Prefer a permanent install? `uv tool install local-refactor-dashboard` (or `pipx install local-refactor-dashboard`) adds the `local-refactor-dashboard` and `refactor` commands to your PATH.

> Until the package is published on PyPI, run it straight from GitHub instead:
> `uvx --from git+https://github.com/czinabu/local-refactor-dashboard local-refactor-dashboard`

### Which model?

| Model | Download | Good for |
| --- | --- | --- |
| `qwen2.5-coder:1.5b` | ~1 GB | Older laptops, 8 GB RAM. Fast, fine for small cleanups. |
| `qwen2.5-coder:7b` (default) | ~4.7 GB | Most laptops with 16 GB RAM. Good balance of quality and speed. |
| `qwen2.5-coder:14b` or larger | 9 GB+ | A GPU with 12 GB+ of VRAM, for bigger refactors. |

Pick one with `--model`, the `MODEL` setting, or the model menu in the dashboard (it lists everything you've downloaded).

### Other model servers

Any server with an OpenAI-compatible API works. Local ones need no key and nothing leaves your machine:

```bash
uvx local-refactor-dashboard --provider lmstudio     # LM Studio's server on :1234 (Developer tab, or `lms server start`)
uvx local-refactor-dashboard --provider llamacpp     # llama-server on :8080
uvx local-refactor-dashboard --provider openai --base-url http://192.168.1.50:8000/v1   # vLLM or anything else
```

With no `--model`, it uses the model the server has loaded.

**Hosted APIs (not local).** No GPU? You can use a hosted service, but your code is then sent to that company, so it's off by default. Opt in with `--allow-cloud` (or `ALLOW_CLOUD=true`), and the dashboard shows a "Not local" badge and banner while it's on:

```bash
API_KEY=sk-or-... uvx local-refactor-dashboard --provider openrouter --model <model-id> --allow-cloud
API_KEY=gsk_...   uvx local-refactor-dashboard --provider groq --model <model-id> --allow-cloud
```

Get keys at [openrouter.ai/keys](https://openrouter.ai/keys) or [console.groq.com/keys](https://console.groq.com/keys), and pick a model ID from their model lists (both offer free tiers on some models). Any URL that isn't localhost, a private/LAN address or Tailscale counts as hosted.

## Docker

Runs the app and Ollama together. You need [Docker](https://docs.docker.com/get-docker/) with Compose v2.

```bash
git clone https://github.com/czinabu/local-refactor-dashboard.git
cd local-refactor-dashboard
docker compose up -d
```

Then open **http://localhost:8000**.

On the first run, the `ollama-pull` service downloads the model (about 4.7 GB for `qwen2.5-coder:7b`). Refactor requests will fail until it finishes. Follow its progress with:

```bash
docker compose logs -f ollama-pull
```

The model is stored in a Docker volume, so later starts are instant.

**Using a smaller or different model.** Set `OLLAMA_MODEL` in your shell or in a `.env` file next to `docker-compose.yml`:

```bash
OLLAMA_MODEL=qwen2.5-coder:1.5b docker compose up -d
```

**Using an NVIDIA GPU.** Install the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html), then add the GPU override:

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d
```

On macOS, Docker can't use the Apple GPU, so for speed run Ollama natively and use the local setup below.

Refactor history is kept in the `app-data` volume, so it survives restarts and rebuilds.

**Stopping.** `docker compose down` stops everything. Add `-v` to also delete the downloaded models and your history.

## Development setup (from a clone)

1. Install [Ollama](https://ollama.com/download) and pull a model:
   ```bash
   ollama pull qwen2.5-coder:7b
   ```
2. Clone the repo and install dependencies (Python 3.10+):
   ```bash
   git clone https://github.com/czinabu/local-refactor-dashboard.git
   cd local-refactor-dashboard
   python -m venv .venv && source .venv/bin/activate
   pip install -e .
   ```
   This installs the dependencies and the `refactor` command. (`pip install -r requirements.txt` also works if you only want the web app.)
3. Configure (optional). Copy `.env.example` to `.env` and adjust the values below.
4. Run the app with `local-refactor-dashboard`, or with auto-reload while you work on it:
   ```bash
   uvicorn refactor_dashboard.main:app --reload
   ```
   Then open **http://localhost:8000**.

## Command-line tool

Installing the package (`uv tool install local-refactor-dashboard`, or `pip install -e .` in a clone) also adds a `refactor` command (or run `python -m refactor_dashboard`). It talks to the model server directly, so the web app doesn't need to be running, and it uses the same settings.

```bash
refactor app.py                          # print the refactored code and a summary of changes
refactor app.py -p simplify --diff       # use a preset and show a unified diff
refactor app.py -i "Add type hints" -w   # overwrite the file in place
refactor app.py -o app_clean.py -m qwen2.5-coder:7b
cat snippet.js | refactor - -l javascript
refactor --history 10                    # list recent refactors
refactor --show 42                       # print a past refactor
refactor --check                         # test your setup
```

Presets are `simplify`, `optimize` and `types_docs`. Add `--no-history` to skip saving a run, and `-q` to hide the summary. Using the Docker setup? The bundled Ollama is published on port 11434, so the CLI on your host works against it with the default settings.

## Configuration

Settings are read from environment variables or a `.env` file in the directory you start the app from.

Command-line flags of `local-refactor-dashboard` (`--provider`, `--model`, `--base-url`, `--allow-cloud`) override them. Copy [.env.example](.env.example) for a commented template.

| Variable          | Default                  | Description                                                                 |
| ----------------- | ------------------------ | --------------------------------------------------------------------------- |
| `PROVIDER`        | `ollama`                 | `ollama`, `lmstudio`, `llamacpp`, `openai` (any OpenAI-compatible server), `openrouter` or `groq`. |
| `MODEL`           | (empty)                  | Model to use. Empty means `OLLAMA_MODEL` for Ollama, or the server's loaded model for the others. Required for OpenRouter and Groq. |
| `API_BASE_URL`    | per provider             | OpenAI-compatible base URL including `/v1`. Defaults: LM Studio `http://localhost:1234/v1`, llama.cpp `http://localhost:8080/v1`. |
| `API_KEY`         | (empty)                  | API key for servers that need one.                                          |
| `ALLOW_CLOUD`     | `false`                  | Allow sending code to a server that isn't on this machine, your LAN or Tailscale. |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server URL, without a path. Use a LAN or Tailscale IP for a remote GPU box. |
| `OLLAMA_MODEL`    | `qwen2.5-coder:7b`       | Ollama model used when `MODEL` isn't set.                                   |
| `OLLAMA_TIMEOUT`  | `60`                     | Seconds to wait for the model server, for every provider (Docker Compose uses `120`). When streaming, the longest allowed gap between tokens. |
| `DATA_DIR`        | `~/.local-refactor-dashboard` | Folder for local data (the `history.db` SQLite file). Docker uses `/data` on a volume. |
| `HISTORY_ENABLED` | `true`                   | Set to `false` to stop saving refactors to history.                         |

Docker Compose also reads `APP_PORT` (default `8000`) and `OLLAMA_PORT` (default `11434`) to change the published ports.

**Ollama on another machine?** Skip the bundled Ollama container and run just the app:

```bash
docker build -t local-refactor-dashboard .
docker run --rm -p 8000:8000 -e OLLAMA_BASE_URL=http://100.x.y.z:11434 local-refactor-dashboard
```

If Ollama runs on the same host as Docker, use `http://host.docker.internal:11434` (add `--add-host=host.docker.internal:host-gateway` on Linux), and make sure Ollama listens on all interfaces (`OLLAMA_HOST=0.0.0.0`).

## How it works

```
Browser ──POST /refactor/stream──▶ FastAPI app ──▶ ModelClient ──▶ Ollama /api/generate
   ▲                                 │                         └──▶ OpenAI-compatible /chat/completions
   └──── NDJSON: tokens, then code ──┘  builds the prompt, splits out reasoning, extracts the code block
```

The FastAPI backend serves a single-page UI, wraps your code and instruction (or preset) in a refactoring prompt, and streams the model's output back to the browser as it arrives. When the model finishes, it extracts the code block and the UI renders a side-by-side diff.

All model access goes through one small interface, `ModelClient` in `llm.py` (generate, stream, list models). `OllamaClient` and `OpenAICompatClient` implement it and normalize streamed chunks to one shape, so routes, the CLI and the setup check don't care which server is behind them. Before any request, the client refuses hosted endpoints unless `ALLOW_CLOUD` is set.

## API

The UI is a thin client over a small JSON API, so you can script it too:

| Method & path | What it does |
| --- | --- |
| `POST /refactor` | Refactor and return the code as one JSON response |
| `POST /refactor/stream` | Same request, streamed as NDJSON events: `start`, `thinking`, `token`, then `done` (with `code`, `summary`, `raw`, `stats` and `history_id`) or `error` |
| `GET /api/models` | Available models, the configured default, the `provider` (with `local: true/false`), and an `error` if the server is unreachable |
| `GET /api/check` | Test my setup: privacy, server, model and a tiny request, each with a `fix` when it fails (`?generate=false` skips the request) |
| `GET /api/presets` | Instruction presets |
| `GET /api/history` | Recent refactors (`limit`, `offset`) |
| `GET /api/history/{id}` | One past refactor, with its original and refactored code |
| `DELETE /api/history/{id}` | Delete one entry (`DELETE /api/history` clears it all) |

Both refactor endpoints take `code` and `language`, plus optional `model`, `preset` (`simplify`, `optimize`, `types_docs`) and `instruction` (a non-empty instruction overrides the preset), `filename`, and `save_history` (default `true`). Responses include the code, a `summary` of what changed and the `history_id`:

```bash
curl -s http://localhost:8000/refactor \
  -H 'Content-Type: application/json' \
  -d '{"code": "def f(l):\n  r=[]\n  for i in l:\n    if i%2==0: r.append(i*i)\n  return r", "language": "python", "instruction": "Simplify and add type hints."}'
```

```json
{"status": "success", "code": "def square_evens(numbers: list[int]) -> list[int]:\n    ...", "summary": "- Renamed f to square_evens ...", "history_id": 7}
```

Interactive API docs are at **http://localhost:8000/docs**.

## Project layout

```
refactor_dashboard/
  main.py        # app factory
  launcher.py    # `local-refactor-dashboard`: setup check, model download, start server, open browser
  cli.py         # `refactor` command-line tool (also `python -m refactor_dashboard`)
  config.py      # settings (env vars / .env)
  routes.py      # "/" page and the API
  llm.py         # ModelClient interface every provider implements
  ollama.py      # Ollama client (generate, streaming, models, pull)
  openai_compat.py  # OpenAI-compatible client (LM Studio, llama.cpp, OpenRouter, Groq, ...)
  providers.py   # provider presets and the local-vs-hosted URL check
  checks.py      # "Test my setup"
  presets.py     # instruction presets
  history.py     # SQLite refactor history
  languages.py   # supported languages and file-extension detection
  prompts.py     # prompt building and output cleanup
  schemas.py     # request models
  templates/     # index.html
  static/        # style.css, app.js, vendor/ (jsdiff, highlight.js)
tests/
Dockerfile               # app image
docker-compose.yml       # app + Ollama + one-shot model download
docker-compose.gpu.yml   # optional NVIDIA GPU override
```

## Development

```bash
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
pytest
```

CI runs the same checks on every pull request, and also builds the package and starts it with `uvx` from the built wheel.

### Releasing to PyPI

The [publish workflow](.github/workflows/publish.yml) uploads to PyPI when a GitHub release is published, using [trusted publishing](https://docs.pypi.org/trusted-publishers/) (no API token stored in the repo). One-time setup:

1. On PyPI, add a pending trusted publisher for project `local-refactor-dashboard`: owner `czinabu`, repository `local-refactor-dashboard`, workflow `publish.yml`, environment `pypi`.
2. In the repo settings, create an environment named `pypi` (optionally requiring your approval).

Then bump `__version__` in `refactor_dashboard/__init__.py`, merge, and publish a release tagged `v<version>`. To check a build locally: `uv build && uvx --from dist/*.whl local-refactor-dashboard --version`.

## Tech stack

[FastAPI](https://fastapi.tiangolo.com/) · [Ollama](https://ollama.com/) · OpenAI-compatible APIs · [httpx](https://www.python-httpx.org/) · [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) · [Jinja2](https://jinja.palletsprojects.com/) · [jsdiff](https://github.com/kpdecker/jsdiff) · [highlight.js](https://highlightjs.org/) · Docker Compose

## License

MIT. See [LICENSE](LICENSE).
