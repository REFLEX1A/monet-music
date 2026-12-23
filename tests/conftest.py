"""pytest 全局夹具：干净仓库首次运行测试前先准备演示数据库。

与首次启动时的自检（app.main.lifespan → seed.ensure_seeded）一致：
若 data/monet.db 不存在则自动建库并写入演示曲目《無能》，
这样「git clone 后直接 pytest」不会因为库文件被 .gitignore 排除而失败。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

from app.services import seed  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _ensure_demo_database():
    seed.ensure_seeded()
