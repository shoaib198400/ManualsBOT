from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import faiss
import numpy as np
import torch
try:
    from sentence_transformers import SentenceTransformer
except Exception:
    SentenceTransformer = None

from core.settings import Settings


@dataclass
class RetrievalHit:
    score: float
    metadata: dict[str, Any]


class Retriever:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.faiss_path = settings.index_dir / "vectors.faiss"
        self.chunks_path = settings.index_dir / "chunks.json"

        self._chunks: list[dict[str, Any]] = []
        self._index: faiss.Index | None = None
        self._embedding_model = None

    def _ensure_embedding_model(self):
        if self._embedding_model is not None:
            return self._embedding_model
        if SentenceTransformer is None:
            return None
        device = "cuda" if (self.settings.performance_mode == "gpu" and torch.cuda.is_available()) else "cpu"
        try:
            self._embedding_model = SentenceTransformer(
                self.settings.embedding_model_name,
                device=device,
                local_files_only=True,
            )
            return self._embedding_model
        except Exception:
            return None

    def _lexical_search(self, query: str, top_k: int) -> list[RetrievalHit]:
        query_terms = set(re.findall(r"\w+", query.lower()))
        if not query_terms:
            return []

        ranked: list[tuple[float, dict[str, Any]]] = []
        for chunk in self._chunks:
            text = str(chunk.get("text", ""))
            terms = set(re.findall(r"\w+", text.lower()))
            if not terms:
                continue
            overlap = len(query_terms & terms)
            if overlap <= 0:
                continue
            score = overlap / max(len(query_terms), 1)
            ranked.append((score, chunk))

        ranked.sort(key=lambda item: item[0], reverse=True)
        return [RetrievalHit(score=score, metadata=meta) for score, meta in ranked[:top_k]]

    def _load_index_data(self) -> None:
        if self._index is not None and self._chunks:
            return

        if self.chunks_path.exists():
            with self.chunks_path.open("r", encoding="utf-8") as file:
                self._chunks = json.load(file)

        if self.faiss_path.exists():
            self._index = faiss.read_index(str(self.faiss_path))

    def search(self, query: str, top_k: int | None = None) -> list[RetrievalHit]:
        self._load_index_data()
        if not self._chunks:
            return []

        k = max(1, top_k or self.settings.top_k)
        if self._index is None:
            return self._lexical_search(query, k)

        try:
            model = self._ensure_embedding_model()
            if model is None:
                return self._lexical_search(query, k)

            vector = model.encode(
                [query],
                show_progress_bar=False,
                normalize_embeddings=True,
                convert_to_numpy=True,
            ).astype(np.float32)

            scores, indices = self._index.search(vector, k)
            hits: list[RetrievalHit] = []
            for score, index in zip(scores[0], indices[0]):
                if index < 0 or index >= len(self._chunks):
                    continue
                hits.append(RetrievalHit(score=float(score), metadata=self._chunks[index]))
            return hits
        except Exception:
            return self._lexical_search(query, k)
