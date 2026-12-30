"""รู้ว่าเป็นเครื่องยนต์อะไรโดย **ถามตัวเซิร์ฟเวอร์** ไม่ใช่เดาจากชื่อ image/argv

ตารางจับคำใน `fleet/adopt.py` กับ `_ENGINE_IMAGE_HINTS` เดาจากสตริง ซึ่งพลาดได้สองทาง:
ชื่อโมเดลมีชื่อเครื่องยนต์ติดมา (เคสจริง `GLM-5.3-Flash-EXL3-4bpw-TensorFold` ที่เสิร์ฟ
ด้วย image ghcr คนละตัว) และเครื่องยนต์ใหม่ที่ตารางยังไม่รู้จักจะขึ้น unknown ตลอดไป

ไอเดียมาจาก sparkDash (MiaAI-Lab) — "positive-signature first" · ตรวจจริงบนฟลีตนี้
2026-12-30: TensorFold · vLLM · SGLang ตอบ `owned_by` เป็นชื่อตัวเองทั้งสามตัว

เทสนี้ยกเซิร์ฟเวอร์ HTTP จริงขึ้นมาตอบ แทนการ mock — คำตอบปลอมที่เขียนเองพิสูจน์แค่ว่า
เราอ่านของที่เราเขียนได้ ไม่ได้พิสูจน์ว่าโค้ดคุยกับของจริงเป็น
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from lmds.fleet.manager import engine_from_http


def _serve(routes: dict[str, tuple[int, object]]):
    """ยกเซิร์ฟเวอร์ที่ตอบตาม routes — คืน (port, stop)"""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            status, body = routes.get(self.path, (404, {"error": "no"}))
            raw = json.dumps(body).encode() if not isinstance(body, bytes) else body
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *a):  # เงียบ
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_port, server.shutdown


def _models(owner: str) -> tuple[int, dict]:
    return (200, {"object": "list", "data": [{"id": "m", "object": "model", "owned_by": owner}]})


@pytest.mark.parametrize("owner,expected", [
    ("tensorfold", "tensorfold"),
    ("vllm", "vllm"),
    ("sglang", "sglang"),
])
def test_the_server_names_its_own_engine(owner, expected):
    port, stop = _serve({"/v1/models": _models(owner)})
    try:
        assert engine_from_http(port) == expected
    finally:
        stop()


def test_an_unknown_owner_is_not_guessed():
    """owned_by เป็นชื่อองค์กรก็ได้ (เช่น ชื่อ org บน HF) — ห้ามเดาว่าเป็นเครื่องยนต์"""
    port, stop = _serve({"/v1/models": _models("Mia-AiLab")})
    try:
        assert engine_from_http(port) == ""
    finally:
        stop()


def test_a_server_that_answers_200_on_every_path_is_not_identified():
    """กับดักที่ sparkDash เตือน: บาง engine ตอบ 200 พร้อม JSON ทุก path

    ตอบ 200 แต่ไม่มี owned_by ที่รู้จัก = ไม่ระบุ · ห้ามเดาเอาเองจากการที่มันตอบได้
    """
    port, stop = _serve({"/v1/models": (200, {"anything": True})})
    try:
        assert engine_from_http(port) == ""
    finally:
        stop()


def test_a_non_200_reply_identifies_nothing():
    port, stop = _serve({"/v1/models": (503, {"error": "loading"})})
    try:
        assert engine_from_http(port) == ""
    finally:
        stop()


def test_nothing_listening_returns_empty_without_raising():
    """worker rank ไม่เปิด HTTP — ต้องได้ "" เฉย ๆ ไม่ใช่ขึ้น exception

    เคสจริง FT02: `glm53-spark` เป็น rank 1 ของโมเดลที่กระจายสองเครื่อง (TF_GLM_RANK=1)
    ไม่มี HTTP server เลย
    """
    assert engine_from_http(9) == ""


def test_port_zero_asks_nobody():
    assert engine_from_http(0) == ""


def test_the_cheap_path_is_used_not_health():
    """ต้องยิง /v1/models เท่านั้น — /health ของ SGLang รันโมเดลจริงหนึ่งรอบทุกครั้ง

    ถ้าวันหนึ่งมีคนเปลี่ยนไปใช้ /health เทสนี้จะจับได้ เพราะเซิร์ฟเวอร์นี้ตอบแต่ /health
    """
    port, stop = _serve({"/health": _models("vllm")})   # มีแต่ /health ไม่มี /v1/models
    try:
        assert engine_from_http(port) == "", "ไปยิง /health แทน /v1/models — ปลุก GPU ฟรี"
    finally:
        stop()
