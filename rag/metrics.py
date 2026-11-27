import argparse
import csv
import re
from pathlib import Path

from common import ROOT
from refusal import is_refusal


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def norm(text):
    """去掉空格和换行，避免“11.23 亿人”和“11.23亿人”对不上。"""
    return re.sub(r"\s+", "", text or "")


def compute(questions_path, results_path):
    questions = {row["id"]: row for row in read_csv(questions_path)}
    rows = read_csv(results_path)

    answerable = [row for row in rows if row["answerable"] == "是"]
    noanswer = [row for row in rows if row["answerable"] == "否"]

    def answered(row):
        """有答案题的回答里有没有标准答案。

        用来区分两种“资料中未直接给出”：
        - 先说没直接给、后面又算出了标准答案 → 不算误拒；
        - 只说没给、没给出答案 → 才算误拒。
        """
        expected = norm(questions[row["id"]]["expected_answer"])
        return bool(expected) and expected in norm(row["answer"])

    retrieval_hit = sum(
        1
        for row in answerable
        if questions[row["id"]]["expected_source"]
        and questions[row["id"]]["expected_source"] in row["retrieved"]
    )
    citation_ok = sum(1 for row in answerable if row["citation_ok"] == "Y")
    refusal_correct = sum(1 for row in noanswer if is_refusal(row["answer"]))
    false_refusal = sum(
        1 for row in answerable
        if is_refusal(row["answer"]) and not answered(row)
    )
    correct = sum(1 for row in rows if row["correct"] == "Y")

    # 有答案题要人工判分；第一次跑新结果文件时 correct / citation_ok 是空的。
    # 空值不能当成“答错”，也不能直接拿去做对比，先把数量单独算出来。
    # correct 为空＝还没判。
    # 已判 N（误拒）时 citation 留空是正常的：没有回答，就没有引用可评。
    ungraded = [
        row for row in answerable
        if not row["correct"] or (row["correct"] == "Y" and not row["citation_ok"])
    ]

    seconds = [float(row["seconds"]) for row in rows if row.get("seconds")]
    costs = [float(row["cost"]) for row in rows if row.get("cost")]

    failures = []
    for row in rows:
        # 没评分的有答案题不列进异常题，避免把“待评分”误说成“答错”。
        # 顶部会单独提示还有多少道没评分。
        if row["answerable"] == "是" and (
            not row["correct"] or (row["correct"] == "Y" and not row["citation_ok"])
        ):
            continue
        q = questions[row["id"]]
        problems = []
        if row["answerable"] == "否":
            # 无答案题只有一种错法：该拒答却没拒答。
            # 拒答了但人工判了 N（比如拒答后又补了一句猜测），才记“答错”。
            if not is_refusal(row["answer"]):
                problems.append("没有拒答")
            elif row["correct"] != "Y":
                problems.append("答错")
        else:
            if row["correct"] != "Y":
                problems.append("答错")
            if q["expected_source"] not in row["retrieved"]:
                problems.append("检索未命中")
            # 只有明确判了 N 才算“引用不对”；
            # 误拒时 citation 留空，不重复记一条。
            if row["citation_ok"] == "N":
                problems.append("引用不对")
            if is_refusal(row["answer"]) and not answered(row):
                problems.append("有答案却拒答")
        if problems:
            failures.append((row["id"], row["question"], "、".join(problems)))

    return {
        "total": len(rows),
        "answerable": len(answerable),
        "noanswer": len(noanswer),
        "correct": correct,
        "retrieval_hit": retrieval_hit,
        "citation_ok": citation_ok,
        "refusal_correct": refusal_correct,
        "false_refusal": false_refusal,
        "ungraded": len(ungraded),
        "avg_seconds": sum(seconds) / len(seconds) if seconds else 0,
        "total_cost": sum(costs),
        "avg_cost": sum(costs) / len(costs) if costs else 0,
        "failures": failures,
    }


def to_markdown(stats, title="评测结果"):
    lines = [f"# {title}", ""]

    # 没评分就先把话说明白：下面的答对/引用只算已评分部分，
    # 不能拿这个半成品去和 v1 比。
    if stats["ungraded"]:
        lines += [
            f"- 注意：还有 {stats['ungraded']} 道有答案题没评分"
            "（correct / citation_ok 为空），答对和引用只统计已评分部分。",
            "",
        ]

    correct_text = f"{stats['correct']} / {stats['total']}"
    citation_text = f"{stats['citation_ok']} / {stats['answerable']}"
    if stats["ungraded"]:
        correct_text += f"（{stats['ungraded']} 道待评分）"
        citation_text += f"（{stats['ungraded']} 道待评分）"

    lines += [
        f"- 题目：{stats['total']} 道（{stats['answerable']} 有答案 + {stats['noanswer']} 无答案）",
        "",
        "| 指标 | 数值 |",
        "|---|---|",
        f"| 答对 | {correct_text} |",
        f"| 检索命中率 | {stats['retrieval_hit']} / {stats['answerable']} |",
        f"| 引用正确率 | {citation_text} |",
        f"| 正确拒答率 | {stats['refusal_correct']} / {stats['noanswer']} |",
        f"| 误拒率 | {stats['false_refusal']} / {stats['answerable']} |",
        f"| 平均耗时 | {stats['avg_seconds']:.2f} 秒 |",
        f"| 总成本 | {stats['total_cost']:.6f} 元 |",
        f"| 单次平均成本 | {stats['avg_cost']:.6f} 元 |",
    ]
    if stats["failures"]:
        lines += ["", "## 异常题", ""]
        for qid, question, problem in stats["failures"]:
            lines.append(f"- {qid}. {question}：{problem}")
    else:
        lines += ["", "没有异常题。"]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", default=str(ROOT / "data" / "eval_questions.csv"))
    parser.add_argument("--results", default=str(ROOT / "data" / "eval_results.csv"))
    parser.add_argument("--out", default="")
    parser.add_argument("--title", default="评测结果")
    args = parser.parse_args()

    stats = compute(args.questions, args.results)
    md = to_markdown(stats, args.title)
    print(md)
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
        print("写出", args.out)


if __name__ == "__main__":
    main()