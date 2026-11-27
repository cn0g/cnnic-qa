"""把 data/raw 下的报告文本清洗、切片，写成 data/chunks.jsonl（一行一张卡片）。"""
import argparse
import json
from pathlib import Path

from splitter import clean_text, make_chunks

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "chunks.jsonl"


def build(raw_dir=RAW, out_path=OUT, min_len=300, max_len=500, overlap=100):
    rows = []
    for txt in sorted(Path(raw_dir).glob("*.txt")):
        cleaned = clean_text(txt.read_text(encoding="utf-8"))
        chunks = make_chunks(cleaned, min_len=min_len, max_len=max_len, overlap=overlap)
        if not chunks:
            print(f"{txt.name}：没有切出卡片，跳过")
            continue

        for i, chunk in enumerate(chunks):
            rows.append({
                "id": f"{txt.stem}-{i:04d}",
                "source": txt.name,
                "text": chunk,
                "start": cleaned.find(chunk[:60]),
            })
        print(f"{txt.name}：{len(chunks)} 张，{min(map(len, chunks))}–{max(map(len, chunks))} 字")

    out_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows),
        encoding="utf-8",
    )
    print(f"写出 {out_path}，共 {len(rows)} 张")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", default=str(RAW))
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--min", type=int, default=300, dest="min_len")
    parser.add_argument("--max", type=int, default=500, dest="max_len")
    parser.add_argument("--overlap", type=int, default=100)
    args = parser.parse_args()
    build(Path(args.raw), Path(args.out), args.min_len, args.max_len, args.overlap)