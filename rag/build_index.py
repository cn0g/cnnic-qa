"""把 chunks.jsonl 写进 Chroma 向量库。

    python rag/build_index.py
    python rag/build_index.py --chunks data/chunks_500_800.jsonl --collection cnnic_docs_500_800
"""
import argparse
import json
from pathlib import Path

import chromadb

from common import ROOT, embed_texts

CHUNKS = ROOT / "data" / "chunks.jsonl"
DB = ROOT / "data" / "vector_db"
COLLECTION = "cnnic_docs"


def main(chunks_path=CHUNKS, collection=COLLECTION, db=DB):
    rows = [
        json.loads(line)
        for line in Path(chunks_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not rows:
        raise SystemExit(f"没有读到卡片：{chunks_path}")

    texts = [row["text"] for row in rows]
    metadatas = [
        {"source": row["source"], "chunk_id": row["id"], "start": row["start"]}
        for row in rows
    ]

    # 先建集合再向量化：集合名或路径写错时，不会白算一遍 embedding
    client = chromadb.PersistentClient(path=str(db))
    try:
        client.delete_collection(name=collection)
        print("已删除旧集合：", collection)
    except Exception:
        pass

    col = client.get_or_create_collection(
        name=collection,
        metadata={"hnsw:space": "cosine"},
    )

    print("卡片数：", len(rows))
    vectors = embed_texts(texts)
    col.upsert(
        ids=[row["id"] for row in rows],
        embeddings=vectors,
        documents=texts,
        metadatas=metadatas,
    )
    print(f"入库完成：{collection}，总数 {col.count()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunks", default=str(CHUNKS))
    parser.add_argument("--collection", default=COLLECTION)
    parser.add_argument("--db", default=str(DB))
    args = parser.parse_args()
    main(Path(args.chunks), args.collection, Path(args.db))