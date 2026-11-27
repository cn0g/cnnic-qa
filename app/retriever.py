"""检索：原文库和上传库各取 k 张，合并后按距离升序。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))

from common import embed_texts
from search import retrieve as retrieve_docs
from store import upload_collection


def search_docs(question, k=5):
    """查原文库（cnnic_docs）。"""
    return retrieve_docs(question, k=k)


def search_uploads(question, k=5):
    """查上传库（uploads）；集合为空时直接返回空列表。"""
    col = upload_collection()
    if col.count() == 0:
        return []

    vec = embed_texts([question])[0]
    res = col.query(
        query_embeddings=[vec],
        n_results=k,
        include=["documents", "metadatas", "distances"],
    )
    cards = []
    for i in range(len(res["ids"][0])):
        meta = res["metadatas"][0][i]
        cards.append({
            "id": res["ids"][0][i],
            "source": meta["source"],
            "text": res["documents"][0][i],
            "distance": res["distances"][0][i],
        })
    return cards


def search_all(question, k=5):
    """两个库各取 k 张，按距离升序只留前 k 张；回答里的 [卡片 n] 以此顺序为准。

    两边能直接比距离，是因为都用的 text-embedding-v4 向量和 cosine 距离。
    """
    cards = search_docs(question, k=k)
    cards += search_uploads(question, k=k)
    return sorted(cards, key=lambda card: card["distance"])[:k]