"""10 条自动测试：1–9 离线（不调模型、不花钱），第 10 条真调一次验证拒答。

    .venv\\Scripts\\python.exe -m pytest app\\tests -q
"""
import pytest

import answerer
import loader
import retriever
import splitter
import store

# 1463 字，会稳定切出多张 300–500 字的卡片
LONG_TEXT = "".join(
    f"第{i}项指标显示，截至2025年6月，我国互联网用户规模持续增长，相关服务覆盖城乡各类人群。"
    for i in range(1, 33)
)

# 120 字：超过 100 字的重叠尾巴，但不够 300 字，应原样收成 1 张
SHORT_TEXT = "".join(
    f"第{i}条记录说明，该计划按年度分批推进，各地执行节奏基本一致。"
    for i in range(1, 5)
)


def test_01_chunk_len_in_range():
    """长文切片：不止一张，且每张都在 300–500 字之间。"""
    chunks = splitter.make_chunks(splitter.clean_text(LONG_TEXT), min_len=300, max_len=500)
    assert len(chunks) > 1
    for c in chunks:
        assert 300 <= len(c) <= 500, f"越界：长度 {len(c)}，开头 {c[:20]}"


def test_02_short_text_stays_one_chunk():
    """短文切片：只出 1 张，且内容不丢字。"""
    chunks = splitter.make_chunks(splitter.clean_text(SHORT_TEXT), min_len=300, max_len=500)
    assert len(chunks) == 1
    assert chunks[0] == SHORT_TEXT


def test_03_read_utf8_txt():
    """读：UTF-8 的 txt 按原样读出。"""
    text = "网民规模稳步增长，互联网普及率持续提高。"
    assert loader.extract("sample.txt", text.encode("utf-8")) == text


def test_04_read_gbk_txt():
    """读：GBK 编码的 txt 也能读（utf-8 解码失败后回退 gbk）。"""
    text = "这份资料由旧版记事本保存，编码是 GBK。"
    assert loader.extract("sample.txt", text.encode("gbk")) == text


def test_05_read_rejects_bad_suffix():
    """读：不支持的扩展名抛 ValueError，页面才能翻译成中文提示。"""
    with pytest.raises(ValueError, match="不支持的文件类型"):
        loader.extract("bad.xlsx", b"")


def test_06_ingest_rejects_empty_text():
    """存：切出 0 张卡片时必须报错，且在调用向量化之前就报错（不花钱）。"""
    with pytest.raises(ValueError):
        store.ingest("empty.txt", b"")


def test_07_search_all_merges_sorts_limits(monkeypatch):
    """找：两边结果合并后按距离升序，只留前 k 张。"""
    fake_docs = [
        {"id": "doc-1", "source": "a.txt", "text": "x", "distance": 0.50},
        {"id": "doc-2", "source": "b.txt", "text": "y", "distance": 0.30},
    ]
    fake_uploads = [
        {"id": "upload-1", "source": "c.txt", "text": "z", "distance": 0.10},
        {"id": "up-2", "source": "d.txt", "text": "w", "distance": 0.90},
    ]
    monkeypatch.setattr(retriever, "search_docs", lambda question, k=5: fake_docs)
    monkeypatch.setattr(retriever, "search_uploads", lambda question, k=5: fake_uploads)

    cards = retriever.search_all("测试问题", k=3)
    assert [card["id"] for card in cards] == ["upload-1", "doc-2", "doc-1"]


class _EmptyCollection:
    """假的空集合：count() 为 0；一旦有人调 query() 就说明没短路，直接报错。"""

    def count(self):
        return 0

    def query(self, **kwargs):
        raise AssertionError("空集合不应该执行 query()")


def test_08_empty_uploads_returns_empty(monkeypatch):
    """找：上传库为空时直接返回空列表，不查库、不向量化。"""
    monkeypatch.setattr(retriever, "upload_collection", lambda: _EmptyCollection())
    assert retriever.search_uploads("测试问题") == []


class _FakeUsage:
    total_tokens = 42


def test_09_answer_question_returns_triple(monkeypatch):
    """答：返回 (回答, 卡片, 用量)，资料和问题都进了提示词。"""
    fake_cards = [
        {"id": "upload-test-0000", "source": "test.txt",
         "text": "星海计划2027年备案1234款服务模型。", "distance": 0.1}
    ]
    captured = {}

    def fake_chat(user_text, **kwargs):
        captured["user_text"] = user_text
        captured["kwargs"] = kwargs
        return "星海计划2027年备案1234款服务模型 [卡片 1]", _FakeUsage()

    monkeypatch.setattr(answerer, "search_all", lambda question, k=5: fake_cards)
    monkeypatch.setattr(answerer, "chat_with_usage", fake_chat)

    answer, cards, usage = answerer.answer_question("星海计划备案多少款服务模型？")
    assert answer == "星海计划2027年备案1234款服务模型 [卡片 1]"
    assert cards == fake_cards
    assert usage.total_tokens == 42
    assert "资料：" in captured["user_text"]
    assert "问题：星海计划备案多少款服务模型？" in captured["user_text"]
    assert captured["kwargs"]["system"] is answerer.SYSTEM


def test_10_refuses_when_answer_not_in_docs():
    """拒答（真调 API）：资料里没有的问题只能回“资料里没有”。"""
    answer, cards, usage = answerer.answer_question("资料里有没有提到2026年世界杯冠军")
    assert "资料里没有" in answer, answer