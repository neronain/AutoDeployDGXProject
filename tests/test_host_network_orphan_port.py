"""container ที่ไม่มีทะเบียนและรัน `--network host` ต้องได้พอร์ตจริง ไม่ใช่ 0

เคสจริง 2026-12-17 บน spark-head: DeepSeek-V4.1 (TensorFold 2 เครื่อง) ที่ kit ของมันสั่ง
`docker run --network host … tensorfold-native serve … --port 8888` LIVE อยู่ และ sparkDash
เห็นที่ 8888 แต่คอนโซล LMDS ขึ้น `dsv41-1017-exl3-tf :0 loading` ตลอด

`docker ps` ของ container ที่ใช้ host network มีคอลัมน์ Ports ว่าง → พอร์ต 0 → endpoint ว่าง และ
`_health_ok` ตอบ False โดยไม่ได้ถามเลย · เทสในไฟล์นี้ป้อน docker จำลองที่ตอบแบบของจริง
แล้วดูผลที่ `discover()` คืนมา ไม่ได้ดูข้อความในซอร์ส
"""

from __future__ import annotations

import importlib
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

manager = importlib.import_module("lmds.fleet.manager")

TAB = chr(9)
DSV41_ARGS = ("tensorfold-native serve /hf/tensorfold-dsv41/45ee5d0f/model --backend cuda "
              "--host 0.0.0.0 --port 8888 --name DeepSeek-V4.1-Flash-1017 --context 1048576 "
              "--parallel 4 --api-key-file /run/secrets/tensorfold-api-key --spill-gib 64")


def _fake_docker(containers: dict[str, tuple[str, str]]):
    """docker จำลอง: ชื่อ → (NetworkMode, Args) · `docker ps` ไม่มีพอร์ตเพราะไม่ได้ publish อะไร"""
    def run(cmd, **kw):
        if cmd[:2] == ["docker", "ps"]:
            rows = [TAB.join([name, "tensorfold-dsv41:exl3-tp2-8a98ae503d85", "", "running"])
                    for name in containers]
            return SimpleNamespace(returncode=0, stdout="\n".join(rows) + "\n", stderr="")
        if cmd[:2] == ["docker", "inspect"]:
            name = cmd[2]
            if name not in containers:
                return SimpleNamespace(returncode=1, stdout="", stderr="No such object")
            mode, args = containers[name]
            fmt = cmd[cmd.index("--format") + 1]
            if "NetworkMode" in fmt:
                return SimpleNamespace(returncode=0, stdout=f"{mode}{TAB}{args}\n", stderr="")
            return SimpleNamespace(returncode=0, stdout=args + "\n", stderr="")
        return SimpleNamespace(returncode=1, stdout="", stderr="unexpected")
    return run


@pytest.fixture
def machine(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("LMDS_BUNDLE_DIRS", raising=False)
    monkeypatch.chdir(home)
    monkeypatch.setattr(manager.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(manager, "_orphan_native", lambda *a, **k: [])
    asked: list[tuple[int, str]] = []

    def health(port, engine="", host="127.0.0.1"):
        asked.append((port, host))
        return port == 8888            # มีแต่ DeepSeek ที่ตอบอยู่จริง
    monkeypatch.setattr(manager, "_health_ok", health)
    return monkeypatch, asked


def test_a_host_network_container_gets_its_serve_port_and_is_healthy(machine):
    monkeypatch, asked = machine
    monkeypatch.setattr(manager.subprocess, "run", _fake_docker({"dsv41-1017-exl3-tf": ("host", DSV41_ARGS)}))

    found = {s.slug: s for s in manager.discover()}

    ds = found["dsv41-1017-exl3-tf"]
    assert ds.port == 8888, "พอร์ตต้องมาจาก --port ของ serve ไม่ใช่ 0"
    assert ds.endpoint == "http://127.0.0.1:8888/v1"
    assert ds.healthy is True, "โมเดลตอบ /health อยู่ ต้องไม่ค้าง 'loading'"
    assert (8888, "127.0.0.1") in asked, "ต้องถามเซิร์ฟเวอร์จริง ไม่ใช่สรุปเอง"


def test_a_bridge_container_does_not_get_an_inside_port_it_cannot_be_reached_on(machine):
    """ไม่ใช่ host network: `--port` คือพอร์ตข้างใน container — ไม่ได้ publish ก็ไม่มีใครฟังที่ host"""
    monkeypatch, _ = machine
    monkeypatch.setattr(manager.subprocess, "run", _fake_docker({"inside-only": ("bridge", DSV41_ARGS)}))

    found = {s.slug: s for s in manager.discover()}

    assert found["inside-only"].port == 0
    assert found["inside-only"].healthy is False


def test_inspect_failing_leaves_the_port_unknown_instead_of_guessing(monkeypatch):
    monkeypatch.setattr(manager.subprocess, "run",
                        lambda cmd, **kw: SimpleNamespace(returncode=1, stdout="", stderr="permission denied"))
    assert manager._host_network_port("anything") == 0


@pytest.mark.parametrize("words, port", [
    (["serve", "/m", "--port", "8888"], 8888),
    (["serve", "/m", "--port=8020", "--host", "0.0.0.0"], 8020),
    (["serve", "/m", "--host", "0.0.0.0"], 0),            # ไม่ได้ระบุ = ไม่รู้ ไม่เดาค่าตั้งต้น
    (["serve", "--port", "abc"], 0),
    (["serve", "--port", "70000"], 0),
    (["serve", "--port"], 0),                              # argv ขาดท้าย
])
def test_port_is_read_from_both_flag_spellings(words, port):
    assert manager._port_from_words(words) == port


# ── ป้ายบนคอนโซล ────────────────────────────────────────────────────────────────
# rank ที่สองของ TensorFold 2 เครื่อง (`tf-dsv41-lanes` บน spark-worker) คุยกับ head ทาง RDMA
# ไม่เปิด HTTP และไม่มี `--port` · พอร์ตจึงเป็น 0 อย่างถูกต้อง แต่คอนโซลเคยขึ้น "loading" ไปตลอด
CONSOLE = Path(__file__).resolve().parents[1] / "src" / "lmds" / "web" / "static" / "index.html"


def _run_label(cases: list[dict]) -> list[str]:
    page = CONSOLE.read_text(encoding="utf-8")
    start = page.index("function runLabel(m) {")
    end = page.index("\n}", start) + 2
    script = page[start:end] + f"\nconsole.log(JSON.stringify({json.dumps(cases)}.map(runLabel)));\n"
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="ต้องมี node")
def test_a_running_external_container_without_an_api_port_is_not_shown_as_loading():
    labels = _run_label([
        {"running": True, "healthy": False, "external": True, "port": 0},      # rank 1 ของ DeepSeek
        {"running": True, "healthy": True, "external": True, "port": 8888},    # head ที่ตอบ /health
        {"running": True, "healthy": False, "external": True, "port": 8888},  # มีพอร์ตแต่ยังไม่ตอบ = กำลังขึ้นจริง
        {"running": True, "healthy": False, "external": False, "port": 0},    # ของ LMDS เอง: ไม่เปลี่ยนพฤติกรรม
        {"running": False, "healthy": False, "external": True, "port": 0},
    ])
    assert labels == ["running · no API port", "running", "loading", "loading", "stopped"]


def test_the_new_label_has_a_thai_translation():
    assert '"running · no API port": "' in CONSOLE.read_text(encoding="utf-8")
