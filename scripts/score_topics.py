#!/usr/bin/env python3
"""选题打分：按六维加权排序并分层。

用法:
    python3 scripts/score_topics.py topics.json
    python3 scripts/score_topics.py topics.json --md

输入见 references/scoring-rubric.md。输出加权分（1-5）、结论分层、以及命中强制规则的原因。
"""

import argparse
import json
import sys

WEIGHTS = {
    "hook": 0.25,
    "audience": 0.20,
    "novelty": 0.20,
    "feasibility": 0.15,
    "monetize": 0.10,
    "safety": 0.10,
}

TIERS = [
    (4.2, "立刻拍"),
    (3.5, "备选池"),
    (0.0, "弃"),
]

DOWNGRADE = {"立刻拍": "备选池", "备选池": "弃", "弃": "弃"}


def tier_of(score):
    for threshold, name in TIERS:
        if score >= threshold:
            return name
    return "弃"


def evaluate(topic):
    scores = topic.get("scores") or {}
    missing = [k for k in WEIGHTS if k not in scores]
    if missing:
        raise ValueError(f"{topic.get('id', '?')} 缺少维度: {', '.join(missing)}")

    for k, v in scores.items():
        if k in WEIGHTS and not (1 <= float(v) <= 5):
            raise ValueError(f"{topic.get('id', '?')} 的 {k} = {v}，需在 1-5 之间")

    total = sum(float(scores[k]) * w for k, w in WEIGHTS.items())
    tier = tier_of(total)
    notes = []

    if float(scores["safety"]) <= 2:
        tier = "弃"
        notes.append("合规安全 <=2，强制弃")
    elif any(float(scores[k]) == 1 for k in WEIGHTS):
        downgraded = DOWNGRADE[tier]
        if downgraded != tier:
            notes.append(f"有维度为 1 分，由「{tier}」降为「{downgraded}」")
        tier = downgraded

    return {
        "id": topic.get("id", ""),
        "title": topic.get("title", ""),
        "prototype": topic.get("prototype", ""),
        "line": topic.get("line", ""),
        "scores": {k: float(scores[k]) for k in WEIGHTS},
        "total": round(total, 2),
        "tier": tier,
        "notes": "；".join(notes),
    }


def render(rows, batch, as_md_only):
    rows = sorted(rows, key=lambda r: r["total"], reverse=True)
    lines = []
    if not as_md_only:
        lines.append(f"批次: {batch or '(未命名)'}   共 {len(rows)} 条")
        lines.append("")
    lines.append("| # | 编号 | 标题 | 原型 | 加权分 | 结论 | 备注 |")
    lines.append("|---|---|---|---|---|---|---|")
    for i, r in enumerate(rows, 1):
        lines.append(
            f"| {i} | {r['id']} | {r['title']} | {r['prototype']} | "
            f"{r['total']} | {r['tier']} | {r['notes']} |"
        )

    if not as_md_only:
        for tier_name in ("立刻拍", "备选池", "弃"):
            hits = [r for r in rows if r["tier"] == tier_name]
            lines.append("")
            lines.append(f"{tier_name}（{len(hits)} 条）:")
            if not hits:
                lines.append("  - 无")
            for r in hits:
                lines.append(f"  - {r['id']} {r['title']}  {r['total']}")

        prototypes = {r["prototype"] for r in rows if r["prototype"]}
        if len(prototypes) < 2:
            lines.append("")
            lines.append("提醒: 本批只覆盖 1 种内容原型，建议补充其他原型再开拍。")

        stable = [
            r for r in rows
            if r["tier"] != "弃"
            and r["scores"]["audience"] == 5
            and r["scores"]["feasibility"] == 5
        ]
        if not stable:
            lines.append("")
            lines.append("提醒: 没有「稳选题」（人群相关 5 且可拍性 5），整批偏赌，建议补一条。")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="选题六维加权打分")
    parser.add_argument("path", help="选题 JSON 文件路径")
    parser.add_argument("--md", action="store_true", help="只输出 Markdown 表格")
    args = parser.parse_args()

    with open(args.path, encoding="utf-8") as f:
        data = json.load(f)

    topics = data.get("topics") or data.get("candidates") or []
    if not topics:
        print("JSON 中没有 topics 数组", file=sys.stderr)
        return 1

    try:
        rows = [evaluate(t) for t in topics]
    except ValueError as exc:
        print(f"输入错误: {exc}", file=sys.stderr)
        return 1

    print(render(rows, data.get("batch"), args.md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
