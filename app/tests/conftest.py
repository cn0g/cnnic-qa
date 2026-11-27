"""pytest 共享配置：收集测试前把 rag/ 和 app/ 加进 sys.path。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # tests → app → 项目根目录
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "rag"))