"""Web UI — หน้าเดียวสำหรับคุม fleet + doctor (เฟส 2)

ชั้นนี้ไม่มี logic ของตัวเอง: เรียก core เดิมทั้งหมด (hardware / fleet / doctor)
แล้วแปลงเป็น JSON เท่านั้น — อะไรที่ CLI ทำได้ เว็บต้องได้ผลเหมือนกันเป๊ะ

ความปลอดภัย (ตาม PRD §9): หน้านี้สั่ง start/stop โมเดลได้ จึง
- bind 127.0.0.1 เป็นค่าเริ่มต้น — ต้องตั้งใจเปิดออก network เอง
- ตั้ง token ได้ และถ้า bind ออก network โดยไม่มี token จะเตือนเสียงดัง
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import secrets
import shlex
import threading
import time
import unicodedata
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

import lmds
from lmds.config import SettingsError
from lmds.shellsafe import BUNDLE_SLUG
from lmds.web import logstream, state

STATIC = Path(__file__).parent / "static"
# dashboard ใหม่ (React+Vite, sparkDash-style) — build output ที่ commit ไว้ใน repo เอง เพราะ
# เครื่องที่ติดตั้งผ่าน pip/uv ไม่มี node/npm ให้ build ตอน install (ดู frontend/README.md)
DASHBOARD_STATIC = Path(__file__).parent / "dashboard_static"

# ถี่แค่ไหนถึงจะเช็คว่ามีอะไรเปลี่ยน — แค่เทียบ int ในหน่วยความจำ ไม่แตะ SSH
# ลายเซ็นของ process นี้ — สุ่มใหม่ทุกครั้งที่ import ซึ่งคือทุกครั้งที่บริการเริ่มใหม่
# หน้าเว็บเทียบค่านี้เพื่อรู้ว่า restart เสร็จแล้วจริง โดยไม่ต้องพึ่งว่า commit เปลี่ยนไหม
_BOOT_ID = secrets.token_hex(8)

_EVENT_TICK = 0.5
_EVENT_KEEPALIVE = 15.0


def _timestamp() -> str:
    from datetime import datetime

    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _host_payload() -> dict:
    from lmds.inventory import host_payload

    return host_payload()


def _active_job(slug: str) -> dict | None:
    from . import jobs

    job = jobs.active_for(slug)
    return {"id": job.id, "command": job.command} if job else None


def _model_payload(server) -> dict:
    from lmds.inventory import model_payload

    return model_payload(server, _active_job(server.slug))


# กันเดา token: token สั้นสุด 8 ตัวที่ผู้ใช้ตั้งเองอาจเป็นคำที่เดาได้ ถ้ายิงได้ไม่จำกัด
# บอตในวง network เดาจนเจอได้ · หน่วงเป็นขั้นตามจำนวนครั้งที่ผิดติดกันจาก IP เดียวกัน
_FAIL_WINDOW = 300.0      # ลืมความผิดพลาดหลังเงียบไป 5 นาที
_FAIL_FREE = 5            # ผิดได้เท่านี้ก่อนโดนหน่วง (พิมพ์ผิดจริง ๆ ไม่ควรโดนลงโทษ)
_FAIL_LOCK_MAX = 60.0     # หน่วงสูงสุดต่อครั้ง
_GUESS_MEMORY = 32        # จำ token ผิดที่เคยเห็นต่อ IP ได้เท่านี้ตัว (เก็บเป็น digest) — เกินแล้วตัวเก่าสุดหลุด


class _Attempts:
    """นับความพยายามที่ผิดต่อ IP — อยู่ในหน่วยความจำของ process เดียว พอสำหรับงานนี้

    **นับ "การเดา" ไม่ใช่ "คำขอที่ถูกปฏิเสธ"** (audit หน้าเว็บ 2026-10):

    เปลี่ยน token ที่ hub ระหว่างที่มีแท็บเปิดค้างอยู่ → แท็บนั้น poll ต่อด้วย token เก่าทุก 5 วิ · เดิมทุกคำขอ
    ถูกนับเป็นการเดาผิด ห้าครั้งก็ล็อกทั้ง IP — ทุกแท็บและทุกคนหลัง NAT เดียวกัน รวมถึงคนที่กำลังกรอก
    token ที่ **ถูกต้อง** (ได้ 429) · แต่ token เก่าที่ถูกยื่นซ้ำ ๆ ไม่ได้บอกอะไรผู้โจมตีเพิ่มเลย: คำตอบของ
    ครั้งที่สองเหมือนครั้งแรกทุกตัวอักษร สิ่งที่ต้องจำกัดคือจำนวน *ค่าที่ต่างกัน* ที่ลองได้ต่อหน่วยเวลา

    - `POST /api/auth` (กด Sign in เอง) — นับทุกครั้งเหมือนเดิม ไม่ว่าจะซ้ำหรือไม่
    - คำขออื่นที่พก token ผิด — นับเฉพาะ **ค่าที่ยังไม่เคยเห็น** จาก IP นั้นในหน้าต่างเวลาเดียวกัน
      (เดา token ทาง header/`?token=` ของ endpoint ไหนก็ตาม จึงยังชนเพดานเดิมที่ค่าที่ 6)
    - คำขอที่ไม่พก token เลย — ไม่ใช่การเดา ไม่นับ (ได้ 401 ตามเดิม)

    ค่าที่เห็นเก็บเป็น digest ที่ใส่ key สุ่มต่อ process — token ผิดอาจเป็น token *เก่าที่เคยถูก* หรือ token จริง
    ที่พิมพ์ตกไปตัวเดียว จึงไม่เก็บตัวมันเองไว้ในหน่วยความจำ
    """

    def __init__(self) -> None:
        self._by_ip: dict[str, tuple[int, float]] = {}
        self._seen: dict[str, dict[bytes, None]] = {}     # ip -> digest ของ token ผิดที่เห็นแล้ว (เรียงตามเวลา)
        self._key = secrets.token_bytes(16)
        self._lock = threading.Lock()

    def locked_for(self, ip: str) -> float:
        count, last = self._by_ip.get(ip, (0, 0.0))
        if count <= _FAIL_FREE or time.time() - last > _FAIL_WINDOW:
            return 0.0
        wait = min(2.0 ** (count - _FAIL_FREE), _FAIL_LOCK_MAX)
        remaining = wait - (time.time() - last)
        return max(0.0, remaining)

    def failed(self, ip: str, supplied: str = "", explicit: bool = True) -> None:
        import hashlib

        # route แบบ sync รันใน threadpool — แท็บเก่าที่ยิงพร้อมกันหลายคำขอมาถึงตรงนี้พร้อมกันจริง
        with self._lock:
            count, last = self._by_ip.get(ip, (0, 0.0))
            if time.time() - last > _FAIL_WINDOW:
                # เงียบไปนานพอ = เริ่มนับใหม่ และลืมค่าที่เคยเห็นไปด้วยกัน (สองอย่างนี้ต้องหมดอายุพร้อมกัน
                # ไม่งั้น token เก่าที่ถูกลืมจะกลับมานับซ้ำทับยอดเดิม)
                count = 0
                self._seen.pop(ip, None)
            if not explicit:
                if not supplied:
                    return
                mark = hashlib.blake2b(supplied.encode("utf-8", "replace"), key=self._key, digest_size=8).digest()
                seen = self._seen.setdefault(ip, {})
                if mark in seen:
                    return
                seen[mark] = None
                while len(seen) > _GUESS_MEMORY:
                    seen.pop(next(iter(seen)), None)
            self._by_ip[ip] = (count + 1, time.time())

    def passed(self, ip: str) -> None:
        with self._lock:
            self._by_ip.pop(ip, None)
            self._seen.pop(ip, None)


# ── เทียบ token ──
#
# audit 2026-10: `secrets.compare_digest(str, str)` โยน TypeError เมื่อมีอักขระนอก ASCII ·
# `lmds web --token` รับ passphrase ภาษาไทยโดยตั้งใจ (daemon.validate_token) ผลคือ
#   · ตั้ง token ไทย → ทุกคำขอที่ผ่าน guard ตอบ 500 รวมทั้งตัวที่ถูก ขณะที่ `lmds web` บอกว่าเปิดแล้ว
#   · token ASCII + เดาด้วยค่าที่ไม่ใช่ ASCII → 500 ก่อนถึง attempts.failed จึงไม่เคยนับเข้า lockout
# เทียบ digest ของไบต์ UTF-8 แทน: ไม่มีชนิดไหนทำให้ระเบิด และไม่รั่วความยาวของ token
class TokenUnusable(ValueError):
    """token ที่ตั้งไว้ไม่มีทางถูกยืนยันได้ — หน้าเว็บต้องไม่ขึ้นด้วย token แบบนี้"""


def _token_digest(text: str) -> bytes:
    # NFC: "é" ที่พิมพ์บนเครื่องหนึ่งอาจเป็นสองจุดรหัส อีกเครื่องเป็นจุดเดียว — ต้องนับเป็น passphrase เดียวกัน
    # surrogatepass: ค่าที่ client ส่งมาจะเพี้ยนแค่ไหนก็ต้องเทียบได้ (แล้วไม่ตรง) ไม่ใช่โยน error
    normal = unicodedata.normalize("NFC", text if isinstance(text, str) else "")
    return hashlib.sha256(normal.encode("utf-8", "surrogatepass")).digest()


def token_matches(supplied: str, token: str) -> bool:
    """เทียบ token ในเวลาคงที่ — รับทุกสตริง ไม่โยน error ไม่ว่าจะมีอักขระอะไร"""
    return secrets.compare_digest(_token_digest(supplied), _token_digest(token))


def supplied_token(request: Request) -> str:
    """token ที่คำขอนี้แนบมา — header `x-lmds-token` ก่อน แล้ว `?token=` (EventSource ใส่ header ไม่ได้)

    header ของ HTTP เป็นไบต์ · ASGI ถอดเป็น latin-1 ให้ทุกครั้ง ส่วน client (curl · หน้าเว็บ) ส่งไบต์
    UTF-8 ของ token มา — ถอดกลับเป็น UTF-8 ก่อนเทียบ · ถอดไม่ได้ = ไม่ใช่ token ของเราอยู่แล้ว
    ส่งต่อไปให้เทียบแล้วไม่ตรง (นับเข้า lockout ตามปกติ)
    """
    raw = request.headers.get("x-lmds-token")
    if raw:
        try:
            return raw.encode("latin-1").decode("utf-8")
        except UnicodeError:
            return raw
    return request.query_params.get("token", "")


def _selfcheck_token(guard, token: str) -> None:
    """ส่ง token ของตัวเองผ่าน guard ตัวจริงทั้งทาง header และทาง ?token= — ไม่ผ่าน = TokenUnusable

    ใช้ guard ตัวที่จะเฝ้าคำขอจริง ไม่ใช่ตรรกะสำเนา: วันที่ guard เปลี่ยนแล้วมี token รูปแบบไหน
    ที่มันยืนยันไม่ได้ (เคส 2026-10 คือ token ที่ไม่ใช่ ASCII) process จะไม่ขึ้น แทนที่จะขึ้นแล้วตอบ
    500/401 ให้ทุกคน · token จาก environment ที่มีไบต์ซึ่งไม่ใช่ UTF-8 ก็ตกที่นี่ (ไม่มี client ไหนส่งได้)
    """
    from urllib.parse import quote

    try:
        if token != token.strip() or any(ord(ch) < 32 or ord(ch) == 127 for ch in token):
            raise ValueError("มีช่องว่างหัวท้ายหรือตัวควบคุม — header ของ HTTP ส่งค่านี้ไม่ได้")
        wire = token.encode("utf-8")
        probes = (
            {"headers": [(b"x-lmds-token", wire)], "query_string": b""},
            {"headers": [], "query_string": b"token=" + quote(wire, safe="").encode("ascii")},
        )
        for probe in probes:
            guard(Request({"type": "http", "method": "POST", "path": "/api/auth",
                           "client": ("selfcheck", 0), **probe}))
    except Exception as exc:  # noqa: BLE001 — อะไรก็ตามที่ทำให้ guard ไม่ยอมรับ token ของตัวเอง
        reason = getattr(exc, "detail", None) or str(exc) or type(exc).__name__
        raise TokenUnusable(
            f"token ของหน้าเว็บใช้ไม่ได้ — guard ยืนยันค่านี้ไม่ได้ ({reason}) · "
            "ตั้งใหม่: lmds web --new-token หรือ lmds web --token <ค่าใหม่>"
        ) from exc


def _running_unit() -> str:
    """unit ที่ process ของเว็บนี้อยู่ — ว่างเมื่อไม่ได้รันใต้ systemd

    ใช้ชื่อจริงดีกว่าค่า default: เครื่องที่ติดตั้งด้วยชื่ออื่นจะได้ restart ถูกตัว
    """
    from pathlib import Path as _P

    try:
        text = _P("/proc/self/cgroup").read_text(encoding="utf-8")
    except OSError:
        return ""
    for line in text.splitlines():
        part = line.rsplit("/", 1)[-1].strip()
        if part.endswith(".service"):
            return part
    return ""


# slug ที่รับจาก URL ถูกต่อเป็นคำสั่ง shell ไปรันบนเครื่องอื่น (ls -d ~/bundles/<slug>,
# echo 'ไม่พบ bundle <slug>') และเป็นชื่อไฟล์ (<slug>.zip) · shlex.quote ครอบไว้บางจุดแต่ไม่ทุกจุด —
# review 2026-09-04 พบ echo ที่ใส่ slug ดิบ ๆ ใน single quote ซึ่ง `x';id;'` ทะลุออกมาได้
# ตรวจรูปแบบตั้งแต่ปากทางแทนที่จะไล่ quote ทีละบรรทัด: slug ของ bundle ที่ LMDS สร้างมีแค่ตัวพวกนี้
# ตัว regex อยู่ที่ shellsafe.BUNDLE_SLUG — ปากทางของ MCP (`lmds mcp`) ใช้ตัวเดียวกัน
_SLUG_OK = BUNDLE_SLUG


def _check_slug(slug: str) -> str:
    """slug ต้องเป็นชื่อ bundle ที่ปลอดภัยพอจะไปอยู่ในคำสั่ง shell/ชื่อไฟล์ — ไม่ผ่าน = 400"""
    if not _SLUG_OK.fullmatch(slug or ""):
        # เดิมตัดโชว์ 40 ตัวเสมอ — slug ที่ยาวเกินจึงขึ้นบนจอเป็นชื่อครึ่งท่อนลงท้ายด้วยขีด ดูเหมือน
        # "ชื่อมีอักขระต้องห้าม" ทั้งที่ปัญหาคือความยาว (เคสจริง 2026-09-08 hub aicontrol → MSI10)
        shown = slug if len(slug or "") <= 72 else f"{slug[:69]}…"
        why = ("ยาว {n} ตัว (เกิน 64)".format(n=len(slug))
               if len(slug or "") > 64 else "ใช้ได้เฉพาะ a-z A-Z 0-9 . _ - และขึ้นต้นด้วยตัวอักษร/ตัวเลข")
        raise HTTPException(
            status_code=400,
            detail=f"ชื่อโมเดล (slug) ไม่ถูกต้อง: {shown!r} — {why} · ตั้งชื่อสั้นลงตอน deploy: lmds deploy <repo> --name <slug>",
        )
    return slug


# ── รูปร่างของ body — ด่านเดียวสำหรับทุก route ที่เปลี่ยนสถานะ ──
#
# audit 2026-10: `{"name": 5}` ไปถึง `(body.get("name") or "").strip()` แล้วระเบิดเป็น AttributeError
# → 500 เปล่า ๆ บน route ที่เปลี่ยนสถานะ 8 ตัว (PUT /api/provider · POST /api/secrets/hf ·
# /api/cluster/write|pair|apply · …/clone · PATCH /api/nodes/{name}) · คนกรอกผิดชนิดควรได้ 400 ที่บอกว่า
# ฟิลด์ไหนผิด ไม่ใช่ "Internal Server Error" · ใช้ตัวช่วยชุดนี้แทน try/except รายบรรทัด — route ใหม่ที่
# อ่าน body ผ่านตัวช่วยจะไม่มีทางพังแบบเดียวกัน
def _bad_field(key: str, expected: str) -> HTTPException:
    return HTTPException(status_code=400, detail=f"ฟิลด์ '{key}' ต้องเป็น{expected}")


def _obj(body) -> dict:
    """body ที่ไม่ส่งมา = {} · ส่งมาแล้วไม่ใช่ JSON object = 400"""
    if body is None:
        return {}
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="body ต้องเป็น JSON object")
    return body


def _text(body: dict, key: str, default: str = "", *, strip: bool = True) -> str:
    """ฟิลด์ข้อความ — ไม่ส่ง/null = default · ชนิดอื่น (ตัวเลข, list, object) = 400"""
    value = body.get(key)
    if value is None:
        return default
    if not isinstance(value, str):
        raise _bad_field(key, "ข้อความ")
    return value.strip() if strip else value


def _names(body: dict, key: str) -> list[str]:
    """ฟิลด์รายชื่อ — ต้องเป็น list ของข้อความ · ตัดช่องว่างและตัวว่างทิ้ง"""
    value = body.get(key)
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise _bad_field(key, "รายการของข้อความ")
    return [item.strip() for item in value if item.strip()]


def _mapping(body: dict, key: str) -> dict:
    """ฟิลด์ที่เป็น object — ไม่ส่ง/null = {} · ชนิดอื่น = 400"""
    value = body.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise _bad_field(key, " object")
    return value


def _run_on_hub(script: str, timeout: int = 60):
    """รันสคริปต์ฝั่ง head ของ cluster_ssh บน hub เอง — hub ไม่มีแถวในทะเบียนให้ ssh ไปหา

    สคริปต์มาจาก nodes/cluster_ssh ล้วน ๆ (ssh-keygen · stanza ใน ~/.ssh/config · ssh ทดสอบ) — ไม่มีส่วนไหน
    มาจากผู้เรียก · ห่อด้วย `bash -lc` เหมือน nodes.ssh.run เพื่อให้ผลเท่ากับรันบน node
    """
    import subprocess

    from lmds.nodes.ssh import Result

    try:
        done = subprocess.run(["bash", "-lc", script], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return Result(124, "", f"หมดเวลา {timeout} วินาที")
    except OSError as exc:
        return Result(127, "", str(exc))
    return Result(done.returncode, done.stdout, done.stderr)


# start/stop ของโมเดลในเครื่องนี้ส่ง option ให้ controller ผ่าน os.environ (ทางเดียวกับที่ CLI ใช้)
# ซึ่งเป็นของทั้ง process · สอง start ที่ซ้อนกันจะ save/restore ค่าของกันและกัน — ตัวที่จบทีหลัง
# คืนค่าที่ตัวแรกตั้งไว้กลับเข้าไป API_PORT จึงค้างอยู่ใน env ถาวร และ subprocess ทุกตัวที่เกิด
# ระหว่างนั้นได้ API_KEY ของอีกโมเดลไปด้วย · ล็อกให้ทำทีละตัว (subprocess อื่นยังเห็น env ช่วงสั้น ๆ
# ที่ถือล็อกอยู่ — แก้ให้หมดต้องส่ง env ตรงเข้า fleet.manager ซึ่งเป็นงานอีกก้อน)
_ENV_LOCK = threading.Lock()


def create_app(token: str = "") -> FastAPI:
    app = FastAPI(title="LMDS", docs_url=None, redoc_url=None, openapi_url=None)
    attempts = _Attempts()

    @app.exception_handler(SettingsError)
    def _settings_broken(request: Request, exc: SettingsError):
        """config.yaml เสีย = ทุกหน้าพังพร้อมกัน — อย่างน้อยต้องบอกว่าไฟล์ไหนและแก้ยังไง"""
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    def _client_ip(request: Request) -> str:
        return request.client.host if request.client else "?"

    def require_token(request: Request) -> None:
        if not token:
            return
        ip = _client_ip(request)
        wait = attempts.locked_for(ip)
        if wait:
            raise HTTPException(status_code=429, detail=f"ผิดหลายครั้งเกินไป — รออีก {wait:.0f} วินาที")
        # เทียบเป็นไบต์ UTF-8 ในเวลาคงที่ (ดู token_matches) — เดิมค่าที่ไม่ใช่ ASCII ระเบิดก่อนถึงตัวนับ
        supplied = supplied_token(request)
        if not token_matches(supplied, token):
            # กด Sign in เอง = นับทุกครั้ง · คำขออื่น = นับเฉพาะค่าที่ยังไม่เคยเห็นจาก IP นี้ในรอบนี้ (ดู _Attempts)
            explicit = request.method == "POST" and request.url.path == "/api/auth"
            attempts.failed(ip, supplied, explicit=explicit)
            raise HTTPException(status_code=401, detail="token ไม่ถูกต้อง")
        attempts.passed(ip)

    # ตรวจก่อนรับคำขอแรก: guard ตัวจริงต้องยอมรับ token ของตัวเองผ่านทุกทางที่ client ส่งมาได้
    # ไม่ผ่าน = create_app ล้มตรงนี้ `lmds web` จึงรายงานว่า "เปิดแล้ว" ทั้งที่ไม่มีใครเข้าได้ไม่ได้อีก
    if token:
        _selfcheck_token(require_token, token)

    guarded = [Depends(require_token)]

    # ร่องรอยของคำสั่งที่เปลี่ยนสถานะ — ทำที่ middleware ไม่ใช่ในแต่ละ route เพราะ route
    # ใหม่ที่ลืมใส่จะเงียบ ไม่ใช่พัง · เก็บเฉพาะ method+path ไม่เอา query string
    # (`require_token` รับ token ทาง ?token= ได้ การเก็บ query = เขียน token ลงไฟล์)
    @app.middleware("http")
    async def _audit(request: Request, call_next):
        from lmds.web import audit

        timer = audit.Timer().__enter__()
        mutating = request.method in {"POST", "PUT", "DELETE", "PATCH"}
        try:
            response = await call_next(request)
        except Exception as exc:
            # route ที่ระเบิดก็คือคำสั่งที่ถูกสั่ง — เดิมบันทึกหลัง call_next คืนค่าเท่านั้น คำสั่งเปลี่ยนสถานะที่ตาย
            # กลางทาง (อาจทำไปแล้วครึ่งหนึ่ง) จึงไม่เหลือร่องรอยเลย ทั้งที่เป็นตัวที่ต้องย้อนดูมากที่สุด (audit 2026-10)
            # เก็บเป็น 500 พร้อมชื่อชนิดของ exception แล้วปล่อยให้ระเบิดต่อตามเดิม
            if mutating:
                audit.record(request.method, request.url.path, ip=_client_ip(request),
                             status=500, ms=timer.ms, error=type(exc).__name__)
            raise
        # 401/429 ต้องเก็บทุก method: การไล่เดา token คือสิ่งที่ audit มีไว้ให้เห็น
        if mutating or response.status_code in {401, 403, 429}:
            audit.record(request.method, request.url.path, ip=_client_ip(request),
                         status=response.status_code, ms=timer.ms)
        return response

    @app.get("/api/auth")
    def auth_mode() -> dict:
        """หน้าเว็บถามก่อนวาดว่าเครื่องนี้ต้อง token ไหม — bind 127.0.0.1 ไม่ต้อง"""
        return {"required": bool(token)}

    @app.post("/api/auth")
    def auth_check(request: Request, _: None = Depends(require_token)) -> dict:
        """ตรวจ token ที่กรอกในหน้า login — ผ่านแล้วเบราว์เซอร์ถึงจะเก็บไว้ใช้ต่อ"""
        return {"ok": True}

    # ตัวเดียวที่คุยกับ node จริง — endpoint ทุกตัวอ่านจากแคชที่มันเติมให้ จึงตอบทันทีเสมอ
    state.start_refresher()

    # กราฟเทรนด์ของ /dashboard — สุ่มจากแคชเดิมทุก 2 นาที ไม่ยิง SSH เพิ่ม (ดู web/history.py)
    from lmds.web import history

    history.start_sampler()

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        # ไฟล์ถูกอ่านสดทุกครั้งอยู่แล้ว แต่เบราว์เซอร์แคชหน้าเก่าไว้จน "อัปเดตแล้วไม่เห็น"
        # — บอกไม่ให้แคช ผู้ใช้จะได้ไม่ต้อง hard-refresh ทุกครั้งที่ console เปลี่ยน
        return HTMLResponse(
            (STATIC / "index.html").read_text(encoding="utf-8"),
            headers={"Cache-Control": "no-store, must-revalidate"},
        )

    # ฟอนต์ของหน้าเว็บ (Geist / Geist Mono, OFL) อยู่ในแพ็กเกจ — เสิร์ฟจากที่นี่ ไม่ใช่ Google Fonts
    # เพราะเครื่องลูกค้าอาจ air-gapped · ไม่ต้องใช้ token: หน้า login ก็ใช้ฟอนต์นี้ และไฟล์ไม่มีความลับ
    # · ชื่อไฟล์ต้องอยู่ในรายการเท่านั้น ไม่รับ path จากภายนอก
    _fonts = {f.name: f for f in (STATIC / "fonts").glob("*.woff2")}

    @app.get("/fonts/{name}")
    def font(name: str) -> FileResponse:
        path = _fonts.get(name)
        if path is None:
            raise HTTPException(status_code=404, detail="ไม่มีฟอนต์ชื่อนี้")
        # ไฟล์เปลี่ยนเฉพาะตอนอัปเดตแพ็กเกจ — ให้เบราว์เซอร์แคชได้นาน
        return FileResponse(path, media_type="font/woff2",
                            headers={"Cache-Control": "public, max-age=31536000, immutable"})

    @app.get("/api/version", dependencies=guarded)
    def version(check_repo: bool = False) -> dict:
        """เวอร์ชันของ hub — พร้อม commit เพื่อให้เทียบกับ node ได้

        เลข version ไม่ขยับทุกคอมมิต จึงบอกไม่ได้ว่าใครรันโค้ดเก่า · `check_repo=true`
        ไปถาม GitHub ด้วยว่ามีของใหม่กว่าที่ hub ถืออยู่ไหม (ช้ากว่า จึงไม่ทำทุกครั้ง)
        """
        from lmds.inventory import installed_commit, source_commit

        # `installed` = ของบนดิสก์ · `commit` = ของที่ process นี้รันอยู่จริง
        # ต่างกัน = ติดตั้งใหม่แล้วแต่ยังไม่รีสตาร์ต ซึ่งหน้าเว็บต้องบอก ไม่งั้นมันจะโชว์
        # commit เก่าค้างแล้วไปกล่าวหา node ที่อัปเดตถูกต้องว่ารันโค้ดเก่า
        from lmds.cli import banner

        payload = {
            "version": lmds.__version__,
            "commit": source_commit(),
            "installed": installed_commit(),
            # ลายเซ็นของ *process นี้* — เปลี่ยนทุกครั้งที่บริการเริ่มใหม่
            #
            # หน้าเว็บใช้ตอบคำถาม "restart เสร็จหรือยัง" ซึ่งเดิมถามผ่าน commit แล้วผิด
            # เมื่ออัปเดตแล้วไม่มีอะไรเปลี่ยน (ดึงมาแล้วเป็นของเดิม): commit ไม่ขยับ
            # หน้าเว็บเลยรอจนหมดเวลาแล้วสรุปว่าเซิร์ฟเวอร์ไม่กลับมา ทั้งที่กลับมาตั้งนานแล้ว
            # — และหยุดก่อนไล่อัปเดต node ที่เหลือ ซึ่งคือทั้งหมดที่ผู้ใช้กดปุ่มมาเพื่อทำ
            "boot": _BOOT_ID,
            "upstream": "",
            # ลายเซ็นเดินทางมากับ payload ที่หน้าเว็บอ่านทุกครั้ง — ถอดออกเมื่อไร
            # footer หายทันที ซึ่งเห็นได้ ไม่ใช่หายไปเงียบ ๆ ในไฟล์ที่ไม่มีใครเปิด
            "author": banner.AUTHOR,
            "author_url": banner.AUTHOR_URL,
            "product": banner.PRODUCT,
            "license": banner.LICENSE_NOTE,
        }
        if check_repo:
            payload["upstream"] = _upstream_commit()
        return payload

    @app.post("/api/restart", dependencies=guarded)
    def restart_console(body: dict | None = None) -> dict:
        """รีสตาร์ตบริการหน้าเว็บของเครื่องนี้

        โค้ดที่ pull มาใหม่จะมีผลก็ต่อเมื่อ process โหลดใหม่ · เดิมทางเดียวคือ ssh เข้าไป
        พิมพ์ `systemctl --user restart lmds-web` ซึ่งคนที่ใช้ผ่านหน้าเว็บล้วน ๆ ทำไม่ได้
        แล้วก็ไม่มีทางรู้ว่าของที่อัปไปแล้วทำงานหรือยัง

        ยิงแบบหลุดจาก process นี้ (setsid + หน่วง) ไม่งั้น systemd ฆ่าตัวที่สั่ง restart
        ก่อนที่คำตอบจะเดินทางกลับถึงเบราว์เซอร์
        """
        import subprocess

        unit = _running_unit()
        if not unit:
            # เดิมถอยไปใช้ชื่อ default แล้วสั่ง systemctl ทั้งที่ process นี้ไม่ได้อยู่ใต้ systemd
            # (รัน `lmds web` ในเทอร์มินัล) — คำสั่งล้มเงียบ ๆ ส่วนหน้าเว็บบอกว่า "กำลังรีสตาร์ต…"
            # แล้ว reload ไปเจอ process เดิมที่ไม่เคยเปลี่ยน
            raise HTTPException(
                status_code=409,
                detail="ไม่ได้รันใต้ systemd — restart เอง: lmds web --restart",
            )
        try:
            subprocess.Popen(
                ["setsid", "bash", "-c", f"sleep 1; systemctl --user restart {unit}"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, start_new_session=True,
            )
        except OSError as exc:
            raise HTTPException(
                status_code=500,
                detail=f"สั่ง restart ไม่ได้: {exc} — รันเอง: systemctl --user restart {unit}",
            ) from exc
        return {"unit": unit, "restarting": True}

    @app.post("/api/update", dependencies=guarded)
    def self_update(body: dict | None = None) -> dict:
        """อัปเดตตัว hub เอง — git pull + ติดตั้ง + restart บริการ

        เดิมทำได้เฉพาะ node · ตัว hub ขึ้นได้แค่ป้าย "มีอัปเดต" พร้อมคำสั่งให้ไปพิมพ์เอง
        ผลคือ hub ค้างที่ commit เก่า node ทุกเครื่องจึง "ตรงกับ hub" และไม่มีปุ่ม update ขึ้น
        ทั้งที่ของจริงบน GitHub ไปไกลแล้ว
        """
        from . import jobs, selfupdate

        root = selfupdate.source_root()
        if root is None:
            raise HTTPException(
                status_code=409,
                detail="hub ตัวนี้ไม่ได้ติดตั้งจาก git checkout — อัปเดตจากหน้าเว็บไม่ได้\n"
                       "ติดตั้งใหม่จาก: git clone https://github.com/neronain/AutoDeployDGXProject",
            )
        dirty = selfupdate.dirty_files(root)
        if dirty and not (body or {}).get("force"):
            # กลืนงานที่ยังไม่ได้ commit ของใครสักคนไปเงียบ ๆ แย่กว่าล้มแล้วบอก
            raise HTTPException(
                status_code=409,
                detail=f"มีไฟล์ที่แก้ค้างไว้ใน {root} — `git pull --ff-only` จะล้ม\n"
                       + "\n".join(f"  · {name}" for name in dirty[:10])
                       + ("\n  …" if len(dirty) > 10 else ""),
            )
        unit = _running_unit()
        if not unit:
            # pull+install สำเร็จแต่ restart ไม่ได้ = โค้ดใหม่ไม่เคยถูกโหลด แล้วหน้าเว็บบอกว่าอัปเดตแล้ว
            raise HTTPException(
                status_code=409,
                detail="ไม่ได้รันใต้ systemd — restart เอง: lmds web --restart",
            )
        try:
            job = jobs.start_shell("_hub", "update",
                                   selfupdate.update_script(restart=True, unit=unit), cwd=str(root))
        except jobs.JobError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"job": job.payload()}

    def _upstream_commit() -> str:
        """commit ล่าสุดบน remote — ว่างเมื่อถามไม่ได้ (ไม่มีเน็ต/ไม่ใช่ git checkout)

        ใช้ `git ls-remote` ไม่ใช่ `git fetch` — แค่ถามว่าปลายทางอยู่ที่ไหน ไม่แตะ working tree
        ของเครื่องที่กำลังให้บริการอยู่
        """
        import subprocess

        from . import selfupdate

        # ตำแหน่งเดียวกับที่ปุ่มอัปเดตใช้ — เดาจากที่อยู่โมดูลผิดบนเครื่องที่ติดตั้งจริง
        # (โค้ดอยู่ใน site-packages ไม่มี .git ใกล้ ๆ) ป้าย "มีอัปเดต" จึงไม่เคยขึ้นที่นั่น
        root = selfupdate.source_root()
        if root is None:
            return ""
        try:
            done = subprocess.run(["git", "-C", str(root), "ls-remote", "origin", "HEAD"],
                                  capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        if done.returncode != 0 or not done.stdout.strip():
            return ""
        return done.stdout.split()[0][:7]

    @app.get("/api/host", dependencies=guarded)
    def host() -> dict:
        # อ่านจากแคช — แต่ครั้งแรกยังไม่มีข้อมูล ต้องคำนวณสด ไม่งั้นหน้าเว็บว่างเปล่าตอนเปิด
        cached = (state.STORE.snapshot()["host"] or {}).get("data")
        return cached["host"] if cached else _host_payload()

    @app.get("/api/models", dependencies=guarded)
    def models() -> dict:
        from lmds.fleet import discover

        cached = (state.STORE.snapshot()["host"] or {}).get("data")
        if cached:
            return {"models": cached["models"]}
        return {"models": [_model_payload(s) for s in discover()]}

    @app.get("/api/health", dependencies=guarded)
    def health_local() -> dict:
        from lmds.web import health

        return health.local_findings()

    @app.get("/api/health/fleet", dependencies=guarded)
    def health_fleet() -> dict:
        from lmds.web import health

        return health.fleet_findings()

    @app.get("/api/usage", dependencies=guarded)
    def usage_local() -> dict:
        from lmds.web import usage

        return usage.local_usage()

    @app.get("/api/usage/fleet", dependencies=guarded)
    def usage_fleet() -> dict:
        from lmds.web import usage

        return usage.fleet_usage()

    @app.get("/api/history/fleet", dependencies=guarded)
    def history_fleet() -> dict:
        from lmds.web import history

        return history.fleet_series()

    @app.get("/metrics", dependencies=guarded)
    def metrics() -> PlainTextResponse:
        from lmds.web import prometheus

        body = prometheus.render(state.STORE.snapshot())
        return PlainTextResponse(body, media_type=prometheus.PROMETHEUS_CONTENT_TYPE)

    @app.get("/api/events", dependencies=guarded)
    async def events(request: Request) -> StreamingResponse:
        """สตรีมสถานะแทนการให้เบราว์เซอร์ถามซ้ำ ๆ

        เดิม poll ทุก 5 วิ = SSH ไปทุกเครื่องทุกรอบ · ผ่าน relay 150ms ต่อเครื่องแล้วกระตุก
        ตอนนี้ refresher เบื้องหลังคุยกับ node ตัวเดียว แล้ว push ให้ทุกหน้าที่เปิดอยู่

        เป็น async และเช็ก is_disconnected() เพราะ generator แบบ blocking จะค้างอยู่หลัง
        ผู้ใช้ปิดแท็บไปแล้ว — เปิดหน้าเว็บทิ้งไว้ทั้งวันจะสะสม thread ค้างเรื่อย ๆ
        """

        async def stream():
            last = -1
            idle = 0.0
            while not await request.is_disconnected():
                snapshot = state.STORE.snapshot()
                if snapshot["version"] != last:
                    last, idle = snapshot["version"], 0.0
                    yield f"data: {json.dumps(snapshot, ensure_ascii=False)}\n\n"
                else:
                    idle += _EVENT_TICK
                    if idle >= _EVENT_KEEPALIVE:
                        idle = 0.0
                        yield ": keepalive\n\n"   # กัน proxy ปิด connection ที่เงียบนานเกิน
                # เทียบเลขเวอร์ชันในหน่วยความจำ ไม่ได้แตะ SSH — ถูกมากพอที่จะเช็คถี่ ๆ ได้
                await asyncio.sleep(_EVENT_TICK)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={
            "Cache-Control": "no-cache", "X-Accel-Buffering": "no",
        })

    @app.get("/api/models/{slug}/doctor", dependencies=guarded)
    def doctor(slug: str) -> dict:
        from lmds.doctor import diagnose

        return diagnose(slug).payload()

    @app.get("/api/models/{slug}/logs", dependencies=guarded)
    def logs(slug: str, lines: int = Query(200, ge=1, le=2000)) -> dict:
        from lmds.fleet import FleetError, find, logs_text

        server = find(slug)
        if server is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        try:
            return {"slug": slug, "text": logs_text(server, lines)}
        except FleetError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/models/{slug}/logs/stream", dependencies=guarded)
    async def logs_follow(request: Request, slug: str,
                          tail: int = Query(logstream.TAIL_DEFAULT, ge=1, le=2000),
                          worker: int = Query(0, ge=0, le=1)) -> StreamingResponse:
        """ตาม log ของโมเดลในเครื่องนี้แบบเกือบ realtime (SSE) — แผง Follow ของหน้าเว็บ

        spawn `controller logs N -f` (หรือ `logs worker N -f` เมื่อ worker=1) หนึ่ง process ต่อสาย ·
        ปิดแท็บ/แผง = ฆ่ามัน · token มาทาง ?token= ได้เหมือน /api/events (EventSource ใส่ header ไม่ได้)
        """
        from lmds.fleet import FleetError, find, follow_argv

        _check_slug(slug)
        # find() ไล่ docker/ps — บล็อก · endpoint นี้เป็น async จึงต้องยกไป thread ไม่งั้นค้างทั้ง hub
        server = await asyncio.get_running_loop().run_in_executor(None, find, slug)
        if server is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        try:
            argv = follow_argv(server, tail, worker=bool(worker))
        except FleetError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        cwd = str(Path(server.controller).parent) if server.controller_exists else None
        return logstream.response(request, key=slug, spawn=lambda: logstream.local_process(argv, cwd=cwd))

    def _action(slug: str, verb: str, options: dict | None = None) -> JSONResponse:
        import os

        from lmds.fleet import FleetError, find, restart_server, start_server, stop_server

        from . import jobs

        server = find(slug)
        if server is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        runner = {"start": start_server, "stop": stop_server, "restart": restart_server}[verb]
        # ตรวจค่าก่อนแปลงเป็น env — เดิม controller_env() ทำ int("abc") แล้วระเบิดเป็น 500
        # และ image หลุดไปโดยไม่ผ่าน allowlist ทั้งที่ทางของ node ตรวจครบ
        try:
            env = jobs.controller_env(jobs.clean_options(options))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        # ตัวเลือก port/API key/context ส่งผ่าน env เหมือนที่ผู้ใช้พิมพ์หน้าคำสั่งบน CLI
        # ถือล็อกตลอดช่วง ตั้ง → รัน → คืนค่า ไม่งั้น start สองตัวที่ซ้อนกันคืน env ของกันและกัน
        with _ENV_LOCK:
            saved = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                outcome = runner(server)
            except FleetError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            finally:
                for key, value in saved.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
                # ทิ้งแคชหลังคำสั่งจบ ไม่ใช่ก่อนเริ่ม — ทิ้งก่อนแล้ว refresher มีเวลาทั้งช่วงที่
                # คำสั่งกำลังทำงานให้เอาภาพเดิมกลับเข้าแคช · อยู่ใน finally เพราะคำสั่งที่ล้ม
                # กลางคันก็เปลี่ยนสถานะไปแล้วบางส่วน แคชเก่าจึงเชื่อไม่ได้เหมือนกัน
                state.STORE.invalidate_local()
        # start คืน exit code (int) ส่วน stop/restart คืนวิธีที่ใช้ (str)
        ok = outcome == 0 if isinstance(outcome, int) else True
        return JSONResponse(
            {"slug": slug, "action": verb, "ok": ok, "outcome": outcome},
            status_code=200 if ok else 500,
        )


    @app.get("/api/models/{slug}/settings", dependencies=guarded)
    def settings_get(slug: str) -> dict:
        """ค่าที่บันทึกไว้กับ bundle นี้ (ไม่ใช่ค่าที่กำลังรันอยู่)"""
        from pathlib import Path as _Path

        from lmds.fleet import find
        from lmds.fleet.bundle_settings import read

        server = find(slug)
        if server is None or not server.controller:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        return {"slug": slug, "saved": read(_Path(server.controller).parent)}

    @app.get("/api/models/{slug}/settings/suggest", dependencies=guarded)
    def settings_suggest(slug: str) -> dict:
        """ค่าที่ควรใส่ตามโมเดล (parser / image / env) — เสนออย่างเดียว ยังไม่บันทึก

        ผู้ใช้ 2026-09-04: "ทำให้ระบบกรอกให้เองตาม model ได้ไหม … กลัวใส่ผิด" · ความรู้มีอยู่แล้ว
        ใน recipes กับ arch_notes แต่ไม่เคยไหลมาถึงช่องกรอก — endpoint นี้คือสะพานนั้น
        """
        from lmds.fleet import bundle_profile, find
        from lmds.fleet.suggest import suggest_settings
        server = find(slug)
        if server is None or not server.controller:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        prof = bundle_profile(server.controller) or {}
        model = prof.get("model") or {}
        mm = ((prof.get("features") or {}).get("multimodal") or {})
        return {"slug": slug, **suggest_settings(
            model.get("id") or server.model_id or "",
            (prof.get("runtime") or {}).get("engine") or server.engine or "",
            architecture=model.get("architecture") or "",
            quantization=model.get("quantization") or "",
            memory_model=(prof.get("target") or {}).get("memory_model") or "",
            projector=bool(mm.get("projector_files")),
        )}

    @app.get("/api/models/{slug}/optimize", dependencies=guarded)
    def model_optimize(slug: str) -> dict:
        """เมนู Optimize — การจูนที่รันผ่านจริงบนฟลีตนี้ ที่ bundle นี้ยังไม่ได้ใช้

        ผู้ใช้ 2026-12-30: "บ้างตัวผมมีการปรับจูนการทำงานไป … ทำเป็นเมนู optimize ได้ไหม
        หากบ้างครั้งลูกค้าหรือทีมงานผมมีการอยากได้จูนนิ่งแบบผม ไม่ว่าจะเป็น prompt cache
        หรืออื่น ๆ" · ความรู้นั้นอยู่ใน argv/env ของคอนเทนเนอร์ที่รันอยู่เท่านั้น — endpoint
        นี้คือสะพานออกมา เหมือนที่ settings/suggest เป็นสะพานของ parser/image

        เสนออย่างเดียว ไม่บันทึกและไม่ restart · ผู้ใช้กดเลือกแล้วค่อยส่งเข้า PUT /settings
        """
        from pathlib import Path as _Path

        from lmds.fleet import bundle_profile, find
        from lmds.fleet.bundle_settings import read
        from lmds.fleet.optimize import optimize_plan, running_argv
        server = find(slug)
        if server is None or not server.controller:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        saved = read(_Path(server.controller).parent) or {}
        prof = bundle_profile(server.controller) or {}
        model = prof.get("model") or {}
        env = saved.get("engine_env") or ""
        args = saved.get("extra_args") or ""
        # โมเดลที่แบ่งหลายเครื่องบอกตัวเองผ่าน env (TF_GLM_WORLD=2) ไม่ใช่ argv
        world = 2 if "_WORLD=" in env or "WORLD_SIZE=" in env else 1
        return {"slug": slug, "engine": server.engine, **optimize_plan(
            server.engine or "",
            current_args=args, current_env=env,
            model_id=model.get("id") or server.model_id or "",
            node_count=world,
            has_draft_model=bool(prof.get("drafter") or "--drafter" in args),
            running_args=running_argv(server.container) if server.running else "",
            controller=server.controller or "",
        )}

    @app.get("/api/models/{slug}/memory", dependencies=guarded)
    def model_memory(slug: str) -> dict:
        """ข้อเท็จจริงสำหรับบรรทัด "ต้องใช้แรมเท่าไร" ใต้ฟอร์ม settings (เลขคณิตทำที่หน้าเว็บ)"""
        from lmds.fleet import bundle_profile, find
        from .memory import memory_facts
        server = find(slug)
        if server is None or not server.controller:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        host = ((state.STORE.snapshot().get("host") or {}).get("data") or {}).get("host") or {}
        return {"slug": slug, **memory_facts(bundle_profile(server.controller), host)}

    @app.get("/api/nodes/{name}/models/{slug}/memory", dependencies=guarded)
    def node_model_memory(name: str, slug: str) -> dict:
        """เหมือน model_memory แต่สำหรับ bundle บนเครื่องอื่น — host จากแคช · profile อ่านผ่าน SSH ครั้งเดียว"""
        from lmds.nodes import NodeError, find
        from .memory import memory_facts, read_node_profile
        _check_slug(slug)
        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        data = (state.STORE.snapshot()["nodes"].get(name) or {}).get("data") or {}
        entry = next((m for m in (data.get("models") or []) if m.get("slug") == slug), None)
        try:
            profile = read_node_profile(node, slug)
        except NodeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"node": name, "slug": slug, **memory_facts(profile, data.get("host") or {}, entry)}

    def _fit_response(fn, *args):
        """ตาราง Fit หรือ 409 พร้อมตาราง (ถ้าคำนวณได้) — หน้าเว็บโชว์ว่าทำไมถึงไม่พอ ไม่ใช่แค่ข้อความ"""
        from .fit import FitUnavailable

        try:
            return fn(*args)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FitUnavailable as exc:
            return JSONResponse(status_code=409, content={"detail": str(exc), "plan": exc.plan})

    @app.post("/api/models/{slug}/fit", dependencies=guarded)
    def model_fit(slug: str, body: dict | None = None):
        """ตั้ง slots/context/KV pin ให้พอดี — {slots, context, apply} · apply=false ดูก่อน · true เขียนเหมือน `lmds set --fit`

        เจ้าของ 2026-09-07: "slot, gpu util จะตั้งค่าอย่างไรให้พอดี" — สูตรอยู่ที่ fit/sizing.py ที่เดียว หน้าเว็บแค่โชว์
        """
        from .fit import local_fit

        return _fit_response(local_fit, slug, body)

    @app.post("/api/nodes/{name}/models/{slug}/fit", dependencies=guarded)
    def node_model_fit(name: str, slug: str, body: dict | None = None):
        """เหมือน model_fit แต่สั่ง `lmds fit/set --fit --json` บนเครื่องนั้นผ่าน SSH — ได้ log/nvidia-smi จริงของเครื่องนั้น"""
        from .fit import node_fit

        _check_slug(slug)
        return _fit_response(node_fit, name, slug, body)

    @app.get("/api/nodes/{name}/models/{slug}/settings/suggest", dependencies=guarded)
    def node_settings_suggest(name: str, slug: str) -> dict:
        """เหมือน settings_suggest แต่สำหรับ bundle บนเครื่องอื่น — อ่านจากแคช inventory ไม่ยิง SSH"""
        from lmds.fleet.suggest import suggest_settings
        _check_slug(slug)
        entry = state.STORE.snapshot()["nodes"].get(name) or {}
        data = entry.get("data") or {}
        model = next((m for m in (data.get("models") or []) if m.get("slug") == slug), None)
        if model is None:
            raise HTTPException(status_code=404, detail=f"ยังไม่มีข้อมูล {slug} บน {name} — กด refresh ที่การ์ดเครื่องก่อน")
        host = data.get("host") or {}
        return {"node": name, "slug": slug, **suggest_settings(
            model.get("model_id") or "", model.get("engine") or "",
            memory_model=host.get("memory_model") or "",
            projector=bool(model.get("projector")),
        )}

    @app.put("/api/models/{slug}/settings", dependencies=guarded)
    def settings_put(slug: str, body: dict | None = None) -> dict:
        """บันทึกค่า start ลงข้าง bundle เพื่อให้ทุกทางที่เรียก controller ได้ค่าเดียวกัน

        เดิมค่าที่กรอกบนหน้าเว็บอยู่แค่ในเบราว์เซอร์ ส่งไปเป็น env เฉพาะตอนกดปุ่ม
        นั้นครั้งเดียว · systemd ตอน autostart และปุ่ม test-* เรียก controller
        เปล่า ๆ จึงตกไปใช้ default — พอ reboot โมเดลทุกตัวบนเครื่องเดียวกันไปชนกัน
        ที่ port เดียว

        ค่าว่าง = เอาออก กลับไปใช้ค่าของ bundle · API key ไม่ถูกบันทึก ตามที่หน้าเว็บ
        บอกผู้ใช้ไว้ (โฟลเดอร์นี้ถูก zip แจกต่อได้)

        แก้เฉพาะคีย์ที่อยู่ใน body — คีย์ที่ไม่ส่งมาไม่ถูกแตะ (เดิม body ที่ไม่ครบลบทุกค่าที่ไม่ได้ส่ง รวมทั้ง bundle.args ·
        audit 2026-10-06) · body ว่าง = ปุ่ม Clear: เอา knob ของ `lmds set` ออกทั้งหมด (ไม่แตะ bundle.args และบรรทัดที่
        ผู้ดูแลเพิ่มเองใน bundle.env) · `saved` ที่ตอบคือค่าที่บันทึกไว้ทั้งหมดหลังเขียน
        """
        from pathlib import Path as _Path

        from lmds.fleet import find
        from lmds.fleet.bundle_settings import SettingsError, clear, write

        server = find(slug)
        if server is None or not server.controller:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        try:
            bundle_dir = _Path(server.controller).parent
            saved = write(bundle_dir, body) if body else clear(bundle_dir)
        except SettingsError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        state.STORE.invalidate_local()
        # ตัวที่รันอยู่ยังใช้ค่าเดิมจน restart — หน้าเว็บบอกได้ทันที ไม่ต้องรอรอบ refresh ให้ป้าย restart to apply ขึ้น
        from lmds.inventory import pending_restart

        drift = pending_restart(server, saved=saved) if server.running else None
        return {"slug": slug, "saved": saved, "restart_needed": bool(drift and drift.get("pending")),
                "pending_restart": drift, "running_served_name": server.model if server.running else None}

    @app.post("/api/models/{slug}/start", dependencies=guarded)
    def start(slug: str, body: dict | None = None) -> JSONResponse:
        return _action(slug, "start", body)

    @app.post("/api/models/{slug}/stop", dependencies=guarded)
    def stop(slug: str, body: dict | None = None) -> JSONResponse:
        return _action(slug, "stop", body)

    @app.post("/api/models/{slug}/restart", dependencies=guarded)
    def restart(slug: str, body: dict | None = None) -> JSONResponse:
        return _action(slug, "restart", body)

    @app.post("/api/models/{slug}/adopt", dependencies=guarded)
    def adopt_running(slug: str, body: dict | None = None) -> JSONResponse:
        """รับโมเดลที่รันอยู่ก่อน LMDS เข้าระบบ — สร้าง controller จากของที่รันจริง

        หน้าเว็บติดป้าย "ไม่ลงทะเบียน" ให้ตัวพวกนี้มานานแล้วแต่ไม่มีปุ่มให้กด ผู้ใช้ต้อง
        ไป ssh แล้วพิมพ์ `lmds adopt` เอง ซึ่งเป็นขั้นที่คนส่วนใหญ่ไม่รู้ว่ามี
        """
        from lmds.fleet import FleetError, find
        from lmds.fleet.adopt import adopt_process, adopt_with_report

        body = body or {}
        server = find(slug)
        if server is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก '{slug}'")
        if server.controller_exists:
            raise HTTPException(
                status_code=400,
                detail=f"'{slug}' มี controller อยู่แล้ว — ไม่ต้องรับเข้าระบบซ้ำ",
            )

        from pathlib import Path as _Path

        # ลงที่เดียวกับที่ fleet สแกน (~/bundles) ไม่งั้นสร้างเสร็จแล้ว lmds list ไม่เห็น
        output = _Path.home() / "bundles"
        try:
            if server.mode == "docker" and server.container:
                report = adopt_with_report(server.container, slug=body.get("slug") or "", output=output)
                path = report.controller
                # ต่างจาก container เดิมตรงไหน — หน้าเว็บต้องบอกก่อนคนกด restart (stop ของ controller ลบ container เดิม)
                info = {"kind": "container", "source": server.container,
                        "not_reproduced": report.not_reproduced, "notes": report.notes,
                        "replaced": report.replaced}
            else:
                target_pid = server.pid or 0
                if not target_pid and not server.port:
                    raise FleetError(f"'{slug}' ไม่มีทั้ง PID และ port ให้อ้างอิง")
                path, proc = adopt_process(
                    pid=target_pid, port=server.port, slug=body.get("slug") or "", output=output
                )
                info = {
                    "kind": "native", "source": f"pid {proc.pid}",
                    "engine": proc.engine, "binary": proc.exe,
                    "weights": proc.model_path, "context": proc.context,
                    # unit ที่ Restart=always จะแย่ง port กลับ — หน้าเว็บต้องเตือนต่อ
                    "owning_unit": proc.unit,
                    "notes": proc.notes,
                }
        except FleetError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        state.STORE.invalidate_local()
        return JSONResponse({"slug": slug, "controller": str(path), **info})

    # ── deploy wizard ──────────────────────────────────────────────────────
    def _suggest_target(host: dict | None) -> str:
        """เดา target preset จากฮาร์ดแวร์ที่ตรวจพบของเครื่องนั้น

        deploy สำหรับเครื่องอื่นต้องระบุ target เอง (เครื่องนี้ตรวจตัวเองไม่ได้แทนเขา) —
        ถ้าไม่แนะนำให้ ผู้ใช้ต้องรู้เองว่าเครื่องปลายทางคือ preset ไหน ซึ่งเดาผิดแล้ว
        แผนที่ได้จะคำนวณ context จากหน่วยความจำที่ไม่ใช่ของจริง
        """
        host = host or {}
        gpus = host.get("gpus") or []
        if not gpus:
            return ""
        if host.get("memory_model") == "unified":
            return "dgx-spark-single"
        name = (gpus[0].get("name") or "").lower().replace("nvidia ", "").strip()
        from lmds.fit.targets import PRESETS

        slug = name.replace("geforce ", "").replace(" ", "-")
        for preset in PRESETS:
            if preset == slug or slug.endswith(preset):
                return preset
        return ""

    @app.get("/api/provider", dependencies=guarded)
    def provider_get() -> dict:
        """LLM ที่ใช้เป็นสมองของระบบตอนนี้ — key ถูก mask เสมอ ไม่ส่งค่าจริงออกไป"""
        from lmds.config import DEFAULT_MODELS, ProviderName, Settings
        from lmds.secrets import get_secret

        settings = Settings.load()
        provider = settings.provider
        key = get_secret(provider.name.value) if provider else ""
        return {
            "configured": provider is not None,
            "name": provider.name.value if provider else "",
            "model": provider.model if provider else "",
            "base_url": provider.base_url if provider else "",
            # ไม่ส่ง key จริงกลับไปเด็ดขาด — บอกแค่ว่ามีหรือยัง และท้าย 4 ตัวไว้ยืนยันว่าใช่ตัวที่คิด
            "has_key": bool(key),
            "key_hint": f"…{key[-4:]}" if key else "",
            "choices": [n.value for n in ProviderName],
            "defaults": {n.value: DEFAULT_MODELS[n] for n in ProviderName},
        }

    @app.put("/api/provider", dependencies=guarded)
    def provider_set(body: dict) -> dict:
        """ตั้ง provider / model / base URL / API key จากหน้าเว็บ

        เดิมต้องกลับไป CLI ทุกครั้ง ทั้งที่หน้าเว็บคือที่ที่ผู้ใช้เห็นว่าแผนออกมาไม่ดี
        """
        from lmds.config import ProviderName, Settings
        from lmds.secrets import set_secret, validate_secret

        body = _obj(body)
        name = _text(body, "name")
        try:
            provider_name = ProviderName(name)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"ไม่รู้จัก provider '{name}'") from None
        key = _text(body, "api_key")
        settings = Settings.load()
        try:
            # ตรวจ key ก่อนบันทึกอะไร — key ที่ผิดรูป (ขึ้นบรรทัดใหม่ · ตัวควบคุม) ต้องไม่ทิ้ง provider ที่เปลี่ยนไปครึ่งเดียว
            if key:
                validate_secret(provider_name.value, key)
            settings.set_provider(provider_name, _text(body, "model"), _text(body, "base_url") or None)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        settings.save()
        if key:
            set_secret(provider_name.value, key)
        return provider_get()

    @app.post("/api/provider/models", dependencies=guarded)
    def provider_models(body: dict) -> dict:
        """ถาม provider ว่า key นี้ใช้โมเดลอะไรได้บ้าง

        ผู้ใช้ที่ไม่ได้อยู่กับ provider นั้นทุกวันไม่มีทางรู้ชื่อโมเดล — พิมพ์ผิดตัวเดียว
        แล้วรู้ตอน deploy ล้มกลางทาง · key ที่ยังไม่ได้บันทึกก็ลองได้ (ส่งมากับ request)
        """
        from lmds.brain.providers import ProviderError, list_models, stored_key_may_go_to
        from lmds.config import ProviderName, Settings
        from lmds.secrets import get_secret

        body = _obj(body)
        try:
            name = ProviderName(_text(body, "name"))
        except ValueError:
            raise HTTPException(status_code=400, detail="ไม่รู้จัก provider นี้") from None
        base_url = _text(body, "base_url") or None
        # ยังไม่กรอก key ใหม่ = ใช้ตัวที่บันทึกไว้ — **เฉพาะเมื่อปลายทางคือที่อยู่ที่บันทึกคู่กับ key นั้น**
        # (base URL ของ provider ที่ตั้งไว้ หรือที่อยู่ทางการ) · เดิม key ที่บันทึกไว้ถูกส่งไปยัง base_url อะไรก็ตามที่
        # คำขอระบุ: ชี้มาที่เครื่องตัวเองก็ได้ key จริงไป · ปลายทางอื่นต้องส่ง key มากับคำขอนี้เอง (ไม่ถูกบันทึก)
        # · ไม่มี key เลยก็ยังลองได้ (endpoint ในวงมักไม่ต้องใช้)
        key, key_from = _text(body, "api_key"), "request"
        if not key:
            key, key_from = "", "none"
            if stored_key_may_go_to(name, base_url, Settings.load().provider):
                stored = get_secret(name.value) or ""
                key, key_from = stored, ("saved" if stored else "none")
        try:
            models = list_models(name, key, base_url)
        except ProviderError as exc:
            detail = str(exc)
            if key_from == "none" and get_secret(name.value):
                detail += (" · key ที่บันทึกไว้ไม่ถูกส่งไปยังที่อยู่นี้ (ไม่ใช่ base URL ที่บันทึกคู่กับมัน) — "
                           "ถ้าปลายทางนี้ต้องใช้ key ให้กรอกในช่อง API key ด้วย")
            raise HTTPException(status_code=422, detail=detail) from exc
        # key_sent: หน้าเว็บ/ผู้ตรวจเห็นได้ว่าคำขอนี้ใช้ key จากไหน — "none" = ไม่ได้ส่ง key ไปเลย
        return {"models": models, "key_sent": key_from}

    @app.get("/api/assistant", dependencies=guarded)
    def assistant_status() -> dict:
        """หน้าเว็บถามก่อนวาดว่าจะมีกล่องแชทไหม

        LMDS ทำงานได้เต็มที่ในโหมด rule-based การไม่มี provider จึงไม่ใช่ error
        แค่แปลว่าไม่มีอะไรให้คุย — ซ่อนกล่องไปดีกว่าโชว์กล่องที่ตอบไม่ได้
        """
        from lmds.assistant import brain as fleet_brain
        from lmds.web import assistant

        ok, reason = assistant.available()
        brain = assistant.gather_state().get("brain") if ok else None
        if brain:
            # สมองเป็นโมเดลในฟลีตหรือเปล่า — หัวกล่องแชทจะได้บอกว่า "spark-head · nemotron" ไม่ใช่แค่ openai-compat
            try:
                from lmds.config import Settings

                brain["from_fleet"] = fleet_brain.owner(Settings.load().provider)
            except Exception:
                brain["from_fleet"] = None
        return {"available": ok, "reason": reason, "brain": brain,
                "capabilities": assistant.capabilities()}

    @app.post("/api/assistant/brain", dependencies=guarded)
    def assistant_brain(body: dict) -> dict:
        """ใช้โมเดลที่รันอยู่ในฟลีตเป็นสมองของผู้ช่วย — ปุ่มบนการ์ด vLLM/llama.cpp

        ตั้งผ่าน `Settings.set_provider` ตัวเดียวกับหน้า Provider (openai-compat ไม่ต้องใช้ key) ·
        ตรวจจากแคชว่า slug นั้นรันอยู่จริงและเสิร์ฟ chat ได้ ไม่รับ base URL ที่พิมพ์มาเอง
        """
        from lmds.assistant import brain as fleet_brain

        node = str(body.get("node") or "").strip()
        slug = _check_slug(str(body.get("slug") or "").strip())
        try:
            chosen = fleet_brain.from_cache(node, slug)
            provider = fleet_brain.apply(chosen)
        except fleet_brain.BrainError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "brain": {"provider": provider.name.value, "model": provider.model,
                                      "base_url": provider.base_url, "from_fleet": chosen.payload()}}

    @app.post("/api/assistant/chat", dependencies=guarded)
    def assistant_chat(body: dict) -> StreamingResponse:
        """คุยกับผู้ช่วย — สตรีมกลับเป็น SSE เสมอ

        provider ที่สตรีมไม่ได้ (Gemini/MiniMax) จะได้ก้อนเดียวจบ ฝั่งหน้าเว็บ
        จึงเขียนทางเดียว ไม่ต้องรู้ว่าหลังบ้านเป็นตัวไหน
        """
        from lmds.brain.providers import ProviderError, make_provider
        from lmds.config import Settings
        from lmds.secrets import get_secret
        from lmds.web import assistant

        ok, reason = assistant.available()
        if not ok:
            raise HTTPException(status_code=503, detail=reason)

        history = [
            {"role": m.get("role"), "content": str(m.get("content") or "")}
            for m in (body.get("messages") or [])
            if m.get("role") in ("user", "assistant")
        ]
        if not history:
            raise HTTPException(status_code=400, detail="ไม่มีข้อความ")
        if any(len(m["content"]) > assistant.MAX_MESSAGE_CHARS for m in history):
            raise HTTPException(
                status_code=400,
                detail=f"ข้อความยาวเกิน {assistant.MAX_MESSAGE_CHARS} ตัวอักษร",
            )

        provider_config = Settings.load().provider
        provider = make_provider(
            provider_config, get_secret(provider_config.name.value) or None
        )
        question = next(
            (m["content"] for m in reversed(history) if m["role"] == "user"), ""
        )
        # การ์ดที่ผู้ใช้เปิดอยู่ — "ตัวนี้" ในคำถามหมายถึงอะไร · ชื่อที่ไม่มีจริงถูกทิ้ง ไม่ปฏิเสธคำถาม
        try:
            context = assistant.clean_context(body.get("context"))
        except Exception:
            context = {}

        def send(payload: dict) -> str:
            return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

        def stream():
            # ตรวจเครื่องก่อนตอบ แล้วค่อยสตรีมคำตอบ — ทำข้างในตัวสตรีมเพื่อให้ผู้ใช้
            # เห็นว่ากำลังทำอะไรอยู่ระหว่างรอ SSH ตอบ แทนที่จะเห็นกล่องค้างเงียบ ๆ
            yield send({"status": "กำลังดูสถานะเครื่องจริง…"})
            try:
                evidence = assistant.investigate(question, context=context)
            except Exception as exc:  # การตรวจล้ม ≠ ตอบไม่ได้ — ตอบจากสถานะแคชต่อไป
                evidence = {"note": f"ตรวจเครื่องไม่สำเร็จ: {exc}", "probes": [], "docs": [],
                            "context": context}
            # ส่งให้หน้าเว็บวาดว่าไปดูอะไรมา และวาดเมนูอนุมัติถ้ามีงานที่เสนอ
            yield send({"evidence": {
                "probes": [
                    {k: v for k, v in probe.items() if k != "output"}
                    for probe in evidence.get("probes") or []
                ],
                "docs": [entry.get("query") for entry in evidence.get("docs") or []],
                "note": evidence.get("note") or "",
            }})
            if evidence.get("ticket"):
                yield send({"ticket": evidence["ticket"]})
            # "สิ่งที่ผู้ช่วยทำได้ต่อ" — ชิปใต้คำตอบ กฎล้วนจากสิ่งที่เพิ่งดูมา
            try:
                yield send({"suggest": assistant.followups(evidence, context)})
            except Exception:
                pass

            system, messages = assistant.build_messages(history, evidence, context)
            try:
                for piece in provider.stream_chat(system, messages):
                    yield send({"delta": piece})
            except ProviderError as exc:
                # ส่ง error ลงไปใน stream แทนการตัดสาย: หน้าเว็บได้ขึ้นข้อความจริง
                # แทนที่จะเห็นแค่ connection ขาดแล้วเดาเอาเองว่าเกิดอะไรขึ้น
                yield send({"error": str(exc)})
            yield "data: [DONE]\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream", headers={
            "Cache-Control": "no-cache", "X-Accel-Buffering": "no",
        })

    @app.get("/api/assistant/ticket/{ticket_id}", dependencies=guarded)
    def assistant_ticket(ticket_id: str) -> dict:
        """สถานะงานที่ผู้ช่วยเสนอ — หน้าเว็บใช้วาดปุ่มและผลของแต่ละขั้น"""
        from lmds.assistant import policy

        try:
            return policy.get(ticket_id).payload()
        except policy.PolicyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/assistant/ticket/{ticket_id}/choose", dependencies=guarded)
    def assistant_ticket_choose(ticket_id: str, body: dict) -> dict:
        """ผู้ใช้เลือกจากเมนู: แก้เลย / ทีละขั้น / ยังไม่ทำ

        endpoint นี้คือจุดเดียวที่งานเปลี่ยนสภาพเครื่องเริ่มทำงานได้ และมันต้องถูกเรียก
        จากเบราว์เซอร์ของผู้ใช้เท่านั้น — ตั๋วออกโดยเซิร์ฟเวอร์ ผู้ช่วยออกให้ตัวเองไม่ได้
        """
        from lmds.assistant import policy

        body = _obj(body)
        mode = _text(body, "mode")
        try:
            # งานลบถาวรต้องส่ง confirm:true มากับ "แก้เลย" — หน้าเว็บถามซ้ำก่อน
            ticket, first = policy.choose_once(ticket_id, mode, confirm=bool(body.get("confirm")))
        except policy.PolicyError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if mode == policy.HOLD:
            return ticket.payload()
        if not first:
            # เลือกไปแล้ว (กดปุ่มซ้ำ · คำขอส่งซ้ำ) — คำขอนี้ต้องไม่เริ่มงานเอง: การเลือกคือสิ่งที่ปล่อยขั้นแรก
            # และเกิดได้ครั้งเดียว · ขั้นถัดไปของโหมด "ทีละขั้น" ไปทาง …/advance ซึ่งเป็นการกดของคนอีกครั้ง
            if ticket.busy:
                raise HTTPException(status_code=409, detail="ตั๋วนี้เลือกไปแล้วและกำลังทำงานอยู่ — รอให้ขั้นที่รันอยู่จบก่อน")
            return ticket.payload()
        return _advance_ticket(policy, ticket_id)

    def _advance_ticket(policy, ticket_id: str) -> dict:
        """เดินตั๋วหนึ่งครั้ง — กำลังทำอยู่/ขั้นก่อนล้ม = 409 (สถานะของตั๋วไม่ให้ทำต่อ ไม่ใช่คำขอผิดรูป)"""
        try:
            ticket, _ = policy.advance(ticket_id)
        except (policy.PolicyBusy, policy.PolicyHalted) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except policy.PolicyError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return ticket.payload()

    @app.post("/api/assistant/ticket/{ticket_id}/advance", dependencies=guarded)
    def assistant_ticket_advance(ticket_id: str) -> dict:
        """ทำขั้นถัดไป — ใช้กับโหมด 'ทีละขั้น' ที่ผู้ใช้กดต่อเองทุกครั้ง"""
        from lmds.assistant import policy

        return _advance_ticket(policy, ticket_id)

    @app.get("/api/models/{slug}/script", dependencies=guarded)
    def script_read(slug: str, node: str = "") -> dict:
        """เนื้อ controller ตัวจริง — ทั้งการเสนอและการตรวจต้องยึดกับไฟล์นี้เท่านั้น"""
        from lmds.web import scriptedit

        _check_slug(slug)
        try:
            script = scriptedit.read_script(slug, node)
        except scriptedit.ScriptError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {
            "slug": slug, "node": node, "path": script.path,
            "content": script.content, "commands": script.commands,
        }

    @app.post("/api/models/{slug}/script/propose", dependencies=guarded)
    def script_propose(slug: str, body: dict) -> dict:
        """ให้ LLM เสนอวิธีแก้ — ยังไม่เขียนอะไรทั้งนั้น

        ข้อเสนอถูกตรวจกับไฟล์จริงก่อนส่งกลับ: ข้อความที่ LLM อ้างว่ามีในไฟล์ ต้องมี
        จริงและมีครั้งเดียว ไม่งั้นปฏิเสธทั้งก้อน · ข้อเสนอที่ยึดกับไฟล์ไม่ได้ ไม่ควร
        ถูกเอาไปให้คนกดอนุมัติตั้งแต่แรก
        """
        from lmds.web import scriptedit

        _check_slug(slug)
        request = str(body.get("request") or "").strip()
        if not request:
            raise HTTPException(status_code=400, detail="ยังไม่ได้บอกว่าอยากแก้อะไร")
        try:
            script = scriptedit.read_script(slug, str(body.get("node") or ""))
            return scriptedit.propose(script, request)
        except scriptedit.ScriptError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/models/{slug}/script/apply", dependencies=guarded)
    def script_apply(slug: str, body: dict) -> dict:
        """เขียนจริง — เรียกได้ก็ต่อเมื่อคนกดปุ่มหลังอ่าน diff แล้ว

        คิดเนื้อไฟล์ใหม่จากไฟล์ ณ ตอนนี้ ไม่ใช้ preview ที่คำนวณไว้ตอนเสนอ · ระหว่าง
        นั้นอาจมีคนแก้ไฟล์ไปแล้ว และ preview เก่าจะเขียนทับงานของเขาโดยไม่มีใครรู้
        """
        from lmds.web import scriptedit

        _check_slug(slug)
        edits = body.get("edits") or []
        if not isinstance(edits, list) or not edits:
            raise HTTPException(status_code=400, detail="ไม่มีรายการแก้")
        try:
            script = scriptedit.read_script(slug, str(body.get("node") or ""))
            return scriptedit.apply(script, edits)
        except scriptedit.ScriptError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/targets", dependencies=guarded)
    def targets_list() -> dict:
        from .deploy import targets

        return {"targets": targets()}

    def _deploy_error(exc) -> HTTPException:
        # kind บอก UI ว่าให้ทำอะไรต่อ (ขอ token / ให้เลือกไฟล์ / แสดงทางเลือกอื่น)
        return HTTPException(status_code=422, detail={"kind": exc.kind, "message": exc.message, **exc.extra})

    @app.post("/api/deploy/analyze", dependencies=guarded)
    def deploy_analyze(body: dict) -> dict:
        from .deploy import DeployError, analyze

        model = (body.get("model") or "").strip()
        if not model:
            raise HTTPException(status_code=400, detail="ต้องระบุลิงก์โมเดล")
        target = body.get("target") or ""
        machine = (body.get("machine") or "").strip()
        # worker มีความหมายเฉพาะ target แบบ stacked — draft ของหน้าเว็บจำ worker ไว้ข้ามการเปลี่ยน target
        # (เลือก stacked แล้วเปลี่ยนใจเป็น single) แล้ว budget ก็หักหน่วยความจำของ worker ที่ไม่เกี่ยวด้วย
        # · ไม่ระบุ target = ส่งต่อตามเดิม (analyze เดา preset จากเครื่องเอง)
        worker = (body.get("worker") or "").strip()
        if target and not _is_stacked_target(target):
            worker = ""
        # hub เองเป็น head ของกลุ่ม stacked ได้ (hub ที่เป็น Spark) — หน้า Cluster เสนอมันเป็น head อันดับแรกด้วยซ้ำ
        # แต่ hub ไม่มีแถวในทะเบียน: หน้าเว็บจึงเคยส่ง machine="" ซึ่งข้ามการตรวจคู่ข้างล่างทั้งก้อน (audit หน้าเว็บ
        # 2026-10 ข้อ 6) · ตอนนี้หน้าเว็บส่งชื่อของ hub มา → ตรวจคู่ด้วยชื่อนั้น (ชื่อเดียวกับในกลุ่ม) แล้ววิเคราะห์
        # แบบ "เครื่องนี้" (analyze ใช้ machine หาแคชของ *node* ซึ่ง hub ไม่มี)
        head_is_hub = bool(machine) and _is_hub_name(machine)
        if _is_stacked_target(target) and machine:
            # ตรวจคู่ก่อนไปดึง metadata — เดิมรับอะไรก็ได้ แล้วไปตายที่ push/cluster.env ทีหลังโดยไม่มีเหตุผล
            problem = _stacked_pair_problem(machine, worker, _target_node_count(target))
            if problem:
                raise HTTPException(status_code=422, detail={"kind": "cluster", "message": problem})
        try:
            return analyze(
                model,
                target=target or None,
                revision=body.get("revision") or None,
                no_llm=bool(body.get("no_llm")),
                hf_token=body.get("hf_token") or "",
                selected_gguf=body.get("selected_gguf") or "",
                engine=body.get("engine") or "",
                # เครื่องปลายทางในฟลีต — fit ต้องหักหน่วยความจำที่เครื่องนั้นใช้อยู่แล้ว
                machine="" if head_is_hub else machine,
                worker=worker,
            )
        except DeployError as exc:
            raise _deploy_error(exc) from exc

    def _is_stacked_target(target: str) -> bool:
        return _target_node_count(target) > 1

    def _hub_cluster_name() -> str:
        """ชื่อที่ hub ใช้ในมุมมองคลัสเตอร์ (cluster_view) — ชื่อเดียวกับที่ปรากฏเป็นสมาชิกกลุ่ม"""
        from lmds.inventory import host_payload

        return host_payload().get("hostname") or "this machine"

    def _is_hub_name(name: str) -> bool:
        """`name` หมายถึง hub เองหรือเปล่า — เครื่องในทะเบียนที่ชื่อเดียวกันชนะ (ssh ไปหามันได้ตามปกติ)"""
        from lmds.nodes import find

        return bool(name) and find(name) is None and name == _hub_cluster_name()

    def _target_node_count(target: str) -> int:
        """จำนวนเครื่องของ preset — ชื่อที่ไม่รู้จักถือเป็นเครื่องเดียว"""
        if not target:
            return 1
        try:
            from lmds.fit import PRESETS

            spec = PRESETS.get(target)
            return int(getattr(spec, "node_count", 1) or 1) if spec is not None else (
                2 if "stacked" in target else 1)
        except Exception:  # noqa: BLE001 — preset table ไม่พร้อม = อย่าให้ analyze ล้มเพราะเรื่องนี้
            return 2 if "stacked" in target else 1

    def _stacked_pair_problem(machine: str, worker: str, nnodes: int = 2) -> str:
        """ทำไม (head, worker) คู่นี้ deploy แบบ stacked ไม่ได้ — ว่าง = ไม่มีปัญหา

        ใช้กติกาเดียวกับหน้า Cluster (cluster_groups จากแคชของ refresher) เพื่อให้ wizard กับ
        กลุ่มที่โชว์อยู่บนหน้าจอพูดตรงกัน · ข้อความเป็นอังกฤษเพราะหน้าเว็บโชว์ตรง ๆ
        """
        from lmds.nodes.stacked import StackedError, select_members

        if not worker:
            return (f"a stacked deployment needs a worker next to {machine} — pick one in the "
                    "Worker box (or press Deploy on a ready group in the cluster view)")
        if worker == machine:
            return f"'{machine}' cannot be both head and worker — pick a different worker"
        groups = (cluster_view() or {}).get("groups") or []
        try:
            select_members(groups, machine, workers=[worker])
        except StackedError as exc:
            return str(exc)
        # wizard เลือก worker ได้ตัวเดียว — target 4 เครื่องแค่ต้องมีกลุ่มที่ใหญ่พอ ที่เหลือเติมตอนเขียน cluster.env
        size = max((len(g["members"]) for g in groups if g.get("ready")
                    and any(m["name"] == machine for m in g["members"])), default=0)
        if size < nnodes:
            return (f"this target needs {nnodes} machines but the ready group of '{machine}' has {size} — "
                    "set the cluster IP on the other machines or pick a 2-machine target")
        return ""

    @app.get("/api/deploy/{session_id}/context", dependencies=guarded)
    def deploy_context_advice(session_id: str, value: int, kv_dtype: str = "bf16") -> dict:
        from .deploy import DeployError, context_advice

        try:
            return context_advice(session_id, value, kv_dtype)
        except DeployError as exc:
            raise _deploy_error(exc) from exc
        except ValueError as exc:  # kv_dtype ที่ไม่รู้จัก
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/deploy/{session_id}/generate", dependencies=guarded)
    def deploy_generate(session_id: str, body: dict) -> dict:
        from .deploy import DeployError, generate

        try:
            return generate(
                session_id,
                context=body.get("context"),
                approved_flags=body.get("approved_flags") or [],
                approved_assets=body.get("approved_assets") or [],
                output=body.get("output") or "./bundles",
                # ผู้ใช้แก้พอร์ตในหน้า wizard ได้ — ว่าง = พอร์ตว่างที่ analyze เลือกให้
                port=body.get("port"),
            )
        except DeployError as exc:
            raise _deploy_error(exc) from exc

    # เลือก controller ในโฟลเดอร์ bundle (รันใน cwd ของ bundle) — profile บอก stacked = ตัว -stacked.sh ก่อน ·
    # ไม่งั้น/ไม่มี = ตัวแรกที่เจอ · `.replaced-*` ของ renderer ไม่ตรง glob จึงไม่ถูกหยิบ
    _CTL_PICK = (
        "ctl=\"\"; if grep -qsE '^topology: *stacked' MODEL_PROFILE.yaml; then "
        "ctl=\"$(ls ./*-stacked.sh 2>/dev/null | head -1)\"; fi; "
        "[ -n \"$ctl\" ] || ctl=\"$(ls ./*-single.sh ./*-stacked.sh 2>/dev/null | head -1)\";"
    )

    @app.post("/api/nodes/{name}/models/{slug}/ctl/{command}", dependencies=guarded)
    def node_controller_command(name: str, slug: str, command: str) -> dict:
        """สั่ง *คำสั่งของ controller* บนเครื่องอื่น — ชุดทดสอบ/ข้อมูล ที่ `lmds` ไม่ได้ห่อไว้

        ปุ่มบนหน้าเว็บขึ้นตาม `commands` ที่ bundle นั้นรองรับจริงอยู่แล้ว แต่ allowlist
        ที่นี่กันไว้อีกชั้น: รับเฉพาะคำสั่งที่ **อ่านอย่างเดียวหรือทดสอบ** ไม่ใช่ทุกอย่าง
        ที่ dispatch table มี (download/start/stop มีทางของมันเองที่จัดการ option แล้ว)
        """
        from lmds.nodes import NodeError, find, run

        from . import jobs

        allowed = {
            "test-text", "test-vision", "test-reasoning", "test-tools", "test-embed", "test-rerank",
            "bench", "stress", "client-config", "network-info", "status", "props",
            "verify-files", "prepare-runtime", "sync-worker", "verify-worker", "clear-fi-cache",
            # log ของ worker อยู่อีกเครื่อง — ปุ่ม logs ธรรมดาเห็นแต่ head · controller มี `logs worker`
            "logs-worker",
            # llama.cpp: build/image รู้จัก arch ของโมเดลไหม · update-runtime = prepare-runtime ที่ข้าม lock
            # (LLAMA_CPP_UPDATE=1) — ปุ่มแก้ของป้าย "runtime older than model" (spark-worker 2026-09-06:
            # build 18 ส.ค. ไม่รู้จัก qwen4exp · เดิมต้อง ssh ไปพิมพ์เอง)
            "check-runtime", "update-runtime",
        }
        # ชื่อปุ่ม → argv จริงของ controller (คำสั่งที่มี argument ผ่านทางเดียวไม่ได้)
        argv = {"logs-worker": "logs worker 200", "update-runtime": "prepare-runtime"}
        # env ที่ต้องนำหน้า controller — ชื่อปุ่มพูดกับผู้ใช้ ส่วน env พูดกับสคริปต์
        env_prefix = {"update-runtime": "LLAMA_CPP_UPDATE=1 "}
        # คำสั่งที่กินเวลาเป็นสิบนาทีขึ้นไป — sync-worker คัดลอก weight ทั้งก้อนข้ามเครื่อง,
        # prepare-runtime สร้าง/ดึง image, stress ยิงโหลดยาว · รอใน HTTP request เดียวแปลว่า
        # ผู้ใช้เห็นปุ่มค้างเงียบ ๆ แล้วสายมักถูกตัดกลางทางก่อนงานจบด้วย (เจอจริงกับ sync-worker)
        long_running = {"prepare-runtime", "update-runtime", "sync-worker", "verify-worker", "verify-files",
                        "clear-fi-cache", "bench", "stress"}
        if command not in allowed:
            raise HTTPException(status_code=400, detail=f"คำสั่ง '{command}' ไม่อยู่ในรายการที่อนุญาต")
        _check_slug(slug)
        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        quoted = shlex.quote(slug)
        script = (
            f"dir=\"$(ls -d ~/bundles/{quoted} ~/*/bundles/{quoted} 2>/dev/null | head -1)\"; "
            # ข้อความ echo ก็ต้องใช้ตัวที่ quote แล้ว — slug ดิบใน single quote คือช่องที่ review เจอ
            f"[ -n \"$dir\" ] || {{ echo 'ไม่พบ bundle '{quoted}' บน '{shlex.quote(name)} >&2; exit 1; }}; "
            f"cd \"$dir\" || exit 1; "
            # bundle ที่มีทั้ง -single.sh กับ -stacked.sh (deploy single แล้ว deploy stacked ทับก่อน renderer จะ
            # ย้ายตัวเก่าเป็น .replaced-*) — เคสจริง spark-head 2026-09-05 · `ls | head -1` ได้ single เสมอ แล้ว
            # sync-worker/verify-worker/logs-worker จากหน้าเว็บตายด้วย "unknown command" ของ controller เดี่ยว ·
            # เลือกตาม topology ใน MODEL_PROFILE.yaml เหมือน fleet._pick_controller
            f"{_CTL_PICK} "
            f"[ -n \"$ctl\" ] || {{ echo 'ไม่พบ controller' >&2; exit 1; }}; "
            f"{env_prefix.get(command, '')}\"$ctl\" {argv.get(command) or shlex.quote(command)}"
        )
        if command in long_running:
            try:
                return {"node": name, "slug": slug, "command": command,
                        "job": jobs.start_remote(name, slug, command, script).payload()}
            except jobs.JobError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        try:
            # คำสั่งที่เหลือเป็นชุดทดสอบสั้น ๆ กับการอ่านสถานะ — 10 นาทีเหลือเฟือ
            # (เดิมตั้งไว้ 1 ชั่วโมง ซึ่งแปลว่ายึด thread ของเว็บไว้ได้นานขนาดนั้นด้วย)
            result = run(node, script, timeout=600)
        except NodeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"node": name, "slug": slug, "command": command,
                "exit_code": result.exit_code, "output": (result.stdout + result.stderr)[-8000:]}

    @app.get("/api/nodes/{name}/models/{slug}/logs/stream", dependencies=guarded)
    async def node_logs_follow(request: Request, name: str, slug: str,
                               tail: int = Query(logstream.TAIL_DEFAULT, ge=1, le=2000),
                               worker: int = Query(0, ge=0, le=1)) -> StreamingResponse:
        """ตาม log ของโมเดลบนเครื่องอื่นแบบเกือบ realtime (SSE) — ssh ค้างสายเดียวต่อแผง

        ห้ามใช้ nodes.run (หมดเวลา 60 วิ) — ใช้ stream() ที่ถือ stdin ไว้ ปลายทางถูกห่อด้วย follow_wrap
        ให้หยุดทันทีที่ hub ปิดสาย · worker=1 = `logs worker N -f` ของ controller stacked
        """
        from lmds.nodes import find, stream
        from lmds.nodes.ssh import ctl_script, follow_wrap

        _check_slug(slug)
        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        verb = f"logs {'worker ' if worker else ''}{int(tail)} -f"
        script = ctl_script(slug, name, follow_wrap(verb))
        return logstream.response(request, key=f"{name}/{slug}",
                                  spawn=lambda: stream(node, script, hold_stdin=True))

    @app.get("/api/nodes/{name}/bench/{slug}", dependencies=guarded)
    def node_bench_detail(name: str, slug: str) -> dict:
        """ผลวัดเต็มของโมเดลบนเครื่องอื่น — ไฟล์อยู่ที่นั่น hub แค่ไปอ่านมา"""
        import shlex as _shlex

        from lmds.nodes import NodeError, find, run
        from lmds.nodes.ssh import _json_object

        _check_slug(slug)
        node_obj = find(name)
        if node_obj is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        try:
            result = run(node_obj, f"lmds agent bench --slug {_shlex.quote(slug)}", timeout=60)
        except NodeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        payload = _json_object(result.stdout) if result.ok else None
        if payload is None:
            raise HTTPException(
                status_code=409,
                detail=f"{name} ตอบกลับไม่ได้: {(result.stderr or result.stdout).strip()[:200]}")
        return payload

    @app.post("/api/nodes/{name}/bench/{slug}/remove", dependencies=guarded)
    def node_bench_delete(name: str, slug: str, body: dict | None = None) -> dict:
        """ลบผลวัดของโมเดลบนเครื่องอื่น — ผลอยู่ที่เครื่องที่วัด ไม่ได้อยู่ที่ hub"""
        import shlex as _shlex

        from lmds.nodes import NodeError, find, run

        _check_slug(slug)
        node_obj = find(name)
        if node_obj is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        keep = max(0, int((body or {}).get("keep_last") or 0))
        command = f"lmds bench remove {_shlex.quote(slug)} --keep-last {keep}"
        try:
            result = run(node_obj, command, timeout=120)
        except NodeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"node": name, "slug": slug, "ok": result.ok,
                "output": (result.stdout + result.stderr).strip()[-500:]}

    @app.post("/api/nodes/{name}/models/{slug}/bench", dependencies=guarded)
    def node_bench(name: str, slug: str, body: dict | None = None) -> dict:
        """สั่งวัดคะแนนโมเดลบนเครื่องอื่น — ผลถูกเก็บไว้ที่เครื่องนั้นตามเดิม

        ใช้ `lmds bench` ไม่ใช่ `bench` ของ controller เพราะตัวหลังมีไม่ครบทุก engine
        และวัดคนละวิธี ตัวเลขจึงเทียบข้ามเครื่องไม่ได้ ซึ่งเป็นเหตุผลเดียวที่มีตารางนี้
        """
        from lmds.nodes import find

        from . import jobs

        _check_slug(slug)
        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        options = body or {}
        flags = []
        if options.get("quick"):
            flags.append("--quick")
        if options.get("caps_only"):
            flags.append("--caps-only")
        flags += ["--runs", str(max(1, min(10, int(options.get("runs") or 3))))]
        script = f"lmds bench run {shlex.quote(slug)} {' '.join(flags)}"
        try:
            return {"node": name, "slug": slug, "command": "bench",
                    "job": jobs.start_remote(name, slug, "bench", script).payload()}
        except jobs.JobError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/models/{slug}/push/{name}", dependencies=guarded)
    def push_bundle(slug: str, name: str) -> dict:
        """ส่ง bundle ที่สร้าง+ตรวจแผนไว้ในเครื่องนี้ ไปติดตั้งบนเครื่องอื่น

        ทำไมส่ง ZIP แทนการสั่งให้ปลายทาง `lmds deploy` เอง: ผู้ใช้ตรวจแผนและอนุมัติ flag
        ไปแล้วบน bundle *ตัวนี้* — ให้ปลายทางวางแผนใหม่เองอาจได้คนละค่า กลายเป็นอนุมัติ
        แผนหนึ่งแล้วได้อีกแผนหนึ่งไปรัน
        """
        from lmds.fleet import bundle_roots
        from lmds.nodes import NodeError, find, push_file, run

        _check_slug(slug)   # กลายเป็นชื่อไฟล์ {slug}.zip และ path บนเครื่องปลายทาง
        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        archive = next((r / f"{slug}.zip" for r in bundle_roots() if (r / f"{slug}.zip").is_file()), None)
        if archive is None:
            raise HTTPException(status_code=404, detail=f"ไม่พบ {slug}.zip ในเครื่องนี้")
        # zip ถูกสร้างตอน generate — bundle.env/bundle.args ที่บันทึกจากหน้าเว็บทีหลังไม่อยู่ในนั้น ·
        # CLI `node push` แพ็กใหม่ตั้งแต่ 2026-09-03 แต่ปุ่มบนหน้าเว็บยังส่งของเก่า → node start ด้วย
        # ค่า default ทั้งที่ hub บอกว่าบันทึกแล้ว (audit 2026-09-04) · แพ็กจากโฟลเดอร์ทุกครั้งก่อนส่ง
        if archive.with_suffix("").is_dir():
            from lmds.packager.bundle import make_zip

            archive = make_zip(archive.with_suffix(""))
        try:
            sent = push_file(node, str(archive), f"/tmp/{slug}.zip")
            if not sent.ok:
                raise HTTPException(status_code=409, detail=(sent.stderr or "ส่งไฟล์ไม่สำเร็จ")[:300])
            quoted = shlex.quote(slug)
            unpacked = run(node, (
                f"mkdir -p ~/bundles && cd ~/bundles && unzip -oq /tmp/{quoted}.zip && "
                f"rm -f /tmp/{quoted}.zip && chmod +x ~/bundles/{quoted}/*.sh 2>/dev/null; "
                f"ls -d ~/bundles/{quoted}"
            ), timeout=300)
        except NodeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if not unpacked.ok:
            raise HTTPException(status_code=409, detail=(unpacked.stderr or "แตกไฟล์ไม่สำเร็จ")[:300])
        state.STORE.force(name)
        return {"node": name, "slug": slug, "path": unpacked.stdout.strip(),
                "size_mb": round(archive.stat().st_size / 1024**2, 1)}

    # ── งานที่ใช้เวลานาน: download / start / verify ────────────────────────
    @app.post("/api/models/{slug}/run/{command}", dependencies=guarded)
    def run_command(slug: str, command: str, body: dict | None = None) -> dict:
        state.STORE.invalidate_local()
        from lmds.fleet import find

        from . import jobs

        server = find(slug)
        if server is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        # ตรวจค่าเหมือนทางของ node — เดิมส่ง body ดิบ int("abc") ระเบิดเป็น 500 และ image
        # ข้าม allowlist ไปถึง `docker run` ได้
        try:
            options = jobs.clean_options(body)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        try:
            return jobs.start(slug, command, server.controller, options).payload()
        except jobs.JobError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    # ── คะแนนโมเดล ─────────────────────────────────────────────────────────
    @app.get("/api/bench", dependencies=guarded)
    def bench_index() -> dict:
        """ตารางคะแนน — รอบล่าสุดของทุกโมเดลที่เคยวัดบนเครื่องนี้"""
        from lmds.bench import all_runs, summarize

        return {"runs": [summarize(run) for run in all_runs()]}

    @app.get("/api/bench/fleet", dependencies=guarded)
    def bench_fleet() -> dict:
        """คะแนนของทั้งฟลีต — ของเครื่องนี้ + ถามทุก node ผ่าน SSH

        ผลวัดอยู่บนเครื่องที่รันโมเดล ไม่ใช่บน hub · ถ้าไม่รวมให้ hub คอนโซลที่คนใช้ประจำ
        จะขึ้นว่างเปล่าตลอด ทั้งที่เพิ่งวัดไปเมื่อกี้บน spark-head

        ไม่ยัดรวมกับ `agent info` ที่ถูก poll ทุกไม่กี่วินาที — อ่านตอนผู้ใช้เปิดดูเท่านั้น
        """
        import concurrent.futures

        from lmds.bench import all_runs, summarize
        from lmds.nodes import load as load_nodes
        from lmds.nodes.ssh import _json_object, run as node_run

        local = [dict(summarize(entry), machine_name="") for entry in all_runs()]

        def ask(node) -> tuple[str, list, str]:
            try:
                result = node_run(node, "lmds agent bench", timeout=45)
            except Exception as exc:
                return node.name, [], str(exc)[:200]
            if not result.ok:
                return node.name, [], (result.stderr or result.stdout).strip()[:200]
            payload = _json_object(result.stdout)
            if payload is None:
                # node เวอร์ชันเก่ายังไม่มีคำสั่งนี้ — ไม่ใช่ความผิดพลาดที่ต้องตกใจ
                return node.name, [], "node นี้ยังไม่มี `lmds agent bench` (อัปเดตก่อน)"
            return node.name, payload.get("runs") or [], ""

        nodes = [n for n in load_nodes()]
        remote: list[dict] = []
        unreachable: list[dict] = []
        if nodes:
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                for name, runs, error in pool.map(ask, nodes):
                    if error:
                        unreachable.append({"node": name, "error": error})
                        continue
                    remote += [dict(entry, machine_name=name) for entry in runs]
        return {"runs": local + remote, "unreachable": unreachable}

    @app.get("/api/bench/{slug}", dependencies=guarded)
    def bench_detail(slug: str) -> dict:
        from lmds.bench import BenchStoreError, load, runs_for

        _check_slug(slug)   # กลายเป็น path ใต้ ~/.lmds/bench — เดิมรับ slug ดิบจาก URL
        try:
            paths = runs_for(slug)
        except BenchStoreError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not paths:
            return {"run": None, "history": []}
        history = []
        for path in paths:
            try:
                entry = load(path)
            except (OSError, ValueError):
                continue
            history.append({
                "stamped_at": entry.get("stamped_at"),
                "engine_build": (entry.get("environment") or {}).get("engine_build", ""),
            })
        return {"run": load(paths[0]), "history": history}

    @app.delete("/api/bench/{slug}", dependencies=guarded)
    def bench_delete(slug: str, keep_last: int = 0) -> dict:
        """ลบผลวัดของโมเดลหนึ่งบนเครื่องนี้ — ผลสะสมจนตารางอ่านไม่ไหวถ้าไม่มีทางลบ"""
        from lmds.bench import BenchStoreError, remove

        # เดิมไม่ตรวจ slug เลย ทั้งที่ทางเดียวกันของ node (node_bench_delete) ตรวจ — และ remove()
        # ลบทุก *.json ใน path ที่ต่อได้ (audit 2026-10-06: `bench remove ../../myproject`)
        _check_slug(slug)
        try:
            return {"slug": slug, "removed": remove(slug, keep_last=max(0, keep_last))}
        except BenchStoreError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/bench/{slug}/run", dependencies=guarded)
    def bench_start(slug: str, body: dict | None = None) -> dict:
        """สั่งวัดเป็นงานเบื้องหลัง — วัดเต็มชุดกินเวลาหลายนาที คำขอ HTTP รอไม่ไหว"""
        import shlex as _shlex

        from lmds.fleet import find

        from . import jobs

        _check_slug(slug)
        server = find(slug)
        if server is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        if not server.running:
            raise HTTPException(
                status_code=409,
                detail=f"{slug} ยังไม่ได้รัน — วัดได้เฉพาะโมเดลที่รันอยู่",
            )
        options = body or {}
        flags = []
        if options.get("quick"):
            flags.append("--quick")
        if options.get("speed_only"):
            flags.append("--speed-only")
        if options.get("caps_only"):
            flags.append("--caps-only")
        runs = int(options.get("runs") or 3)
        flags += ["--runs", str(max(1, min(10, runs)))]
        script = f"lmds bench run {_shlex.quote(slug)} {' '.join(flags)}"
        try:
            job = jobs.start_shell(slug, "bench", script)
        except jobs.JobError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"job": job.payload()}

    @app.get("/api/jobs/{job_id}", dependencies=guarded)
    def job_status(job_id: str) -> dict:
        from . import jobs

        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="ไม่พบงานนี้")
        return job.payload()

    @app.post("/api/jobs/{job_id}/cancel", dependencies=guarded)
    def job_cancel(job_id: str) -> dict:
        """ยกเลิกงานที่ค้าง — งานที่ ssh แฮงค์ไม่มีทางจบเอง และล็อก (เครื่อง, โมเดล) ไว้ตลอดกาล

        เดิมไม่มีปุ่มนี้: start ที่ค้างอยู่ทำให้สั่งอะไรกับโมเดลนั้นไม่ได้อีกเลย (409 "กำลังรัน…")
        จนกว่าจะ restart ทั้ง hub

        `cancelled: true` แปลว่า process ของงาน **ทั้งกลุ่ม** หายแล้วจริง (TERM → รอ → KILL → รอ) ไม่ใช่แค่
        "ส่งสัญญาณไปแล้ว" — เดิมตอบ true ทั้งที่ตัวโหลดยังรันเป็นกำพร้าและล็อกยังไม่หลุด (audit 2026-10) ·
        ยังเหลือ = `cancelled: false` + `still_running: true` + `detail` · `notes` บอกสิ่งที่การฆ่า process
        **ไม่ได้** หยุด: container ที่ controller สั่ง docker สร้างไว้ และคำสั่งที่รันอยู่บนเครื่องอื่น
        """
        from . import jobs

        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="ไม่พบงานนี้")
        result = jobs.cancel(job)
        notes: list[str] = []
        if result["signalled"]:
            if job.node:
                # ที่ถูกฆ่าคือ ssh บน hub — คำสั่งปลายทางไม่มี tty จึงไม่ได้ SIGHUP และมักรันต่อบนเครื่องนั้น
                notes.append(f"only the ssh session on the hub was closed — the command may still be running on {job.node}; "
                             f"check before starting again (lmds node run {job.node} logs {job.slug})")
                # stacked: container ของ worker ที่ head สั่งไว้ยังอยู่จนกว่าจะ stop
                if job.command in {"start", "restart"} and _is_stacked_model(job.node, job.slug):
                    notes.append("stacked: the worker container(s) may still be running — "
                                 f"press stop on {job.slug} (lmds node run {job.node} stop {job.slug}) before starting again")
            elif job.command in jobs.MAY_LEAVE_CONTAINERS:
                # `docker run -d` ของ start และ container download ไม่ใช่ลูกของงาน — ฆ่ากลุ่มแล้วมันยังอยู่ได้
                notes.append("containers this command already asked docker to start are not part of the job and were "
                             f"not stopped — check the model card and press Stop on {job.slug} if one is still up")
        for note in notes:
            job.lines.append(note + "\n")
        return {"id": job.id, **result, "notes": notes}

    def _cached_model(name: str, slug: str) -> dict | None:
        cached = state.STORE.snapshot()["nodes"].get(name) or {}
        for model in ((cached.get("data") or {}).get("models") or []):
            if model.get("slug") == slug:
                return model
        return None

    def _is_stacked_model(name: str, slug: str) -> bool:
        model = _cached_model(name, slug) or {}
        return model.get("topology") == "stacked" and model.get("stacked_role", "head") == "head"

    # ── ลบ / autostart — ทำผ่าน fleet ตรง ๆ ไม่ใช่ job เพราะไม่ใช่คำสั่งของ controller ──
    @app.get("/api/models/{slug}/removal-plan", dependencies=guarded)
    def removal_preview(slug: str, keep_weights: bool = False) -> dict:
        from lmds.fleet import find, removal_plan

        server = find(slug)
        if server is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        from lmds.fleet.manager import is_kept

        items = removal_plan(server, include_weights=not keep_weights)
        return {
            "slug": slug,
            # kept = bundle อื่นยังใช้ของก้อนนี้ (weight ของโมเดลเดียวกัน) — จะไม่ถูกลบ · shared_with = ใครใช้
            "items": [{"label": i.label, "path": str(i.path), "bytes": i.size_bytes,
                       "is_weights": i.is_weights, "kept": is_kept(i),
                       "shared_with": list(getattr(i, "shared_with", None) or [])} for i in items],
            # ยอดที่ "จะหายไปจริง" — ไม่นับของที่เก็บไว้ ไม่งั้นกล่องยืนยันบอกว่าลบ 65 GB ทั้งที่ลบแค่ bundle
            "total_bytes": sum(i.size_bytes for i in items if not is_kept(i)),
        }

    @app.post("/api/models/{slug}/remove", dependencies=guarded)
    def remove(slug: str, body: dict | None = None) -> dict:
        """ลบ bundle ของโมเดลในเครื่องนี้ — สองขั้นเหมือนทางของ node: ดู removal-plan แล้วส่ง confirm = slug

        body: {"confirm": "<slug>", "keep_weights"?: bool (ไม่ส่ง = **เก็บ** weight)}

        เดิม handler รับแค่ `keep_weights` และ body ว่าง = ลบ weight หลายสิบ GB ทันที · การยืนยันอยู่ใน JS ของ
        หน้าเว็บอย่างเดียว ทั้งที่ SECURITY.md เขียนว่าหน้าเว็บต้องผ่านสองขั้น และ endpoint ของ node บังคับ
        confirm == slug อยู่แล้ว (audit 2026-10) · ค่าตั้งต้นของ weight ตามช่องติ๊กบนหน้าเว็บ ("Keep the weights"
        ติ๊กไว้ก่อน): จะลบ weight ต้องส่ง `keep_weights: false` มาเอง ไม่ใช่ได้มาเพราะลืมใส่ฟิลด์
        """
        from lmds.fleet import FleetError, find, remove_server

        server = find(slug)
        if server is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        body = _obj(body)
        if body.get("confirm") != slug:
            raise HTTPException(
                status_code=400,
                detail="ชื่อยืนยันไม่ตรงกับโมเดลที่จะลบ — ดูรายการที่จะถูกลบที่ "
                       f"GET /api/models/{slug}/removal-plan แล้วส่ง {{\"confirm\": \"{slug}\"}} · ยังไม่ได้ลบอะไร",
            )
        keep = body.get("keep_weights", True)
        if not isinstance(keep, bool):
            raise _bad_field("keep_weights", " true หรือ false")
        from lmds.fleet import removal_failed

        try:
            lines = remove_server(server, include_weights=not keep)
        except FleetError as exc:
            # หยุดโมเดลไม่ได้ → ยังไม่ได้ลบอะไร · 409 พร้อมเหตุผล หน้าเว็บโชว์ detail แล้วคงรายการไว้
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        finally:
            # หลังลบเสร็จเท่านั้น — ลบไปแล้วบางส่วนก็ยังต้องทิ้งแคช ไม่งั้นหน้าเว็บโชว์ของที่ไม่มีอยู่
            state.STORE.invalidate_local()
        return {"slug": slug, "done": lines, "failed": removal_failed(lines)}

    @app.post("/api/models/{slug}/autostart", dependencies=guarded)
    def autostart(slug: str, body: dict | None = None) -> dict:
        from lmds.fleet import FleetError, disable_autostart, enable_autostart, find

        server = find(slug)
        if server is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จัก {slug}")
        enabled = bool((body or {}).get("enabled"))
        try:
            # ต้องใช้ sudo — เว็บไม่มี tty ให้กรอกรหัส ถ้าไม่ผ่าน FleetError จะบอกคำสั่งให้รันเอง
            name = enable_autostart(server) if enabled else disable_autostart(server)
        except FleetError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        finally:
            state.STORE.invalidate_local()
        return {"slug": slug, "unit": name, "enabled": enabled}

    # ── fleet หลายเครื่อง — hub คุม node อื่นผ่าน SSH ────────────────────────
    @app.get("/api/nodes", dependencies=guarded)
    def nodes_list() -> dict:
        return {"nodes": [
            {"name": n.name, "host": n.host, "user": n.user, "port": n.port, "note": n.note,
             "site": n.site,
             "lmds_version": n.lmds_version, "lmds_commit": n.lmds_commit,
             "last_seen": n.last_seen, "last_error": n.last_error,
             # IP ที่เครื่องนั้นรายงานเอง — ค่าล่าสุดจากทะเบียน จึงบอกได้ทันทีตั้งแต่การ์ดขึ้น
             # และยังบอกได้ตอนเครื่องดับ (host ที่ใช้ SSH เป็นชื่อได้ ไม่ใช่ IP เสมอไป)
             "local_ip": n.local_ip,
             "cluster_ip": n.cluster_ip, "cluster_iface": n.cluster_iface,
             # deploy สำหรับเครื่องอื่นต้องระบุ target เอง — แนะนำจากฮาร์ดแวร์ที่เคยตรวจไว้
             "suggested_target": _node_target_hint(n.name)}
            # ลำดับที่ผู้ใช้ลากจัดเอง — หน้าเว็บวางการ์ดตามลำดับที่ได้รับ ไม่ต้องเรียงเองอีก
            for n in _ordered_nodes()
        ]}

    @app.get("/api/fleet/summary", dependencies=guarded)
    def fleet_summary() -> dict:
        """Fleet at a glance — machines, GPUs, VRAM and running models across all.

        Reads only what the store already cached from the last `agent info` per
        node (plus the hub), so it costs no SSH on a poll. Nodes not yet probed
        are reported as `pending` rather than counted as zero, so the numbers say
        'known so far' honestly instead of undercounting a fleet still loading.
        """
        from lmds.nodes import load

        snap = state.STORE.snapshot()

        def agg(data: dict | None) -> tuple[int, float, int, int, int]:
            data = data or {}
            host = data.get("host") or {}
            # แถว "เงา" ที่ state.decorate_stacked เติมลงการ์ดของ worker ไม่ใช่ bundle อีกตัว — โมเดล stacked
            # หนึ่งตัวนับที่ head ครั้งเดียว (เดิมไทล์ "Models running" ขึ้น 2 running · 2 deployed สำหรับโมเดลเดียว ·
            # กติกาเดียวกับ fleet/consistency.py และ isWorkerShadow ของหน้าเว็บ)
            models = [m for m in (data.get("models") or []) if m.get("stacked_role") != "worker"]
            gpus = host.get("gpus") or []
            vram = sum((g.get("vram_gb") or 0) for g in gpus)
            running = sum(1 for m in models if m.get("running"))
            healthy = sum(1 for m in models if m.get("healthy"))
            return len(gpus), vram, running, healthy, len(models)

        gpus, vram, running, healthy, models_total = agg((snap.get("host") or {}).get("data"))
        machines = online = 1  # the hub itself
        pending = 0
        nodes = snap.get("nodes") or {}
        for n in load():
            machines += 1
            if not n.last_error:
                online += 1
            data = (nodes.get(n.name) or {}).get("data")
            if data:
                g, v, r, h, mt = agg(data)
                gpus += g
                vram += v
                running += r
                healthy += h
                models_total += mt
            else:
                pending += 1
        return {
            "machines": machines, "online": online, "pending": pending,
            "gpus": gpus, "vram_gb": round(vram),
            "models_running": running, "models_healthy": healthy, "models_total": models_total,
        }

    @app.put("/api/nodes/order", dependencies=guarded)
    def nodes_reorder(body: dict) -> dict:
        """บันทึกลำดับการ์ดที่ผู้ใช้ลากจัด — เก็บที่ hub ไม่ใช่ในเบราว์เซอร์

        เก็บเฉพาะชื่อที่มีในทะเบียนจริง ไม่งั้นลิสต์จะโตขึ้นเรื่อย ๆ ทุกครั้งที่ลบเครื่อง
        """
        from lmds.config import Settings
        from lmds.nodes import load

        names = body.get("names")
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise HTTPException(status_code=400, detail="ต้องส่ง names เป็นลิสต์ของชื่อเครื่อง")
        known = {n.name for n in load()}
        seen: list[str] = []
        for name in names:
            if name in known and name not in seen:
                seen.append(name)
        settings = Settings.load()
        settings.ui.node_order = seen
        settings.save()
        return {"names": seen}

    @app.post("/api/nodes/{name}/install", dependencies=guarded)
    def node_install(name: str, body: dict | None = None) -> dict:
        """ติดตั้ง/อัปเดต LMDS บนเครื่องนั้นจากหน้าเว็บ

        เครื่องที่เพิ่งเพิ่มเข้ามามักยังไม่มี LMDS — เดิมหน้าเว็บบอกแค่ว่าติดต่อไม่ได้
        พร้อมคำสั่งให้ไป ssh ทำเอง ทั้งที่ hub ต่อ SSH ได้อยู่แล้วและ CLI ก็มี
        `lmds node install` มาตลอด
        """
        from lmds.nodes import HubDirtyError, find, prepare_install

        from . import jobs

        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        # prerequisite (docker/toolkit) ต้องใช้ sudo ซึ่งไม่มี tty ให้กรอกรหัส — ค่าเริ่มต้นจึงข้าม
        # hub ส่งโค้ดของตัวเองไปให้ก่อน (scp ~2 MB) — เครื่องนั้นไม่ต้องมีสิทธิ์เข้า GitHub
        # hub ที่มีไฟล์แก้ค้าง = 409 (node จะได้ commit ไม่ใช่โค้ดที่ hub รัน) เว้นแต่ force:true (audit 2026-09-06 C3)
        try:
            script = prepare_install(node, with_prereq=bool((body or {}).get("with_prereq")),
                                     force=bool((body or {}).get("force")))
        except HubDirtyError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        def refresh_after(job) -> list[str]:
            # การ์ดต้องไม่โชว์ commit/controller เก่าอีก 15 วิหลังงานจบ — ปุ่ม Update อ่านผล probe ซ้ำจากตรงนี้
            state.STORE.force(name)
            return []

        try:
            job = jobs.start_remote(name, "_install", "install", script, on_done=refresh_after)
        except jobs.JobError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"node": name, "job": job.payload()}

    @app.get("/api/fleet/consistency", dependencies=guarded)
    def fleet_consistency() -> dict:
        """"ตรง hub" 3 มิติต่อเครื่อง (code · controllers · runtimes) — จากแคช agent info + ทะเบียน ไม่ SSH

        โครงเดียวกับ `lmds fleet check --json` (ฟังก์ชันเดียวกัน) · เครื่องที่แคชยังไม่มีข้อมูลใช้ตัวนับจากทะเบียน
        (`source: registry`) ซึ่งบอกได้ว่าค้างกี่ใบแต่ไม่รู้ชื่อ
        """
        from lmds.fleet.consistency import fleet_report

        snap = state.STORE.snapshot()
        return fleet_report(snap.get("nodes") or {}, _ordered_nodes(), (snap.get("host") or {}).get("data"))

    @app.post("/api/models/{slug}/regenerate", dependencies=guarded)
    def regenerate_local(slug: str, body: dict | None = None) -> dict:
        """regenerate controller ของ bundle บนเครื่องนี้จาก MODEL_PROFILE.yaml — ออฟไลน์ (ไม่ใช่ lmds rebuild)"""
        from lmds.fleet.refresh import format_result, refresh_bundles

        _check_slug(slug)
        results = refresh_bundles([slug], if_older=bool((body or {}).get("if_older")))
        state.STORE.invalidate_local()
        result = results[0]
        if result.action == "missing":
            raise HTTPException(status_code=404, detail=result.detail or f"ไม่รู้จัก {slug}")
        return {"slug": slug, **result.payload(), "line": format_result(result), "ok": result.ok}

    @app.post("/api/nodes/{name}/models/{slug}/regenerate", dependencies=guarded)
    def regenerate_on_node(name: str, slug: str, body: dict | None = None) -> dict:
        """`lmds bundles refresh <slug>` บนเครื่องนั้น — ปุ่ม regenerate บนการ์ด (ทำงานออฟไลน์ ไม่กี่วินาที)"""
        from lmds.nodes import NodeError, find, run

        _check_slug(slug)
        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        flags = " --if-older" if (body or {}).get("if_older") else ""
        remote = f"lmds bundles refresh {shlex.quote(slug)}{flags}"
        try:
            result = run(node, remote, timeout=300)
            state.STORE.force(name)
        except NodeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"node": name, "slug": slug, "command": "regenerate",
                "exit_code": result.exit_code, "output": (result.stdout + result.stderr)[-8000:]}

    @app.post("/api/hub/fix-docker", dependencies=guarded)
    def hub_fix_docker(body: dict) -> dict:
        """ให้ user ของ hub เรียก docker ได้ — usermod -aG docker แล้วรีสตาร์ต session ของ user ให้กลุ่มมีผล

        เคสจริง 2026-09-05 (ลูกค้า cynbangkok): hub เป็นเครื่อง GPU เครื่องเดียว ติดตั้งผ่านปุ่ม Update แล้ว
        "มี Docker แต่ user ปัจจุบันเรียกไม่ได้" — เครื่องอื่นมีฟอร์ม Set up (รหัส sudo ผ่าน ssh) แต่ hub เองไม่มี
        body: {"password"} → {"ok", "steps", "restart_scheduled", "note"}
        · รหัสไปทาง stdin ของ sudo -S เท่านั้น · ไม่เขียนลงดิสก์ · ไม่ขึ้น argv
        · กลุ่มใหม่ไม่มีผลกับ process ที่รันอยู่ (รวม lmds-web) → ถ้า lmds-web เป็น unit ที่ enable ไว้ จะสั่ง
          systemd-run หน่วง 5 วิ ให้ restart user@<uid> (คอนโซลหายไปครู่เดียวแล้วกลับมาพร้อมสิทธิ์ใหม่)
          ไม่งั้นบอกให้ logout/login เอง
        """
        import getpass
        import subprocess

        from lmds.hardware.profiler import docker_access

        password = str((body or {}).get("password") or "")
        user = getpass.getuser()
        steps: list[dict] = []

        def sudo(args: list[str], what: str) -> bool:
            done = subprocess.run(["sudo", "-S", "-p", "", *args], input=password + "\n",
                                  capture_output=True, text=True, timeout=120)
            steps.append({"step": what, "ok": done.returncode == 0,
                          "detail": "" if done.returncode == 0 else (done.stderr or done.stdout).strip()[-300:]})
            return done.returncode == 0

        before = docker_access(user)
        if before["usable"]:
            return {"ok": True, "steps": [{"step": "docker already usable", "ok": True, "skipped": True}],
                    "restart_scheduled": False, "note": "nothing to do"}
        if not before["installed"]:
            raise HTTPException(status_code=400, detail="Docker is not installed on the hub — install it first: curl -fsSL https://get.docker.com | sudo sh")
        if not password:
            raise HTTPException(status_code=400, detail="sudo password required")
        if not before["in_group"]:
            if not sudo(["usermod", "-aG", "docker", user], f"add {user} to the docker group"):
                return {"ok": False, "steps": steps, "restart_scheduled": False, "note": ""}
        else:
            steps.append({"step": f"{user} already in the docker group", "ok": True, "skipped": True})
        after = docker_access(user)
        if after["usable"]:
            return {"ok": True, "steps": steps, "restart_scheduled": False, "note": "docker is usable now"}
        # กลุ่มมีผลกับ session ใหม่เท่านั้น — รีสตาร์ต user manager ให้ (คอนโซลจะดับ ~10 วิ)
        enabled = subprocess.run(["systemctl", "--user", "is-enabled", "lmds-web"], capture_output=True, text=True).stdout.strip()
        uid = os.getuid()
        if enabled == "enabled":
            ok = sudo(["systemd-run", "--on-active=5", "--unit=lmds-relogin", "--collect",
                       "systemctl", "restart", f"user@{uid}.service"],
                      "restart this user's session in 5 s so the new group takes effect")
            return {"ok": ok, "steps": steps, "restart_scheduled": ok,
                    "note": "the console goes away for ~10 s while the session restarts — reload the page after"}
        steps.append({"step": "lmds-web is not an enabled service — log out and back in (or reboot) to pick up the group",
                      "ok": True, "skipped": True})
        return {"ok": True, "steps": steps, "restart_scheduled": False,
                "note": f"log out and back in, or: sudo systemctl restart user@{uid}"}

    @app.post("/api/nodes/{name}/setup", dependencies=guarded)
    def node_setup(name: str, body: dict) -> dict:
        """ตั้งค่าที่ต้องใช้ root บนเครื่องนั้น — รหัสผ่านมากับ request นี้ ใช้ครั้งเดียว

        **ไม่เก็บรหัสผ่าน**: ไม่เขียนลงดิสก์ ไม่ใส่ใน argv (ส่งทาง stdin ของ ssh)
        ไม่ log และทะเบียน node ไม่มีฟิลด์ให้เก็บ · ผู้ใช้ต้องกรอกใหม่ทุกครั้งที่ต้องใช้
        """
        from lmds.nodes import NodeError, find, run_privileged

        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        password = (body or {}).get("password") or ""
        if not password:
            raise HTTPException(status_code=400, detail="ต้องใส่รหัสผ่าน sudo ของ user บนเครื่องนั้น")
        try:
            outcomes = run_privileged(node, password, with_prereq=bool((body or {}).get("with_prereq")))
        except NodeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        state.STORE.force(name)
        return {"node": name, "steps": outcomes,
                "ok": all(step["ok"] for step in outcomes)}

    @app.post("/api/secrets/hf", dependencies=guarded)
    def save_hf_token(body: dict) -> dict:
        """เก็บ HF token ไว้ที่ hub — ใช้กับรุ่น gated/private ครั้งต่อ ๆ ไปโดยไม่ต้องพิมพ์ซ้ำ

        เก็บผ่าน keyring ของเครื่องถ้ามี ไม่มีก็ไฟล์สิทธิ์ 0600 · **ไม่เคยเขียนลง bundle**
        และไม่ตอบค่ากลับออกไป — คืนแค่ว่าเก็บไว้ที่ backend ไหน
        """
        from lmds.secrets import set_secret

        token = _text(_obj(body), "token")
        if not token:
            raise HTTPException(status_code=400, detail="ต้องใส่ token ก่อน")
        try:
            # set_secret ปฏิเสธค่าที่มีตัวควบคุม — token ที่มีบรรทัดใหม่เคยเขียนบรรทัดของ secret ตัวอื่นลงไฟล์ได้
            backend = set_secret("hf", token)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"saved": True, "backend": backend}

    @app.post("/api/nodes/{name}/fix-permissions", dependencies=guarded)
    def node_fix_permissions(name: str, body: dict) -> dict:
        """คืนสิทธิ์แคชโมเดลบนเครื่องนั้นให้เป็นของ user — ทางเดียวกับปุ่ม setup (รหัสใช้ครั้งเดียว)

        เคสจริง: container ที่รันเป็น root โหลด weight ลงแคช พอสั่ง sync-worker ซึ่งคัดลอก
        ในฐานะ user ผ่าน SSH ก็เจอไฟล์ของ root โหมด 600 แล้ว rsync ตายด้วย exit 23
        """
        from lmds.nodes import NodeError, find, ownership_steps, run_privileged

        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        password = (body or {}).get("password") or ""
        if not password:
            raise HTTPException(status_code=400, detail="ต้องใส่รหัสผ่าน sudo ของ user บนเครื่องนั้น")
        try:
            outcomes = run_privileged(node, password, steps=ownership_steps(node.user))
        except NodeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"node": name, "steps": outcomes, "ok": all(step["ok"] for step in outcomes)}

    @app.post("/api/nodes/{name}/fix-docker", dependencies=guarded)
    def node_fix_docker(name: str, body: dict) -> dict:
        """ให้ user บนเครื่องนั้นเรียก docker ได้ — ทางเดียวกับปุ่ม setup (รหัสใช้ครั้งเดียว)

        เคสจริง 2026-09-22 (ลูกค้า cynbangkok, Kirz-MSI-203): กด download แล้ว docker ตอบ
        `permission denied ... unix:///var/run/docker.sock` · hub มี /api/hub/fix-docker
        มาตั้งแต่ 2026-09-05 แต่ node ไม่มี — ลูกค้าที่ใช้หน้าเว็บอย่างเดียวจึงตันสนิท
        """
        from lmds.nodes import NodeError, docker_group_steps, find, run_privileged

        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        password = (body or {}).get("password") or ""
        if not password:
            raise HTTPException(status_code=400, detail="ต้องใส่รหัสผ่าน sudo ของ user บนเครื่องนั้น")
        try:
            outcomes = run_privileged(node, password, steps=docker_group_steps(node.user))
        except NodeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        state.STORE.force(name)
        return {"node": name, "steps": outcomes, "ok": all(step["ok"] for step in outcomes)}

    # ── เปลี่ยน hostname ของ OS บนเครื่องนั้น ──────────────────────────────────────
    # เครื่องที่ส่งออกไปแล้วเข้าได้ทางคอนโซลนี้ทางเดียว (ไม่มี SSH ตรง) — ปุ่มนี้จึงเป็น *ทางเดียว*
    # ที่ผู้ดูแลจะแก้ชื่อที่ตั้งซ้ำกันได้ · เดินตามรอยเดียวกับ wizard เครือข่ายคลัสเตอร์ทุกอย่าง:
    # รหัส sudo มากับ request นี้ ใช้ครั้งเดียว ไปทาง stdin ของ ssh ไม่เขียนดิสก์ ไม่อยู่ใน argv
    def _rename_context(name: str) -> tuple:
        """(node, ทะเบียนทั้งฟลีต, host payload จากแคช, โมเดลของเครื่องนี้, hostname ของ hub)"""
        import platform

        from lmds.nodes import find

        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        nodes, hosts, _errors = _cluster_hosts()
        entry = state.STORE.snapshot()["nodes"].get(name) or {}
        models = ((entry.get("data") or {}).get("models")) or []
        # hub ไม่มีแถวในทะเบียน — ชื่อสมาชิกคลัสเตอร์ของมันคือ hostname ของ OS ตรง ๆ (ดู /api/cluster)
        # จึงต้องนับเข้าไปในรายการ "ชื่อที่ถูกใช้ไปแล้ว" ด้วย · platform.node() คือแหล่งเดียวกับที่
        # profiler ใช้ ไม่ต้องไป profile ฮาร์ดแวร์ใหม่เพื่ออ่านสตริงเดียว
        return node, nodes, hosts, models, platform.node()

    @app.get("/api/nodes/{name}/rename-host", dependencies=guarded)
    def node_rename_host_preflight(name: str, hostname: str = "") -> dict:
        """สิ่งที่ต้องรู้ก่อนโชว์ฟอร์มเปลี่ยนชื่อ — {current, new, valid, error, blockers, warnings, sudo_needed}

        `?hostname=` ว่าง = ยังไม่ได้พิมพ์ (ตรวจเฉพาะข้อห้ามที่ไม่ขึ้นกับชื่อใหม่) · ตรวจที่นี่เป็นการ
        บอกล่วงหน้าเท่านั้น POST ตรวจซ้ำทุกข้อกับเครื่องจริงอีกครั้ง
        """
        from lmds.nodes import NodeError, run
        from lmds.nodes.hostname import preflight
        from lmds.nodes.netplan import sudo_needs_password

        node, nodes, hosts, models, hub = _rename_context(name)
        try:
            needed = sudo_needs_password(node, runner=run)
        except NodeError:
            needed = None      # ถามไม่ได้ (hub ไม่มี ssh · เครื่องไม่ตอบ) = ไม่รู้ → ถือว่าต้องใส่รหัส ไม่ใช่ 500
        return preflight(node, hostname, nodes=nodes, hosts=hosts, models=models,
                         hub_hostname=hub, sudo_needed=True if needed is None else needed)

    @app.post("/api/nodes/{name}/rename-host", dependencies=guarded)
    def node_rename_host(name: str, body: dict) -> dict:
        """เปลี่ยน hostname ของ OS บนเครื่องนั้น — body: {"hostname", "password"?}

        → {ok, changed, old, new, steps, rolled_back, blockers, warnings} · ล้มกลางคัน = ถอยกลับ
        ให้เองด้วยสำเนาของรอบนั้น (เก็บไว้ที่ /root/lmds-hostname บนเครื่อง ไม่ได้ลบทิ้ง)

        **ชื่อในทะเบียนไม่ถูกแตะ** — คนละอย่างกับ hostname ของ OS โดยตั้งใจ (ดู nodes/hostname.py)
        ทะเบียนไม่มีฟิลด์ hostname ด้วยซ้ำ จึงแค่สั่งสำรวจเครื่องนั้นใหม่ให้ป้ายบนจอตรงทันที
        """
        from lmds.nodes import NodeError, run
        from lmds.nodes.hostname import HostnameError, rename_host, twin_names

        node, nodes, hosts, models, hub = _rename_context(name)
        twins = twin_names(name, hosts)
        try:
            result = rename_host(node, str((body or {}).get("hostname") or ""),
                                 str((body or {}).get("password") or ""),
                                 nodes=nodes, hosts=hosts, models=models, hub_hostname=hub, runner=run)
        except HostnameError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except NodeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if result["changed"]:
            # ป้ายในคอนโซลและตัวยุบฝาแฝด (machine_identity = hostname + ชุด IP) อ่านจาก payload
            # ที่แคชไว้ — ไม่บังคับสำรวจใหม่ ชื่อเก่าจะค้างบนจออีก 15 วินาทีแล้วดูเหมือนกดไม่ติด
            # · แถวฝาแฝด (เครื่องเดียวกันที่ถูก add ไว้สองชื่อ) ต้องสำรวจพร้อมกัน ไม่งั้นช่วง 15 วิ นั้น
            #   มันจะถือ hostname คนละค่ากัน แล้วถูกนับเป็นสองเครื่องจนแผน parallel ของกลุ่มเปลี่ยน
            for target in [name, *twins]:
                state.STORE.force(target)
        return result

    def _attach_node_jobs(name: str, payload: dict) -> dict:
        """แปะงานที่กำลังรันของแต่ละโมเดลลงไปใน payload — หน้าเว็บจะได้ตามต่อได้หลังรีเฟรช"""
        from . import jobs

        for model in payload.get("models") or []:
            job = jobs.active_for(model.get("slug", ""), name)
            if job is not None:
                model["job"] = job.payload()
        return payload

    def _ordered_nodes():
        """ทะเบียนเรียงตามลำดับที่ผู้ใช้ลากจัดไว้ — ใช้ให้เหมือนกันทุกที่ที่แสดงรายชื่อเครื่อง

        รวมถึงลำดับสมาชิกในกลุ่ม stacked ด้วย เพราะสมาชิกตัวแรกคือเครื่องที่ถูกเสนอเป็น head
        """
        from lmds.config import Settings
        from lmds.nodes import in_saved_order, load

        return in_saved_order(load(), Settings.load().ui.node_order)

    def _node_target_hint(name: str) -> str:
        # เครื่องที่ติดต่อไม่ได้มี entry อยู่แต่ data เป็น None — `.get("data", {})` ไม่ช่วย
        # เพราะ default ใช้เฉพาะตอน "ไม่มีคีย์" ไม่ใช่ตอนค่าเป็น None · เคสนี้ทำให้ /api/nodes
        # ตอบ 500 แล้วทั้งส่วน Other machines หายไปทั้งก้อน
        cached = state.STORE.snapshot()["nodes"].get(name) or {}
        return _suggest_target((cached.get("data") or {}).get("host"))

    @app.get("/api/nodes/{name}/inventory", dependencies=guarded)
    def node_inventory(name: str, refresh: bool = False) -> dict:
        """สถานะของ node หนึ่งเครื่อง — เครื่องล่มต้องไม่ทำให้ทั้งหน้าพัง จึงคืน reachable=false"""
        from lmds.nodes import NodeError, find, probe, status_from_probe, update

        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")

        # ปกติอ่านจากแคช (ตอบทันทีแม้เครื่องนั้นอยู่ไกล) · refresh=true = ผู้ใช้กดเอง
        if not refresh:
            cached = state.STORE.snapshot()["nodes"].get(name)
            if cached and not cached["stale"]:
                if cached["data"]:
                    return _attach_node_jobs(name, {
                        "name": name, "reachable": True, "error": "",
                        "age_seconds": cached["age_seconds"], **cached["data"]})
                return {"name": name, "reachable": False, "error": cached["error"],
                        "age_seconds": cached["age_seconds"], "host": None, "models": []}
        def remember(**changes: str) -> None:
            """บันทึกสถานะกลับ registry — ล้มเหลวได้ ห้ามลามไปล้มคำตอบของผู้ใช้

            update() โยน NodeError ถ้าหาเครื่องไม่เจอตอนนั้น ซึ่งเกิดได้จริงเพราะ
            ระหว่าง find() กับตรงนี้มี probe() คั่นอยู่หลายวินาที และ nodes.yaml
            ถูก read-modify-write ร่วมกันทุกคำขอ เคยทำให้ web daemon ล้มมาแล้ว
            """
            try:
                update(name, **changes)
            except NodeError:
                pass

        state.STORE.mark_refreshing(name)
        # ผลต้องลงแคชด้วย — เดิมตอบกลับอย่างเดียว refresher ส่ง snapshot เก่าผ่าน SSE ภายใน 3 วิ
        # ทับการ์ดที่เพิ่งสด และ `refreshing` ค้างเป็น true เพราะไม่มีใครมา set_node ให้
        try:
            info = probe(node)
        except NodeError as exc:
            state.STORE.set_node(name, None, str(exc)[:300])
            remember(last_error=str(exc)[:200])
            return {"name": name, "reachable": False, "error": str(exc), "host": None, "models": []}
        state.STORE.set_node(name, info)
        # last_seen ด้วย — ทะเบียนที่มีผล probe ใหม่แต่เวลาเก่า ถูกอ่านว่า "ยังไม่ได้ตรวจตอนนี้" (consistency.remembered_only)
        remember(last_error="", last_seen=_timestamp(), **status_from_probe(info))
        # อ่านกลับจากแคชเพื่อให้ได้บทบาท stacked (decorate_stacked) เหมือนทางแคช/SSE
        decorated = (state.STORE.snapshot()["nodes"].get(name) or {}).get("data") or info
        return _attach_node_jobs(name, {"name": name, "reachable": True, "error": "", **decorated})

    @app.get("/api/scan", dependencies=guarded)
    def scan_weights(all_nodes: bool = False) -> dict:
        """weight ที่มีอยู่แล้วบนเครื่อง — อ่านอย่างเดียว ไม่ย้ายไม่ลบ"""
        import json as json_module

        from lmds.scanner import scan

        def rows(models) -> list[dict]:
            return [{"kind": m.kind, "name": m.name, "path": m.path, "size_gb": m.size_gb,
                     "shards": m.shard_count, "layout": m.layout} for m in models]

        payload = {"host": rows(scan())}
        if all_nodes:
            import concurrent.futures

            from lmds.nodes import load, run as run_remote

            # ถามทุกเครื่องพร้อมกัน (แบบเดียวกับ bench_fleet) — เดิมไล่ทีละเครื่อง timeout 300
            # ฟลีต 8 เครื่องที่มีตัวหนึ่งค้างคือ request แขวน thread ของเว็บไว้เป็นสิบนาที
            def ask(node) -> tuple[str, list]:
                try:
                    result = run_remote(node, "lmds scan --json", timeout=60)
                    return node.name, (json_module.loads(result.stdout).get("host", [])
                                       if result.ok else [])
                except Exception:  # noqa: BLE001 — เครื่องเดียวตอบไม่ได้ = ช่องว่าง ไม่ใช่ทั้งหน้าพัง
                    return node.name, []

            nodes = load()
            if nodes:
                with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                    for name, found in pool.map(ask, nodes):
                        payload[name] = found
        return payload

    @app.get("/api/recipes", dependencies=guarded)
    def recipes_list() -> dict:
        """สูตรที่รันผ่านจริง — สิ่งที่ใช้แทน LLM เมื่อเครื่องไม่มี provider"""
        from lmds.recipes import load_catalog
        from lmds.recipes.sync import configured_source, synced_source

        configured_repo, _configured_ref = configured_source()
        return {"recipes": [
            {"match": r.match, "label": r.label, "engine": r.engine, "image": r.image,
             "serving": r.serving, "tools": r.tool_calling.get("parser"),
             "reasoning": r.reasoning.get("parser"), "notes": r.notes,
             "source": r.source, "validated_on": r.validated_on,
             # สูตรที่ดึงมาจากรีโป controller ของทีม — บอกที่มาให้เห็นว่าไม่ใช่ของที่ฝังมากับโปรแกรม
             "controller": r.controller, "topology": r.topology}
            for r in load_catalog()
            # รีโปที่ปุ่ม Sync จะดึง — ค่าจาก config.yaml (recipes.sync_repo) ว่าง = ของทีม
        ], "source": synced_source(), "default_repo": configured_repo}

    @app.post("/api/recipes/sync", dependencies=guarded)
    def recipes_sync(body: dict | None = None) -> dict:
        """ดึงสูตรใหม่จากรีโป controller ของทีม — อ่านไฟล์อย่างเดียว ไม่รันสคริปต์

        **ต้นทางเป็นค่าตั้งของ hub ไม่ใช่ของ request** (recipes.sync_repo / recipes.sync_ref ใน config.yaml
        · ว่าง = รีโปของทีม) — เดิมรับ `repo`/`ref` จาก body แล้วส่งตรงให้ git: ใครก็ตามที่ยิง endpoint นี้ได้
        (ทุกคนเมื่อเปิด `--no-auth`) เลือกได้ว่า hub จะ clone อะไรลงที่ไหน · audit 2026-10 พิสูจน์ในแซนด์บ็อกซ์
        ว่า POST เดียวลบ config dir ทั้งโฟลเดอร์ และอีก POST รันคำสั่งบน hub · เหตุผลเดียวกับที่
        web/selfupdate.py ไม่รับ remote จาก request · หน้าเว็บส่ง `{}` มาตลอดอยู่แล้ว
        """
        from lmds.recipes.sync import SyncError, configured_source
        from lmds.recipes.sync import sync as sync_recipes

        body = _obj(body)
        repo, ref = configured_source()
        for key, configured in (("repo", repo), ("ref", ref)):
            asked = body.get(key)
            if asked not in (None, "", configured):
                raise HTTPException(
                    status_code=400,
                    detail=f"endpoint นี้ไม่รับ {key} จากคำขอ — ต้นทางของสูตรเป็นค่าตั้งของ hub ({repo} @ {ref}) · "
                           "เปลี่ยนที่ recipes.sync_repo / recipes.sync_ref ใน config.yaml ของ hub "
                           "หรือรันบน hub เอง: lmds recipes --sync --repo <url> --ref <branch>",
                )
        try:
            return sync_recipes(repo, ref, now=_timestamp())
        except SyncError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/cluster", dependencies=guarded)
    def cluster_view(refresh: bool = False) -> dict:
        """เครื่องไหนจับคู่ stacked กันได้บ้าง

        ค่าเริ่มต้นอ่านจาก**แคชของ refresher** จึงตอบทันทีและเรียกถี่ได้ — สถานะคลัสเตอร์
        จะได้อยู่บนหน้าจอตลอด ไม่ใช่ต้องกดปุ่มทุกครั้งถึงจะเห็น (ผู้ใช้ขอ 2026-08-31)

        `refresh=true` = ไปต่อทุกเครื่องสด ๆ ซึ่งช้ากว่ามาก — ใช้กับปุ่ม "ตรวจใหม่" เท่านั้น

        ข้อมูลที่ cluster_groups ต้องใช้ (host payload + cluster_ip + site + ชื่อคลัสเตอร์)
        อยู่ในแคชครบอยู่แล้ว เพราะ refresher probe ทุกเครื่องรอบละ 15 วิเพื่อทำการ์ดสถานะ
        อยู่ดี — ของเดิมไปเรียก probe() ซ้ำอีกชุดโดยไม่จำเป็น
        """
        from lmds.config import Settings
        from lmds.inventory import host_payload
        from lmds.nodes import (
            NodeError, check_cluster_ip, cluster_groups, probe, stack_ready,
            suggest_cluster_ip,
        )

        def row(name, host, cluster_ip, is_self, stack, cluster_name: str = ""):
            # ส่งข้อมูลดิบอย่างเดียว — หน้าเว็บเป็นภาษาอังกฤษ จึงเรียบเรียงประโยคฝั่ง JS
            check = check_cluster_ip(host, cluster_ip)
            has_gpu = bool(host.get("gpus"))
            return {
                "name": name, "self": is_self, "reachable": True,
                # ผู้ใช้สั่งไว้ว่าเครื่องนี้เอาไปจับกลุ่มได้ไหม — ต่างจาก ready ที่มาจากการตรวจ
                "stack": stack,
                # เครื่องที่ไม่มี GPU (hub ที่เป็น VM ควบคุม) ไม่มีวันเข้ากลุ่มได้ — เดิมขึ้นแถวแรกว่า
                # "not ready · 10G too slow" เหมือนเป็นเครื่องที่ต้องไปแก้ ทั้งที่มันไม่ใช่ผู้สมัครตั้งแต่แรก
                "candidate": has_gpu,
                "reason": "" if has_gpu else "control-plane",
                # ชื่อจริงของเครื่อง — ต่างจากชื่อในทะเบียน จึงเป็นทางเดียวที่ผู้ใช้จะเห็นว่า
                # สองรายการนี้คือเครื่องเดียวกันที่ถูกเพิ่มไว้สองชื่อ
                "hostname": host.get("hostname") or "",
                "ready": stack_ready(host), "has_gpu": has_gpu,
                "fabric": host.get("fabric"), "cluster_ip": cluster_ip,
                # ชื่อคลัสเตอร์ที่ตั้งเอง — ช่องแก้ในหน้าเว็บอ่านค่านี้ ถ้าไม่ส่งมาช่องจะว่าง
                # ทุกครั้งที่รีเฟรช แล้วดูเหมือนกด Save ไม่ติด
                "cluster_name": cluster_name,
                # IP ที่ตั้งไว้แล้วและผ่านการตรวจ = คำแนะนำที่ดีที่สุด · เดิมเสนอเส้น 200G อีกเส้น
                # (spark-head: ตั้ง 10.100.152.1 แต่ช่องเสนอ 10.100.153.1) ดูเหมือนตั้งผิดทั้งที่ถูก
                "suggested_ip": cluster_ip if check["state"] == "ok" else suggest_cluster_ip(host),
                "ip": check,
            }

        local = host_payload()
        local_name = local.get("hostname") or "this machine"
        # hub เองไม่ได้อยู่ในทะเบียน จึงยังไม่มีที่เก็บ cluster IP ของตัวเอง — เสนอจากการ์ดที่ตรวจพบ
        # ส่วน "เอาเข้ากลุ่มไหม" และไซต์ เก็บใน config.yaml (ทะเบียนไม่มีแถวของ hub ให้เก็บ)
        # ไซต์เป็นคีย์หนึ่งของการจับกลุ่ม (cluster.py) — เดิมฝังเป็น "" ตายตัว hub จึงจับคู่กับ
        # เครื่องที่ผู้ใช้จัดไว้ไซต์เดียวกันไม่ได้เลย แม้สายและฮาร์ดแวร์จะตรงกันทุกอย่าง
        hub_cluster = Settings.load().cluster
        stack_self = hub_cluster.stack_self
        machines = [{"name": local_name, "host": local, "cluster_ip": suggest_cluster_ip(local),
                     "site": hub_cluster.site, "cluster_name": "", "stack": stack_self}]
        rows = [row(local_name, local, machines[0]["cluster_ip"], True, stack_self, "")]
        snapshot = state.STORE.snapshot() if not refresh else {}
        cached_nodes = (snapshot.get("nodes") or {}) if isinstance(snapshot, dict) else {}
        for node in _ordered_nodes():
            try:
                if refresh:
                    host = (probe(node).get("host")) or {}
                else:
                    entry = cached_nodes.get(node.name) or {}
                    data = entry.get("data")
                    if not data:
                        # ยังไม่เคยสำรวจสำเร็จ — บอกตามจริง ดีกว่าไปต่อสดแล้วทำหน้าค้าง
                        raise NodeError(entry.get("error") or "ยังไม่มีข้อมูล — รอ refresher รอบถัดไป")
                    host = data.get("host") or {}
            except NodeError as exc:
                rows.append({"name": node.name, "self": False, "reachable": False, "ready": False,
                             "hostname": "", "has_gpu": False, "error": str(exc)[:200], "fabric": None,
                             "stack": node.stack, "cluster_ip": node.cluster_ip,
                             "cluster_name": node.cluster_name, "suggested_ip": "",
                             "ip": {"state": "unset", "iface": "", "speed_gbps": None}})
                continue
            machines.append({"name": node.name, "host": host, "cluster_ip": node.cluster_ip,
                             "site": node.site, "cluster_name": node.cluster_name,
                             "stack": node.stack})
            rows.append(row(node.name, host, node.cluster_ip, False, node.stack, node.cluster_name))
        return {"machines": rows, "groups": cluster_groups(machines), "live": refresh}

    @app.get("/api/nodes/{name}/models/{slug}/clone/targets", dependencies=guarded)
    def clone_targets(name: str, slug: str) -> dict:
        """เครื่องไหนรับสำเนาได้บ้าง — ไซต์เดียวกันขึ้นก่อน และบอกว่าจะวิ่งเส้นไหน"""
        from lmds.fleet.clone import CloneError, plan_clone
        from lmds.nodes import find, in_saved_order, load
        from lmds.config import Settings

        _check_slug(slug)
        source = find(name)
        if source is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")

        rows = []
        order = Settings.load().ui.node_order
        for node in in_saved_order(load(), order):
            if node.name == name:
                continue
            try:
                plan = plan_clone(slug, name, node.name)
            except CloneError:
                continue
            rows.append({"name": node.name, "site": node.site,
                         "same_site": plan.same_site, "link": plan.link,
                         "addr": plan.target_addr})
        # ไซต์เดียวกันมาก่อน — สายในแร็คเร็วกว่าข้ามไซต์เป็นสิบเท่า
        rows.sort(key=lambda r: (not r["same_site"], r["link"] != "cluster", r["name"]))
        return {"targets": rows}

    @app.post("/api/nodes/{name}/models/{slug}/clone", dependencies=guarded)
    def clone_model(name: str, slug: str, body: dict) -> dict:
        """ทำสำเนาโมเดลไปอีกเครื่อง — ไฟล์วิ่งตรงระหว่างสองเครื่อง ไม่ผ่าน hub

        ทำเป็น job เบื้องหลังเพราะ 90 GB ใช้เวลาเป็นนาที · รอใน HTTP request เดียว
        ผู้ใช้จะเห็นหน้าค้างโดยไม่รู้ว่าคืบหน้าหรือตายไปแล้ว
        """
        import pathlib as _pathlib
        import shutil as _shutil
        import subprocess as _subprocess
        import tempfile as _tempfile

        from lmds.fleet.clone import (
            CloneError, _install_temp_key, build_rsync_command, check_target_space,
            inspect_source, make_marker, plan_clone, revoke_temp_key,
        )
        from lmds.nodes import find
        from lmds.web import jobs

        _check_slug(slug)
        target_name = _text(_obj(body), "to")
        if not target_name:
            raise HTTPException(status_code=400, detail="ต้องระบุเครื่องปลายทาง (to)")

        try:
            plan = inspect_source(plan_clone(slug, name, target_name))
            # ดิสก์ปลายทางไม่พอ = rsync ตายกลางทางแล้วทิ้งไฟล์ครึ่ง ๆ ไว้ · ถามก่อนเสียเวลา 1 วินาที
            check_target_space(plan)
        except CloneError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        target_node = find(target_name)
        marker = make_marker()
        key_dir = _tempfile.mkdtemp(prefix="lmds-clone-")
        key_file = _pathlib.Path(key_dir) / "id"
        try:
            _subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", marker,
                             "-f", str(key_file)], check=True)
            private = key_file.read_text(encoding="utf-8")
            public = (key_file.with_suffix(".pub")).read_text(encoding="utf-8")
        except (OSError, _subprocess.CalledProcessError) as exc:
            raise HTTPException(status_code=500, detail=f"สร้างกุญแจชั่วคราวไม่ได้: {exc}") from exc
        finally:
            _shutil.rmtree(key_dir, ignore_errors=True)

        try:
            _install_temp_key(target_node, public, marker)
        except CloneError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        def cleanup(job):
            # ถอนกุญแจเสมอ ไม่ว่างานจะสำเร็จหรือล้ม
            if revoke_temp_key(target_node, marker):
                return [f"\nถอนกุญแจชั่วคราวออกจาก {target_name} แล้ว\n"]
            return [f"\nถอนกุญแจชั่วคราวออกจาก {target_name} ไม่สำเร็จ — "
                    f"ลบบรรทัดที่มี {marker} ใน ~/.ssh/authorized_keys เองด้วย\n"]

        try:
            job = jobs.start_remote(
                name, slug, f"clone → {target_name}",
                build_rsync_command(plan, target_node.user),
                stdin_text=private, on_done=cleanup,
            )
        except jobs.JobError as exc:
            revoke_temp_key(target_node, marker)
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        return {"id": job.id, "slug": slug, "source": name, "target": target_name,
                "total_bytes": plan.total_bytes, "link": plan.link,
                "same_site": plan.same_site}

    @app.post("/api/cluster/write", dependencies=guarded)
    def cluster_write(body: dict) -> dict:
        """เขียน cluster.env ลง bundle ของกลุ่มที่เลือก — ขั้นสุดท้ายของ deploy แบบ stacked

        เดิมหน้าเว็บทำขั้นนี้ไม่ได้เลย: หน้า Cluster พิมพ์คำสั่ง
        `lmds node cluster --write <slug> --on <เครื่อง>` ให้ไปก็อปรันเอง · คนที่ deploy
        ผ่านหน้าเว็บล้วน ๆ จึงได้ bundle ที่ยังไม่รู้ IP ของคู่ตัวเอง แล้ว start ก็ค้างที่
        NCCL init โดยไม่มีอะไรบอกว่าเพราะอะไร
        """
        from lmds.fleet.cluster_env import ClusterEnvError, write_cluster_env
        from lmds.nodes.stacked import StackedError, select_members

        body = _obj(body)
        slug, head = _text(body, "slug"), _text(body, "head")
        if not slug or not head:
            raise HTTPException(status_code=400, detail="ต้องระบุ slug และ head")
        _check_slug(slug)
        workers = _worker_names(body)
        nnodes_asked = body.get("nnodes")
        if nnodes_asked is not None and (isinstance(nnodes_asked, bool) or not isinstance(nnodes_asked, int)
                                         or not 2 <= nnodes_asked <= 64):
            raise _bad_field("nnodes", "จำนวนเต็ม 2-64")
        if body.get("on") is not None and not isinstance(body.get("on"), str):
            raise _bad_field("on", "ข้อความ (ชื่อเครื่อง)")

        groups = (cluster_view() or {}).get("groups") or []
        try:
            # จำนวนเครื่องตาม bundle ที่ render ไว้บน hub — ไม่ใช่ตามขนาดกลุ่ม (กลุ่ม 4 เครื่องกับ
            # bundle 2 เครื่องเคยได้ NNODES=4 ทับแผน) และไม่ใช่ตามจำนวน worker ที่ส่งมา
            nnodes = nnodes_asked or _local_bundle_node_count(slug)
            trimmed = select_members(groups, head, workers=workers, nnodes=nnodes)
            # bundle ที่รันจริงอยู่บน head เสมอ — ไม่ส่ง `on` = head · ส่ง "" = สำเนาบน hub (ไม่มีวันถูกรัน แต่ขอได้)
            on = body.get("on")
            on_node = head if on is None else (str(on).strip() or None)
            result = write_cluster_env(slug, [trimmed], head, None, on_node)
        except (ClusterEnvError, StackedError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"target": result.target, "head_ip": result.head_ip,
                "worker_ips": result.worker_ips, "nnodes": result.nnodes,
                "workers": [m["name"] for m in trimmed["members"][1:]],
                "iface": result.iface}

    def _local_bundle_node_count(slug: str) -> int | None:
        """NNODES ของ bundle ที่อยู่บน hub — None เมื่อไม่มี bundle ที่นี่ (เขียนตามทั้งกลุ่ม)"""
        from lmds.fleet import bundle_roots
        from lmds.nodes.stacked import bundle_node_count

        for root in bundle_roots():
            if (root / slug).is_dir():
                return bundle_node_count(root / slug)
        return None

    def _cluster_hosts() -> tuple[dict, dict, dict]:
        """(ทะเบียน, host payload จากแคช, error จากแคช) — ของที่หมอและการจับคู่ต้องใช้"""
        from lmds.nodes import load

        nodes = {n.name: n for n in load()}
        snap = state.STORE.snapshot()["nodes"]
        hosts = {name: ((entry.get("data") or {}).get("host")) for name, entry in snap.items()}
        errors = {name: entry.get("error") or "" for name, entry in snap.items()}
        return nodes, hosts, errors

    def _fill_sudo_needed(summary: dict, nodes: dict) -> None:
        from concurrent.futures import ThreadPoolExecutor

        from lmds.nodes import run
        from lmds.nodes.netplan import sudo_needs_password

        names = [n for n, v in summary.items() if v.get("reachable") and n in nodes]
        if not names:
            return
        with ThreadPoolExecutor(max_workers=min(8, len(names))) as pool:
            for name, needed in zip(names, pool.map(lambda n: sudo_needs_password(nodes[n], runner=run), names), strict=True):
                summary[name]["sudo_needed"] = True if needed is None else needed

    def _worker_names(body: dict) -> list[str]:
        """`workers` (รายชื่อ) + `worker` (ตัวเดียว · มาก่อน) → รายชื่อไม่ซ้ำ · ชนิดผิด = 400"""
        workers = _names(body, "workers")
        first = _text(body, "worker")
        return [first, *[w for w in workers if w != first]] if first else workers

    def _pair_names(body: dict) -> tuple[str, list[str]]:
        body = _obj(body)
        head = _text(body, "head")
        workers = _worker_names(body)
        if not head or not workers:
            raise HTTPException(status_code=400, detail="ต้องระบุ head และ worker")
        return head, workers

    @app.post("/api/cluster/pair", dependencies=guarded)
    def cluster_pair(body: dict) -> dict:
        """ให้ head เข้า worker ได้โดยไม่ถามรหัส — ข้อต่อที่ controller stacked ต้องใช้แต่ไม่มีใครติดตั้งให้

        `lmds node setup` ติดตั้งแต่กุญแจของ hub · controller บน head ssh ไป worker ด้วยกุญแจของ
        head เอง จึงตายด้วย "Permission denied (publickey)" ที่ sync-worker/start — เหตุผลอันดับต้น
        ที่ลูกค้าบอกว่า "multi-node ไม่เคยติด" · กุญแจเกิดบน head ไม่ผ่าน hub (ดู nodes/cluster_ssh)
        """
        from lmds.nodes import NodeError, find, run
        from lmds.nodes.cluster_ssh import pair_workers

        head_name, worker_names = _pair_names(body)
        head = find(head_name)
        runner = run
        if head is None and _is_hub_name(head_name):
            # hub เป็น head: กุญแจเกิดบน hub เอง (ไม่ ssh ไปหาตัวเอง) · ขั้นของ worker ยังไปทาง ssh ตามเดิม
            # · เดิมตอบ 404 "ไม่รู้จักเครื่อง" ทั้งที่หน้า Cluster เสนอ hub เป็น head และปุ่มสัญญาว่าจะจับคู่ ssh ให้
            from types import SimpleNamespace

            head = SimpleNamespace(name=head_name)

            def runner(node, script, timeout=60):  # noqa: ANN001 — รูปเดียวกับ nodes.run
                return _run_on_hub(script, timeout) if node is head else run(node, script, timeout=timeout)
        if head is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {head_name}")
        workers = []
        for name in worker_names:
            worker = find(name)
            if worker is None:
                raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
            if not worker.cluster_ip:
                raise HTTPException(status_code=400,
                                    detail=f"{name} has no cluster IP yet — set it first, the head reaches "
                                           "the worker over that address")
            workers.append((worker, worker.cluster_ip))
        try:
            steps = pair_workers(head, workers, runner=runner)
        except NodeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"head": head_name, "workers": worker_names, "steps": steps,
                "ok": bool(steps) and all(s["ok"] for s in steps)}

    @app.get("/api/cluster/doctor", dependencies=guarded)
    def cluster_doctor(head: str = "", worker: str = "", slug: str = "") -> dict:
        """ทำไมคู่นี้ยังใช้ stacked ไม่ได้ — ทีละข้อพร้อมคำสั่งแก้ (อ่านอย่างเดียว ไม่แตะอะไรบนเครื่อง)"""
        from lmds.nodes import run
        from lmds.nodes.doctor import describe, diagnose_pair

        head, worker = head.strip(), worker.strip()
        if not head or not worker:
            raise HTTPException(status_code=400, detail="ต้องระบุ head และ worker")
        if slug:
            _check_slug(slug)
        nodes, hosts, errors = _cluster_hosts()
        report = diagnose_pair(head, worker, nodes=nodes, hosts=hosts, errors=errors,
                               runner=run, slug=slug)
        for finding in report["findings"]:
            finding["text"] = describe(finding, "en")
        return report

    # ── ตั้งค่าสาย ConnectX จาก hub (เทียบเท่า Cluster Assistant ของ NVIDIA Sync) ──
    # apply ใช้เวลาเป็นนาที (netplan apply + ยืนยัน + ping + กุญแจ หลายเครื่อง) จึงเป็น job ที่หน้าเว็บตามด้วย
    # GET /api/jobs/{id} เหมือนงานอื่น — แต่ไม่ใช่ "หนึ่ง ssh หนึ่งงาน" ของ jobs.start_remote จึงสร้าง Job เองแล้ว
    # ป้อน output เป็นบรรทัด `[เครื่อง] ขั้น: ok|failed — รายละเอียด` ที่ wizard แปลงเป็นติ๊กต่อเครื่อง
    _net_results: dict[str, dict] = {}
    _net_steps: dict[str, list[dict]] = {}
    _net_lock = threading.Lock()
    NET_JOB_SLUG = "cluster-network"

    def _net_order(body: dict) -> list[str]:
        from lmds.nodes import find

        names = [str(n).strip() for n in (body.get("nodes") or []) if str(n).strip()]
        if len(names) < 2:
            raise HTTPException(status_code=400, detail="ต้องระบุ nodes อย่างน้อย 2 เครื่อง")
        unknown = [n for n in names if find(n) is None]
        if unknown:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {', '.join(unknown)}")
        return names

    @app.post("/api/cluster/inspect", dependencies=guarded)
    def cluster_inspect(body: dict) -> dict:
        """ดูสาย/พอร์ต/IP ปัจจุบันของเครื่องที่เลือก แล้วเดา topology — อ่านจากแคช ไม่แตะเครื่อง

        body: {"nodes": [...], "topology"?: direct|ring|switch (หรือค่า kind ที่เคยตอบไป)}
        → {"nodes": {name: {reachable, error, hostname, spark, sudo_needed,
             fabric: {ports: [{qsfp_port, carrier, speed_gbps, interfaces: [{iface, function, carrier, speed_gbps,
                               ip, prefix, rdma_device, netplan_managed}]}], links, netplan_files, nvidia_sync},
             ports, netplan_files, nvidia_sync}},
           "topology": {kind, topology, links, reason, order, cabled}, "findings": [...doctor...], "ok"}
        """
        from lmds.nodes.doctor import describe, diagnose_network
        from lmds.nodes.netplan import inspect_nodes

        order = _net_order(body)
        nodes, hosts, errors = _cluster_hosts()
        topology = str(body.get("topology") or "")
        result = inspect_nodes(order, hosts, errors, topology)
        # sudo ต้องใส่รหัสไหม — ถามเครื่องจริงพร้อมกัน (เคสจริง msi-5 มี NOPASSWD · wizard ไม่ควรบังคับกรอก)
        _fill_sudo_needed(result["nodes"], nodes)
        from lmds.nodes import run as _run_node

        report = diagnose_network(order, nodes=nodes, hosts=hosts, errors=errors, topology=topology, runner=_run_node)
        for finding in report["findings"]:
            finding["text"] = describe(finding, "en")
        return {**result, "findings": report["findings"], "ok": report["ok"]}

    @app.post("/api/cluster/plan", dependencies=guarded)
    def cluster_plan(body: dict) -> dict:
        """วางแผน IP/netplan ให้กลุ่ม — body: {"nodes", "base_subnet"?, "topology"?} → แผน (netplan.build_plan)

        `ok: false` + `reason` เมื่อสายไม่ตรงผัง (200 ไม่ใช่ 4xx — หน้าเว็บโชว์เหตุผลให้คนไปเสียบสาย)
        """
        from lmds.nodes.netplan import DEFAULT_BASE_SUBNET, NetplanError, build_plan

        order = _net_order(body)
        nodes, hosts, _errors = _cluster_hosts()
        try:
            return build_plan(order, hosts, base_subnet=str(body.get("base_subnet") or DEFAULT_BASE_SUBNET),
                              topology=str(body.get("topology") or ""), nodes=nodes)
        except NetplanError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    def _net_step_lines(step: dict) -> list[str]:
        """แปลง step ของ apply_plan เป็นบรรทัดในภาษาที่ wizard อ่าน (write netplan · netplan apply · verify addresses ·
        ping X (ip) · pair SSH · registry) — คำว่า ok/failed ตัดสินสี"""
        node = step.get("node") or "hub"
        what, ok, detail = step.get("step", ""), step.get("ok"), step.get("detail") or ""
        tail = f" — {detail}" if detail else ""
        state = "ok" if ok else "failed"
        # ตรวจก่อนแตะเครื่อง (netplan.PREFLIGHT_STEP) — เดิมไม่มีสาขานี้จะตกไป "pair SSH — …" ข้างล่างซึ่งอ่านผิดเรื่อง
        if what.startswith("safe to write netplan"):
            return [f"[{node}] netplan preflight: {state}{tail}"]
        if what == "stage netplan file":
            return [f"[{node}] write netplan: {state}{tail}"]
        if what.startswith("write ") and "netplan apply" in what:
            return [f"[{node}] netplan apply: {state}{tail}"]
        if what.startswith("verify addresses"):
            return [f"[{node}] verify addresses: {state}{tail}"]
        if what.startswith("rollback"):
            return [f"[{node}] rolled back to the previous netplan: {state}{tail}"]
        if what.startswith("ping "):
            _, peer, ip, _via, iface = what.split(" ", 4)
            return [f"[{node}] ping {peer} ({ip}) via {iface}: {state}{tail}"]
        if what.startswith("registry updated"):
            return [f"[{node}] registry: {detail} saved" if ok else f"[{node}] registry: failed{tail}"]
        if what.startswith("iperf3"):
            return [f"[{node}] {what}: {detail or state}"]
        if what.startswith("sudo password"):
            return [f"[{node}] sudo: {state}{tail}"]
        # ufw (0.6.1) — เคยตกไปสาขา pair SSH ข้างล่างแล้วขึ้นว่า "pair SSH — firewall: … : paired" ซึ่งอ่านผิดเรื่อง
        if what.startswith("firewall"):
            return [f"[{node}] firewall: {state}{tail}"]
        # ขั้นของ cluster_ssh.pair_workers (กุญแจ/authorized_keys/config/ทดสอบ)
        return [f"[{node}] pair SSH — {what}: {'paired' if ok else 'failed'}{tail}"]

    @app.post("/api/cluster/apply", dependencies=guarded)
    def cluster_apply(body: dict) -> dict:
        """ตั้งค่าตามแผน — body: {"plan", "passwords": {node: sudo pw}, "wait"?: bool, "pair"?, "speed_test"?}

        → {"job": {...jobs payload...}} แล้วตามด้วย GET /api/jobs/{id} (output = บรรทัด `[node] step: ok|failed`,
        exit_code 0 = IP ขึ้นครบ ping ถึง กุญแจใช้ได้) · ผลเต็ม (netplan.apply_plan: {ok, applied, steps, nodes,
        pings, pairing, speed, registry}) อยู่ที่ GET /api/cluster/apply/{id} · `wait: true` = รอในคำขอเดียว
        แล้วคืน {"job", "result"} · รหัสอยู่แค่ในหน่วยความจำระหว่างงานรัน
        """
        import uuid

        from lmds.nodes import find, run
        from lmds.nodes.netplan import apply_plan
        from lmds.web import jobs

        body = _obj(body)
        plan = body.get("plan") or {}
        # รหัส sudo ต่อเครื่อง: {ชื่อเครื่อง: รหัส} — list/ข้อความ เคยระเบิดที่ .items() เป็น 500
        passwords = _mapping(body, "passwords")
        if not all(isinstance(k, str) and isinstance(v, str) for k, v in passwords.items()):
            raise _bad_field("passwords", " object ของ {ชื่อเครื่อง: รหัสผ่าน}")
        if not isinstance(plan, dict) or not plan.get("nodes"):
            raise HTTPException(status_code=400, detail="ต้องส่ง plan จาก /api/cluster/plan")
        order = plan.get("order") or []
        if not isinstance(order, list) or not all(isinstance(n, str) for n in order):
            raise HTTPException(status_code=400, detail="plan.order ต้องเป็นรายชื่อเครื่อง — ส่ง plan จาก /api/cluster/plan")
        # ไม่มีรหัสของเครื่องไหน = apply_plan ตรวจ `sudo -n` ให้ (NOPASSWD ผ่าน · ไม่งั้นล้มก่อนแตะอะไร)
        nodes = {n: find(n) for n in order}
        if any(v is None for v in nodes.values()):
            raise HTTPException(status_code=404, detail="มีเครื่องในแผนที่ไม่อยู่ในทะเบียนแล้ว")
        options = {"pair": bool(body.get("pair", True)), "speed_test": bool(body.get("speed_test", True))}

        with jobs._LOCK:
            current = jobs._JOBS.get(jobs._ACTIVE.get(NET_JOB_SLUG, ""))
            if current and current.running:
                raise HTTPException(status_code=409, detail="a cluster network apply is already running — wait for it")
            job = jobs.Job(id=uuid.uuid4().hex, slug=NET_JOB_SLUG, command="cluster-apply",
                           steps=["cluster-apply"])
            jobs._JOBS[job.id] = job
            jobs._ACTIVE[NET_JOB_SLUG] = job.id
        job.lines.append(f"cluster network apply: {' → '.join(order)} ({plan.get('topology')})\n")
        # step แบบโครงสร้างสะสมไว้ให้ wizard อ่านระหว่างงานเดิน — wizard วาดติ๊กต่อเครื่องจาก `steps` ของ
        # GET /api/cluster/apply/{id} ไม่ใช่จากบรรทัด log · เดิม route นั้นให้แค่ result ตอนจบ → ติ๊กเป็น "·" และ
        # log "Started…" ตลอดหลายนาทีที่ netplan/ping/pair กำลังทำงาน
        with _net_lock:
            _net_steps[job.id] = []

        def progress(step: dict) -> None:
            with _net_lock:
                _net_steps[job.id].append(dict(step))
            for line in _net_step_lines(step):
                job.lines.append(line + "\n")

        def work() -> None:
            try:
                result = apply_plan(plan, passwords, nodes=nodes, runner=run, progress=progress, **options)
            except Exception as exc:  # noqa: BLE001 — งานเบื้องหลังต้องจบด้วยผล ไม่ใช่หายไปเฉย ๆ
                job.lines.append(f"[hub] apply: failed — {str(exc)[:300]}\n")
                result = {"ok": False, "applied": False, "steps": [], "nodes": {}, "pings": [], "pairing": [],
                          "speed": [], "registry": {}, "error": str(exc)[:300]}
            with _net_lock:
                _net_results[job.id] = result
            job.lines.append("done — cluster IPs saved to the registry\n" if result.get("ok")
                             else ("addresses are up but ping/pairing did not all pass\n" if result.get("applied")
                                   else "apply failed — see the lines above\n"))
            for name in order:
                state.STORE.force(name)
            job.exit_code = 0 if result.get("ok") else 1

        if body.get("wait"):
            work()
            return {"job": job.payload(), "result": _net_results.get(job.id)}
        threading.Thread(target=work, daemon=True).start()
        return {"job": job.payload()}

    @app.get("/api/cluster/apply/{job_id}", dependencies=guarded)
    def cluster_apply_status(job_id: str) -> dict:
        """ผลเต็มของงาน apply — {"id", "running", "steps": [step ที่ทำแล้ว…], "job": payload,
        "result": null|{...apply_plan...}} · `steps` มาตั้งแต่งานยังเดิน (wizard วาดติ๊กจากตรงนี้)"""
        from lmds.web import jobs

        job = jobs.get(job_id)
        if job is None or job.slug != NET_JOB_SLUG:
            raise HTTPException(status_code=404, detail="ไม่รู้จักงานนี้")
        with _net_lock:
            result = _net_results.get(job_id)
            steps = list(_net_steps.get(job_id) or [])
        return {"id": job_id, "running": job.running, "steps": steps, "job": job.payload(), "result": result}

    @app.post("/api/cluster/remove-net", dependencies=guarded)
    def cluster_remove_net(body: dict) -> dict:
        """ถอนไฟล์ netplan ของ LMDS บนเครื่องนั้น (ย้ายไป /root/netplan-disabled) — body: {"node", "password"}
        → {"node", "ok", "removed", "absent", "detail", "steps"}"""
        from lmds.nodes import find, run
        from lmds.nodes.netplan import DISABLED_DIR, remove_net

        name = str(body.get("node") or "").strip()
        password = str(body.get("password") or "")
        node = find(name) if name else None
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        # ไม่มีรหัส = remove_net ตรวจ `sudo -n` (NOPASSWD) ให้เอง
        result = remove_net(node, password, runner=run)
        state.STORE.force(name)
        failed = next((s for s in result["steps"] if not s["ok"]), None)
        detail = (f"{failed['step']}: {failed['detail'] or 'failed'}" if failed
                  else "no LMDS netplan file was present — registry cleared" if result.get("absent")
                  else f"netplan file moved to {DISABLED_DIR} on {name}, ports released, registry cleared")
        return {"node": name, "detail": detail, **result}

    @app.get("/api/license", dependencies=guarded)
    def license_get() -> dict:
        """สถานะไลเซนส์ของ hub นี้ + ตัวเลขที่นับได้ — ไม่ต่อออกเน็ตทั้งสิ้น"""
        from lmds import licensing
        from lmds.licensing import store as license_store

        status = licensing.load()
        count = licensing.count_here()
        lic = status.license
        return {
            "state": status.state,
            "summary": status.describe(),
            "reason": status.reason,
            "path": str(status.path or licensing.license_path()),
            "read_only": status.read_only,
            "unlimited": status.unlimited,
            "machines_allowed": status.machines_allowed,
            "free_machines": licensing.FREE_SERVING_MACHINES,
            "permissions_warning": license_store.permissions_warning(status.path),
            "counted": {
                "serving": count.serving,
                "control_plane": count.control_plane,
                "unknown": count.unknown,
                "serving_names": count.serving_names,
                "unknown_names": count.unknown_names,
                "explain": count.explain(),
            },
            "license": None if lic is None else {
                "id": lic.id,
                "tier": lic.tier,
                "licensed_to": lic.licensed_to,
                "machines": lic.machines,
                "issued": lic.issued.isoformat(),
                "expires": lic.expires.isoformat() if lic.expires else None,
                "contact": lic.contact,
            },
        }

    @app.post("/api/license", dependencies=guarded)
    def license_post(body: dict) -> dict:
        """ติดตั้งไฟล์ไลเซนส์ที่วางมาในช่อง — ตรวจลายเซ็นก่อนเขียนเสมอ

        ใบที่ใช้ไม่ได้ต้องไม่เขียนทับใบเดิมที่ยังดีอยู่ (store.install จัดการให้แล้ว)
        จึงตอบ 400 พร้อมเหตุผล ไม่ใช่เขียนลงไปก่อนแล้วค่อยบ่น
        """
        from lmds import licensing

        text = str((body or {}).get("text") or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="วางเนื้อไฟล์ไลเซนส์มาด้วย")
        status = licensing.install(text)
        if status.state == "invalid":
            raise HTTPException(status_code=400,
                                detail=f"ไลเซนส์ใช้ไม่ได้ — ไม่ได้เขียนทับของเดิม · {status.reason}")
        return {"state": status.state, "summary": status.describe(), "path": str(status.path)}

    @app.patch("/api/cluster/self", dependencies=guarded)
    def cluster_self_patch(body: dict) -> dict:
        """ค่าของ hub เองที่เครื่องอื่นเก็บไว้ในทะเบียน — node อื่นใช้ PATCH /api/nodes/{name}

        stack = เอา hub เข้ากลุ่ม stacked ไหม · site = ไซต์ที่ hub ตั้งอยู่ (ว่าง = เอาป้ายออก)
        ทั้งคู่ลงที่ config.yaml เพราะ hub ไม่มีแถวของตัวเองใน nodes.yaml
        """
        from lmds.config import Settings

        if "stack" not in body and "site" not in body:
            raise HTTPException(status_code=400, detail="ต้องระบุฟิลด์ stack (true/false) หรือ site")
        settings = Settings.load()
        if "stack" in body:
            settings.cluster.stack_self = bool(body["stack"])
        if "site" in body:
            # ตัดช่องว่างหัวท้ายเหมือน PATCH /api/nodes/{name} — " isit" กับ "isit" ต้องเป็นไซต์เดียวกัน
            # ไม่งั้นรางซ้ายจะขึ้นสองกลุ่มที่อ่านแล้วเหมือนกันเป๊ะ
            settings.cluster.site = str(body["site"] or "").strip()
        settings.save()
        return {"stack": settings.cluster.stack_self, "site": settings.cluster.site}

    @app.patch("/api/nodes/{name}", dependencies=guarded)
    def node_patch(name: str, body: dict) -> dict:
        """แก้ค่าที่แก้ได้ของเครื่อง — cluster IP/interface, โน้ต, และไซต์ (จัดกลุ่มบนหน้าจอ)"""
        from lmds.nodes import NodeError, find, update

        if find(name) is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        body = _obj(body)
        changes = {k: body[k] for k in ("cluster_ip", "cluster_iface", "note", "site",
                                        "cluster_name", "stack")
                   if k in body}
        # ชนิดต้องตรงก่อนถึงทะเบียน — `{"cluster_ip": 5}` เคยระเบิดใน validate_cluster_ip เป็น 500 และค่าที่
        # ไม่ใช่ข้อความ (list/object) จะถูกเขียนลง nodes.yaml ทั้งอย่างนั้นแล้วพังตอนอ่านกลับ
        for key, value in changes.items():
            if key == "stack":
                if not isinstance(value, bool):
                    raise _bad_field(key, " true หรือ false")
            elif value is None:
                changes[key] = ""                       # null = ล้างค่า เหมือนส่งข้อความว่าง
            elif not isinstance(value, str):
                raise _bad_field(key, "ข้อความ")
        if "site" in changes:
            changes["site"] = changes["site"].strip()   # ว่าง = เอาป้ายออก
        if not changes:
            raise HTTPException(status_code=400, detail="ไม่มีฟิลด์ที่แก้ได้ในคำขอนี้")
        try:
            node = update(name, **changes)
        except NodeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"name": node.name, "cluster_ip": node.cluster_ip,
                "cluster_iface": node.cluster_iface, "note": node.note,
                "site": node.site, "stack": node.stack}

    @app.post("/api/nodes", dependencies=guarded)
    def node_add(body: dict) -> dict:
        """เพิ่มเครื่อง — รหัสผ่านใช้ครั้งเดียวเพื่อติดตั้ง key แล้วทิ้ง ไม่เขียนลงดิสก์"""
        from lmds.nodes import (
            Node, NodeError, add, check_login, ensure_key, install_key, load, probe,
            status_from_probe, suggest_name,
        )

        host = (body.get("host") or "").strip()
        user = (body.get("user") or "").strip()
        if not host or not user:
            raise HTTPException(status_code=400, detail="ต้องระบุทั้ง host และ user")
        # int("ssh") จากช่องกรอกเคยระเบิดเป็น 500 เปล่า ๆ — หน้าเว็บได้แค่ "Internal Server Error"
        try:
            port = int(body.get("port") or 22)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="port ต้องเป็นตัวเลข 1-65535") from None
        if not 1 <= port <= 65535:
            raise HTTPException(status_code=400, detail="port ต้องเป็นตัวเลข 1-65535")
        password = body.get("password") or ""

        try:
            ensure_key()
            name = (body.get("name") or "").strip() or suggest_name(host, {n.name for n in load()})
            node = Node(name=name, host=host, user=user, port=port, note=body.get("note") or "")
            if not check_login(host, user, port):
                if not password:
                    raise HTTPException(
                        status_code=422,
                        detail={"kind": "need-password",
                                "message": f"ยังเข้า {user}@{host} ด้วย key ไม่ได้ — ใส่รหัสผ่านครั้งเดียวเพื่อติดตั้ง key"},
                    )
                install_key(host, user, password, port)
                if not check_login(host, user, port):
                    raise HTTPException(status_code=422,
                                        detail={"kind": "key-failed", "message": "ติดตั้ง key แล้วแต่ยัง login ไม่ได้"})
            # ยังไม่ได้ติดตั้ง LMDS บนเครื่องนั้นก็เพิ่มได้ — key ติดตั้งไปแล้ว ค่อยไปลงทีหลังได้
            try:
                info = probe(node)
                reachable = True
            except NodeError as exc:
                info, reachable = {}, False
                node.last_error = str(exc)[:200]
            for key, value in status_from_probe(info).items():
                setattr(node, key, value)
            node.last_seen = _timestamp() if reachable else ""
            add(node)
        except NodeError as exc:
            raise HTTPException(status_code=422, detail={"kind": "node", "message": str(exc)}) from exc
        finally:
            password = ""  # noqa: F841 — เคลียร์ทันที ไม่ให้ค้างในเฟรม
        return {"name": node.name, "reachable": reachable, "error": node.last_error, **info}

    @app.delete("/api/nodes/{name}", dependencies=guarded)
    def node_remove(name: str) -> dict:
        from lmds.nodes import NodeError, remove

        try:
            node = remove(name)
        except NodeError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"name": node.name, "removed": True}

    def _node_env(command: str, body: dict) -> str:
        """แปลง option จากหน้าเว็บเป็น env ที่ controller อ่าน — **ชุดเดียวกับโมเดลในเครื่องนี้**

        เดิม node ใช้ flag ส่วน local ใช้ env ทำให้ตั้งค่าได้ไม่เท่ากัน (node ไม่มี slots,
        bind, API key) ทั้งที่ controller ตัวเดียวกันรับได้หมด — ผู้ใช้เห็นสองหน้าจอที่
        ทำงานคนละอย่างทั้งที่ควรเหมือนกัน
        """
        if not body:
            return ""
        if command not in {"start", "restart"}:
            raise HTTPException(status_code=400, detail=f"'{command}' ไม่รับ option (รับเฉพาะ start/restart)")
        from . import jobs

        try:
            env = jobs.controller_env(jobs.clean_options(body))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return " ".join(f"{k}={shlex.quote(v)}" for k, v in env.items())

    def _require_controller(name: str, slug: str, options: dict) -> None:
        """option ไปถึง controller เท่านั้น — โมเดลที่ไม่มี controller ต้องไม่รับไว้เฉย ๆ

        โมเดลที่ LMDS "รับเลี้ยง" (คนรัน container เอง แล้ว lmds ps เห็นทีหลัง) สั่ง
        start/stop ได้ผ่าน docker แต่ LMDS ไม่ได้เป็นเจ้าของคำสั่งที่ใช้รัน env ที่
        ส่งมาจึงไม่มีทางไปถึงเซิร์ฟเวอร์ · เดิมรับไว้แล้วตอบ 0 ซึ่งทำให้ทุกอย่างที่
        อยู่เหนือขึ้นไปรายงานว่าสำเร็จทั้งที่ไม่ได้ทำอะไรให้เลย
        """
        cached = state.STORE.snapshot()["nodes"].get(name) or {}
        models = ((cached.get("data") or {}).get("models")) or []
        entry = next((m for m in models if m.get("slug") == slug), None)
        if entry is None:
            return  # ยังไม่เคยตรวจเครื่องนี้ — ให้ผ่านไปแล้วให้ controller เป็นคนบอกเอง
        if entry.get("controller_exists"):
            return
        raise HTTPException(
            status_code=409,
            detail=(
                f"'{slug}' บน {name} ไม่มี controller ของ LMDS — สั่ง start/stop ได้ "
                f"แต่ตั้งค่า ({', '.join(sorted(options))}) ไม่ได้ เพราะ LMDS ไม่ได้เป็น "
                f"เจ้าของคำสั่งที่ใช้รันตัวนี้ · deploy ใหม่ผ่าน LMDS ถึงจะตั้งค่าจากที่นี่ได้"
            ),
        )

    def _borrowed_secrets(command: str) -> dict[str, str]:
        """HF token ของ hub ให้ node ยืมใช้เฉพาะคำสั่งที่ต้องโหลด weight

        เคสจริง 2026-08-20: repo gated ถูก push ไป msi-5 แล้ว download ล้มเพราะ node
        ไม่มี token · hub มีอยู่ (ผู้ใช้ติ๊ก "Keep on this hub" ไว้) แต่ไม่มีทางส่งให้
        · bundle จงใจไม่พก token ไปด้วยเพื่อไม่ให้ secret รั่วไปกับไฟล์ ซึ่งถูกแล้ว
        — ที่ขาดคือช่องทางยืมแบบชั่วคราว

        ยืมทาง stdin เท่านั้น: ไม่เขียนลงดิสก์ของ node ไม่โผล่ใน argv/`ps`
        และหมดอายุพร้อมคำสั่งนั้น · node ไม่ได้ "มี" token หลังจบงาน
        """
        if command not in ("repair", "download"):
            return {}
        from lmds.secrets import get_secret

        token = get_secret("hf") or ""
        return {"HF_TOKEN": token} if token else {}

    @app.post("/api/nodes/{name}/models/{slug}/{command}", dependencies=guarded)
    def node_command(name: str, slug: str, command: str, body: dict | None = None) -> dict:
        """สั่งงานโมเดลบนเครื่องอื่น — ผ่าน CLI ของ node ตัวเดียวกับที่ผู้ใช้พิมพ์เอง"""
        from lmds.nodes import NodeError, find, run

        # allowlist ไม่ใช่พิธีกรรม — หน้าเว็บสั่งข้ามเครื่องได้ ทุกตัวที่เพิ่มต้องรันแบบ
        # ไม่โต้ตอบได้จริง (ssh ปิด stdin)
        allowed = {
            "start": "", "stop": "", "restart": "", "repair": "", "doctor": "",
            "logs": "-n 300", "enable": "", "disable": "",
            # remove ลบ weight หลายสิบ GB และกู้คืนไม่ได้ — หน้าเว็บต้องเรียก preview ก่อน
            # (`--dry-run` ไม่ลบอะไร) แล้วส่ง confirm ที่ตรงกับ slug กลับมาถึงจะลบจริง
            # ปุ่มเดียวจบไม่ได้ แต่ "ทำไม่ได้เลย" ก็ไม่ใช่คำตอบ — ผู้ใช้ต้องไป ssh เองอยู่ดี
            "remove": "--dry-run",
            # ค่าที่บันทึกกับ bundle — flag ประกอบจาก body ด้านล่าง ไม่ใช่ env
            # เพราะ env มีผลแค่ครั้งที่รัน ซึ่งคือปัญหาที่คำสั่งนี้มีไว้แก้
            "set": "",
        }
        if command not in allowed:
            raise HTTPException(status_code=400, detail=f"คำสั่ง '{command}' ไม่อยู่ในรายการที่อนุญาต")
        _check_slug(slug)
        if command == "remove" and (body or {}).get("confirm"):
            if (body or {}).get("confirm") != slug:
                raise HTTPException(status_code=400, detail="ชื่อยืนยันไม่ตรงกับโมเดลที่จะลบ")
            allowed = {**allowed, "remove": "-y"}
        node = find(name)
        if node is None:
            raise HTTPException(status_code=404, detail=f"ไม่รู้จักเครื่อง {name}")
        options = {k: v for k, v in (body or {}).items() if k != "confirm"}
        if options:
            _require_controller(name, slug, options)
        if command == "set":
            # ไม่ส่งผ่าน env: `lmds set` ต้องได้ค่ามาเป็น flag เพื่อเขียนลงไฟล์
            # ส่ง body ว่าง = --clear (ลบค่าที่บันทึกไว้)
            flags = {"port": "--port", "context": "--context", "slots": "--slots",
                     "bind": "--bind", "gpu_util": "--gpu-util",
                     "served_name": "--model-id", "image": "--image",
                     # knob ที่ engine อ่านจาก environment ล้วน ๆ — ส่ง flag ไม่ได้
                     "engine_env": "--engine-env",
                     # แฟล็กเพิ่มของ engine (MTP ฯลฯ) — เก็บใน bundle.args ไม่ใช่ bundle.env
                     "extra_args": "--extra-args",
                     "tool_parser": "--tool-parser", "reasoning_parser": "--reasoning-parser",
                     # vision ของ llama.cpp — auto = ใช้ค่าของ projector (Gemma-4 ต้องใช้ auto)
                     "image_min_tokens": "--image-min-tokens"}
            parts = ["lmds", "set", shlex.quote(slug)]
            given = [(flags[k], v) for k, v in options.items()
                     if k in flags and str(v).strip() != ""]
            if given:
                for flag, value in given:
                    parts += [flag, shlex.quote(str(value))]
            else:
                parts.append("--clear")
            remote = " ".join(parts)
            node_obj = find(name)
            try:
                result = run(node_obj, remote, timeout=60)
                state.STORE.force(name)
            except NodeError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            return {"node": name, "slug": slug, "command": "set",
                    "ok": result.ok, "output": (result.stdout or result.stderr or "").strip()}
        env = _node_env(command, options)
        parts = ([env] if env else []) + ["lmds", command, shlex.quote(slug)]
        if allowed[command]:
            parts.append(allowed[command])
        remote = " ".join(parts)
        label = command
        # stacked: download ที่ head อย่างเดียวไม่พอ — weight ต้องไปถึง worker ก่อน start ไม่งั้น
        # head รอ NCCL แล้ว worker ตายด้วย "snapshot missing" · ต่อ sync-worker + verify-worker
        # ให้เลย (ขั้นถัดไปรันเมื่อขั้นก่อนสำเร็จเท่านั้น) — ผู้ใช้หน้าเว็บไม่มีทางรู้ว่าต้องกดสามปุ่มตามลำดับ
        if command == "repair":
            # ตัดสินบน node จาก MODEL_PROFILE ไม่ใช่จากแคชของ hub — หลัง push แคชเพิ่งถูก force ยังไม่ทันสำรวจ
            # (การ์ดยังไม่มี bundle นี้) → เดิมได้ `lmds repair` เปล่า ๆ แล้ว start ตายที่ worker "snapshot missing" ·
            # bundle เดี่ยวไม่เข้าเงื่อนไข = ไม่แตะ worker · แคชใช้แค่ตั้งชื่องานให้ตรง
            quoted = shlex.quote(slug)
            remote = (
                f"{remote} && dir=\"$(ls -d ~/bundles/{quoted} ~/*/bundles/{quoted} 2>/dev/null | head -1)\" && "
                f"cd \"$dir\" && if grep -qsE '^topology: *stacked' MODEL_PROFILE.yaml && "
                f"ctl=\"$(ls ./*-stacked.sh 2>/dev/null | head -1)\" && [ -n \"$ctl\" ]; then "
                f"\"$ctl\" sync-worker && \"$ctl\" verify-worker; fi"
            )
            if _is_stacked_model(name, slug):
                label = "download + sync-worker + verify-worker"

        from . import jobs

        # งานยาว (download หลายสิบ GB, start ที่โหลดโมเดลเป็นนาที) ตอบกลับเป็น job แล้วสตรีมผล
        # — รอใน request เดียวคือให้ผู้ใช้มองหน้าค้างโดยไม่รู้ว่าคืบหน้าหรือตายไปแล้ว
        # `remove --dry-run` ไม่นับว่ายาว: มันแค่คิดขนาดไฟล์แล้วจบ
        long_running = command in jobs.REMOTE_LONG and not (
            command == "remove" and not (body or {}).get("confirm"))
        if long_running:
            try:
                return {"node": name, "slug": slug, "command": command,
                        "job": jobs.start_remote(name, slug, label, remote,
                                                 _borrowed_secrets(command)).payload()}
            except jobs.JobError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        try:
            # ที่เหลือคือ doctor/logs/enable/disable/remove --dry-run — งานสั้น · เดิม 1800 วิ
            # = เครื่องที่ ssh ค้างยึด thread ของเว็บไว้ครึ่งชั่วโมง (stop ย้ายไปเป็น job แล้ว)
            result = run(node, remote, timeout=120)
            state.STORE.force(name)   # สถานะเพิ่งเปลี่ยน — อย่าให้ผู้ใช้เห็นของเก่าอีก 15 วิ
        except NodeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"node": name, "slug": slug, "command": command,
                "exit_code": result.exit_code, "output": (result.stdout + result.stderr)[-8000:]}

    # key ของโมเดลกับ audit อยู่คนละไฟล์ — สองเรื่องนี้แตะความลับ แยกไว้ให้รีวิวได้
    # โดยไม่ต้องอ่าน api.py ทั้ง 2,800 บรรทัด · ส่ง guarded/_check_slug เข้าไปแทนที่จะให้
    # มัน import เอง เพราะทั้งคู่ผูกกับ token ของแอปตัวนี้ (create_app รับ token เป็นพารามิเตอร์)
    from lmds.web import keysapi

    keysapi.register(app, guarded, _check_slug)

    # dashboard ใหม่ (sparkDash-style, React+Vite) — ไฟล์ล้วน ๆ ไม่มี route, คุยกับ /api/* ที่มี
    # guard อยู่แล้วเหมือนกัน · ไม่ใส่ guard ตรงนี้ด้วยเหตุผลเดียวกับ "/" (index()): ตัว shell
    # ไม่มีความลับ มีแต่ข้อมูลหลัง /api/* ที่ต้องมี token — กันไว้เผื่อ build output ยังไม่ถูก
    # commit/คัดลอกมา (เช่น checkout ที่เก่ากว่า) ไม่งั้น mount ล้มแล้วทั้ง console ขึ้นไม่ได้เลย
    if DASHBOARD_STATIC.is_dir():
        # index.html ต้องอ่านสดเหมือน index() ของคอนโซลเดิม (เจอจริงตอน verify: StaticFiles
        # ปล่อยให้เบราว์เซอร์แคชแบบ heuristic จน deploy ใหม่แล้วยังเห็นของเก่า) — ไฟล์ใน assets/
        # ชื่อมี content hash (Vite) จึง cache ยาวได้ปลอดภัย ต่างจาก index.html ที่ชื่อไฟล์ไม่เปลี่ยน
        @app.get("/dashboard", include_in_schema=False)
        @app.get("/dashboard/", include_in_schema=False)
        @app.get("/dashboard/index.html", include_in_schema=False)
        def dashboard_index() -> HTMLResponse:
            return HTMLResponse(
                (DASHBOARD_STATIC / "index.html").read_text(encoding="utf-8"),
                headers={"Cache-Control": "no-store, must-revalidate"},
            )

        app.mount("/dashboard", StaticFiles(directory=DASHBOARD_STATIC, html=True), name="dashboard")

    return app


def serve(host: str = "127.0.0.1", port: int = 8600, token: Optional[str] = None) -> None:
    import uvicorn

    import os
    import sys

    # SSE (/api/events) เป็น connection ที่ไม่มีวันปิดเอง — uvicorn รอให้ connection หมดก่อนจบ
    # จึงค้างจน systemd หมดความอดทน (TimeoutStopSec=10) แล้ว SIGKILL ทุก restart
    # (journal 2026-09-04: "State 'stop-sigterm' timed out. Killing.") · ให้รอแค่ 3 วิ
    try:
        application = create_app(token or "")
    except TokenUnusable as exc:
        # ยังไม่ได้ bind พอร์ต — จบด้วยรหัสไม่ใช่ 0 พร้อมเหตุผล · `lmds web -b` รอพอร์ตแล้วเห็น process ตาย
        # จึงรายงาน "เปิดไม่สำเร็จ" พร้อมบรรทัดนี้จาก log แทนที่จะพิมพ์ลิงก์กับ token ที่ไม่มีใครเข้าได้
        print(f"lmds web: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1) from None
    uvicorn.run(application, host=host, port=port, log_level="warning",
                timeout_graceful_shutdown=3)
    # ThreadPoolExecutor ของ refresher ถูก join ตอน interpreter ออก (atexit ของ concurrent.futures)
    # → รอ ssh probe ที่ค้างอยู่ได้ถึง 30 วิ · หลัง uvicorn จบไม่มีอะไรต้อง flush อีก ออกเลย
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)
