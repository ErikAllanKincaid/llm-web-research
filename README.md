# llm-web-research

Scriptable, pipe-friendly local LLM web research tool. No cloud APIs required.

- **CLI-first**: designed to be scripted, piped, and automated
- **Instruction files**: multi-step sequential research with context carry-forward
- **Multiple backends**: Ollama (default), llama.cpp (local binary or Docker), OpenAI-compatible
- **llama.cpp VRAM release**: loads model, runs research, unloads -- VRAM freed when done
- **Search engines**: SearXNG (self-hosted, Docker included) with DuckDuckGo fallback
- **No paid APIs**: runs entirely on your hardware

## Quick start

### Prerequisites

- Python 3.11+ with [uv](https://docs.astral.sh/uv/) (`pip install uv`)
- [Ollama](https://ollama.com) with a model pulled (`ollama pull qwen3.5:9b-q8_0-64K`)
- Docker + Docker Compose (for SearXNG)

### 1. Start SearXNG

```bash
cp .env.example .env
# Edit .env: set SEARXNG_SECRET to a random string
docker compose up -d searxng
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
# or: uv pip install -r requirements.txt
```

### 3. Run a query

```bash
python web_research.py "what is llama.cpp and how does it compare to Ollama?"
```

Output is markdown to stdout. Pipe or redirect as needed:

```bash
python web_research.py "query" > results.md
python web_research.py "query" --output results.md
```

---

## Backends

### Ollama (default)

Requires Ollama running locally. Uses `OLLAMA_HOST` env var or `--ollama-host`.

```bash
python web_research.py "query"
python web_research.py --model llama3.2:8b "query"
python web_research.py --ollama-host http://192.168.1.10:11434 "query"
```

### llama.cpp (local binary)

Starts `llama-server`, runs research, stops server. VRAM is freed on exit.

```bash
python web_research.py \
  --backend llama-cpp \
  --model-path /home/user/models/Qwen3.5-9B-Q8_0.gguf \
  "query"
```

Override the binary path if not in `$PATH`:

```bash
python web_research.py \
  --backend llama-cpp \
  --llama-binary /home/user/code/llama.cpp/build/bin/llama-server \
  --model-path /home/user/models/model.gguf \
  "query"
```

Or set env vars in `.env`:

```bash
LLAMA_BINARY=/home/user/code/llama.cpp/build/bin/llama-server
MODEL_PATH=/home/user/models/Qwen3.5-9B-Q8_0.gguf
```

### llama.cpp (Docker)

Requires [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html).

```bash
# .env
MODEL_DIR=/home/user/models
MODEL_FILE=Qwen3.5-9B-Q8_0.gguf

docker compose --profile llama-docker up -d llama-server
python web_research.py --backend llama-cpp --model-path /models/Qwen3.5-9B-Q8_0.gguf \
  --llama-binary docker-managed "query"
```

### OpenAI API

```bash
OPENAI_API_KEY=sk-... python web_research.py --backend openai --model gpt-4o-mini "query"
```

---

## Instruction files

Research broken into sequential steps. Each step sees findings from prior steps.

```bash
python web_research.py --file examples/research_brief.txt --output results.md
```

File format:

```
# Comments are ignored

First research step.

Second step -- model sees findings from step 1.

Third step -- model sees findings from steps 1 and 2.
```

---

## Options

```
positional:
  query                 Single research query

input/output:
  --file, -f FILE       Instruction file (blank-line separated steps)
  --output, -o FILE     Save output to file (also prints to stdout)

backend:
  --backend             ollama | llama-cpp | openai  (default: ollama)
  --model               Model name for Ollama or OpenAI
  --ollama-host         Ollama base URL (default: http://localhost:11434)
  --model-path          Path to .gguf file (llama-cpp backend)
  --llama-binary        Path to llama-server binary (default: llama-server)
  --n-gpu-layers        GPU layers for llama-cpp (-1 = all, default: -1)
  --ctx-size            Context size in tokens (default: 32768)

search:
  --engine              searxng | ddg | auto  (default: auto)
  --searxng-url         SearXNG base URL (default: http://localhost:8080)

behaviour:
  --thorough            Exhaustive research: multiple angles, full pages, follow-up
  --raw                 Skip synthesis -- return raw research output instead
  --think               Enable chain-of-thought (slower, more thorough)
  --verbose, -v         Show tool calls as they happen
```

---

## Docker architecture

```
docker compose up -d searxng          # SearXNG search engine (always-on)
docker compose --profile llama-docker up -d llama-server  # llama-server (opt-in)
```

SearXNG is a custom image built `FROM searxng/searxng:latest` with pre-tuned settings baked in. No configuration needed after `docker compose up`.

The llama-server Docker service uses the official `ghcr.io/ggerganov/llama.cpp:server-cuda` image. Your model files are mounted read-only from `MODEL_DIR`.

---

## Compared to alternatives

| | llm-web-research | Perplexica | GPT-Researcher | Web-LLM-Assistant |
|---|---|---|---|---|
| CLI / scriptable | Yes | No (web UI) | No | Partial (chat) |
| Instruction files | Yes | No | No | No |
| llama.cpp backend | Yes | No | No | Yes |
| SearXNG built in | Yes | Yes | Optional | No |
| VRAM release | Yes | No | No | No |
| No paid APIs | Yes | Yes | No | Yes |
| Pipe-friendly output | Yes | No | No | No |

---

## Contributing

Pull requests welcome. The backend system is designed to be extended:

1. Create `backends/your_backend.py` implementing `Backend` (see `backends/base.py`)
2. Add it to `backends/__init__.py`
3. Wire it into `_build_backend()` in `web_research.py`

---

## License

MIT
