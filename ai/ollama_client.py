"""Yerel Ollama sunucusu için ince istemci. Veri bilgisayardan dışarı çıkmaz."""
from collections.abc import Iterator

from config import OLLAMA_HOST, OLLAMA_MODEL, OLLAMA_TIMEOUT


class AIUnavailableError(Exception):
    pass


def _client(timeout: float = OLLAMA_TIMEOUT):
    try:
        import ollama
    except ImportError as exc:  # pragma: no cover
        raise AIUnavailableError("'ollama' paketi kurulu değil.") from exc
    return ollama.Client(host=OLLAMA_HOST, timeout=timeout)


def status() -> dict:
    """Ollama çalışıyor mu, model indirilmiş mi?"""
    try:
        models = _client(timeout=3).list()
    except Exception:
        return {"online": False, "model_ready": False, "model": OLLAMA_MODEL}
    names = []
    for m in models.get("models", []) if isinstance(models, dict) else models.models:
        names.append(m.get("model") if isinstance(m, dict) else m.model)
    ready = any(n == OLLAMA_MODEL or n.split(":")[0] == OLLAMA_MODEL for n in names if n)
    return {"online": True, "model_ready": ready, "model": OLLAMA_MODEL}


def chat_stream(messages: list[dict], temperature: float = 0.2) -> Iterator[str]:
    try:
        stream = _client().chat(
            model=OLLAMA_MODEL,
            messages=messages,
            stream=True,
            options={"temperature": temperature},
        )
        for chunk in stream:
            yield chunk["message"]["content"]
    except Exception as exc:
        raise AIUnavailableError(
            f"Ollama'ya ulaşılamadı ({OLLAMA_HOST}). `ollama serve` çalışıyor mu? Hata: {exc}"
        ) from exc
