"""切：清洗 PDF 文本的排版噪声，再按 300–500 字切片，相邻卡片重叠 100 字。"""
import re
from collections import Counter


def clean_text(text):
    """去掉页码、目录点线、重复页眉和排版折行，保留段落结构。"""
    lines = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            # 空行要保留：段落边界靠它区分
            lines.append("")
            continue

        # 整行只有数字或罗马数字，通常是页码
        if re.fullmatch(r"[0-9IVXLCDMivxlcdm]+", s):
            continue

        # 目录的点线行
        if s.count(".") > len(s) * 0.3:
            continue

        # 去掉汉字与英文/数字之间的排版空格
        s = re.sub(r"\s+(?=[\u4e00-\u9fff])", "", s)
        s = re.sub(r"(?<=[\u4e00-\u9fff])\s+", "", s)
        lines.append(s)

    # 反复出现且很短的行基本是页眉，整行丢弃
    counts = Counter(lines)
    kept = {line for line, n in counts.items() if not (n >= 8 and len(line) <= 40)}

    # 过滤必须作用在原始行上（保留重复与顺序），空行单独放行
    lines = [line for line in lines if not line or line in kept]

    text = "\n".join(lines)
    # 只删单个换行（排版折行），保留双换行（段落）
    text = re.sub(r"(?<!\n)\n(?!\n)", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def split_sentences(text):
    """按中文句末标点切句；句号等标点留在句子里。"""
    text = re.sub(r"\s+", " ", text)
    parts = re.split(r"(?<=[。！？!?；;])", text)
    return [p.strip() for p in parts if p.strip()]


def make_chunks(text, min_len=300, max_len=500, overlap=100):
    """把长文切成 min_len–max_len 字的卡片，相邻卡片重叠约 overlap 字。"""
    sentences = split_sentences(text)
    chunks = []
    cur = ""

    for s in sentences:
        # 单句就超过上限：先收口当前卡片，再把长句按上限硬切
        if len(s) > max_len:
            if len(cur.strip()) > overlap:
                chunks.append(cur.strip())
            cur = ""
            for i in range(0, len(s), max_len):
                chunks.append(s[i:i + max_len])
            continue

        # 加上这句会超上限：收口当前卡片，只留最后 overlap 字做重叠
        if len(cur) + len(s) > max_len:
            if len(cur.strip()) > overlap:
                chunks.append(cur.strip())
            # 尾巴必须取自旧的 cur；尾巴加新句子仍超限时就不要尾巴
            tail = cur[-overlap:] if cur else ""
            cur = tail if len(tail) + len(s) <= max_len else ""

        cur = cur + s

        # 够 min_len 就封口，并留最后 overlap 字作为下一张的开头
        if len(cur) >= min_len:
            chunks.append(cur.strip())
            cur = cur[-overlap:]

    # 收尾：剩下的内容超过 overlap 才算新内容，否则只是上一张的尾巴
    if len(cur.strip()) > overlap:
        chunks.append(cur.strip())

    # 最后一张太短时并入前一张，避免孤立的短卡片
    if len(chunks) >= 2 and len(chunks[-1]) < min_len and len(chunks[-2]) + len(chunks[-1]) <= max_len:
        chunks[-2] += chunks[-1]
        chunks.pop()

    return chunks