"""`/dashboard` ต้อง parse ผ่าน — เหตุผลเดียวกับ test_console_html_parses.py

build output ของ frontend/ (React+Vite) ถูก commit เข้า src/lmds/web/dashboard_static/ เพราะ
เครื่องที่ติดตั้งผ่าน pip/uv ไม่มี node/npm ให้ build เอง (ดู frontend/README.md) — ไฟล์ที่ commit
ไว้จึง *เป็น* สิ่งที่ลูกค้าจะได้รัน ไม่ใช่แค่ของที่ใช้พัฒนา ต้องยืนยันว่า parse ผ่านจริงแบบเดียวกับ
คอนโซลเดิม ไม่ใช่เชื่อว่า `npm run build` ไม่มี error แล้วพอ
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

DASHBOARD_STATIC = Path(__file__).resolve().parents[1] / "src" / "lmds" / "web" / "dashboard_static"


def test_the_build_output_exists_and_was_committed():
    assert (DASHBOARD_STATIC / "index.html").is_file(), (
        "ไม่มี src/lmds/web/dashboard_static/index.html — ต้อง `cd frontend && npm run build` "
        "แล้ว commit ผลลัพธ์ก่อน เครื่องที่ติดตั้งผ่าน pip จะไม่มี /dashboard เลย"
    )


@pytest.mark.skipif(shutil.which("node") is None, reason="ต้องมี node")
def test_every_built_js_bundle_parses():
    bundles = sorted((DASHBOARD_STATIC / "assets").glob("*.js")) if (DASHBOARD_STATIC / "assets").is_dir() else []
    assert bundles, "ไม่เจอ .js ใน dashboard_static/assets — build output หายไปหรือ path เปลี่ยน"
    for bundle in bundles:
        done = subprocess.run(["node", "--check", str(bundle)], capture_output=True, text=True)
        assert done.returncode == 0, f"{bundle.name} parse ไม่ผ่าน:\n{done.stderr[:2000]}"


def test_the_dashboard_is_mounted_without_breaking_the_console_if_the_build_is_missing(tmp_path, monkeypatch):
    """mount ต้องไม่ทำให้ create_app() ทั้งก้อนล้ม ถ้า build output ยังไม่มี (checkout เก่ากว่า)"""
    pytest.importorskip("fastapi", reason="ส่วนเว็บเป็น optional extra")
    import lmds.web.api as api_module

    monkeypatch.setattr(api_module, "DASHBOARD_STATIC", tmp_path / "does-not-exist")
    app = api_module.create_app()
    assert app is not None
