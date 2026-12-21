import os
from dotenv import load_dotenv

load_dotenv()

# DeepSeek
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"
DEEPSEEK_MODEL = "deepseek-flash"

# 和风天气
QWEATHER_KEY = os.getenv("QWEATHER_KEY")
QWEATHER_HOST = os.getenv("QWEATHER_HOST", "https://devapi.qweather.com")

# Embedding
EMBEDDING_MODEL = "BAAI/bge-small-zh-v1.5"

# 缓存
WEATHER_CACHE_TTL = 1800

# RAG 检索
RAG_TOP_K = 5      # 默认召回条数
RAG_RRF_K = 60     # RRF 融合的平滑常数，取常见默认值 60