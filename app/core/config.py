"""全局配置：路径与环境变量。"""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import urlparse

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
# DeepSeek 为默认推荐的接入方（Base URL 与模型名见 https://api-docs.deepseek.com）
AI_CONFIG_PATH = DATA_DIR / "ai_config.json"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-flash"
DEEPSEEK_PRO_MODEL = "deepseek-v4-pro"
AI_PRESETS = (
    {"id": "deepseek", "label": "DeepSeek", "base_url": DEEPSEEK_BASE_URL, "model": DEEPSEEK_MODEL},
    {"id": "deepseek-pro", "label": "DeepSeek Pro", "base_url": DEEPSEEK_BASE_URL, "model": DEEPSEEK_PRO_MODEL},
)
AI_BASE_URL = os.getenv("MONET_AI_BASE_URL", "").rstrip("/")
AI_API_KEY = os.getenv("MONET_AI_API_KEY", "") or os.getenv("DEEPSEEK_API_KEY", "")
AI_MODEL = os.getenv("MONET_AI_MODEL", "")
# 只设置了 DEEPSEEK_API_KEY、没写地址和模型时：自动按 DeepSeek 默认配置生效
_DEEPSEEK_ENV_ONLY = (
    not os.getenv("MONET_AI_BASE_URL", "")
    and not os.getenv("MONET_AI_MODEL", "")
    and not os.getenv("MONET_AI_API_KEY", "")
    and bool(os.getenv("DEEPSEEK_API_KEY", ""))
)
AI_BASE_URL = AI_BASE_URL or (DEEPSEEK_BASE_URL if _DEEPSEEK_ENV_ONLY else "")
AI_MODEL = AI_MODEL or (DEEPSEEK_MODEL if _DEEPSEEK_ENV_ONLY else "")
AI_ENABLED = bool(AI_BASE_URL and AI_API_KEY and AI_MODEL)


def is_deepseek(base_url: str | None) -> bool:
    """是否指向 DeepSeek 官方接口（api.deepseek.com）。"""
    try:
        host = (urlparse(str(base_url or "")).hostname or "").lower()
    except ValueError:
        return False
    return host == "deepseek.com" or host.endswith(".deepseek.com")


def normalize_ai_base_url(base_url: str | None) -> str:
    """规整 Base URL：去末尾斜杠；DeepSeek 官方的 /v1 后缀统一去掉（官方文档给的是 https://api.deepseek.com）。"""
    url = str(base_url or "").strip().rstrip("/")
    if is_deepseek(url):
        try:
            parsed = urlparse(url)
            if parsed.path.rstrip("/") in ("", "/v1"):
                return f"{parsed.scheme}://{parsed.netloc}"
        except ValueError:
            pass
    return url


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
    base_url = normalize_ai_base_url(saved.get("base_url") or AI_BASE_URL or "")
    api_key = str(saved.get("api_key") or AI_API_KEY or "").strip()
    model = str(saved.get("model") or AI_MODEL or "").strip()
    # 选了 DeepSeek 却空着模型：按官方默认模型补齐（deepseek-flash）
    if base_url and not model and is_deepseek(base_url):
        model = DEEPSEEK_MODEL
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
    base = normalize_ai_base_url(base_url) or prev.get("base_url", "")
    payload = {
        "base_url": base,
        "api_key": (api_key or "").strip() or prev.get("api_key", ""),
        "model": (model or "").strip() or prev.get("model", "") or (DEEPSEEK_MODEL if is_deepseek(base) else ""),
    }
    AI_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    AI_CONFIG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return get_ai_settings()
