"""เก็บ time-series สั้น ๆ ของ GPU/usage ไว้ในหน่วยความจำ — LMDS ไม่มี TSDB ระยะยาว

ตัวเลือกที่ตั้งใจเลือกไว้สำหรับ v1 (กราฟบน `/dashboard`):

  - **เก็บในหน่วยความจำของ process เดียว** เหมือน web/state.py — รีสตาร์ต `lmds-web` แล้ว
    ประวัติหายไป ยอมรับได้เพราะของที่ต้องคงอยู่ข้ามรีสตาร์ตคือของจริงบนเครื่อง (nodes.yaml,
    bundle) ไม่ใช่กราฟเทรนด์ — ไม่คุ้มที่จะเพิ่มไฟล์ + rollup logic ตั้งแต่รอบแรก
  - **สุ่มตัวอย่างทุก 2 นาที** (`SAMPLE_INTERVAL`) — อิสระจาก LOCAL_INTERVAL/NODE_INTERVAL ของ
    refresher (3/15 วิ) เพราะถี่เท่านั้นจะได้กราฟฟันเลื่อยจาก jitter ของ SSH ไม่ใช่การเปลี่ยนแปลงจริง
  - **เก็บ 48 ชั่วโมง ไม่มี rollup ระยะยาว** → 1440 จุดต่อ series ต่อเครื่อง เล็กพอเก็บทั้งฟลีต
    16 เครื่องในหน่วยความจำได้สบาย (`deque(maxlen=MAX_POINTS)`)

อ่านจากแคชของ state.STORE เท่านั้น (เหตุผลเดียวกับ web/health.py, web/usage.py) — ไม่ยิง SSH เพิ่มเอง
และไม่ทำให้ snapshot ของหน้าเว็บช้าลงแม้แต่ ms เดียว
"""

from __future__ import annotations

import threading
import time
from collections import deque

from lmds.web import state

SAMPLE_INTERVAL = 120.0
RETENTION_HOURS = 48
MAX_POINTS = int(RETENTION_HOURS * 3600 / SAMPLE_INTERVAL)  # 1440


def _sample_entry(entry: dict) -> dict | None:
    """payload รูปเดียวกับ snapshot["host"]/snapshot["nodes"][name] → จุดเดียวของ series

    None = ไม่มีข้อมูลให้เก็บตอนนี้ (เครื่องต่อไม่ได้/ยังไม่สำรวจรอบแรก) — ข้าม ไม่ใช่เก็บเป็นศูนย์
    (หลักเดียวกับทุกไฟล์ใน web/: None = ไม่รู้ ไม่ใช่ปกติ)
    """
    data = entry.get("data")
    if not data:
        return None
    host = data.get("host") or {}
    usage: dict[str, dict] = {}
    for model in data.get("models") or []:
        u = model.get("usage")
        slug = model.get("slug")
        if u is not None and slug:
            usage[slug] = {
                "requests_24h": u.get("requests_24h"),
                "prompt_tokens_24h": u.get("prompt_tokens_24h"),
                "generated_tokens_24h": u.get("generated_tokens_24h"),
            }
    ram_total, ram_used = host.get("ram_total_gb"), host.get("ram_used_gb")
    return {
        "ts": time.time(),
        "gpus": [
            {
                "temperature_c": gpu.get("temperature_c"),
                "power_w": gpu.get("power_w"),
                "utilization_pct": gpu.get("utilization_pct"),
            }
            for gpu in host.get("gpus") or []
        ],
        "ram_free_gb": round(ram_total - ram_used, 1) if ram_total is not None and ram_used is not None else None,
        "disk_free_gb": host.get("disk_free_gb"),
        "usage": usage,
    }


class _Series:
    """ring buffer ต่อชื่อเครื่อง (`"_host"` สำหรับ hub เอง, ชื่อ node สำหรับที่เหลือ)"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_name: dict[str, deque] = {}

    def append(self, name: str, point: dict) -> None:
        with self._lock:
            self._by_name.setdefault(name, deque(maxlen=MAX_POINTS)).append(point)

    def get(self, name: str) -> list[dict]:
        with self._lock:
            return list(self._by_name.get(name, ()))

    def all(self) -> dict[str, list[dict]]:
        with self._lock:
            return {name: list(points) for name, points in self._by_name.items()}

    def drop_missing(self, keep: set[str]) -> None:
        """node ที่ถูกลบออกจากทะเบียน — เลิกเก็บประวัติให้ ไม่งั้นกองค้างไปเรื่อย ๆ"""
        with self._lock:
            for name in [n for n in self._by_name if n not in keep]:
                del self._by_name[name]

    def clear(self) -> None:
        with self._lock:
            self._by_name.clear()


_series = _Series()


def record_now(snapshot: dict | None = None) -> None:
    """เก็บจุดเดียวจากแคชปัจจุบัน — เรียกเองได้ในเทส หรือจาก sampler loop เบื้องหลัง"""
    snapshot = state.STORE.snapshot() if snapshot is None else snapshot
    point = _sample_entry(snapshot["host"])
    if point is not None:
        _series.append("_host", point)
    for name, entry in snapshot["nodes"].items():
        point = _sample_entry(entry)
        if point is not None:
            _series.append(name, point)
    _series.drop_missing({"_host", *snapshot["nodes"].keys()})


def fleet_series() -> dict:
    """ประวัติของเครื่องนี้ + ทุก node ที่เคยเก็บได้ พร้อมค่าที่ใช้สุ่มตัวอย่าง — หน้าเว็บต้องรู้
    คาบและช่วงเวลาที่เก็บจริง ไม่ใช่เดาจากจำนวนจุด"""
    all_series = _series.all()
    return {
        "retention_hours": RETENTION_HOURS,
        "interval_seconds": SAMPLE_INTERVAL,
        "host": all_series.pop("_host", []),
        "nodes": all_series,
    }


_thread: threading.Thread | None = None
_stop = threading.Event()


def _loop(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            record_now()
        except Exception:  # noqa: BLE001 — รอบเดียวพังไม่ควรหยุดการเก็บของเครื่องอื่นที่เหลือ
            pass
        stop.wait(SAMPLE_INTERVAL)


def start_sampler() -> None:
    """เริ่มตัวสุ่มตัวอย่างเบื้องหลัง — เรียกซ้ำได้ ไม่สร้าง thread ซ้อน (แบบเดียวกับ start_refresher)"""
    global _thread
    if _thread is not None and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, args=(_stop,), daemon=True, name="lmds-history")
    _thread.start()


def stop_sampler(wait: float = 5.0) -> None:
    global _thread
    _stop.set()
    if _thread is not None:
        _thread.join(timeout=wait)
    _thread = None
