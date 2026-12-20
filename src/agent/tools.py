import json
from pathlib import Path

from langchain.tools import tool

from ..weather.client import WeatherClient

# 以文件位置定位数据目录，避免依赖进程当前工作目录（原来用相对路径 "data/..."，换个入口就会失败）
DATA_DIR = Path(__file__).resolve().parents[2] / "data"

weather_client = WeatherClient()


def _load_json(filename: str):
    with open(DATA_DIR / filename, "r", encoding="utf-8") as f:
        return json.load(f)


def _parse_range(text: str):
    """把 '20-30' / '20~30' 解析为 (20.0, 30.0)，解析失败返回 None。"""
    if not text:
        return None
    try:
        low, high = str(text).replace("~", "-").replace("—", "-").split("-", 1)
        return float(low), float(high)
    except (ValueError, AttributeError):
        return None


def _overlaps(a, b) -> bool:
    """两个温度区间是否相交；任一为 None 视为不匹配。"""
    return bool(a) and bool(b) and a[0] <= b[1] and b[0] <= a[1]


@tool
def query_weather(city: str, date: str = "today") -> str:
    """查询指定城市和日期的天气。date 支持 today 或 tomorrow"""
    info = weather_client.get_weather(city, date)
    return info.to_prompt_text()


@tool
def query_material_guide(climate_type: str, temp_range: str) -> str:
    """
    根据气候类型和温度区间查询材质与价格指南。
    参数 climate_type: 例如 '南方湿热', '北方干冷', '昼夜温差大'
    参数 temp_range: 例如 '20-30', '0-10'
    """
    try:
        guides = _load_json("material_guide.json")
    except Exception as e:
        return f"读取材质库失败: {e}"

    wanted = _parse_range(temp_range)

    # 优先：气候匹配 且 温度区间相交
    matched = [
        g for g in guides
        if climate_type in g.get("climate", "")
        and _overlaps(_parse_range(g.get("temp_range", "")), wanted)
    ]
    # 退一步：只要求气候匹配
    if not matched:
        matched = [g for g in guides if climate_type in g.get("climate", "")]
    # 再退一步：只要求温度区间相交
    if not matched:
        matched = [g for g in guides if _overlaps(_parse_range(g.get("temp_range", "")), wanted)]

    if not matched:
        return "未找到精确匹配的材质指南，请根据常识给出符合大众品牌定位的建议。"

    return json.dumps(matched, ensure_ascii=False, indent=2)


@tool
def query_style_guide() -> str:
    """获取应用的核心穿搭风格约束（包括受众、品牌对标和风格铁律）"""
    try:
        style = _load_json("style_guide.json")
        return json.dumps(style, ensure_ascii=False, indent=2)
    except Exception as e:
        return f"读取风格库失败: {e}"
