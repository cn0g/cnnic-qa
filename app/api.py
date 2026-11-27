"""FastAPI 接口：POST /ask。"""
import sys
import time
from pathlib import Path

from fastapi import FastAPI
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))

from answerer import answer_question
from query_log import log_query

app = FastAPI(title="CNNIC 报告问答")


class AskRequest(BaseModel):
    question: str


@app.get("/health")
def health():
    """给启动脚本和探活用。"""
    return {"status": "ok"}


@app.post("/ask")
def ask(req: AskRequest):
    """接收问题，返回回答、引用卡片和 token 用量。"""
    start = time.perf_counter()
    answer, cards, usage = answer_question(req.question)
    log_query(req.question, answer, cards, usage, time.perf_counter() - start)

    return {
        "answer": answer,
        "cards": cards,
        "usage": {
            "prompt_tokens": usage.prompt_tokens,
            "completion_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
        },
    }