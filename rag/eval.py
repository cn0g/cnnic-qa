"""
30 题评测脚本。

它做四件事：
1. 读 data/eval_questions.csv（30 题 + 标准答案）。
2. 每题调用 answer_question_with_usage，拿到回答、卡片和 token 用量。
3. 把回答、卡片、耗时、成本、旧的人工判分写进结果 CSV。
4. 打印答对数、引用数、平均耗时和成本。

注意：
- 每跑一次会重新调用 30 次模型，有少量费用。
- 默认会保留上一次的 correct / citation_ok / notes，避免重跑把评分清空。
- 如果题目文字改了，旧判分不会沿用，需要重新判。
- 想让全部重新判分，把下面的 RESET_GRADES 改成 True。
- 做实验时用 --collection 指定另一个集合，用 --results 指定另一个结果文件，
  不要覆盖基线 data/eval_results.csv。
- --no-refusal：去掉“资料里没有就拒答”的第 4 条，其他提示词和参数都不动，
  只比较这一个变量的影响。
- --rewrite：先把问题改写成检索短查询，再检索；回答仍然用原问题。
  改写多一次模型调用，耗时和成本单独记在 rewrite_prompt_tokens /
  rewrite_completion_tokens 里。
"""

import argparse
import csv
import time
from pathlib import Path

from common import ROOT
from answer import answer_question_with_usage, NO_REFUSAL_SYSTEM
from query_rewrite import rewrite_query_with_usage
from refusal import is_refusal

QUESTIONS = ROOT / "data" / "eval_questions.csv"
RESULTS = ROOT / "data" / "eval_results.csv"

# qwen-plus 华北2北京、非思考模式的价格（元/百万 token）。
# 价格会变；写报告时注明查询日期，或者去控制台核一次。
INPUT_PRICE = 0.8
OUTPUT_PRICE = 2.0

# False：重跑时保留旧判分；True：忽略旧判分，全部重新判。
RESET_GRADES = False

# 输出 CSV 的列顺序。新增字段时记得也加到这里。
FIELDS = [
    "id",
    "question",
    "answerable",
    "expected_answer",
    "expected_source",
    # 实际拿去检索的文字：没开 --rewrite 时等于原问题。
    "retrieval_query",
    "answer",
    "retrieved",
    "correct",
    "citation_ok",
    "notes",
    "seconds",
    # prompt_tokens / completion_tokens 是“改写 + 回答”两次调用的总和。
    # 下面两列只记改写那一次，方便单独看改写花了多少。
    "prompt_tokens",
    "completion_tokens",
    "rewrite_prompt_tokens",
    "rewrite_completion_tokens",
    "cost",
]


def load_previous_grades(results_path):
    """
    读取上一次的结果 CSV，把人工判分保留下来。

    返回：{题目 id: {"question": ..., "correct": ..., "citation_ok": ..., "notes": ...}}

    注意：
    - results_path 是参数：基线用 data/eval_results.csv，实验用另一个文件。
    - 只有题目文字没变时，才沿用旧判分；题目改了就不沿用。
    - 如果模型回答变了，旧判分可能已经不准；要重新判，把 RESET_GRADES 改成 True。

    utf-8-sig：兼容 Excel 保存 CSV 时带的 BOM。
    newline=""：Windows 下防止 CSV 多出空行。
    """
    if RESET_GRADES or not results_path.exists():
        return {}

    previous = {}
    with results_path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            previous[row["id"]] = {
                "question": row["question"],
                "correct": row.get("correct", ""),
                "citation_ok": row.get("citation_ok", ""),
                "notes": row.get("notes", ""),
            }
    return previous


