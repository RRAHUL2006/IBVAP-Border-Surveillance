
import os
import requests

def _ollama_url():
    return os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")

def embed_text(text: str):
    model = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
    # Short timeout: Ollama being slow/unavailable must never block
    # the event-save pipeline. If embedding fails, save_event_bundle
    # stores the event without a vector and logs a warning.
    _timeout = int(os.getenv("IBVAP_OLLAMA_EMBED_TIMEOUT", "5"))
    r = requests.post(
        f"{_ollama_url()}/api/embed",
        json={"model": model, "input": text},
        timeout=_timeout,
    )
    if r.status_code == 404:
        # Compatibility with older Ollama versions.
        r = requests.post(
            f"{_ollama_url()}/api/embeddings",
            json={"model": model, "prompt": text},
            timeout=_timeout,
        )
        r.raise_for_status()
        data = r.json()
        return data["embedding"]
    r.raise_for_status()
    data = r.json()
    embeddings = data.get("embeddings")
    if embeddings:
        return embeddings[0]
    if data.get("embedding"):
        return data["embedding"]
    raise RuntimeError(f"Ollama returned no embedding: {data}")
