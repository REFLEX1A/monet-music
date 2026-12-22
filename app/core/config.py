"""全局配置：路径与环境变量。"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
MUSIC_DIR = DATA_DIR / "music"
DB_PATH = Path(os.getenv("MONET_DB", str(DATA_DIR / "monet.db")))
STATIC_DIR = ROOT / "static"
COVER_DIR = STATIC_DIR / "covers"
AUDIO_DIR = STATIC_DIR / "audio"
PREVIEW_DIR = ROOT / "preview"


def _load_dotenv() -> None:
    """极简 .env 读取：KEY=VALUE，不覆盖已有环境变量。"""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

# AI 配置（OpenAI 兼容接口；不配置时 AI 电台自动降级为本地规则引擎）
AI_BASE_URL = os.getenv("MONET_AI_BASE_URL", "").rstrip("/")
AI_API_KEY = os.getenv("MONET_AI_API_KEY", "")
AI_MODEL = os.getenv("MONET_AI_MODEL", "")
AI_ENABLED = bool(AI_BASE_URL and AI_API_KEY and AI_MODEL)
