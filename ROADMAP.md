# ROADMAP · WeatherOutfitAdvisor

> 定位：把当前「工具调用 demo」升级为「可评估、可溯源的垂域 RAG 系统」，
> 作为暨南大学 085410 人工智能专硕复试的项目支撑材料。
>
> 硬边界：**2027 年 4 月起项目冻结**，全力初试。项目不得挤占 408 / 数学二的复习时间。

---

## 0. 现状快照（2026-12-20 核对）

### 已具备

| 模块 | 文件 | 状态 |
| --- | --- | --- |
| 天气接入 | `src/weather/client.py`、`models.py` | 和风 geo 定位 + 3d 预报，可用 |
| Agent | `src/agent/outfit_agent.py` | `create_agent` + 3 个 `@tool`，ReAct 循环跑通 |
| 知识库 | `data/material_guide.json`、`style_guide.json` | 材质库 1 条；风格库 1 份约束文本 |
| 前端 | `app/gradio_app.py` | Gradio 5 参数，Markdown 输出 |
| 人工评测 | `notebooks/02_validation_test.ipynb`、`data/validation_outputs.json`、`docs/validation_report.md` | 5 条用例，原始输出已存档 |
| 理论输入 | `检索增强生成的自动评估.pdf` | RAGAS（EACL 2024 Demo）已读 |

### 尚缺（按严重度排序）

| 缺口 | 具体表现 | 后果 |
| --- | --- | --- |
| 检索层为空 | `src/rag/` 仅 `__init__.py`；无 embedding、无向量库、无 top-k | 项目不构成 RAG |
| 知识库过小 | `material_guide.json` 仅「南方湿热」1 条，`profiles` 仅「男」 | 选「女」或选其他预算档必然降级为裸 LLM |
| 死参数 | `query_material_guide(climate_type, temp_range)` 中 `temp_range` 从未参与筛选 | 演示被翻到即为硬伤 |
| 死配置 | `WEATHER_CACHE_TTL`、`EMBEDDING_MODEL`、`prompt.py` 均定义了但未接入 | 代码冗余，易被追问 |
| 评估不可信 | 5 条用例、6 维度全过 30/30；无基线、无负向项、无自动化脚本 | 全过率 100% 等于没有区分度 |
| 复现断链 | README 要求 `pip install -r requirements.txt`，仓库只有 `requirements_full.txt` | 他人 clone 无法运行 |
| 无可溯源 | 输出建议不标注取自知识库哪一条 | 无法证明不是模型编的 |
| 无测试 | 无 pytest、无日志、无 `.env.example` | 工程规范扣分 |

---

## P0 · 清障（2026-12-20 → 12-31，约 10 天，每天 1–2 小时）

目标：让别人 clone 下来能一次跑通；清掉会被追问的硬伤。

- [x] 生成精简版 `requirements.txt`（9 个直接依赖），`requirements_full.txt` 保留作完整环境参考
- [x] 补 `.env.example`（占位符，不含真实 Key），确认 `.gitignore` 已排除 `.env`
- [x] 修 `src/agent/tools.py` 的相对路径：改用 `pathlib.Path(__file__).resolve().parents[2] / "data"`，不再依赖 `os.chdir`
- [x] 处理 `temp_range` 死参数：真正参与温度区间筛选（气候匹配 + 温度区间相交 → 逐级回退）
- [x] `src/agent/prompt.py` 收编为 `build_system_prompt(gender, budget)`，`outfit_agent.py` 改为 import，消除死代码
- [x] `WEATHER_CACHE_TTL` 落地：`WeatherClient` 增加按 (城市, 日期) 的内存 TTL 缓存
- [x] 核实 `DEEPSEEK_MODEL = "deepseek-flash"`：调用 `/v1/models` 返回 `['deepseek-flash', 'deepseek-v4-pro']`，确认有效
- [x] 修正 README：Quick Start 补 `.env` 配置步骤与启动命令；把「自动化脚本校验预算约束」改为如实描述的人工 checklist 评审；新增「当前状态」诚实说明

**验收**：干净环境 `git clone` → `conda create` → `pip install -r requirements.txt` → `python app/gradio_app.py` 一次成功。
（本地已用 stub 验证：工具调用、system prompt 组装、天气缓存命中均正常。）

---

## P1 · 真 RAG（2027-01-05 → 02-10，约 5 周，寒假主战场）

目标：把「子串匹配」换成「结构化过滤 + 语义召回」的混合检索。

- [ ] **知识库重构**：由扁平 JSON 转为「条目级文档」，每条含 `doc_id` + `metadata`
  - metadata 字段：`climate`、`temp_min`、`temp_max`、`gender`、`budget_tier`、`layer`、`brand`、`price_low`、`price_high`
- [ ] **语料扩充**（纯数据活，决定系统可用性）
  - 5 气候带（南方湿热 / 南方湿冷 / 北方干冷 / 北方干燥 / 热带）× 2 性别 × 3 预算档 ≈ 30 条
  - 风格规则 8–10 条、场景修饰（通勤 / 约会 / 运动 / 旅游 / 海边 / 日常）6 条
  - 合计约 50 个 doc
- [ ] **切分策略**：条目本就短，不做暴力切分；把结构化字段拼成一段自然语言作为 embedding 输入，原 JSON 作 payload 保留
- [ ] **Embedding + 向量库**：`BAAI/bge-small-zh-v1.5`（config 已写）+ FAISS（本地轻量，简历上比 Chroma 好解释）
- [ ] **检索接口**：统一 `Retriever.retrieve(query, filters, top_k)`
  - query 构造：城市 + 温度 + 场景 + 性别 + 预算 拼接
  - 先按 metadata 硬过滤（气候带 / 性别 / 预算档），再语义召回 top-k
