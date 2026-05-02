import os
from .base import Backend

DEFAULT_HOST  = "http://localhost:11434"
DEFAULT_MODEL = "qwen3.5:9b-q8_0-64K"


class OllamaBackend(Backend):
    def __init__(self, host: str | None = None, model: str | None = None):
        self._host  = (host  or os.environ.get("OLLAMA_HOST",  DEFAULT_HOST)).rstrip("/")
        self._model = model or os.environ.get("OLLAMA_MODEL", DEFAULT_MODEL)

    def start(self) -> None:
        pass  # Ollama manages its own lifecycle

    def stop(self) -> None:
        pass

    @property
    def base_url(self) -> str:
        return f"{self._host}/v1"

    @property
    def model(self) -> str:
        return self._model
