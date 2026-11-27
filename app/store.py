"""存：解析上传文件 → 清洗切片 → 向量化 → 写入 uploads 集合。"""
import sys
from pathlib import Path

import chromadb

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))

from common import embed_texts
from loader import extract
from splitter import clean_text, make_chunks

DB = ROOT / "data" / "vector_db"
MIN_LEN, MAX_LEN = 300, 500


def upload_collection():
    """打开（或新建）上传资料的 uploads 集合，距离算法与原文库一致。"""
    client = chromadb.PersistentClient(path=str(DB))
    return client.get_or_create_collection(
        name="uploads",
        metadata={"hnsw:space": "cosine"},
    )


def ingest(filename, data):
    """解析 → 清洗 → 切片 → 向量化 → 删同名旧卡片 → 写入，返回本次入库张数。"""
    text = extract(filename, data)
    chunks = make_chunks(clean_text(text), min_len=MIN_LEN, max_len=MAX_LEN)
    # 空文件、纯图片 PDF 会切出 0 张，必须报错而不是显示“成功入库 0 张”
    if not chunks:
        raise ValueError("这个文件没有可入库的文字（可能是空文件或扫描版 PDF）")

    col = upload_collection()
    # 先向量化再删旧卡片：向量化失败时，同名文件的原卡片不受影响
    vectors = embed_texts(chunks)
    col.delete(where={"source": filename})
    col.add(
        ids=[f"upload-{filename}-{i:04d}" for i in range(len(chunks))],
        embeddings=vectors,
        documents=chunks,
        metadatas=[{"source": filename} for _ in chunks],
    )
    return len(chunks)


def clear_uploads():
    """清空 uploads 集合，返回删除张数。"""
    col = upload_collection()
    ids = col.get()["ids"]
    if ids:
        col.delete(ids=ids)
    return len(ids)