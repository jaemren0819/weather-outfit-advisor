"""混合检索器：元数据硬过滤 + BM25 / 向量双路召回 + RRF 融合。

检索流程（对应路线图 P1 的「结构化过滤 + 语义召回」）：
    1. filters 做**硬过滤**：气候、性别、预算档先在元数据层面筛掉不相关文档；
    2. 过滤后的子集上分别跑 BM25（词面）与向量（语义），各自出一份排名；
    3. 两路排名用 RRF（Reciprocal Rank Fusion）融合：score(d) = Σ 1 / (k + rank)。
       RRF 只看排名不看原始分数，所以不用操心 BM25 和余弦相似度量纲不同的问题。
"""
from __future__ import annotations

import os
import warnings
from dataclasses import dataclass
from typing import Any

from ..config import RAG_RRF_K, RAG_TOP_K
from .bm25 import BM25, tokenize
from .kb import Doc, load_kb
from .vector_store import DenseIndex

# 过滤器里的「不过滤」语义占位
_NO_FILTER = (None, "", "不限", "全部")


@dataclass
class Hit:
    doc: Doc
    score: float
    source: str = "hybrid"  # bm25 / dense / hybrid，仅用于调试与 P2 分析


class HybridRetriever:
    def __init__(self, docs: list[Doc], embedder=None, rrf_k: int = RAG_RRF_K):
        self.docs = docs
        self.embedder = embedder
        self.rrf_k = rrf_k

        # BM25 索引：用 embed_text（标题 + 元数据 + 正文）分词
        self.bm25 = BM25([tokenize(d.embed_text()) for d in docs])

        # 向量索引：embedder 可用时才建
        self.dense: DenseIndex | None = None
        self.dense_error: str | None = None
        if embedder is not None:
            try:
                vectors = embedder.encode_documents([d.embed_text() for d in docs])
                self.dense = DenseIndex(vectors)
            except Exception as e:  # 没下载模型 / 没装依赖 → 降级
                self.dense_error = f"{type(e).__name__}: {e}"

    # ---------- 过滤 ----------
    def _eligible(self, filters: dict[str, Any] | None) -> list[int]:
        """返回满足过滤条件的文档下标。

        规则：过滤键只对「元数据里带这个字段」的文档生效。
        例如传 climate="南方湿热" 时，场景类文档（没有 climate 字段）不受约束，仍可被召回。
        """
        all_idx = list(range(len(self.docs)))
        if not filters:
            return all_idx

        clean = {k: v for k, v in filters.items() if v not in _NO_FILTER}
        if not clean:
            return all_idx

        out: list[int] = []
        for i, doc in enumerate(self.docs):
            ok = True
            for key, want in clean.items():
                if key not in doc.metadata:
                    continue  # 该文档没有此字段 → 不受此过滤约束
                have = str(doc.metadata[key])
                if isinstance(want, (list, tuple, set)):
                    if not any(str(w) in have for w in want):
                        ok = False
                        break
                elif str(want) not in have:
                    ok = False
                    break
            if ok:
                out.append(i)
        return out

    # ---------- 检索 ----------
    def retrieve(
        self,
        query: str,
        filters: dict[str, Any] | None = None,
        top_k: int = RAG_TOP_K,
        mode: str = "hybrid",
    ) -> list[Hit]:
        """mode 支持 hybrid / dense / bm25 —— 单路模式留给 P2 消融实验用。"""
        if not query or not query.strip():
            return []
        eligible = self._eligible(filters)
        if not eligible:
            return []

        want_bm25 = mode in ("bm25", "hybrid")
        want_dense = mode in ("dense", "hybrid")
        if want_dense and self.dense is None:
            if mode == "dense":
                raise RuntimeError(f"向量索引不可用：{self.dense_error or '未加载 embedder'}")
            want_dense = False  # hybrid 但向量不可用 → 退化为纯 BM25

        ranked: dict[str, list[tuple[int, float]]] = {}

        if want_bm25:
            scores = self.bm25.scores(tokenize(query))
            ranked["bm25"] = sorted(
                ((i, scores[i]) for i in eligible if scores[i] > 0),
                key=lambda kv: -kv[1],
            )

        if want_dense:
            qvec = self.embedder.encode_query(query)
            idx, sims = self.dense.search(qvec, k=len(self.docs))
            allowed = set(eligible)
            ranked["dense"] = [(i, s) for i, s in zip(idx, sims) if i in allowed]

        if not ranked:
            return []

        # 只有一路可用：直接按原始分数返回
        if len(ranked) == 1:
            name, pairs = next(iter(ranked.items()))
            return [Hit(self.docs[i], s, name) for i, s in pairs[:top_k]]

        # 两路融合：RRF
        fused: dict[int, float] = {}
        for pairs in ranked.values():
            for rank, (i, _) in enumerate(pairs, start=1):
                fused[i] = fused.get(i, 0.0) + 1.0 / (self.rrf_k + rank)
        ordered = sorted(fused.items(), key=lambda kv: -kv[1])[:top_k]
        return [Hit(self.docs[i], s, "hybrid") for i, s in ordered]

    # ---------- 调试辅助 ----------
    def eligible_ids(self, filters: dict[str, Any] | None) -> list[str]:
        return [self.docs[i].doc_id for i in self._eligible(filters)]


_default_retriever: HybridRetriever | None = None
_default_error: str | None = None


def get_retriever(force_reload: bool = False, use_dense: bool = True) -> HybridRetriever:
    """全局单例：首次调用时建索引（向量部分需要加载 bge 模型，约 1-3 秒）。

    模型不可用时**不抛异常**，自动降级为纯 BM25，并把原因记在 dense_error 上。
    """
    global _default_retriever, _default_error
    if _default_retriever is not None and not force_reload:
        return _default_retriever

    docs = load_kb()
    embedder = None
    _default_error = None

    # 环境变量 RAG_DISABLE_DENSE=1 时直接跳过向量模型（离线演示 / 模型没下载时用）
    if use_dense and os.getenv("RAG_DISABLE_DENSE", "").lower() not in ("1", "true", "yes"):
        try:
            from .embedder import BgeEmbedder

            embedder = BgeEmbedder()
        except Exception as e:  # 模型没下载 / 没装 sentence-transformers / 没网
            _default_error = f"{type(e).__name__}: {e}"
            warnings.warn(
                f"[RAG] 向量模型加载失败，降级为 BM25-only：{_default_error}",
                RuntimeWarning,
            )

    _default_retriever = HybridRetriever(docs, embedder=embedder)
    if _default_retriever.dense is None and _default_error:
        _default_retriever.dense_error = _default_error
    return _default_retriever