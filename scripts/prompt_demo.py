"""AI 协同复现用对照实验 —— 不属于产品功能，只为录屏取证。

为什么不直接在页面里加个开关：
产品里删掉一条约束再恢复，演示的是一个**不存在**的分支；
用独立脚本跑同一段 Prompt 的变体，才是真实可复现、别人也能跑一遍的过程。

两组对照，分别对应「上下文怎么给」和「Prmopt 怎么锁」：

  实验一 · 上下文：喂不喂「这道题该答到哪几点」
      不喂 → 模型只能泛泛判「答得不够完整」
      喂了 → 精确打在漏掉的那一点上

  实验二 · 格式：写不写「2 条、每条 ≤40 字、用 1. 2. 编号」
      不写 → 输出一大段，几个问题揉在一起，没法用
      写了 → 正好两条短问句

同一份学生作答、同一个模型、同一个 temperature，只改一处。

用法：
    .venv\\Scripts\\python.exe scripts\\prompt_demo.py        # 跑两组
    .venv\\Scripts\\python.exe scripts\\prompt_demo.py 1      # 只跑实验一
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.ai_client import chat_stream, load_config  # noqa: E402

# 产品里真正在跑的版本（prompts/预演台-追问.md 全文）
BASE = """你是答辩现场的评委，正在听这名学生回答你提的问题。

规则：
1. 只针对他回答里空泛、前后不一致、没交代清楚的地方追问
2. 输出 2 条追问，每条不超过 40 字，用「1. 」「2. 」开头
3. 如果他确实答得完整，只输出四个字：暂无可追问
4. 不评价他答得好不好。评委不打分，只继续问
5. 不要复述他的答案，不要给建议"""

# 变体：去掉第 2 条（条数与字数）
NO_FORMAT = """你是答辩现场的评委，正在听这名学生回答你提的问题。

规则：
1. 只针对他回答里空泛、前后不一致、没交代清楚的地方追问
2. 如果他确实答得完整，只输出四个字：暂无可追问
3. 不评价他答得好不好。评委不打分，只继续问
4. 不要复述他的答案，不要给建议"""

QUESTION = "你的数据从哪来的，为什么可信？"
POINTS = "数据来源与版本 / 覆盖范围 / 不适用的场景"
ANSWER = (
    "数据来自 UCI 的 Greenhouse Environment Dataset 2019 版（编号 908），"
    "官网可下载，字段定义见 readme。覆盖温度、湿度、光照三类传感器，15 分钟采样，共 4 个月。"
    "本文只用温湿度，控制类信号不在本文范围。光照通道缺失率 12%，"
    "剔除了单日缺失超过 30% 的时段，剔除比例 8%，列在表 3-2；"
    "所以结论不适用于光照相关分析。"
)


def msg(with_points: bool) -> str:
    if with_points:
        return f"我问的问题：{QUESTION}\n我原本期待他答到这几点：{POINTS}\n他的回答：{ANSWER}"
    return f"我问的问题：{QUESTION}\n他的回答：{ANSWER}"


def run(tag: str, system: str, user: str) -> str:
    cfg = load_config()
    print(f"\n{'-' * 62}\n【{tag}】\n{'-' * 62}")
    out: list[str] = []
    for chunk in chat_stream(cfg, system, user, max_tokens=400, temperature=0.4):
        print(chunk, end="", flush=True)
        out.append(chunk)
        time.sleep(0.04)  # 录屏时让字一个个出来，和产品里的观感一致
    print()
    return "".join(out)


def main() -> int:
    which = sys.argv[1] if len(sys.argv) > 1 else "12"
    cfg = load_config()
    print(f"模型：{cfg.model}　密钥来源：{cfg.source}")
    if not cfg.configured:
        print("密钥未配置，先配 .env 再跑。")
        return 1
    print(f"\n学生这次的作答（同一份，两个实验都用它）：\n  {ANSWER}")

    if "1" in which:
        print("\n\n实验一 · 只改上下文：喂不喂「该答到哪几点」")
        run("不喂要点 —— 模型不知道这道题的标准在哪", BASE, msg(with_points=False))
        run("喂了要点 —— 它知道该盯哪三点", BASE, msg(with_points=True))

    if "2" in which:
        print("\n\n实验二 · 只改格式约束：写不写「2 条 / ≤40 字 / 用 1. 2. 编号」")
        run("不写格式 —— 输出一大段", NO_FORMAT, msg(with_points=True))
        run("写了格式 —— 正好两条短问句", BASE, msg(with_points=True))

    print("\n两处都不是玄学：给什么上下文、锁什么形状，写清楚了才可控。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
