"""Nearest-neighbour search over training websites, used for RAG."""
from __future__ import annotations

import numpy as np

from .config import EMBEDDING_MODEL


class Retriever:
    """kind='minilm' uses sentence embeddings; kind='tfidf' needs no model download."""

    def __init__(self, kind: str = "minilm", model_name: str = EMBEDDING_MODEL,
                 revision: str | None = None):
        self.kind = kind
        self.model_name = model_name
        self.revision = revision
        self._model = None
        self._index = None

    def _embed(self, texts, fit: bool = False):
        if self.kind == "tfidf":
            from sklearn.feature_extraction.text import TfidfVectorizer
            if fit:
                self._model = TfidfVectorizer(max_features=50000, sublinear_tf=True, stop_words="english")
                return self._model.fit_transform(texts)
            return self._model.transform(texts)
        if self.kind == "minilm":
            if self._model is None:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(self.model_name, revision=self.revision)
            return np.asarray(self._model.encode(list(texts), batch_size=64, normalize_embeddings=True,
                                                 show_progress_bar=False))
        raise ValueError(f"Unknown retriever '{self.kind}'")

    def fit(self, texts) -> "Retriever":
        self._index = self._embed(list(texts), fit=True)
        return self

    def query(self, texts, k: int) -> list[list[int]]:
        """Indices of the k most similar training texts for each query (cosine similarity)."""
        q = self._embed(list(texts))
        sims = q @ self._index.T
        sims = np.asarray(sims.todense()) if hasattr(sims, "todense") else np.asarray(sims)
        k = min(k, sims.shape[1])
        top = np.argpartition(-sims, k - 1, axis=1)[:, :k]
        order = np.take_along_axis(sims, top, axis=1).argsort(axis=1)[:, ::-1]
        return np.take_along_axis(top, order, axis=1).tolist()
