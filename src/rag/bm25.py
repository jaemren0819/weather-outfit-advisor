"""手写 BM25（Okapi 版本），不依赖第三方库。

为什么要有 BM25：
- 向量检索是语义匹配，同义改写、口语化描述召回好，但会丢精确词；
- BM25 是词面匹配（词频 + 逆文档频率 + 文档长度归一化），品牌名、材质名、地名能精确命中。
两者互补，所以做混合检索。

得分公式（每个 query 词累加）：
    IDF(q) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))
其中 tf 为词在文档中的频次，dl 为文档长度，avgdl 为平均文档长度，
k1 控制词频饱和程度，b 控制长度归一化强度（常取 1.5 / 0.75）。
"""
from __future__ import annotations

import math
from collections import Counter

try:  # jieba 是可选依赖：装了分词更准，没装退回字符二元组
    import jieba
except ImportError:  # pragma: no cover
    jieba = None

_PUNCT = set("，。、；：！？（）()【】《》〈〉“”‘’\"'·…—-,.;:!?[]{}<>/\\|@#$%^&*+=~`\n\t ")


def tokenize(text: str) -> list[str]:
    """中文分词：优先 jieba；没装 jieba 时退回连续字符二元组。"""
    if jieba is not None:
        tokens = [t.strip() for t in jieba.lcut(text)]
        return [t for t in tokens if t and t not in _PUNCT]

    chars = [c for c in text if c not in _PUNCT]
    if len(chars) < 2:
        return chars
    return [chars[i] + chars[i + 1] for i in range(len(chars) - 1)]


class BM25:
    def __init__(self, tokenized_docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.doc_tf: list[Counter] = [Counter(toks) for toks in tokenized_docs]
        self.doc_len: list[int] = [len(toks) for toks in tokenized_docs]
        self.n_docs = len(tokenized_docs)
        self.avg_len = (sum(self.doc_len) / self.n_docs) if self.n_docs else 0.0

        df: Counter = Counter()
        for tf in self.doc_tf:
            for term in tf:
                df[term] += 1
        # 加 1 是为了让极罕见词不会得到负权重（经典 BM25 变体）
        self.idf = {
            term: math.log(1 + (self.n_docs - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def scores(self, query_tokens: list[str]) -> list[float]:
        """返回每个文档的 BM25 得分，下标与初始化时的文档顺序一致。"""
        out: list[float] = []
        for tf, dl in zip(self.doc_tf, self.doc_len):
            s = 0.0
            for term in query_tokens:
                freq = tf.get(term)
                if not freq:
                    continue
                denom = freq + self.k1 * (1 - self.b + self.b * dl / self.avg_len) if self.avg_len else freq
                s += self.idf.get(term, 0.0) * freq * (self.k1 + 1) / denom
            out.append(s)
        return out