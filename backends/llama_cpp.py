import os
import subprocess
import sys
import time
from pathlib import Path

import requests

from .base import Backend

DEFAULT_BINARY = "llama-server"
DEFAULT_PORT   = 11435
DEFAULT_HOST   = "127.0.0.1"


class LlamaCppBackend(Backend):
    def __init__(
        self,
        model_path: str | None = None,
        binary: str | None = None,
        port: int | None = None,
        host: str | None = None,
        n_gpu_layers: int = -1,
        ctx_size: int = 32768,
    ):
        mp = model_path or os.environ.get("MODEL_PATH")
        if not mp:
            raise ValueError(
                "llama-cpp backend requires --model-path or MODEL_PATH env var"
            )
        self._model_path  = Path(mp)
        self._binary      = binary or os.environ.get("LLAMA_BINARY", DEFAULT_BINARY)
        self._port        = port   or int(os.environ.get("LLAMA_PORT", DEFAULT_PORT))
        self._host        = host   or os.environ.get("LLAMA_HOST",     DEFAULT_HOST)
        self._n_gpu_layers = n_gpu_layers
        self._ctx_size    = ctx_size
        self._proc: subprocess.Popen | None = None

    def start(self) -> None:
        if not self._model_path.exists():
            raise FileNotFoundError(f"Model not found: {self._model_path}")
        cmd = [
            self._binary,
            "--model",        str(self._model_path),
            "--host",         self._host,
            "--port",         str(self._port),
            "--n-gpu-layers", str(self._n_gpu_layers),
            "--ctx-size",     str(self._ctx_size),
        ]
        print(f"[llama-cpp] starting: {' '.join(cmd)}", file=sys.stderr)
        self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._wait_ready()
        print(f"[llama-cpp] ready on port {self._port}", file=sys.stderr)

    def _wait_ready(self, timeout: int = 120) -> None:
        url      = f"http://{self._host}:{self._port}/health"
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if requests.get(url, timeout=2).status_code == 200:
                    return
            except Exception:
                pass
            time.sleep(1)
        self.stop()
        raise RuntimeError(f"llama-server did not become ready within {timeout}s")

    def stop(self) -> None:
        if self._proc:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None
            print("[llama-cpp] stopped, VRAM released", file=sys.stderr)

    @property
    def base_url(self) -> str:
        return f"http://{self._host}:{self._port}/v1"

    @property
    def model(self) -> str:
        # llama-server accepts any string as model name
        return self._model_path.stem
