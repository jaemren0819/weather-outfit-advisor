"""向量索引：精确余弦检索（numpy 实现）。

为什么不用 FAISS：
当前语料 36 条，一次暴力内积不到 1ms；FAISS 的 IVF / HNSW 是为百万级语料设计的，
参数（nlist / ef_search）调不好反而掉召回。这里保留最小接口 search(qvec, k) -> (下标, 分数)，
语料涨到万级以上时换成 faiss.IndexFlatIP，只需要改这一个类，上层不用动。
"""
from __future__ import annotations

import numpy as np


class DenseIndex:
    def __init__(self, vectors: np.ndarray):
        v = np.asarray(vectors, dtype="float32")
        norms = np.linalg.norm(v, axis=1, keepdims=True)
        # 先做 L2 归一化，之后内积即余弦相似度
        self.vectors = v / np.clip(norms, 1e-8, None)

    def __len__(self) -> int:
        return len(self.vectors)

    def search(self, query_vector: np.ndarray, k: int = 5) -> tuple[list[int], list[float]]:
        q = np.asarray(query_vector, dtype="float32").reshape(-1)
        norm = float(np.linalg.norm(q))
        if norm == 0.0:
            return [], []
        sims = self.vectors @ (q / norm)
        k = min(k, len(sims))
        order = np.argsort(-sims)[:k]
        return order.tolist(), [float(sims[i]) for i in order]