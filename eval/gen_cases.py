# -*- coding: utf-8 -*-
"""
eval/gen_cases.py —— P2 评估用例生成器（模板驱动，零人工标注）

核心思路
--------
用例不是手写的，而是从 data/knowledge_base.json 每条 doc 的 metadata「反推」：
    条件 (climate, gender, budget_tier) 就是题目，这条 doc 的 doc_id 就是标准答案 gold。

四类用例
--------
triple : 三个条件都给         -> gold 是 1 条 doc         30 条 × 3 档难度 = 90
pair   : 只给气候 + 性别        -> gold 是 3 条 doc 的集合    10 组 × 2 问法  = 20
scene  : 场景类问题            -> gold 是 1 条 scene doc     6 场景 × 2 问法 = 12
detail : 问品牌 / 价位          -> gold 是 1 条 doc           30 条 × 1       = 30
                                                          合计 152 条

难度档（triple / scene 有梯度）
------------------------------
easy   : 条件用「标签原词」（南方湿热 / 女生 / 学生党），BM25 关键词就能命中
medium : 条件换成口语描述（又闷又热 / 预算不多），要语义检索才接得住
hard   : 口语描述 + 一句干扰项（提到了另一个气候），考过滤通道能不能压住文本干扰

用法
----
    python eval/gen_cases.py                 # 生成 eval/eval_cases.json 并打印统计
    python eval/gen_cases.py --seed 7        # 换随机种子（默认 42，保证可复现）

输出字段（eval/eval_cases.json 里每条）
--------------------------------------
    case_id       c0001 起
    type          triple | pair | scene | detail
    difficulty    easy | medium | hard
    query         给检索器 / Agent 的问题文本
    filters       喂给 retriever.retrieve(..., filters=filters)
    gold_doc_ids  标准答案 doc_id 列表（单条或集合）
    note          备注（hard 用例记录干扰气候是哪一个）
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

# ---------------------------------------------------------------- 路径
ROOT = Path(__file__).resolve().parents[1]
KB_PATH = ROOT / "data" / "knowledge_base.json"
OUT_PATH = ROOT / "eval" / "eval_cases.json"
DEFAULT_SEED = 42

# ---------------------------------------------------------------- 词表
# 结构：标签原值 -> {direct: [标签原词], colloquial: [口语说法...]}
# 改词表只改这里，不用动下面的生成逻辑。

CLIMATE_POOL = {
    "南方湿热": {
        "direct": ["南方湿热"],
        "colloquial": [
            "在广州这种又闷又热的天气里",
            "回南天过后天天三十多度、黏糊糊的",
            "南方夏天又热又潮",
        ],
    },
    "南方湿冷": {
        "direct": ["南方湿冷"],
        "colloquial": [
            "南方冬天没暖气、阴冷潮湿的日子",
            "江浙一带这种湿冷入骨的天气",
            "又阴又冷还一直下雨的冬天",
        ],
    },
    "北方干冷": {
        "direct": ["北方干冷"],
        "colloquial": [
            "东北零下十几度、风刮得脸疼的天气",
            "北方冬天室外干冷、屋里暖气很足",
            "北京一月那种干冷的天",
        ],
    },
    "北方干燥": {
        "direct": ["北方干燥"],
        "colloquial": [
            "北京春秋天那种又干又晒的天气",
            "北方十月风大又干燥",
            "西北这种常年干燥的天气",
        ],
    },
    "热带": {
        "direct": ["热带"],
        "colloquial": [
            "三亚这种一年到头都是夏天的地方",
            "去东南亚海岛玩、天天三十多度",
            "海南那种全年高温的地方",
        ],
    },
}

GENDER_POOL = {
    "男": {"direct": ["男生"], "colloquial": ["男生", "男孩子", "哥们"]},
    "女": {"direct": ["女生"], "colloquial": ["女生", "女孩子", "妹子"]},
}

BUDGET_POOL = {
    "学生党/极致性价比": {
        "direct": ["学生党"],
        "colloquial": ["预算不多", "手头紧、性价比优先", "穷学生一个"],
    },
    "上班族/大众品质": {
        "direct": ["上班族"],
        "colloquial": ["刚工作不久、想要质感好一点的", "已经工作的人、预算中等", "普通打工人"],
    },
    "轻户外/功能性": {
        "direct": ["轻户外"],
        "colloquial": ["经常周末徒步露营、看重功能性", "要户外性能强一点的", "平时爱往山里跑"],
    },
}

SCENE_POOL = {
    "通勤": {"direct": ["通勤"], "colloquial": ["每天上下班", "早高峰挤地铁去上班"]},
    "约会": {"direct": ["约会"], "colloquial": ["周末和喜欢的人出去吃饭看电影", "第一次和对象约会"]},
    "运动": {"direct": ["运动"], "colloquial": ["晚上去夜跑", "周末去健身房练一会儿"]},
    "旅游": {"direct": ["旅游"], "colloquial": ["出去旅游几天", "请年假出去玩一趟"]},
    "海边": {"direct": ["海边"], "colloquial": ["去海边玩水", "到海边度假"]},
    "日常": {"direct": ["日常"], "colloquial": ["平时日常随便穿", "日常生活里出门"]},
}

# ---------------------------------------------------------------- 句式模板
TRIPLE_TPL = {
    "easy": [
        "{climate}，{gender}，{budget}，穿什么材质合适？",
        "{gender}，{climate}，{budget}，推荐什么材质的衣服？",
        "{climate}天气，{gender}，{budget}，应该怎么穿？",
    ],
    "medium": [
        "{climate}，{gender}，{budget}，穿什么材质比较好？",
        "{gender}，最近{climate}，{budget}，衣服应该怎么选？",
        "{climate}，{gender}，{budget}，有什么材质推荐？",
    ],
    "hard": [
        "{climate}，{gender}，{budget}，穿什么材质比较好？{distractor}",
        "{gender}，最近{climate}，{budget}，怎么穿合适？{distractor}",
    ],
}

PAIR_TPL = [
    "{climate}，{gender}，穿什么材质合适？",
    "{gender}，{climate}，推荐一些材质建议？",
]

SCENE_TPL = {
    "easy": ["{scene}穿什么衣服合适？", "「{scene}」的场合穿什么合适？"],
    "medium": ["{scene_coll}，穿什么比较合适？", "{scene_coll}，衣服怎么穿比较好？"],
}

DETAIL_TPL = [
    "{climate}，{gender}，{budget}，推荐哪些品牌？大概什么价位？",
    "{gender}，{climate}，{budget}，有什么品牌和价位可以推荐？",
]

# hard 用例末尾的干扰句：故意提另一个气候，看过滤器能不能压住
DISTRACTOR_TPL = [
    "朋友说{other}那边得穿厚外套，我这边应该不用吧？",
    "网上有人说{other}的穿法也适用，是真的吗？",
    "我查了下{other}的攻略，感觉不太一样，你怎么看？",
]


# ---------------------------------------------------------------- 工具函数
def load_kb(kb_path: Path = KB_PATH) -> list[dict]:
    """读知识库（顶层就是一个 list，36 条 dict）。"""
    return json.loads(Path(kb_path).read_text(encoding="utf-8"))


def _pick(candidates: list[str], seen: set[str], rng: random.Random) -> str:
    """从候选句子里随机挑一条「没出现过」的；全用过就抛错（说明模板不够或数据有问题）。"""
    rng.shuffle(candidates)
    for q in candidates:
        if q not in seen:
            seen.add(q)
            return q
    raise ValueError("候选问法已耗尽：模板/口语说法不够，或数据有重复")


# ---------------------------------------------------------------- 四类用例的生成
def _gen_triple(docs: list[dict], rng: random.Random, seen: set[str]) -> list[dict]:
    """三条件齐 -> 单条 gold。每条 doc 出 easy / medium / hard 三条。"""
    out: list[dict] = []
    for d in docs:
        m = d["metadata"]
        c, g, b = m["climate"], m["gender"], m["budget_tier"]
        filters = {"climate": c, "gender": g, "budget_tier": b}
        base = {"type": "triple", "filters": filters, "gold_doc_ids": [d["doc_id"]]}

        # --- easy：三个标签原词直接进题干
        cand = [
            t.format(climate=CLIMATE_POOL[c]["direct"][0],
                     gender=GENDER_POOL[g]["direct"][0],
                     budget=BUDGET_POOL[b]["direct"][0])
            for t in TRIPLE_TPL["easy"]
        ]
        out.append({**base, "difficulty": "easy", "query": _pick(cand, seen, rng), "note": ""})

        # --- medium：全部换成口语说法（没有标签原词）
        cand = [
            t.format(climate=cp, gender=gp, budget=bp)
            for t in TRIPLE_TPL["medium"]
            for cp in CLIMATE_POOL[c]["colloquial"]
            for gp in GENDER_POOL[g]["colloquial"]
            for bp in BUDGET_POOL[b]["colloquial"]
        ]
        out.append({**base, "difficulty": "medium", "query": _pick(cand, seen, rng), "note": ""})

        # --- hard：口语 + 干扰项（引用另一个气候）
        other = rng.choice([k for k in CLIMATE_POOL if k != c])
        cand = [
            t.format(climate=cp, gender=gp, budget=bp, distractor=dist)
            for cp in CLIMATE_POOL[c]["colloquial"]
            for gp in GENDER_POOL[g]["colloquial"]
            for bp in BUDGET_POOL[b]["colloquial"]
            for t in TRIPLE_TPL["hard"]
            for dist in [rng.choice(DISTRACTOR_TPL).format(other=CLIMATE_POOL[other]["direct"][0])]
        ]
        out.append({
            **base,
            "difficulty": "hard",
            "query": _pick(cand, seen, rng),
            "note": f"干扰气候={other}",
        })
    return out


def _gen_pair(docs: list[dict], rng: random.Random, seen: set[str]) -> list[dict]:
    """只给气候 + 性别（不提预算）-> gold 是该组合下 3 条 doc 的集合。"""
    out: list[dict] = []
    combos = sorted({(d["metadata"]["climate"], d["metadata"]["gender"]) for d in docs})
    for c, g in combos:
        gold = sorted(d["doc_id"] for d in docs
                      if d["metadata"]["climate"] == c and d["metadata"]["gender"] == g)
        for t in PAIR_TPL:  # 每个组合 2 条
            cand = [
                tt.format(climate=cp, gender=gp)
                for cp in CLIMATE_POOL[c]["colloquial"]
                for gp in GENDER_POOL[g]["colloquial"]
                for tt in [t]
            ]
            out.append({
                "type": "pair",
                "difficulty": "medium",
                "query": _pick(cand, seen, rng),
                "filters": {"climate": c, "gender": g},
                "gold_doc_ids": gold,
                "note": "缺 budget 条件，gold 为 3 条集合",
            })
    return out


def _gen_scene(scene_docs: list[dict], rng: random.Random, seen: set[str]) -> list[dict]:
    """场景类：一条 scene doc 出一 easy 一 medium。"""
    out: list[dict] = []
    for d in scene_docs:
        s = d["metadata"]["scene"]
        base = {"type": "scene", "filters": {"scene": s}, "gold_doc_ids": [d["doc_id"]]}

        cand = [t.format(scene=s) for t in SCENE_TPL["easy"]]
        out.append({**base, "difficulty": "easy", "query": _pick(cand, seen, rng), "note": ""})

        cand = [t.format(scene_coll=p) for t in SCENE_TPL["medium"] for p in SCENE_POOL[s]["colloquial"]]
        out.append({**base, "difficulty": "medium", "query": _pick(cand, seen, rng), "note": ""})
    return out


def _gen_detail(docs: list[dict], rng: random.Random, seen: set[str]) -> list[dict]:
    """细节题：问品牌 / 价位（答案只存在于 doc 里，模型背不出来）。"""
    out: list[dict] = []
    for d in docs:
        m = d["metadata"]
        c, g, b = m["climate"], m["gender"], m["budget_tier"]
        cand = [
            t.format(climate=CLIMATE_POOL[c]["direct"][0],
                     gender=GENDER_POOL[g]["direct"][0],
                     budget=BUDGET_POOL[b]["direct"][0])
            for t in DETAIL_TPL
        ]
        out.append({
            "type": "detail",
            "difficulty": "medium",
            "query": _pick(cand, seen, rng),
            "filters": {"climate": c, "gender": g, "budget_tier": b},
            "gold_doc_ids": [d["doc_id"]],
            "note": "问品牌/价位，考 doc 独有信息",
        })
    return out


# ---------------------------------------------------------------- 主入口
def generate(seed: int = DEFAULT_SEED, kb_path: Path = KB_PATH) -> list[dict]:
    """生成全部用例，返回 list[dict]（每条带 case_id）。"""
    docs = load_kb(kb_path)
    material_docs = [d for d in docs if d.get("doc_type") == "material"]
    scene_docs = [d for d in docs if d.get("doc_type") == "scene"]

    rng = random.Random(seed)
    seen: set[str] = set()

    cases: list[dict] = []
    cases += _gen_triple(material_docs, rng, seen)
    cases += _gen_pair(material_docs, rng, seen)
    cases += _gen_scene(scene_docs, rng, seen)
    cases += _gen_detail(material_docs, rng, seen)

    for i, c in enumerate(cases, start=1):
        c["case_id"] = f"c{i:04d}"

    return cases


def sanity_check(cases: list[dict], docs: list[dict]) -> list[str]:
    """自检：返回问题列表，空列表 = 全部通过。"""
    problems: list[str] = []
    ids = {d["doc_id"] for d in docs}

    # 1) case_id 唯一 / 2) query 不重复
    cid = Counter(c["case_id"] for c in cases)
    for k, v in cid.items():
        if v > 1:
            problems.append(f"case_id 重复: {k}")
    q = Counter(c["query"] for c in cases)
    for k, v in q.items():
        if v > 1:
            problems.append(f"query 重复({v}次): {k}")

    # 3) gold 必须都在知识库里
    for c in cases:
        for g in c["gold_doc_ids"]:
            if g not in ids:
                problems.append(f"{c['case_id']} 的 gold 不在知识库: {g}")

    # 4) 知识库每条 doc 都至少被一条用例覆盖
    covered = {g for c in cases for g in c["gold_doc_ids"]}
    for d in docs:
        if d["doc_id"] not in covered:
            problems.append(f"doc 未被任何用例覆盖: {d['doc_id']}")

    # 5) 必备字段
    for c in cases:
        for k in ("case_id", "type", "difficulty", "query", "filters", "gold_doc_ids"):
            if k not in c:
                problems.append(f"{c.get('case_id', '?')} 缺字段: {k}")

    return problems


def summarize(cases: list[dict]) -> str:
    """一行行打印统计：类型 × 难度。"""
    lines = [f"总用例数: {len(cases)}"]
    by_type = Counter(c["type"] for c in cases)
    by_diff = Counter(c["difficulty"] for c in cases)
    by_pair = Counter((c["type"], c["difficulty"]) for c in cases)
    lines.append("按类型: " + ", ".join(f"{k}={v}" for k, v in by_type.items()))
    lines.append("按难度: " + ", ".join(f"{k}={v}" for k, v in by_diff.items()))
    lines.append("类型×难度:")
    for k in sorted(by_pair):
        lines.append(f"  {k[0]:8s} {k[1]:7s} {by_pair[k]}")
    return "\n".join(lines)


def save_cases(cases: list[dict], out_path: Path = OUT_PATH) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def main() -> None:
    # Windows 终端可能默认 GBK，重定向时避免中文乱码
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    ap = argparse.ArgumentParser(description="生成 P2 评估用例")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = ap.parse_args()

    docs = load_kb()
    cases = generate(seed=args.seed)
    print(summarize(cases))

    problems = sanity_check(cases, docs)
    print(f"自检: {'PASS（0 个问题）' if not problems else f'FAIL（{len(problems)} 个问题）'}")
    for p in problems[:20]:
        print("  -", p)

    out = save_cases(cases)
    print(f"已写出: {out}  ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()