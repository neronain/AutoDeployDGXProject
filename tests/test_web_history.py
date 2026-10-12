"""web/history.py — ring buffer ของกราฟเทรนด์บน /dashboard

ยืนยันของจริง (จุดเก็บมีค่าตรงกับ snapshot ที่ป้อนเข้าไป, maxlen ตัดของเก่าออกจริง, node ที่
หายจากทะเบียนถูกเลิกเก็บจริง) ไม่ใช่แค่ "ไม่ throw" — ตามกฎของสคีลนี้: หน้าจอ/ไม่มี error ไม่ใช่หลักฐาน
"""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="ส่วนเว็บเป็น optional extra")

from lmds.web import history  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_series():
    history._series.clear()
    yield
    history._series.clear()


def _entry(*, host=None, models=None, has_data=True):
    return {
        "data": {"host": host or {}, "models": models or []} if has_data else None,
        "error": "",
        "age_seconds": 0.0,
        "stale": not has_data,
    }


def test_an_entry_with_no_data_yet_is_skipped_not_zeroed():
    assert history._sample_entry(_entry(has_data=False)) is None


def test_a_real_entry_is_turned_into_one_point_with_gpu_ram_disk_and_usage():
    entry = _entry(
        host={
            "gpus": [{"temperature_c": 61.5, "power_w": 140.0, "utilization_pct": 83}],
            "ram_total_gb": 128.0, "ram_used_gb": 96.0, "disk_free_gb": 512.0,
        },
        models=[{"slug": "gemma-4", "usage": {
            "requests_24h": 406, "prompt_tokens_24h": 338000, "generated_tokens_24h": 254000,
        }}],
    )
    point = history._sample_entry(entry)
    assert point["gpus"] == [{"temperature_c": 61.5, "power_w": 140.0, "utilization_pct": 83}]
    assert point["ram_free_gb"] == 32.0
    assert point["disk_free_gb"] == 512.0
    assert point["usage"]["gemma-4"] == {
        "requests_24h": 406, "prompt_tokens_24h": 338000, "generated_tokens_24h": 254000,
    }


def test_a_model_without_usage_data_is_left_out_of_the_point_not_zeroed():
    """usage None = โมเดลไม่ได้รัน/อ่านไม่ได้ (ดู inventory.request_usage) — รวมเป็นศูนย์จะโกหกว่ามี traffic"""
    entry = _entry(host={"gpus": []}, models=[{"slug": "idle-model", "usage": None}])
    point = history._sample_entry(entry)
    assert point["usage"] == {}


def test_ram_free_is_none_when_either_side_is_unreported():
    entry = _entry(host={"gpus": [], "ram_total_gb": None, "ram_used_gb": 10.0})
    assert history._sample_entry(entry)["ram_free_gb"] is None


def test_record_now_files_the_hub_under_host_and_each_node_under_its_own_name():
    snapshot = {
        "host": _entry(host={"gpus": []}),
        "nodes": {
            "msi-1": _entry(host={"gpus": [{"temperature_c": 55.0, "power_w": None, "utilization_pct": None}]}),
            "msi-2": _entry(has_data=False),  # ยังต่อไม่ได้ครั้งแรก — ต้องไม่ถูกเก็บเป็นจุด
        },
    }
    history.record_now(snapshot)
    series = history.fleet_series()
    assert len(series["host"]) == 1
    assert len(series["nodes"]["msi-1"]) == 1
    assert "msi-2" not in series["nodes"]


def test_the_buffer_keeps_only_the_newest_max_points_per_series():
    for i in range(history.MAX_POINTS + 50):
        history._series.append("msi-1", {"ts": i})
    kept = history._series.get("msi-1")
    assert len(kept) == history.MAX_POINTS
    assert kept[0]["ts"] == 50  # ของเก่าสุด 50 จุดถูกตัดออกไปแล้ว
    assert kept[-1]["ts"] == history.MAX_POINTS + 49


def test_a_node_removed_from_the_registry_loses_its_history_on_the_next_sample():
    history._series.append("gone-node", {"ts": 1})
    history.record_now({"host": _entry(has_data=False), "nodes": {}})
    assert history.fleet_series()["nodes"] == {}


def test_fleet_series_reports_the_sampling_schedule_so_the_ui_does_not_guess_it():
    series = history.fleet_series()
    assert series["retention_hours"] == history.RETENTION_HOURS
    assert series["interval_seconds"] == history.SAMPLE_INTERVAL
