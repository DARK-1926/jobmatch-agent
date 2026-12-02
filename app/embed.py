"""Embeddings. Backends: 'st' (sentence-transformers), 'onnx' (same model via fastembed, no torch, for small hosts),
'fake' (deterministic vectors so tests need no model download)."""
import hashlib
import threading

import numpy as np

from app.config import get_settings


def _fake_vec(text: str, dim: int) -> np.ndarray:
    # Bag of hashed words -> normalised vector. Shared words => similar vectors.
    v = np.zeros(dim, dtype=np.float32)
    for word in text.lower().split():
        h = int(hashlib.md5(word.encode()).hexdigest(), 16)
        v[h % dim] += 1.0
    n = np.linalg.norm(v)
    return v / n if n else v


_models: dict[str, object] = {}
_load_lock = threading.Lock()


def _model(name: str):  # type: ignore[no-untyped-def]
    # FastAPI runs sync endpoints in a thread pool. Two first requests loading the model at the same time
    # crashed with "Cannot copy out of meta tensor" (seen 26 Nov 2026), so loading is serialised.
    if name not in _models:
        with _load_lock:
            if name not in _models:
                from sentence_transformers import SentenceTransformer  # heavy import, only when needed

                _models[name] = SentenceTransformer(name)
    return _models[name]


def _onnx_model(name: str):  # type: ignore[no-untyped-def]
    # Same model weights as sentence-transformers, run through ONNX Runtime without PyTorch.
    # Used on hosts with little RAM (the free web tier), where torch alone would not fit.
    key = "onnx:" + name
    if key not in _models:
        with _load_lock:
            if key not in _models:
                from fastembed import TextEmbedding  # only installed in requirements-render.txt

                _models[key] = TextEmbedding(model_name=name)
    return _models[key]


def embed(texts: list[str], is_query: bool = False, model: str | None = None) -> list[np.ndarray]:
    s = get_settings()
    if s.embed_backend == "fake":
        return [_fake_vec(t, s.embed_dim) for t in texts]
    name = model or s.embed_model
    if is_query and "bge" in name and s.embed_query_prefix:
        # bge models are trained with this instruction prefix on queries only
        texts = ["Represent this sentence for searching relevant passages: " + t for t in texts]
    if s.embed_backend == "onnx":
        vecs = [np.asarray(v, dtype=np.float32) for v in _onnx_model(name).embed(texts, batch_size=16)]
        return [v / n if (n := np.linalg.norm(v)) else v for v in vecs]  # unit length, like the st backend
    out = _model(name).encode(texts, normalize_embeddings=True, batch_size=32)
    return list(out)
