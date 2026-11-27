"""从 5 个结果 CSV 生成前后对比表。

每个版本跟自己的基线比差值（v3/v4/v5 都跟 v2 比），
输出到 eval/对比_脚本版.md。

运行：
    python rag/compare.py
"""

from common import ROOT
from metrics import compute

QUESTIONS = ROOT / "data" / "eval_questions.csv"
OUT = ROOT / "eval" / "对比_脚本版.md"

# 每个版本：标签、结果文件、跟谁比（None 表示它是基线）。
# v5 用第一次的结果；第二次只作为稳定性说明，不单独占一行。
RUNS = [
    {"label": "v1", "path": ROOT / "data" / "eval_results.csv", "base": None},
    {"label": "v2", "path": ROOT / "data" / "eval_results_300_500.csv", "base": "v1"},
    {"label": "v3", "path": ROOT / "data" / "eval_results_no_refusal.csv", "base": "v2"},
    {"label": "v4", "path": ROOT / "data" / "eval_results_rewrite.csv", "base": "v2"},
    {"label": "v5", "path": ROOT / "data" / "eval_results_rewrite_mine.csv", "base": "v2"},
]


def collect(runs):
    """返回 {标签: stats}；stats 就是 metrics.compute() 的返回值。"""
    result = {}
    for r in runs:
        result[r["label"]] = compute(QUESTIONS, r["path"])
    return result

def delta(stats, base):
    """返回这个版本相对 base 的差值。"""
    deltas = {}
    deltas['correct'] = stats['correct'] - base['correct']
    deltas['retrieval'] = stats['retrieval_hit'] - base['retrieval_hit']
    deltas['citation'] = stats['citation_ok'] - base['citation_ok']
    deltas['false_refusal'] = stats['false_refusal'] - base['false_refusal']
    deltas['seconds'] = stats['avg_seconds'] - base['avg_seconds']
    deltas['cost'] = stats['avg_cost'] - base['avg_cost']
    return deltas


def to_markdown(all_stats, deltas):
    """拼出两张 Markdown 表：先绝对结果，再相对基线的差值。"""

    # 整数差的小工具：0 显示成 "0"，其余带正负号（"+1" / "-2"）。
    def fmt(v):
        return f"{v:+d}" if v else "0"

    lines = []

    # ---- 第一张表：绝对结果 ----
    # 表头 7 列，分隔行也必须是 7 段，否则 Markdown 渲染会错位。
    lines.append("| 版本 | 答对 | 检索 | 引用 | 误拒 | 平均耗时 | 单次成本 |")
    lines.append("|---|---|---|---|---|---|---|")

    for run in RUNS:                  # RUNS 本身按 v1→v5 排列，表格顺序天然正确
        label = run["label"]
        s = all_stats[label]          # 用标签当钥匙取出这个版本的 stats 字典
        lines.append(
            # 答对的分母是 total（30），其余三项的分母是 answerable（25）
            f"| {label} | {s['correct']} / {s['total']}"
            f" | {s['retrieval_hit']} / {s['answerable']}"
            f" | {s['citation_ok']} / {s['answerable']}"
            f" | {s['false_refusal']} / {s['answerable']}"
            # 绝对表不带正负号；耗时 2 位小数、成本 6 位小数
            f" | {s['avg_seconds']:.2f} 秒 | {s['avg_cost']:.6f} 元 |"
        )

    lines.append("")                  # 两张表之间空一行，否则会粘成一张表

    # ---- 第二张表：相对基线的差值 ----
    lines.append("| 对比 | 答对差 | 检索差 | 引用差 | 误拒差 | 耗时差 | 成本差 |")
    lines.append("|---|---|---|---|---|---|---|")

    for run in RUNS:
        label = run["label"]

        # v1 是基线，deltas 里没有 "v1" 这个键，直接取会 KeyError。
        # 这一行整行写破折号，continue 跳进下一次循环。
        if label not in deltas:
            lines.append(f"| {label} | — | — | — | — | — | — |")
            continue

        d = deltas[label]             # 这里的键是 delta() 的短名：correct/retrieval/.../cost
        lines.append(
            # 对比列写成 "v2 比 v1"，基线名从 run["base"] 取
            f"| {label} 比 {run['base']} | {fmt(d['correct'])} | {fmt(d['retrieval'])}"
            f" | {fmt(d['citation'])} | {fmt(d['false_refusal'])}"
            # 差值必须带符号：+0.15 表示变慢，-0.000471 表示变便宜
            f" | {d['seconds']:+.2f} 秒 | {d['cost']:+.6f} 元 |"
        )

    # 列表元素用换行拼起来，末尾再补一个换行
    return "\n".join(lines) + "\n"

def main():
    all_stats = collect(RUNS)
    deltas = {
        run["label"]: delta(all_stats[run["label"]], all_stats[run["base"]])
        for run in RUNS
        if run["base"]
    }
    md = to_markdown(all_stats, deltas)
    OUT.write_text(md, encoding="utf-8")
    print(md)
    print("写出", OUT)


if __name__ == "__main__":
    main()