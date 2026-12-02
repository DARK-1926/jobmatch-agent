"""The 'onnx' embedding backend: query prefix, batching and unit-length output (fastembed stubbed, no download)."""
import sys
import types

import numpy as np

from app import embed as emb


class _FakeTextEmbedding:
    seen: list[str] = []

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name

    def embed(self, texts: list[str], batch_size: int = 256):  # type: ignore[no-untyped-def]
        type(self).seen = list(texts)
        for i, _ in enumerate(texts):
            yield np.full(4, float(i + 2), dtype=np.float32)  # deliberately not unit length


def test_onnx_backend_prefixes_queries_and_normalises(monkeypatch):
    monkeypatch.setitem(sys.modules, "fastembed", types.SimpleNamespace(TextEmbedding=_FakeTextEmbedding))
    monkeypatch.setattr(emb, "_models", {})
    s = types.SimpleNamespace(embed_backend="onnx", embed_model="BAAI/bge-small-en-v1.5",
                              embed_query_prefix=True, embed_dim=4)
    monkeypatch.setattr(emb, "get_settings", lambda: s)

    q = emb.embed(["python backend"], is_query=True)
    assert _FakeTextEmbedding.seen[0].startswith("Represent this sentence for searching relevant passages: ")
    assert np.isclose(np.linalg.norm(q[0]), 1.0)

    docs = emb.embed(["a", "b"], is_query=False)  # documents get no prefix
    assert _FakeTextEmbedding.seen == ["a", "b"]
    assert len(docs) == 2 and all(np.isclose(np.linalg.norm(d), 1.0) for d in docs)
