"""提示词与问答主流程：检索 → 拼资料 → 调模型。"""
import sys

from common import chat_with_usage
from search import retrieve

SYSTEM = """你是资料问答助手。
规则：
1. 只使用我提供的资料回答，不使用资料之外的知识。
2. 资料里有答案时：用简洁中文回答，并在每条结论后标 [卡片 1] 这样的编号。
3. 只标实际用到的卡片，不要每条都标同一个编号。
4. 资料里没有答案时：只回答“资料里没有”，不要补充。"""

# 对照实验用：只删掉第 4 条拒答规则，其余不动，一次只比较一个变量。
NO_REFUSAL_SYSTEM = """你是资料问答助手。
规则：
1. 只使用我提供的资料回答，不使用资料之外的知识。
2. 资料里有答案时：用简洁中文回答，并在每条结论后标 [卡片 1] 这样的编号。
3. 只标实际用到的卡片，不要每条都标同一个编号。"""


def build_context(cards):
    """按检索顺序拼资料，编号和回答里的 [卡片 n] 一一对应。"""
    return "\n\n".join(
        f"【卡片 {i}】来源: {card['source']} / {card['id']}\n{card['text']}"
        for i, card in enumerate(cards, 1)
    )


def answer_question_with_usage(question, collection_name=None, system=None, query_text=None):
    """检索 → 拼资料 → 调模型，返回 (回答, 卡片, token 用量)。

    system 不传就用默认 SYSTEM（带拒答规则）；对照实验可传 NO_REFUSAL_SYSTEM。
    query_text 只影响检索，回答时仍用原问题。
    """
    cards = retrieve(question, collection_name=collection_name, query_text=query_text)
    context = build_context(cards)
    answer, usage = chat_with_usage(
        f"资料：\n{context}\n\n问题：{question}",
        system=SYSTEM if system is None else system,
        max_tokens=600,
        temperature=0.1,
    )
    return answer, cards, usage


def answer_question(question, collection_name=None, system=None, query_text=None):
    """只要回答和卡片时的简写。"""
    answer, cards, _ = answer_question_with_usage(
        question,
        collection_name=collection_name,
        system=system,
        query_text=query_text,
    )
    return answer, cards


def main():
    question = " ".join(sys.argv[1:]) or input("问题：")
    answer, cards = answer_question(question)
    print(answer)
    print("\n--- 引用卡片 ---")
    for i, card in enumerate(cards, 1):
        print(f"[卡片 {i}] {card['source']} / {card['id']}  距离 {round(card['distance'], 4)}")


if __name__ == "__main__":
    main()