"""从 data/raw/*.pdf 抽取文字，写成同名 .txt（PDF 体积大，不进仓库）。"""
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"


def extract_one(pdf_path):
    """返回 (全文, 页数)；扫描版 PDF 没有文字层，会抽到空串。"""
    reader = PdfReader(str(pdf_path))
    text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
    return text, len(reader.pages)


def main():
    pdfs = sorted(RAW.glob("*.pdf"))
    if not pdfs:
        raise SystemExit("data/raw 里没有 PDF")

    for pdf in pdfs:
        text, pages = extract_one(pdf)
        pdf.with_suffix(".txt").write_text(text, encoding="utf-8")
        chars = len(text.strip())
        avg = chars // max(pages, 1)
        print(f"{pdf.name}：{pages} 页，{chars} 字，平均每页 {avg} 字")
        if avg < 100:
            print("  警告：平均每页不足 100 字，可能是扫描版，需要 OCR")


if __name__ == "__main__":
    main()