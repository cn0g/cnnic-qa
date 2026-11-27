"""把用户问题改写成更适合检索的短查询（评测中的对照方案）。

1. 让模型只输出一句检索查询；
2. 取第一行、去掉引号；
3. 失败、为空或过长时退回原问题，保证 30 题评测不中断。
"""
from common import chat_with_usage

REWRITE_SYSTEM = """你是检索查询改写助手。
把用户的问题改写成一句适合在资料库里搜索的短查询。
规则：
1. 保留年份、数字、机构名、指标名等关键词。
2. 不要回答问题，不要解释，不要加“查询：”之类的前缀。
3. 只输出改写后的查询，最多 40 个字。"""


def rewrite_query_with_usage(question):
    """返回 (检索用查询, token 用量)；失败时用量为 None。"""
    usage = None
    try:
        text, usage = chat_with_usage(
            f"用户问题：{question}\n检索查询：",
            system=REWRITE_SYSTEM,
            max_tokens=60,
            temperature=0,
        )
        lines = text.strip().splitlines()
        query = lines[0].strip("“”\"'") if lines else ""
        if not query or len(query) > 80:
            return question, usage
        return query, usage
    except Exception as exc:
        print(f"查询改写失败，改用原问题：{exc}")
        return question, usage


if __name__ == "__main__":
    q = "2025年12月互联网普及率是多少"
    query, usage = rewrite_query_with_usage(q)
    print("原问题：", q)
    print("检索查询：", query)
    if usage:
        print("tokens：", usage.prompt_tokens, "+", usage.completion_tokens)
    else:
        print("改写失败，已退回原问题")