from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from ..config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from .prompt import build_system_prompt
from .tools import query_style_guide, query_weather, search_outfit_knowledge


def get_outfit_advice(city: str, date: str = "today", scene: str = "日常", gender: str = "不限", budget: str = "上班族/大众品质") -> str:
    llm = ChatOpenAI(
        model=DEEPSEEK_MODEL,
        api_key=DEEPSEEK_API_KEY,
        base_url=DEEPSEEK_BASE_URL,
        temperature=0.7,
    )

    agent = create_agent(
        model=llm,
        tools=[query_weather, search_outfit_knowledge, query_style_guide],
        system_prompt=build_system_prompt(gender=gender, budget=budget),
    )

    user_msg = f"我在{city}，{date}，场景是{scene}。我的性别是{gender}，预算偏好是【{budget}】。请给穿搭建议。"

    result = agent.invoke({
        "messages": [{"role": "user", "content": user_msg}]
    })

    return result["messages"][-1].content