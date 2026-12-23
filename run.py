"""一键启动入口：python run.py [--port 8000] [--no-browser]

- 端口空闲：启动 uvicorn，并在服务真正就绪后自动打开浏览器（不依赖批处理/PowerShell 编码）。
- 端口已被「一」占用：直接打开浏览器并提示“已在运行”。
- 端口被其他程序占用：给出清晰提示并退出，方便换端口。

环境变量：PORT（默认 8000）、MONET_NO_BROWSER=1（不自动开浏览器）。
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 模块名 -> pip 包名（requirements.txt 全量列表）
REQUIRED_MODULES = {
    "uvicorn": "uvicorn",
    "fastapi": "fastapi",
    "jinja2": "jinja2",
    "PIL": "pillow",
    "mutagen": "mutagen",
    "httpx": "httpx",
    "pydantic": "pydantic",
    "multipart": "python-multipart",
    "imageio_ffmpeg": "imageio-ffmpeg",
}


def _missing_packages() -> list[str]:
    """返回当前解释器缺失的 pip 包名（供缺依赖时给出可读提示）。"""
    import importlib.util

    missing: list[str] = []
    for module, package in REQUIRED_MODULES.items():
        try:
            if importlib.util.find_spec(module) is None:
                missing.append(package)
        except (ImportError, ValueError):
            missing.append(package)
    return missing


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.4):
            return True
    except OSError:
        return False


def _is_monet(host: str, port: int) -> bool:
    """判断端口上的服务是不是本作品（/api/health 返回 status=ok 与 ai_enabled）。"""
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/health", timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data.get("status") == "ok" and "ai_enabled" in data
    except Exception:
        return False


def _lan_ip() -> str | None:
    """本机在局域网中的 IP（手机同一 Wi-Fi 时访问用）。不依赖联网：UDP connect 只查路由。"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def _open_browser_when_ready(url: str, host: str, port: int, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _is_monet(host, port):
            webbrowser.open(url)
            return
        time.sleep(0.25)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="启动「一 · 本地音乐播放器」本地服务")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1，仅本机）")
    parser.add_argument("--lan", action="store_true", help="允许同一 Wi-Fi 下的手机/平板访问（绑定 0.0.0.0）")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")), help="端口（默认 8000）")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        default=bool(os.environ.get("MONET_NO_BROWSER")),
        help="启动后不自动打开浏览器",
    )
    args = parser.parse_args(argv)
    host = "0.0.0.0" if args.lan else args.host
    probe_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{probe_host}:{args.port}/"

    if _port_open(probe_host, args.port):
        if _is_monet(probe_host, args.port):
            print(f"「一」已经在运行：{url}")
            if args.lan:
                ip = _lan_ip()
                if ip:
                    print(f"手机访问（同一 Wi-Fi）：http://{ip}:{args.port}/")
            if not args.no_browser:
                webbrowser.open(url)
            return 0
        print(f"[错误] 端口 {args.port} 已被其他程序占用，无法启动。")
        print(f"       请换个端口，例如：set PORT=8010 && run.bat")
        return 1

    print("正在启动「一」...")
    print(f"启动完成后会自动打开 {url}")
    if host == "0.0.0.0":
        ip = _lan_ip()
        print(f"手机访问（同一 Wi-Fi）：http://{ip}:{args.port}/" if ip else "未检测到局域网 IP，请检查网络连接。")
        print("若手机打不开：确认手机与电脑在同一 Wi-Fi，并允许 Windows 防火墙放行 python。")
    print("保持本窗口打开；关闭窗口或按 Ctrl+C 即停止服务。")
    print()

    missing = _missing_packages()
    if missing:
        print(f"[错误] 当前 Python 缺少运行依赖：{', '.join(missing)}")
        print(f"       解释器：{sys.executable}")
        print("       请在本目录执行下面命令安装后重试：")
        print(f'       "{sys.executable}" -m pip install -r requirements.txt')
        print("       或直接双击 run.bat，它会自动选用依赖齐全的 Python / 自动安装。")
        return 1

    import uvicorn

    if not args.no_browser:
        threading.Thread(
            target=_open_browser_when_ready, args=(url, probe_host, args.port), daemon=True
        ).start()

    try:
        uvicorn.run("app.main:app", host=host, port=args.port, log_level="info")
    except KeyboardInterrupt:
        pass
    except OSError as exc:
        print(f"[错误] 服务启动失败：{exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
