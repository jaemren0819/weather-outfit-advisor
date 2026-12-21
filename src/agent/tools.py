import json
from pathlib import Path

from langchain.tools import tool

from ..config import RAG_TOP_K
from ..weather.client import WeatherClient

# 以文件位置定位数据目录，避免依赖进程当前工作目录
DATA_DIR = Path(__file__).resolve().parents[2] / "data"

weather_client = WeatherClient()


def _load_json(filename: str):
    with open(DATA_DIR / filename, "r", encoding="utf-8") as f:
        return json.load(f)


@tool
def query_weather(city: str, date: str = "today") -> str:
    """查询指定城市和日期的天气。date 支持 today 或 tomorrow"""
    info = weather_client.get_weather(city, date)
    return info.to_prompt_text()


@tool
def search_outfit_knowledge(query: str, climate: str = "", gender: str = "", budget: str = "") -> str:
    """从穿搭知识库中检索最相关的条目（材质方案 / 场景建议），返回带 doc_id 的内容。

    参数：
      query: 自然语言检索描述，例如 "广州 30℃ 湿度高 通勤 透气"
      climate: 气候类型，可选 '南方湿热' / '南方湿冷' / '北方干冷' / '北方干燥' / '热带'，不确定就留空
      gender: '男' 或 '女'，不确定就留空
      budget: '学生党/极致性价比' 或 '上班族/大众品质' 或 '轻户外/功能性'，不确定就留空
    """
    try:
        from ..rag import get_retriever

        retriever = get_retriever()
        hits = retriever.retrieve(
            query,
            filters={"climate": climate, "gender": gender, "budget_tier": budget},
            top_k=RAG_TOP_K,
        )
    except Exception as e:
        return f"知识库检索失败: {type(e).__name__}: {e}"

    if not hits:
        return "知识库中没有匹配到条目，请根据常识给出符合大众品牌定位的建议。"

    lines = []
    for h in hits:
        lines.append(f"[{h.doc.doc_id}] {h.doc.title}\n{h.doc.content}")
    return "\n\n".join(lines)


@tool
def query_style_guide() -> str:
    """获取应用的核心穿搭风格约束（包括受众、品牌对标和风格铁律）"""
    try:
        style = _load_json("style_guide.json")
        return json.dumps(style, ensure_ascii=False, indent=2)
    except Exception as e:
        return f"读取风格库失败: {e}"
