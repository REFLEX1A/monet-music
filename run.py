"""一键启动入口：python run.py [--port 8000] [--no-browser]

- 端口空闲：启动 uvicorn，并在服务真正就绪后自动打开浏览器（不依赖批处理/PowerShell 编码）。
- 端口已被 Monet Music 占用：直接打开浏览器并提示“已在运行”。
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
    parser = argparse.ArgumentParser(description="启动 Monet Music 本地服务")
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
            print(f"Monet Music 已经在运行：{url}")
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

    print("正在启动 Monet Music ...")
    print(f"启动完成后会自动打开 {url}")
    if host == "0.0.0.0":
        ip = _lan_ip()
        print(f"手机访问（同一 Wi-Fi）：http://{ip}:{args.port}/" if ip else "未检测到局域网 IP，请检查网络连接。")
        print("若手机打不开：确认手机与电脑在同一 Wi-Fi，并允许 Windows 防火墙放行 python。")
    print("保持本窗口打开；关闭窗口或按 Ctrl+C 即停止服务。")
    print()

    import uvicorn  # 延迟导入：缺依赖时能看到完整报错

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
