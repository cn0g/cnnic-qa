"""模型客户端：qwen-plus 对话与 text-embedding-v4 向量化。"""
import os
from pathlib import Path

from dotenv import dotenv_values
from openai import OpenAI

ROOT = Path(__file__).resolve().parent.parent
CHAT_MODEL = "qwen-plus"
EMBED_MODEL = "text-embedding-v4"
EMBED_BATCH = 10
BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"


def _api_key():
    """环境变量优先（云端），本地退回项目根目录的 .env。"""
    key = os.environ.get("DASHSCOPE_API_KEY")
    if key:
        return key
    env_file = ROOT / ".env"
    if not env_file.exists():
        raise SystemExit("缺少 DASHSCOPE_API_KEY：设置环境变量，或在项目根目录新建 .env")
    return dotenv_values(env_file)["DASHSCOPE_API_KEY"]


client = OpenAI(api_key=_api_key(), base_url=BASE_URL)


def chat_with_usage(user_text, system="你是一个中文助手。", max_tokens=600, temperature=0.1):
    """调一次对话模型，返回 (回答正文, token 用量)。"""
    resp = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_text},
        ],
        max_tokens=max_tokens,
        temperature=temperature,
    )
    return resp.choices[0].message.content, resp.usage


def embed_texts(texts):
    """批量向量化；接口单次上限 10 条，按批发送后按 index 还原顺序。"""
    vectors = []
    for i in range(0, len(texts), EMBED_BATCH):
        batch = texts[i:i + EMBED_BATCH]
        resp = client.embeddings.create(model=EMBED_MODEL, input=batch)
        vectors.extend(item.embedding for item in sorted(resp.data, key=lambda x: x.index))
    return vectors