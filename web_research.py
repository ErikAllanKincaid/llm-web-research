#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "openai",
#   "requests",
#   "beautifulsoup4",
#   "ddgs",
# ]
# ///
"""
llm-web-research -- scriptable local LLM web research tool.

Usage:
    uv run web_research.py "query"
    uv run web_research.py --file brief.txt
    uv run web_research.py --file brief.txt --output results.md
    uv run web_research.py --backend llama-cpp --model-path /path/to/model.gguf "query"
    uv run web_research.py --thorough --file brief.txt
    uv run web_research.py --raw "query"                    # skip synthesis, return raw output

Instruction file format (blank line separates steps):
    Search for the latest release of llama.cpp.

    Fetch https://github.com/ggerganov/llama.cpp and extract build instructions.

    Compare llama.cpp vs Ollama for single-user local inference.

Lines starting with # are ignored.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from openai import OpenAI

# ── Defaults ──────────────────────────────────────────────────────────────────

SEARXNG_URL     = "http://localhost:8080"
MAX_FETCH_CHARS = 15000
MAX_PRIOR_CHARS = 8000
MAX_TOOL_ROUNDS = 15
WARN_AT_ROUNDS  = 3       # inject wrap-up prompt when this many rounds remain

# ── Search backends ───────────────────────────────────────────────────────────

_searxng_ok: bool | None = None  # cached per-process; checked once then reused

def _searxng_available() -> bool:
    global _searxng_ok
    if _searxng_ok is None:
        try:
            r = requests.get(f"{SEARXNG_URL}/search",
                             params={"q": "test", "format": "json"}, timeout=3)
            _searxng_ok = r.status_code == 200
        except Exception:
            _searxng_ok = False
    return _searxng_ok


def _search_searxng(query: str, n: int) -> str:
    r = requests.get(f"{SEARXNG_URL}/search",
                     params={"q": query, "format": "json"}, timeout=10)
    r.raise_for_status()
    results = r.json().get("results", [])[:n]
    if not results:
        return "No results found."
    return "\n\n".join(
        f"{i}. {res.get('title', '')}\n   {res.get('url', '')}\n   {res.get('content', '')[:200]}"
        for i, res in enumerate(results, 1)
    )


def _search_ddg(query: str, n: int) -> str:
    try:
        from ddgs import DDGS
    except ImportError:
        from duckduckgo_search import DDGS
    results = list(DDGS().text(query, max_results=n))
    if not results:
        return "No results found."
    return "\n\n".join(
        f"{i}. {res.get('title', '')}\n   {res.get('href', '')}\n   {res.get('body', '')[:200]}"
        for i, res in enumerate(results, 1)
    )


def _web_search(query: str, engine: str, n: int = 5) -> str:
    if engine == "ddg":
        return _search_ddg(query, n)
    if engine == "searxng" or _searxng_available():
        return _search_searxng(query, n)
    return _search_ddg(query, n)


def _web_fetch(url: str) -> str:
    r = requests.get(url, timeout=15,
                     headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    lines = [l for l in soup.get_text(separator="\n", strip=True).splitlines() if l.strip()]
    return "\n".join(lines)[:MAX_FETCH_CHARS]

# ── Tool schemas ──────────────────────────────────────────────────────────────

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web. Returns titles, URLs, and snippets.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query":     {"type": "string",  "description": "Search query"},
                    "n_results": {"type": "integer", "description": "Number of results (default 5)"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_fetch",
            "description": "Fetch and read the full text content of a URL.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL to fetch"},
                },
                "required": ["url"],
            },
        },
    },
]


def _execute_tool(name: str, args: dict, engine: str) -> str:
    if name == "web_search":
        return _web_search(args["query"], engine, args.get("n_results", 5))
    if name == "web_fetch":
        try:
            return _web_fetch(args["url"])
        except Exception as e:
            return f"Error fetching {args['url']}: {e}"
    return f"Unknown tool: {name}"

# ── Model call with tool loop ──────────────────────────────────────────────────

def _force_synthesis(client: OpenAI, model: str, messages: list, verbose: bool) -> str:
    """Called when round limit is hit. Tries one final call without tools to
    synthesize accumulated context; falls back to dumping raw tool results."""
    if verbose:
        print("  [forced synthesis from accumulated context]", file=sys.stderr)
    try:
        synth_msgs = list(messages) + [{
            "role": "user",
            "content": (
                "You have reached the research round limit. "
                "Based on all the search results and page content above, "
                "write a comprehensive markdown answer now. "
                "Include all relevant URLs and key findings."
            ),
        }]
        response = client.chat.completions.create(model=model, messages=synth_msgs)
        content = response.choices[0].message.content or ""
        if len(content) > 100:
            return content
    except Exception as e:
        if verbose:
            print(f"  [synthesis error: {e}]", file=sys.stderr)

    # Fallback: dump raw tool results verbatim so nothing is lost
    findings = [
        m.get("content", "")
        for m in messages
        if isinstance(m, dict) and m.get("role") == "tool" and len(m.get("content", "")) > 50
    ]
    if findings:
        return (
            "[Note: research round limit reached - raw findings below]\n\n"
            + "\n\n---\n\n".join(f[:3000] for f in findings[:8])
        )
    return "[Research incomplete: round limit reached with no usable data.]"


def _run_query(client: OpenAI, model: str, system: str,
               user: str, engine: str, verbose: bool,
               thorough: bool = False, rounds_override: int = 0) -> str:
    messages = [
        {"role": "system", "content": system},
        {"role": "user",   "content": user},
    ]
    rounds = rounds_override or (MAX_TOOL_ROUNDS * 3 if thorough else MAX_TOOL_ROUNDS)
    warned = False

    for round_num in range(rounds):
        remaining = rounds - round_num

        # Warn model to wrap up when few rounds remain
        if not warned and remaining <= WARN_AT_ROUNDS:
            warned = True
            last = messages[-1]
            last_role = last.get("role") if isinstance(last, dict) else getattr(last, "role", "")
            if last_role == "tool":
                messages.append({
                    "role": "user",
                    "content": (
                        f"You have {remaining} research rounds remaining. "
                        "Please wrap up and write your final answer now based on what you have gathered."
                    ),
                })

        if verbose:
            print(f"  [round {round_num + 1}/{rounds}]", file=sys.stderr)

        # Final round: omit tools to force a text answer
        if remaining == 1:
            response = client.chat.completions.create(model=model, messages=messages)
            msg = response.choices[0].message
            if msg.content:
                return msg.content
            break

        response = client.chat.completions.create(
            model=model, messages=messages, tools=TOOLS, tool_choice="auto",
        )
        msg    = response.choices[0].message
        finish = response.choices[0].finish_reason

        if finish == "stop" or not msg.tool_calls:
            return msg.content or ""

        messages.append(msg)
        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments)
            if verbose:
                print(f"  [tool] {tc.function.name}({args})", file=sys.stderr)
            result = _execute_tool(tc.function.name, args, engine)
            if verbose:
                print(f"  [result] {result[:300]}\n", file=sys.stderr)
            messages.append({
                "role": "tool", "tool_call_id": tc.id, "content": result,
            })

    return _force_synthesis(client, model, messages, verbose)

# ── Instruction file parser ───────────────────────────────────────────────────

def _parse_instructions(text: str) -> list[str]:
    blocks, current = [], []
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        if line.strip() == "":
            if current:
                blocks.append("\n".join(current).strip())
                current = []
        else:
            current.append(line)
    if current:
        blocks.append("\n".join(current).strip())
    return [b for b in blocks if b]

# ── System prompt ─────────────────────────────────────────────────────────────

def _system_prompt(think: bool, prior: str, thorough: bool = False,
                   goal: str = "") -> str:
    parts = []
    if not think:
        parts.append("/no_think")

    if thorough:
        focus = f" Stay strictly focused on this goal: {goal}" if goal else ""
        parts.append(
            "You are a thorough web research assistant. For any topic given:\n"
            "1. Search from multiple angles (what it is, who made it, use cases, comparisons, limitations).\n"
            "2. Fetch and read at least 3-5 full pages -- not just snippets.\n"
            "3. Follow up on anything directly relevant you find (papers, repos, authors, tools mentioned).\n"
            "4. Keep searching until you have covered the topic from all major angles.\n"
            "5. Cite every URL you used.\n"
            "Do not stop after one or two searches. Keep going until the topic is well covered."
            f"{focus}"
        )
    else:
        parts.append(
            "You are a web research assistant. Use web_search to find information "
            "and web_fetch to read pages in full. Cite URLs. "
            "After at most 8 tool calls, stop searching and write your final markdown answer "
            "with whatever you have found so far."
        )

    if prior:
        trimmed = prior if len(prior) <= MAX_PRIOR_CHARS else prior[-MAX_PRIOR_CHARS:]
        parts.append(f"Prior findings from this research session:\n{trimmed}")

    return "\n\n".join(parts)

# ── Backend factory ───────────────────────────────────────────────────────────

def _build_backend(args):
    if args.backend == "ollama":
        from backends.ollama import OllamaBackend
        return OllamaBackend(host=args.ollama_host, model=args.model)

    if args.backend == "llama-cpp":
        from backends.llama_cpp import LlamaCppBackend
        return LlamaCppBackend(
            model_path=args.model_path,
            binary=args.llama_binary,
            n_gpu_layers=args.n_gpu_layers,
            ctx_size=args.ctx_size,
        )

    if args.backend == "openai":
        from backends.ollama import OllamaBackend  # reuses base_url pattern
        class OpenAIBackend:
            def start(self): pass
            def stop(self): pass
            base_url = "https://api.openai.com/v1"
            model = args.model or "gpt-4o-mini"
        return OpenAIBackend()

    raise ValueError(f"Unknown backend: {args.backend}")

# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(
        description="Scriptable local LLM web research tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    # Query input
    ap.add_argument("query",       nargs="?",      help="Single research query")
    ap.add_argument("--file",  "-f",               help="Instruction file (blank-line separated steps)")
    ap.add_argument("--output","-o",               help="Save output to this file")

    # Backend
    ap.add_argument("--backend", choices=["ollama", "llama-cpp", "openai"],
                    default="ollama", help="LLM backend (default: ollama)")
    ap.add_argument("--model",                     help="Model name (ollama) or override")
    ap.add_argument("--ollama-host",               help="Ollama base URL (default: http://localhost:11434)")

    # llama-cpp backend options
    ap.add_argument("--model-path",                help="Path to .gguf model file (llama-cpp backend)")
    ap.add_argument("--llama-binary", default="llama-server",
                                                   help="Path to llama-server binary")
    ap.add_argument("--n-gpu-layers", type=int, default=-1,
                                                   help="GPU layers for llama-cpp (-1 = all)")
    ap.add_argument("--ctx-size",     type=int, default=32768,
                                                   help="Context size for llama-cpp")

    # Search engine
    ap.add_argument("--engine", choices=["searxng", "ddg", "auto"], default="auto")
    ap.add_argument("--searxng-url",               help="SearXNG base URL (default: http://localhost:8080)")

    # Behaviour
    ap.add_argument("--raw",        action="store_true",
                                                   help="Skip synthesis pass -- return raw research output")
    ap.add_argument("--think",      action="store_true",
                                                   help="Enable chain-of-thought (slower, more thorough)")
    ap.add_argument("--thorough",   action="store_true",
                                                   help="Exhaustive research: multiple angles, full pages, follow-up")
    ap.add_argument("--rounds",  "-r", type=int, default=0,
                                                   help=f"Max tool rounds per step (default: {MAX_TOOL_ROUNDS}, thorough: {MAX_TOOL_ROUNDS*3})")
    ap.add_argument("--verbose", "-v", action="store_true",
                                                   help="Show tool calls as they happen")
    args = ap.parse_args()

    if not args.query and not args.file:
        ap.print_help()
        sys.exit(1)

    global SEARXNG_URL
    if args.searxng_url:
        SEARXNG_URL = args.searxng_url

    backend = _build_backend(args)
    backend.start()

    try:
        client = OpenAI(base_url=backend.base_url, api_key="local")

        if args.verbose:
            engine_used = "SearXNG" if (args.engine != "ddg" and _searxng_available()) else "DDG"
            print(f"[backend] {args.backend}  [engine] {engine_used}  [model] {backend.model}",
                  file=sys.stderr)

        instructions = _parse_instructions(Path(args.file).read_text()) if args.file \
                       else [args.query]

        goal         = instructions[0] if instructions else ""
        output_parts = [f"# Web Research\nDate: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"]
        prior        = ""

        for i, instruction in enumerate(instructions, 1):
            if len(instructions) > 1:
                hdr = f"## Step {i} of {len(instructions)}: {instruction[:60]}"
                print(hdr, file=sys.stderr)
                output_parts.append(hdr)

            result = _run_query(
                client, backend.model,
                _system_prompt(args.think, prior, args.thorough, goal),
                instruction, args.engine, args.verbose, args.thorough,
                rounds_override=args.rounds,
            )
            output_parts.append(result)
            prior += f"\n\n### Step {i}:\n{result}"

        if not args.raw:
            print("[synthesize]", file=sys.stderr)
            if len(instructions) > 1:
                prompt = f"Synthesize the following research findings into a concise, well-structured markdown document. Remove redundancy, keep all key facts and citations:\n\n{prior}"
            else:
                prompt = f"Rewrite the following research notes into a clean, concise, well-structured markdown document a reader can use directly. Remove redundancy, keep all key facts, code examples, and source URLs:\n\n{prior}"
            output_parts = [output_parts[0]]  # keep only the header
            output_parts.append(_run_query(
                client, backend.model,
                _system_prompt(args.think, ""),
                prompt,
                args.engine, args.verbose,
                rounds_override=args.rounds,
            ))

        final = "\n\n".join(output_parts)
        print(final)

        if args.output:
            Path(args.output).write_text(final)
            print(f"\n[saved to {args.output}]", file=sys.stderr)

    finally:
        backend.stop()


if __name__ == "__main__":
    main()
