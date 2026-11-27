"""回答：检索 → 拼资料 → 调 qwen-plus；答不出时放宽检索再试一次。"""
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))

from answer import SYSTEM, build_context
from common import chat_with_usage
from retriever import search_all

REFUSAL = "资料里没有"


def _ask(question, k):
    """按 k 取卡片、拼资料、问一次，返回 (回答, 卡片, 用量)。"""
    cards = search_all(question, k=k)
    context = build_context(cards)
    answer, usage = chat_with_usage(
        f"资料：\n{context}\n\n问题：{question}",
        system=SYSTEM,
        max_tokens=600,
        temperature=0.1,
    )
    return answer, cards, usage


def answer_question(question, k=5):
    """检索 → 回答，返回 (回答, 卡片列表, token 用量)。

    前 5 张没有答案时，放宽到前 20 张再问一次：口语化压测里
    “手机上网用户”“城镇和农村网民”两题的关键卡片排在第 8—16 名，
    只是被 top-5 截掉。第二次仍拒答，就保留第一次的回答。
    """
    answer, cards, usage = _ask(question, k)

    if REFUSAL in answer:
        retry_answer, retry_cards, retry_usage = _ask(question, 20)
        usage = SimpleNamespace(
            prompt_tokens=usage.prompt_tokens + retry_usage.prompt_tokens,
            completion_tokens=usage.completion_tokens + retry_usage.completion_tokens,
            total_tokens=usage.total_tokens + retry_usage.total_tokens,
        )
        if REFUSAL not in retry_answer:
            return retry_answer, retry_cards, usage

    return answer, cards, usage