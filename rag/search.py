"""Chroma 向量库：打开集合，按问题检索最相关的卡片。"""
import sys

import chromadb

from common import ROOT, embed_texts

DB = ROOT / "data" / "vector_db"
COLLECTION = "cnnic_docs"


def get_collection(name=COLLECTION):
    """打开磁盘上已建好的集合；集合不存在时直接报错，避免悄悄查到空库。"""
    client = chromadb.PersistentClient(path=str(DB))
    return client.get_collection(name=name)


def retrieve(question, k=5, collection_name=None, query_text=None):
    """把问题变向量，在集合里取最相关的 k 张卡片。

    query_text 用于“检索用改写后的短查询、回答仍用原问题”的实验。
    """
    col = get_collection(collection_name) if collection_name else get_collection()
    vec = embed_texts([query_text or question])[0]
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


def main():
    question = " ".join(sys.argv[1:]) or input("问题：")
    for i, card in enumerate(retrieve(question), 1):
        print(f"[{i}] {card['source']} / {card['id']}  距离 {round(card['distance'], 4)}")
        print(card["text"][:200].replace("\n", " "), "\n")


if __name__ == "__main__":
    main()