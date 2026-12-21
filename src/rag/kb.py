"""知识库：加载 data/knowledge_base.json，提供统一的文档表示。

每条文档对应一个可检索单元（一条「气候 × 性别 × 预算」的材质方案，或一条场景建议）。
单条只有几十到一百多字，**不做切分**——切了反而把完整穿搭方案拆碎。
结构化字段（气候 / 温度 / 性别 / 预算 / 场景）会被拼进 embed_text，
这样「广州 28℃ 女 学生党」这类查询在向量空间里也能靠气候名、性别、预算档命中。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
KB_PATH = DATA_DIR / "knowledge_base.json"

# 参与 embed_text 拼接的元数据字段（顺序即拼接顺序）
_META_LABELS = {
    "climate": "气候",
    "temp_range": "适穿温度",
    "gender": "性别",
    "budget_tier": "预算档位",
    "scene": "场景",
}


@dataclass
class Doc:
    doc_id: str
    doc_type: str
    title: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def embed_text(self) -> str:
        """拼出用于向量化 / BM25 的文本。"""
        parts = [self.title]
        for key, label in _META_LABELS.items():
            value = self.metadata.get(key)
            if value:
                parts.append(f"{label}：{value}")
        parts.append(self.content)
        return "｜".join(parts)


def load_kb(path: Path | str = KB_PATH) -> list[Doc]:
    """读取知识库 JSON，返回 Doc 列表。"""
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    docs: list[Doc] = []
    for item in raw:
        docs.append(
            Doc(
                doc_id=item["doc_id"],
                doc_type=item.get("doc_type", "material"),
                title=item.get("title", ""),
                content=item["content"],
                metadata=item.get("metadata", {}),
            )
        )
    return docs