- [ ] **混合检索**：BM25（jieba 分词）+ 向量，RRF 融合；可选 `bge-reranker-base` 重排
- [ ] **接入 Agent**：用 retriever 替换 `tools.py` 中的子串匹配，保留 `@tool` 形态
- [ ] **依据注入**：top-k 结果以带 `doc_id` 的结构块写入 prompt，要求模型输出时引用

**验收**
- 输入「广州 28℃ 女 学生党 通勤」→ 召回南方湿热 + 女 + 平价档，且不召回北方干冷
- 同一 query 连续 3 次，top-3 doc_id 稳定
- 检索耗时 < 300ms（本地）

---

## P2 · 评估体系（2027-02-11 → 03-10，约 4 周）

目标：把「30/30 全过」换成能证明方案优劣的对比实验。**这是复试最值钱的部分。**

- [ ] **用例集扩容**：40–60 条，按 5 气候 × 6 场景 × 3 预算 × 2 性别抽样
  - 每条标注：gold 证据 `doc_id`、应含要素、**禁止要素**（超预算品牌 / 与温度矛盾的单品 / 不存在的品牌）
- [ ] **检索层指标**：Recall@K、MRR、Precision@K（有 gold doc_id 即可计算）
- [ ] **生成层指标**（借鉴 RAGAS，不依赖人工标注真值）
  - Faithfulness：答案能否被检索内容支撑
  - Answer Relevance：答案是否回应了问题
  - Context Precision / Recall：召回内容是否相关且充分
- [ ] **硬约束指标**（比 RAGAS 更贴合本项目）
  - 预算越界率：推荐品牌价格超出档位的比例
  - 虚构率：出现知识库外品牌 / 无法核实价格的比例
  - 温度矛盾率：与气温区间明显冲突的建议比例
- [ ] **自建二元 checklist**：保留 CheckEval 思路，但必须加负向项，否则仍会全过
- [ ] **基线消融（四组）**
  - A：纯 LLM，无工具
  - B：关键词匹配（当前版本，代码留档到 `archive/`）
  - C：纯向量检索
  - D：混合检索 + rerank
- [ ] **人工对照**：自己 + 2–3 位同学对 30 条双盲打分，计算一致率（Cohen's κ 或简单百分比）
- [ ] **产出**：`eval/` 目录（脚本 + 用例 + 结果 json）、`eval/report.md`、`eval/bad_cases.md`

**验收**
- 四组基线在同一批用例上产出可比较的数字表
- 至少指出 3 类系统性失败模式（例：检索漏召回 / 预算约束漂移 / 价格编造）
- 报告开头能直接给出一句结论型摘要（哪个方案在哪个指标上赢多少）

---

## P3 · 可信与工程化（2027-03-11 → 04-10，约 4 周）

目标：让系统「说得清、查得到、跑得稳」。

- [ ] **引用溯源**：输出每条建议携带 `[doc_id]`，前端渲染来源卡片
- [ ] **价格真实性抽查**：抽 20 个品牌单品人工核价，报准确率
- [ ] **容错与降级**：天气 API 失败走缓存兜底；检索为空给明确 fallback 而非裸答；超时重试
- [ ] **调用日志**：每次请求记录 query / filters / top-k docs / 最终答案（jsonl），便于复盘与举证
- [ ] **单测**：pytest 覆盖 retriever、metadata filter、预算解析，各 3–5 个 case
- [ ] **一键运行**：`run.sh` / `run.bat` 或 Dockerfile

**验收**：`pytest` 全绿；断网时前端不白屏且给出可读降级提示；日志能还原任意一次历史回答的检索依据。

---

## 冻结期 → 复试期

| 时间 | 动作 |
| --- | --- |
| 2027-04-11 → 2027-12 | 项目冻结，只保留每周 1 次提交维护；全力初试（408 为主） |
| 2027-12 下旬 | 初试结束 |
| 2028-01 → 02 | 项目复活：补 README、架构图、指标表；整备复试材料 |
| 2028-02 | 视情况礼貌联系导师（附项目链接与一页纸说明） |
| 2028-03 | 复试 |

### 复试材料清单（届时补齐）

- [ ] README 重写：能力现状、架构图、指标对比表、局限、复现步骤
- [ ] 一页纸项目说明（中 / 英各一版）
- [ ] 5 分钟演示脚本 + 录屏
- [ ] 高频追问答案卡（见下）
- [ ] 从「穿搭」抽象到「垂域知识问答」的迁移叙事

### 高频追问答案卡（边做边填）

- 为什么选 bge-small-zh-v1.5？换 large 会怎样？
- 为什么 FAISS 不用 Chroma / Milvus？
- chunk 粒度为什么这么定？重叠多少？
- top-k 取几？怎么定的？
- RRF 的 k 参数取多少？为什么？
- Faithfulness 具体怎么算？和人工判断差多少？
- 你这个场景天然有多个正确答案，评估怎么处理？
- 如果知识库涨到 10 万条，哪里会先崩？

---

## 风险与边界

1. **项目不能吃掉复习**：每周固定投入上限 12 小时，超出即停。408 是决定能否进复试的门槛，项目只决定进复试后好不好看。
2. **不要为了指标好看改评测**：用例和 rubric 一旦定稿，先冻结再跑，改了就失去证据价值。
3. **不要留下无法解释的代码**：凡是被追问到讲不清的部分，宁可删掉也不留。
4. **表述要诚实**：README 与实际能力必须一致；「正在做」和「已完成」分开写。
