"""全局配置：路径与环境变量。"""
from __future__ import annotations

import json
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

# AI 配置（OpenAI 兼容接口；不配置时歌曲分析自动降级为本地规则引擎）
# 默认值来自环境变量 / .env；页面「API 设置」保存的 data/ai_config.json 优先级更高
AI_CONFIG_PATH = DATA_DIR / "ai_config.json"
AI_BASE_URL = os.getenv("MONET_AI_BASE_URL", "").rstrip("/")
AI_API_KEY = os.getenv("MONET_AI_API_KEY", "")
AI_MODEL = os.getenv("MONET_AI_MODEL", "")
AI_ENABLED = bool(AI_BASE_URL and AI_API_KEY and AI_MODEL)


def _read_ai_file() -> dict:
    """读取页面保存的接口配置；文件缺失或损坏时当作没有。"""
    try:
        if AI_CONFIG_PATH.exists():
            data = json.loads(AI_CONFIG_PATH.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        pass
    return {}


def get_ai_settings() -> dict:
    """当前生效的 AI 接口配置：data/ai_config.json 覆盖 .env / 环境变量。

    返回 base_url / api_key / model / enabled / source（env / file / none）。
    """
    saved = _read_ai_file()
    base_url = str(saved.get("base_url") or AI_BASE_URL or "").strip().rstrip("/")
    api_key = str(saved.get("api_key") or AI_API_KEY or "").strip()
    model = str(saved.get("model") or AI_MODEL or "").strip()
    enabled = bool(base_url and api_key and model)
    if saved:
        source = "file"
    elif enabled:
        source = "env"
    else:
        source = "none"
    return {
        "base_url": base_url,
        "api_key": api_key,
        "model": model,
        "enabled": enabled,
        "source": source,
    }


def save_ai_settings(*, base_url: str = "", api_key: str = "", model: str = "", clear: bool = False) -> dict:
    """保存页面里填写的接口配置并返回生效配置。

    - 传入空字符串表示保持原值（API Key 不回显，留空即保留已保存的 Key）；
    - clear=True 删除本地配置文件，回退到 .env / 环境变量。
    """
    if clear:
        try:
            AI_CONFIG_PATH.unlink()
        except FileNotFoundError:
            pass
        return get_ai_settings()

    prev = _read_ai_file()
    payload = {
        "base_url": (base_url or "").strip().rstrip("/") or prev.get("base_url", ""),
        "api_key": (api_key or "").strip() or prev.get("api_key", ""),
        "model": (model or "").strip() or prev.get("model", ""),
    }
    AI_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    AI_CONFIG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return get_ai_settings()
