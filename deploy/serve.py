r"""云端统一入口：一个容器里同时跑 API 和网页。

本机预演（在项目根目录）：
    .venv\Scripts\python.exe deploy\serve.py
浏览器打开 http://127.0.0.1:8501

云托管只给一个容器、一个端口，所以：
    - API 监听 127.0.0.1:8000，只有容器内部能访问；
    - 网页监听 0.0.0.0:8501，云托管把这个端口暴露到公网。
"""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / "data" / "local"
PORT = os.environ.get("PORT", "8501")
API_URL = "http://127.0.0.1:8000"


def wait_api(timeout=60):
    """每 1 秒探一次 /health，通了再启动网页，避免第一问就报“接口没启动”。"""
    for _ in range(timeout):
        try:
            urllib.request.urlopen(API_URL + "/health", timeout=1)
            return True
        except Exception:
            time.sleep(1)
    return False


def main():
    LOCAL.mkdir(parents=True, exist_ok=True)

    api = subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "api:app",
            "--app-dir", "app",
            "--host", "127.0.0.1", "--port", "8000",
            "--log-level", "warning",
        ],
        cwd=ROOT,
    )

    if not wait_api():
        # 不直接退出：网页还能打开，日志里能看到 API 为什么没起来
        print("API 没在 60 秒内就绪，退出码：", api.poll(), flush=True)

    web = subprocess.Popen(
        [
            sys.executable, "-m", "streamlit", "run", "app/app.py",
            "--server.address", "0.0.0.0",
            "--server.port", PORT,
            "--server.headless", "true",
            "--browser.gatherUsageStats", "false",
        ],
        cwd=ROOT,
    )

    # 网页进程退出 → 容器结束；API 子进程随容器一起被回收
    sys.exit(web.wait())


if __name__ == "__main__":
    main()