"""每次成功问答追加一行 JSON 到 data/local/run.log，用于统计耗时与成本。"""
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "data" / "local" / "run.log"

# qwen-plus 单价（元 / 千 token），按百炼控制台核对；价格变了只改这两行
INPUT_PRICE_PER_1K = 0.0008
OUTPUT_PRICE_PER_1K = 0.002


def log_query(question, answer, cards, usage, duration):
    """记录时间、耗时、字数、token、估算费用和命中的文件。"""
    record = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "duration": round(duration, 2),
        "question_chars": len(question),
        "answer_chars": len(answer),
        "context_chars": sum(len(c["text"]) for c in cards),
        "prompt_tokens": usage.prompt_tokens,
        "completion_tokens": usage.completion_tokens,
        "cost": (
            usage.prompt_tokens * INPUT_PRICE_PER_1K
            + usage.completion_tokens * OUTPUT_PRICE_PER_1K
        ) / 1000,
        "files": sorted({c["source"] for c in cards}),
    }
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")