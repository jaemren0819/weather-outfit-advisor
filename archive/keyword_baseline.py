"""归档：P1 之前的「关键词匹配」实现，保留作 P2 消融实验的基线 B。

不要被 src/ 下的代码 import；它只是留档，方便复现旧行为、做对照实验。

旧行为：拿 climate_type 在 data/material_guide.json 里做子串匹配，temp_range 只做区间相交判断。
"""
from __future__ import annotations

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _parse_range(text: str):
    if not text:
        return None
    try:
        low, high = str(text).replace("~", "-").replace("—", "-").split("-", 1)
        return float(low), float(high)
    except (ValueError, AttributeError):
        return None


def _overlaps(a, b) -> bool:
    return bool(a) and bool(b) and a[0] <= b[1] and b[0] <= a[1]


def query_material_guide_keyword(climate_type: str, temp_range: str) -> str:
    """基线 B：关键词匹配版本（P1 之前 tools.query_material_guide 的逻辑）。"""
    try:
        with open(DATA_DIR / "material_guide.json", "r", encoding="utf-8") as f:
            guides = json.load(f)
    except Exception as e:
        return f"读取材质库失败: {e}"

    wanted = _parse_range(temp_range)

    matched = [
        g for g in guides
        if climate_type in g.get("climate", "")
        and _overlaps(_parse_range(g.get("temp_range", "")), wanted)
    ]
    if not matched:
        matched = [g for g in guides if climate_type in g.get("climate", "")]
    if not matched:
        matched = [g for g in guides if _overlaps(_parse_range(g.get("temp_range", "")), wanted)]

    if not matched:
        return "未找到精确匹配的材质指南，请根据常识给出符合大众品牌定位的建议。"

    return json.dumps(matched, ensure_ascii=False, indent=2)