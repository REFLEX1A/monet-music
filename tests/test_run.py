"""启动入口 run.py / run.bat 的回归测试，防止“双击闪退”再次出现。"""
from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import run


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path == "/api/health":
            body = json.dumps({"status": "ok", "ai_enabled": False}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args, **kwargs):  # 静默测试日志
        pass


def test_run_detects_existing_instance(monkeypatch):
    """端口上已经是 Monet Music：不重复启动，返回 0。"""
    server = HTTPServer(("127.0.0.1", 0), _HealthHandler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        opened: list[str] = []
        monkeypatch.setattr(run.webbrowser, "open", lambda url: opened.append(url))
        rc = run.main(["--port", str(port), "--no-browser"])
        assert rc == 0
        assert run._is_monet("127.0.0.1", port) is True
        assert opened == []  # --no-browser 不弹窗
    finally:
        server.shutdown()
        server.server_close()


def test_run_rejects_port_occupied_by_other_app(capsys):
    """端口被别的程序占用：明确报错并返回 1，而不是闪退。"""
    port = _free_port()
    with socket.socket() as blocker:
        blocker.bind(("127.0.0.1", port))
        blocker.listen(1)
        rc = run.main(["--port", str(port), "--no-browser"])
    assert rc == 1
    out = capsys.readouterr().out
    assert "已被其他程序占用" in out
    assert str(port) in out


def test_run_py_helpers_on_closed_port():
    port = _free_port()
    assert run._port_open("127.0.0.1", port) is False
    assert run._is_monet("127.0.0.1", port) is False


def test_run_bat_is_ascii_crlf():
    """run.bat 必须是纯 ASCII + CRLF：中文 Windows 双击解析才稳定（之前闪退的根因）。"""
    raw = (Path(__file__).resolve().parents[1] / "run.bat").read_bytes()
    assert all(b < 128 for b in raw), "run.bat 含非 ASCII 字符，cmd 默认代码页下可能解析失败"
    assert b"\r\n" in raw
    assert raw.count(b"\n") == raw.count(b"\r\n"), "run.bat 存在裸 LF，双击时 cmd 可能异常退出"
    text = raw.decode("ascii")
    assert "run.py" in text  # 实际调用为 "%PY_EXE%" %PY_ARGS% run.py
    # 必须带 Python 自动查找逻辑（PATH → py → .venv → WorkBuddy 运行时 → 常见安装目录）
    assert "workbuddy\\binaries\\python" in text
    assert "set \"PY_EXE=" in text
