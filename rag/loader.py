"""读：按扩展名把上传的文件字节解析成纯文本。"""
import io
from pathlib import Path

from docx import Document
from pypdf import PdfReader

SUPPORTED = (".pdf", ".docx", ".txt", ".md")


def extract(filename, data):
    """解析文件，返回纯文本；不支持的格式抛 ValueError（页面直接展示这句话）。"""
    suffix = Path(filename).suffix.lower()

    if suffix == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        # 扫描版 PDF 没有文字层，extract_text() 返回 None，用空串兜住
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    if suffix == ".docx":
        # 只取正文段落；表格里的文字不在 paragraphs 里
        return "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)

    if suffix in (".txt", ".md"):
        # 记事本存的老文件常是 GBK，utf-8 失败后回退
        try:
            return data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return data.decode("gbk")

    raise ValueError(f"不支持的文件类型：{suffix}")