def main(collection_name=None, results_path=RESULTS, no_refusal=False, rewrite=False):
    # DictReader 把每行变成字典；注意所有值都是字符串：
    #   row["id"] 是 "1" 而不是 1；
    #   row["answerable"] 是 "是" 或 "否"。
    rows = list(csv.DictReader(QUESTIONS.open(encoding="utf-8-sig", newline="")))
    previous = load_previous_grades(results_path)

    # None 表示用 answer.py 里的默认 SYSTEM（带拒答规则）。
    # 做对照实验时才换成 NO_REFUSAL_SYSTEM。
    system = NO_REFUSAL_SYSTEM if no_refusal else None

    out = []
    for idx, row in enumerate(rows, 1):
        # 计时范围：改写（如果开了）+ 检索 + 拼提示词 + 模型回答，
        # 等于用户实际等待时间。
        start = time.perf_counter()

        # 开了 --rewrite 时，先改写成检索短查询。
        # 改写失败会退回原问题，不会让整轮评测中断。
        if rewrite:
            retrieval_query, rewrite_usage = rewrite_query_with_usage(row["question"])
        else:
            retrieval_query, rewrite_usage = row["question"], None

        answer, cards, usage = answer_question_with_usage(
            row["question"],
            collection_name=collection_name,
            system=system,
            query_text=retrieval_query if rewrite else None,
        )
        seconds = time.perf_counter() - start

        # 改写和回答是两次模型调用，token 要相加才算真实成本。
        rewrite_prompt_tokens = rewrite_usage.prompt_tokens if rewrite_usage else 0
        rewrite_completion_tokens = rewrite_usage.completion_tokens if rewrite_usage else 0
        prompt_tokens = (usage.prompt_tokens if usage else 0) + rewrite_prompt_tokens
        completion_tokens = (usage.completion_tokens if usage else 0) + rewrite_completion_tokens
        cost = (
            prompt_tokens / 1_000_000 * INPUT_PRICE
            + completion_tokens / 1_000_000 * OUTPUT_PRICE
        )

        # 卡片顺序就是回答里的 [卡片 1]..[卡片 N]：
        # 回答里的 [卡片 2] 对应 cards[1]。
        retrieved = " | ".join(
            f"{card['source']}#{card['id']}" for card in cards
        )

        old = previous.get(row["id"], {})
        # 题目改了就不沿用旧判分，避免把旧答案的 Y/N 套到新题上。
        same_question = old.get("question") == row["question"]

        correct = old.get("correct", "") if same_question else ""
        citation_ok = old.get("citation_ok", "") if same_question else ""
        notes = old.get("notes", "") if same_question else ""

        # 只有“资料里没有”的题能自动判：
        # 回答包含“资料里没有”算 Y，否则算 N。
        # 有答案的题不自动判，避免把换了说法的正确答案误判成错。
        if row["answerable"] == "否" and not correct:
            # 不要求一字不差说“资料里没有”；
            # “资料中未提及”“无法回答”也算拒答。
            if is_refusal(answer):
                correct = "Y"
                # 拒答时模型有时仍会把卡片编号全标上，别写死“无引用”。
                notes = notes or "已明确拒答；无答案题不评引用。"
            else:
                # 没拒答就是答错；备注也要写对，不能还写“回答正确”。
                correct = "N"
                notes = notes or "没有拒答，可能用了资料外的知识；需人工复核。"

        out.append({
            "id": row["id"],
            "question": row["question"],
            "answerable": row["answerable"],
            "expected_answer": row["expected_answer"],
            "expected_source": row["expected_source"],
            "retrieval_query": retrieval_query,
            # CSV 里一行放一条记录；把回答里的换行压成空格，方便查看。
            # 引号、逗号由 csv 模块自动转义，不用自己处理。
            "answer": answer.replace("\n", " "),
            "retrieved": retrieved,
            "correct": correct,
            "citation_ok": citation_ok,
            "notes": notes,
            "seconds": round(seconds, 3),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "rewrite_prompt_tokens": rewrite_prompt_tokens,
            "rewrite_completion_tokens": rewrite_completion_tokens,
            "cost": round(cost, 6),
        })

        print(f"[{idx}/{len(rows)}] {row['id']} 完成")

    # newline=""：防止 Windows 下每行之间多一个空行。
    # utf-8-sig：让 Excel 打开中文不乱码。
    with results_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(out)

    # correct 的分母是所有题（含 5 道无答案题）。
    correct_count = sum(1 for row in out if row["correct"] == "Y")
    # citation 只对有答案题有意义；无答案题没有引用。
    answerable_total = sum(1 for row in out if row["answerable"] == "是")
    citation_count = sum(1 for row in out if row["citation_ok"] == "Y")

    total_seconds = sum(row["seconds"] for row in out)
    avg_seconds = total_seconds / len(out)
    total_cost = sum(row["cost"] for row in out)
    avg_cost = total_cost / len(out)

    print(f"写出 {results_path}")

    # 有答案题不会自动判分；第一次跑新结果文件时，correct/citation_ok 都是空的。
    # 这里必须把“没评分”和“答错”分开说，否则会误报成“答对 5/30、引用 0/25”。
    # 有答案题：correct 为空＝还没判。
    # 如果已经判了 N（比如误拒），citation 留空是正常的——没有回答就没有引用，
    # 不能因此又说成“没评分”。
    ungraded = [
        row for row in out
        if row["answerable"] == "是"
        and (not row["correct"] or (row["correct"] == "Y" and not row["citation_ok"]))
    ]
    if ungraded:
        print(f"注意：还有 {len(ungraded)} 道有答案题没评分（correct/citation_ok 为空）。")
        print("      下面的答对/引用数只算已评分部分，先补齐评分再对比。")

    print(f"答对 {correct_count}/{len(out)}，引用正确 {citation_count}/{answerable_total}（无答案题不涉及引用）")
    print(f"平均耗时：{avg_seconds:.2f} 秒")
    print(f"总成本：{total_cost:.6f} 元")
    print(f"单次平均成本：{avg_cost:.6f} 元")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--collection", default=None,
                        help="不传用默认 cnnic_docs；实验可传 cnnic_docs_300_500")
    parser.add_argument("--results", default=str(RESULTS),
                        help="结果 CSV 路径；实验时另存，别覆盖基线")
    parser.add_argument("--no-refusal", action="store_true",
                        help="对照：去掉第 4 条“资料里没有就拒答”")
    parser.add_argument("--rewrite", action="store_true",
                        help="对照：先把问题改写成检索短查询，再检索")
    args = parser.parse_args()
    main(args.collection, Path(args.results), args.no_refusal, args.rewrite)