# 🌤️ WeatherOutfitAdvisor (智能天气穿搭推荐引擎)

> **“不被风格定义，只让你在任何天气下都能穿着合适。”**

本项目是一个基于大语言模型（LLM）与检索增强生成（RAG）的智能穿搭推荐引擎。项目旨在解决用户在看天穿衣、多场景切换时的决策痛点，并通过结构化知识库，提供符合 **韩系 Clean Fit 风格**、适配 **真实消费预算**（对标国内大众品牌）的个性化穿搭方案。

## 📸 界面预览 (UI Preview)

<img width="1037" height="621" alt="屏幕截图 2026-10-22 225957" src="https://github.com/user-attachments/assets/296b5b3f-aa9a-42fc-bdb8-7816d8f5788b" />

## ✨ 核心特性 (Features)

* **🌦️ 实时天气感知**：接入和风天气 API，精准提取目标城市的气温、湿度、紫外线及降水概率，动态应对日夜温差。
* **🎨 韩系 Clean Fit 风格约束**：通过强 Prompt 约束与风格检索，拒绝千篇一律的推荐。主打低饱和度（莫兰迪色系）与修身版型（微阔、落肩），提升大众单品的穿搭质感。
* **💰 多档预算与国货品牌对标**：拒绝“虚假高档”。引入品牌梯队 RAG（如学生党-鹿岛/以纯，上班族-优衣库/TOPTEN10），提供单品真实价格与套装折扣计算，实现精准导购。
* **🧠 结构化 RAG 检索架构**：自建结构化知识库 `data/knowledge_base.json`（36 条，含 `doc_id` 与 metadata）与风格库 `style_guide.json`，Agent 根据天气和用户需求，自动调用并过滤匹配的材质与品牌。
* **⚖️ 基于规则的二元校验**：借鉴 CheckEval 思想，用二元 checklist 从温度合理性、分层完整性、材质具体性、场景贴合、特殊提醒、配色建议六个维度评审输出质量（早期人工评审已归档到 `archive/legacy_manual_eval/validation_report.md`；自动化评估在路线图 P2 阶段完成）。

## 🛠️ 技术栈 (Tech Stack)

* **开发语言**：Python 3.11
* **Agent 框架**：LangChain 1.4.4 (基于 LangGraph) + ReAct 模式
* **大语言模型**：DeepSeek V4.1 Flash (通过 OpenAI 兼容接口接入)
* **外部数据**：和风天气 API
* **Web 前端**：Gradio (支持快速交互与 Markdown 渲染)
* **环境管理**：Conda

## 🚀 快速开始 (Quick Start)

### 1. 克隆项目与安装依赖
```bash
git clone https://github.com/jaemren0819/weather-outfit-advisor.git
cd weather-outfit-advisor
conda create -n weather-outfit python=3.11
conda activate weather-outfit
pip install -r requirements.txt
```

> `requirements_full.txt` 是开发环境的完整导出，仅作复现参考；日常安装用 `requirements.txt` 即可。

### 2. 配置密钥

```bash
cp .env.example .env
```

然后填写 `.env` 中的三个变量：

| 变量 | 说明 |
| --- | --- |
| `DEEPSEEK_API_KEY` | DeepSeek 开放平台 API Key |
| `QWEATHER_KEY` | 和风天气 API Key |
| `QWEATHER_HOST` | 和风天气 API Host（开发者版默认 `https://devapi.qweather.com`） |

### 3. 启动界面

```bash
python app/gradio_app.py
```

浏览器打开 <http://127.0.0.1:7860> 即可使用。

## 🗺️ 路线图

后续阶段划分与任务清单见 [ROADMAP.md](ROADMAP.md)。

## 📌 当前状态

- **检索层已实现（P1）**：`src/rag/` 提供混合检索 —— 元数据硬过滤 + BM25 + 向量召回 + RRF 融合，入口是 `tools.search_outfit_knowledge`。
- 知识库 `data/knowledge_base.json` 共 36 条（30 条材质方案 + 6 条场景建议），每条带 `doc_id` 与结构化 metadata；输出可追溯到具体条目。
- 向量模型 `BAAI/bge-small-zh-v1.5` 不可用时会自动降级为 BM25-only，不影响跑通。
- 评估：早期人工评审（5 条用例）已归档到 `archive/legacy_manual_eval/`；P2 的用例生成器已就绪（`eval/gen_cases.py` → `eval/eval_cases.json`，152 条，自动生成、零人工标注），检索指标与四组基线对比待补。
