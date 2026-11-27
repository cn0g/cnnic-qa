"""Streamlit 页面：提问、展示回答与引用卡片、上传资料。"""
import json
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

import requests
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))

from loader import SUPPORTED
from store import clear_uploads, ingest, upload_collection

LOCAL = ROOT / "data" / "local"
HISTORY = LOCAL / "history.json"
ERROR_LOG = LOCAL / "errors.log"
API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000")


def load_history():
    """读历史对话；第一次运行没文件、或文件被改坏，都当作没有历史。"""
    try:
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(messages):
    """写盘，刷新后还能看到之前的对话。"""
    LOCAL.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(
        json.dumps(messages, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def log_error():
    """把当前异常的完整堆栈追加到 data/local/errors.log。"""
    LOCAL.mkdir(parents=True, exist_ok=True)
    with open(ERROR_LOG, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now().isoformat(timespec='seconds')}]\n")
        f.write(traceback.format_exc())
        f.write("\n")


def show_cards(cards):
    """按检索顺序画出引用卡片，编号从 1 开始，与回答里的 [卡片 n] 对齐。"""
    for i, card in enumerate(cards, 1):
        with st.expander(f"卡片 {i} · {card['source']}"):
            st.caption(card["id"])
            st.write(card["text"])


def ask_api(question):
    """调用 FastAPI；出错时给出可操作的提示。"""
    try:
        resp = requests.post(f"{API_URL}/ask", json={"question": question}, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        return data["answer"], data["cards"], data["usage"]
    except requests.ConnectionError:
        st.error("接口没启动，请先运行部署脚本，或另开终端启动 uvicorn")
    except Exception:
        log_error()
        st.error("服务端出错了，请稍后再试")
    st.stop()


st.title("CNNIC 报告问答")
st.caption("只根据已入库的 5 份 CNNIC 报告回答")

with st.sidebar:
    st.header("资料与操作")
    uploaded = st.file_uploader("上传资料（PDF / Word / txt / md）")

    # type 只是浏览器端白名单；0 字节和超大文件仍会进来，入库前再查一遍
    if uploaded is not None:
        st.write(f"已选择：{uploaded.name}（{uploaded.size / 1024:.1f} KB）")

        suffix = Path(uploaded.name).suffix.lower()
        if suffix not in SUPPORTED:
            st.error(f"只支持 PDF、Word、txt、md，当前文件是 {suffix or '无扩展名'}")
            st.stop()

        if uploaded.size == 0:
            st.error("这个文件是空的，换一个再试")
            st.stop()

        if uploaded.size > 20 * 1024 * 1024:
            st.error(f"这个文件太大（{uploaded.size / 1024 / 1024:.1f} MB），请先拆分")
            st.stop()

        if st.button("入库"):
            # 用“文件名 + 大小”判重：同一文件重传不翻倍，内容变了大小变了才重新入库
            key = f"{uploaded.name}-{uploaded.size}"
            if st.session_state.get("ingested_key") == key:
                st.info("这个文件已经入库过")
            else:
                with st.spinner("切片并入库…"):
                    try:
                        n = ingest(uploaded.name, uploaded.getvalue())
                    except ValueError as e:
                        st.error(str(e))
                        st.stop()
                st.session_state["ingested_key"] = key
                st.success(f"已入库 {n} 张卡片")

    st.caption(f"上传资料：{upload_collection().count()} 张卡片")
    if st.button("清空上传资料", use_container_width=True):
        clear_uploads()
        st.session_state.pop("ingested_key", None)
        st.rerun()
    st.divider()
    if st.button("清空对话", use_container_width=True):
        st.session_state.messages = []
        if HISTORY.exists():
            HISTORY.unlink()
        st.rerun()


# Streamlit 每次交互都从头跑脚本，消息不放 session_state 就会丢
if "messages" not in st.session_state:
    st.session_state.messages = load_history()

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        # 用户消息没有 cards；assistant 的卡片随消息一起存，刷新后才画得出来
        if m.get("cards"):
            show_cards(m["cards"])

question = st.chat_input("输入问题，例如：2025 年 6 月中国网民规模是多少？")

if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.spinner("检索并回答中..."):
        answer, cards, usage = ask_api(question)

    with st.chat_message("assistant"):
        st.markdown(answer)
        show_cards(cards)
        st.caption(f"用了 {len(cards)} 张卡片；token {usage['total_tokens']}")

    # cards 必须一起存，否则刷新后引用框消失
    st.session_state.messages.append(
        {"role": "assistant", "content": answer, "cards": cards}
    )
    save_history(st.session_state.messages)