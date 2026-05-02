# Design Decisions

| Decision | Choice | Reason |
|---|---|---|
| Project type | Standalone CLI script, not a framework | Unix philosophy -- do one thing well, pipe to other tools |
| Backend interface | `Backend` ABC with `start()`, `stop()`, `base_url`, `model` | Easy to add new backends (vLLM, LM Studio, OpenAI) without touching core logic |
| Ollama lifecycle | No-op `start()`/`stop()` | Ollama manages itself; script should not kill a shared service |
| llama-cpp lifecycle | Subprocess spawn + health poll + `try/finally` stop | Explicit VRAM release on exit, even on error or Ctrl-C |
| llama-cpp readiness | Poll `/health` every 1s up to 120s | Model load time varies by size; polling is more reliable than a fixed sleep |
| Model name (llama-cpp) | Use `.gguf` filename stem | llama-server accepts any string; stem is human-readable and unique |
| Search engine | SearXNG first, DDG fallback, auto-detected | SearXNG is self-hosted and private; DDG works immediately with no setup |
| SearXNG delivery | Docker image built `FROM searxng/searxng` with settings baked in | Zero config for new users -- one `docker compose up` |
| llama-server in Docker | `ghcr.io/ggerganov/llama.cpp:server-cuda` as compose profile | Official image, maintained upstream; `profiles: [llama-docker]` means it never starts by default |
| NVIDIA in Docker | Require NVIDIA Container Toolkit on host | Cannot bundle GPU drivers in an image; toolkit is a one-time apt install |
| Ollama in Docker | Not included | GPU passthrough + model management inside Docker is clunky; Ollama is a single binary install most users already have |
| Thorough mode focus | Pass original `goal=` string into system prompt | Previous implementation let the model wander into tangential topics; anchoring to the goal keeps searches relevant |
| Thorough mode rounds | `MAX_TOOL_ROUNDS * 3` | More tool calls without changing the prompt structure; model decides when done |
| Prior context | Accumulated findings trimmed at `MAX_PRIOR_CHARS` chars | Prevents overflowing 9B model context on long multi-step runs |
| Synthesis | On by default; `--raw` to skip | Raw research output is verbose and unusable without cleanup; most users want a clean result; power users who need raw output can opt out |
| Thinking mode | Off by default (`/no_think`) | Factual retrieval does not benefit from chain-of-thought; saves significant time |
| Output | Markdown to stdout | Pipe-friendly; redirect to file with `--output` or `>` |
| Config priority | CLI args override env vars, env vars override defaults | Standard 12-factor pattern; scripts use env vars, humans use CLI flags |
| Dependencies | `requirements.txt` + PEP 723 inline block | `requirements.txt` for project installs; inline block for standalone `uv run` |
| License | MIT | Permissive, widely accepted for tools meant to be shared and extended |
