"""BGE 中文小模型封装。

两个容易被追问的细节：
1. bge 系列做**检索**时，query 要加指令前缀，document 不加；两边都归一化后内积 = 余弦。
2. sentence-transformers 体积大（依赖 torch），所以延迟导入——只跑 BM25 时不至于被它拖住。
"""
from __future__ import annotations

import numpy as np

from ..config import EMBEDDING_MODEL

# bge-*-zh-v1.5 官方推荐的检索指令前缀
QUERY_INSTRUCTION = "为这个句子生成表示以用于检索相关文章："


class BgeEmbedder:
    def __init__(self, model_name: str = EMBEDDING_MODEL, device: str | None = None):
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.model = SentenceTransformer(model_name, device=device)

    def encode_documents(self, texts: list[str]) -> np.ndarray:
        return self.model.encode(
            texts,
            batch_size=16,
            normalize_embeddings=True,
            show_progress_bar=False,
        )

    def encode_query(self, text: str) -> np.ndarray:
        return self.model.encode(
            QUERY_INSTRUCTION + text,
            normalize_embeddings=True,
            show_progress_bar=False,
        )