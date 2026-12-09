"""เช็คสถานะต้องไม่ไปปลุก GPU

/health ของ SGLang รันโมเดลจริงหนึ่งรอบทุกครั้งที่ถูกเรียก (prefill 1 token) ไม่ใช่แค่
ตอบว่ายังไม่ตาย · LMDS เช็คสถานะเป็นระยะทั้งจาก CLI และหน้าเว็บ โมเดลจึงถูกสั่งคิด
ตลอดเวลาโดยไม่มีใครถามอะไร

เคสจริง 2026-09-01 บน spark-head: ผู้ใช้เห็น GPU 78% ทั้งที่ยังไม่เคยยิงคำสั่งสักครั้ง
log ฝั่งเซิร์ฟเวอร์มีแต่ `GET /health` 11 ครั้งใน 3 นาที กับ `Prefill batch` 11 ครั้ง
ตรงกันหนึ่งต่อหนึ่ง · วัดเทียบแล้ว /v1/models กับ /get_model_info เสีย prefill +0
ส่วน /health กับ /health_generate เสีย +1
"""

import httpx
import pytest

from lmds.fleet import manager


@pytest.fixture
def seen(monkeypatch):
    calls: list[str] = []

    class R:
        status_code = 200

    def fake_get(url, **_):
        calls.append(url)
        return R()

    monkeypatch.setattr(manager.httpx, "get", fake_get)
    return calls


def test_sglang_is_probed_without_running_the_model(seen):
    assert manager._health_ok(8000, "sglang") is True
    assert seen == ["http://127.0.0.1:8000/v1/models"], seen


@pytest.mark.parametrize("engine", ["vllm", "llamacpp", ""])
def test_other_engines_keep_using_health(seen, engine):
    """/health ของสองตัวนั้นถูกอยู่แล้ว และแยก 'กำลังโหลด' (503) ออกจาก 'พร้อม' ได้"""
    assert manager._health_ok(8000, engine) is True
    assert seen == ["http://127.0.0.1:8000/health"], seen


def test_no_port_means_no_request_at_all(seen):
    assert manager._health_ok(0, "sglang") is False
    assert seen == []


def test_a_server_that_refuses_the_connection_is_not_healthy(monkeypatch):
    def boom(url, **_):
        raise httpx.ConnectError("refused")
    monkeypatch.setattr(manager.httpx, "get", boom)
    assert manager._health_ok(8000, "sglang") is False


def test_sglang_images_are_recognised_so_orphans_get_the_cheap_probe():
    """container ที่ LMDS ไม่ได้สร้างเองก็ต้องได้ engine ที่ถูก ไม่งั้นโดน /health เหมือนเดิม"""
    from lmds.fleet.manager import _engine_from_image
    for image in ("lmsysorg/sglang:latest", "scitrera/dgx-spark-sglang-mm:v0",
                  "nvcr.io/nvidia/sglang:26.02-py3"):
        assert _engine_from_image(image) == "sglang", image
    assert _engine_from_image("nvcr.io/nvidia/vllm:26.08-py3") == "vllm"
    assert _engine_from_image("acme/mystery:1") == ""


# ── TensorFold ────────────────────────────────────────────────────────────────
#
# `_ENGINE_IMAGE_HINTS` ไม่ได้แค่ตั้งชื่อเครื่องยนต์ให้สวย — มันเป็น **ประตูเข้าฟลีต**
# คอนเทนเนอร์ที่ไม่ได้ชื่อ `lmds-` และจับเครื่องยนต์จาก image ไม่ได้ จะถูก `continue`
# ทิ้งไปเลย ไม่โผล่ในฟลีต
#
# สำรวจ 2026-12-09: TensorFold รันอยู่ 6 เครื่อง (spark-head · spark-worker · FT01 ·
# FT02 · FT03 · dgx-veerasiam) · สองตัวบน FT01/FT02 ชื่อ `glm53-spark` ไม่มี bundle
# ไหนคุม (bundle ที่นั่นคุม `glm53-exl3-head`/`-worker` ที่หยุดไปแล้ว) → ก่อนมีคำนี้
# ในตาราง LMDS มองไม่เห็นสองตัวนั้นเลย
TF_IMAGES = ("tensorfold:source-imagelibs",
             "tensorfold-glm53-spark:748a4e4e3e89",
             "tensorfold-qwen38:zig-db28187")


def test_tensorfold_images_are_recognised_as_model_servers():
    from lmds.fleet.manager import _engine_from_image
    for image in TF_IMAGES:
        assert _engine_from_image(image) == "tensorfold", image


def test_an_unadopted_tensorfold_container_is_not_dropped_from_the_fleet():
    """ค่าว่างจากตารางนี้ = ถูกข้ามทิ้ง · นี่คือเหตุที่ต้องมีคำนี้ในตาราง"""
    from lmds.fleet.manager import _engine_from_image
    assert _engine_from_image("tensorfold:source-imagelibs") != ""


def test_tensorfold_does_not_steal_other_engines():
    from lmds.fleet.manager import _engine_from_image
    assert _engine_from_image("vllm/vllm-openai:v0.11.0") == "vllm"
    assert _engine_from_image("lmsysorg/sglang:latest") == "sglang"
    assert _engine_from_image("ollama/ollama") == "ollama"
    assert _engine_from_image("portainer/portainer-ce:latest") == ""


def test_tensorfold_wins_over_vllm_when_an_image_mentions_both():
    """ลำดับคือตัวบั๊ก — ยืนยันลำดับตรง ๆ ไม่ใช่แค่ผลลัพธ์"""
    from lmds.fleet.manager import _ENGINE_IMAGE_HINTS, _engine_from_image
    keys = list(_ENGINE_IMAGE_HINTS)
    assert keys.index("tensorfold") < keys.index("vllm")
    assert _engine_from_image("tensorfold-vllm-compat:1") == "tensorfold"
