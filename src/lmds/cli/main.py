"""LMDS CLI — entry point (`lmds`)"""

from __future__ import annotations

from typing import Optional

import json
import os
import pathlib
import sys

import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

import lmds
from lmds.config import DEFAULT_MODELS, ProviderName, Settings, config_dir
from lmds.secrets import (
    check_credentials_permissions,
    get_secret,
    mask_preview,
    secret_source,
    set_secret,
)

app = typer.Typer(
    name="lmds",
    help="Local Model Deploy Studio — สร้าง deployment bundle สำหรับ DGX Spark และ RTX server",
    no_args_is_help=True,
)
config_app = typer.Typer(help="จัดการ provider, credentials และ site profile", no_args_is_help=True)
app.add_typer(config_app, name="config")

node_app = typer.Typer(help="คุมเครื่องอื่นจากเครื่องนี้ (fleet หลายเครื่อง)", no_args_is_help=True)
app.add_typer(node_app, name="node")
# stacked (หลายเครื่อง = โมเดลเดียว) มีคำสั่งของตัวเอง — เดิมซ่อนอยู่ใต้ `node cluster` คำสั่งเดียว
cluster_app = typer.Typer(help="คลัสเตอร์ stacked: ดูคู่ · เขียน cluster.env · กุญแจ head→worker · หมอ · "
                               "ตั้งสาย ConnectX (inspect/plan/apply/remove-net)",
                          no_args_is_help=True)
app.add_typer(cluster_app, name="cluster")

agent_app = typer.Typer(help="ให้ hub เรียกผ่าน SSH — ปกติผู้ใช้ไม่ต้องเรียกเอง", no_args_is_help=True)
app.add_typer(agent_app, name="agent")

# bundle บนเครื่องนี้ — regenerate controller ที่เก่ากว่า template ของ lmds แบบออฟไลน์ (Update path เรียกให้เอง)
bundles_app = typer.Typer(help="จัดการ bundle บนเครื่องนี้: regenerate controller เก่าให้ตรง template ปัจจุบัน (ออฟไลน์)",
                          no_args_is_help=True)
app.add_typer(bundles_app, name="bundles")
# ฟลีต "ตรง hub" 3 มิติ (code · controllers · runtimes) จากสิ่งที่ hub ถืออยู่ — ไม่ SSH
fleet_app = typer.Typer(help="ภาพรวมทั้งฟลีต: ทุกเครื่องตรง hub ครบ 3 มิติ (code · controller · runtime) ไหม",
                        no_args_is_help=True)
app.add_typer(fleet_app, name="fleet")

license_app = typer.Typer(help="ไลเซนส์ของเครื่องนี้: ดูสถานะ · ติดตั้งใบ · นับเครื่องที่นับตามสัญญา",
                          no_args_is_help=True)
app.add_typer(license_app, name="license")

key_app = typer.Typer(help="API key ของ model server บนเครื่องนี้ — เก็บนอกโฟลเดอร์ bundle จึงไม่ติดไปกับ zip",
                      no_args_is_help=True)
app.add_typer(key_app, name="key")

console = Console()
err_console = Console(stderr=True)


@app.callback()
def _entry() -> None:
    """Local Model Deploy Studio — โดย neronain (fb.com/neronain.minidev)"""
    from .banner import show_banner

    # hub ที่ถามแทนเครื่องมือ MCP ส่งคำสั่งอ่านมาเป็น `LMDS_READ_ONLY=1 lmds agent info` (และ fit/logs/doctor/watchdog
    # status) — ผนึก process นี้แบบเดียวกับ `lmds mcp` ก่อนเข้าคำสั่ง: เขียนไฟล์ไม่ได้ สั่งคำสั่งที่เปลี่ยนสถานะไม่ได้ ·
    # คำสั่งที่ต้องเขียน (start/set/remove …) ใต้ตัวแปรนี้จึงล้มพร้อมข้อความที่บอกว่าทำไม ซึ่งคือสิ่งที่ตั้งใจ
    if os.environ.get("LMDS_READ_ONLY") == "1":
        from lmds.mcp import seal

        seal.seal()
    show_banner(err_console)


# ── Shell completion ───────────────────────────────────────────────────────────
# ต้องเร็วและห้าม crash: shell เรียกทุกครั้งที่กด TAB — ห้ามยิง docker/health check
def _complete_slug(incomplete: str) -> list[str]:
    """เติมชื่อ slug จากทะเบียน ~/.lmds/run/ + โฟลเดอร์ bundle ในไดเรกทอรีปัจจุบัน"""
    names: set[str] = set()
    try:
        from lmds.fleet import run_root

        root = run_root()
        if root.is_dir():
            names.update(d.name for d in root.iterdir() if d.is_dir())
    except Exception:
        pass
    try:
        from pathlib import Path as _Path

        bundles = _Path("./bundles")
        if bundles.is_dir():
            names.update(d.name for d in bundles.iterdir() if d.is_dir())
    except Exception:
        pass
    return sorted(n for n in names if n.startswith(incomplete))


def _complete_target(incomplete: str) -> list[str]:
    """เติมชื่อ target preset (dgx-spark-single, rtx-4090, ...)"""
    try:
        from lmds.fit.targets import PRESETS

        return sorted(name for name in PRESETS if name.startswith(incomplete))
    except Exception:
        return []


def _now() -> str:
    from datetime import datetime

    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ── ตรวจค่าของ option ตั้งแต่ตอน parse ───────────────────────────────────────────
# ทำไมไม่ใช้ `min=`/`click.Choice` ของ typer ตรง ๆ: ค่าที่ไม่ผ่านจะออกด้วย exit 2 (usage error ของ click) ซึ่ง
# docs/CLI_SPEC.md จองไว้ให้ "ไม่ผ่าน quality gates" ของ deploy/validate/smoke — สคริปต์ที่แยกสองอาการนี้ด้วย exit code
# จะอ่าน `--concurrency 0` เป็น "bundle ไม่ผ่าน gate" · ค่าผิด = "input ผิด" = exit 1 เหมือน --target/--engine ที่ไม่รู้จัก
def _bad_option(param, value, want: str) -> None:
    name = (getattr(param, "opts", None) or [getattr(param, "name", "option")])[0]
    err_console.print(f"[red]{name} {want} (ได้ '{value}')[/red]")
    raise typer.Exit(code=1)


def _at_least(minimum: int, maximum: int | None = None):
    """callback ของ option ตัวเลข: ต่ำกว่า `minimum` (หรือเกิน `maximum`) = ข้อความแดง + exit 1 · None = ไม่ได้ระบุ ผ่าน"""
    def check(ctx, param, value):
        if value is None or getattr(ctx, "resilient_parsing", False):   # shell completion — ห้ามพังห้ามพิมพ์
            return value
        if value < minimum or (maximum is not None and value > maximum):
            _bad_option(param, value, f"ต้องเป็นจำนวนเต็มตั้งแต่ {minimum:,} ขึ้นไป" if maximum is None
                        else f"ต้องอยู่ระหว่าง {minimum:,} ถึง {maximum:,}")
        return value
    return check


def _one_of(choices):
    """callback ของ option ที่เป็นตัวเลือก: ตัดช่องว่าง + ตัวพิมพ์เล็ก แล้วต้องอยู่ในรายการ — ไม่อยู่ = exit 1 พร้อมรายการ

    `choices` เป็น tuple หรือฟังก์ชันที่คืนรายการ (ให้รายการมาจากโมดูลที่เป็นเจ้าของค่าโดยไม่ต้อง import ตอนเปิด CLI)
    """
    def check(ctx, param, value):
        if value is None or getattr(ctx, "resilient_parsing", False):
            return value
        allowed = tuple(choices() if callable(choices) else choices)
        cleaned = str(value).strip().lower()
        if cleaned not in allowed:
            _bad_option(param, value, "ต้องเป็นค่าใดค่าหนึ่งใน: " + ", ".join(allowed))
        return cleaned
    return check


def _kv_dtypes() -> tuple[str, ...]:
    from lmds.fit.memory import KV_DTYPE_BYTES

    return tuple(KV_DTYPE_BYTES)


def _print_install_notice(result) -> None:
    """บอกเมื่อ `install_lmds` ไม่ได้ส่งโค้ดของ hub ไป (ถอยไป GitHub) พร้อมเหตุผล

    เดิมไม่มีบรรทัดไหนบอกเลย: rollout 15 เครื่องพร้อมกัน 14 เครื่องถอยไป `git pull` จาก GitHub เงียบ ๆ
    (audit 2026-10-06) · เหตุผลอยู่ในบรรทัดแรกของ stdout ของสคริปต์ด้วย แต่คำสั่งนี้โชว์แค่ 6 บรรทัดท้าย
    และ `--all` ไม่โชว์เลย — จึงพิมพ์จาก notice ตรง ๆ · getattr เพราะตัวแทนเก่า (เทส/ปลั๊กอิน) ไม่มีฟิลด์นี้
    """
    notice = getattr(result, "notice", "")
    if notice:
        err_console.print(f"[yellow]{notice}[/yellow]", highlight=False)


def _complete_node(incomplete: str) -> list[str]:
    try:
        from lmds.nodes import load

        return [n.name for n in load() if n.name.startswith(incomplete)]
    except Exception:  # noqa: BLE001 — completion ห้ามพังทั้งคำสั่ง
        return []


# ── agent: ให้ hub เรียกผ่าน SSH (node ไม่ต้องรัน daemon อะไรเลย) ─────────────
@agent_app.command("info")
def agent_info() -> None:
    """พิมพ์สถานะเครื่องนี้เป็น JSON — hub เรียกผ่าน `ssh <node> lmds agent info`"""
    import json as json_module

    from lmds.inventory import snapshot

    print(json_module.dumps(snapshot(), ensure_ascii=False))


@agent_app.command("bench")
def agent_bench(
    slug: str = typer.Option("", "--slug", help="เอาผลเต็มของโมเดลนี้ตัวเดียว (ไม่ใส่ = สรุปทุกตัว)"),
) -> None:
    """พิมพ์คะแนนที่วัดไว้บนเครื่องนี้เป็น JSON — hub เอาไปรวมเป็นตารางของทั้งฟลีต

    แยกจาก `agent info` โดยตั้งใจ: info ถูก poll ทุกไม่กี่วินาทีเพื่ออัปเดตสถานะ
    ส่วนคะแนนอ่านตอนผู้ใช้เปิดดูเท่านั้น — ยัดรวมกันคือทำให้ทุกการ poll แพงขึ้นเปล่า ๆ
    """
    import json as json_module

    from lmds.bench import all_runs, latest_merged, runs_for, summarize

    if slug:
        _bench_slug_or_exit(slug)
        # หน้ารายละเอียดต้องการตัวเลขต่องานทุกงาน ไม่ใช่แค่บทสรุป — ส่งทั้งก้อนไปเลย
        merged = latest_merged(slug)
        print(json_module.dumps(
            {"run": merged,
             "history": [{"stamped_at": p.stem} for p in runs_for(slug)]},
            ensure_ascii=False))
        return
    print(json_module.dumps({"runs": [summarize(run) for run in all_runs()]},
                            ensure_ascii=False))


# ── node: ทะเบียนเครื่องที่ hub คุมอยู่ ───────────────────────────────────────
@node_app.command("add")
def node_add(
    host: str = typer.Argument(..., help="IP หรือ hostname ของเครื่องปลายทาง"),
    user: str = typer.Option(..., "--user", "-u", help="user ปกติที่อยู่ในกลุ่ม docker (ไม่ต้องเป็น root)"),
    name: Optional[str] = typer.Option(None, "--name", help="ชื่อเรียกในระบบ (ว่าง = ตั้งให้จาก host)"),
    port: int = typer.Option(22, "--port", help="พอร์ต SSH"),
    note: str = typer.Option("", "--note", help="โน้ตสั้น ๆ เช่นตำแหน่งเครื่อง"),
    cluster_ip: str = typer.Option(
        "", "--cluster-ip",
        help="IP บนสายเร็ว (ConnectX/200G) ที่ใช้คุยกันตอน stacked — ว่าง = เสนอให้จากที่ตรวจพบ",
    ),
    cluster_iface: str = typer.Option("", "--cluster-iface", help="ชื่อ interface ของสายเร็ว"),
    install: bool = typer.Option(
        False, "--install", help="ติดตั้ง LMDS บนเครื่องนั้นให้เลยถ้ายังไม่มี (ต้องมี Docker อยู่แล้ว)",
    ),
) -> None:
    """เพิ่มเครื่องเข้าทะเบียน — ถามรหัสผ่านครั้งเดียวเพื่อติดตั้ง SSH key แล้วทิ้งทันที

    ไม่ต้องใช้ root: user ที่อยู่ในกลุ่ม docker ทำได้ทุกอย่างที่ LMDS ต้องการ
    """
    from lmds.nodes import (
        Node,
        NodeError,
        add,
        check_login,
        ensure_key,
        install_key,
        load,
        probe,
        install_lmds,
        public_key_path,
        status_from_probe,
        suggest_cluster_ip,
        suggest_name,
    )

    try:
        ensure_key()
        chosen = name or suggest_name(host, {n.name for n in load()})
        node = Node(name=chosen, host=host, user=user, port=port, note=note,
                    cluster_ip=cluster_ip.strip(), cluster_iface=cluster_iface.strip())

        if check_login(host, user, port):
            console.print("[green]key ใช้ได้อยู่แล้ว[/green] — ข้ามการถามรหัสผ่าน")
        else:
            console.print(f"ติดตั้ง SSH key ของ LMDS ไปยัง {user}@{host}")
            console.print(f"[dim]public key: {public_key_path()}[/dim]")
            console.print("[dim]รหัสผ่านใช้ครั้งเดียวเพื่อติดตั้ง key — ไม่ถูกบันทึกลงดิสก์[/dim]")
            password = typer.prompt(f"รหัสผ่านของ {user}@{host}", hide_input=True)
            install_key(host, user, password, port)
            del password
            if not check_login(host, user, port):
                err_console.print("[red]ติดตั้ง key แล้วแต่ยัง login ไม่ได้[/red]")
                raise typer.Exit(code=1)
            console.print("[green]ติดตั้ง key สำเร็จ[/green]")

        # เครื่องที่ยังไม่ได้ติดตั้ง LMDS ต้องเพิ่มเข้าทะเบียนได้ — key ติดตั้งไปแล้ว
        # และ hub ยังใช้ node run สั่งติดตั้งต่อได้ การบังคับให้ติดตั้งก่อนเป็นการวางลำดับกลับหัว
        try:
            info = probe(node)
            reachable = True
        except NodeError as exc:
            info, reachable = {}, False
            node.last_error = str(exc)[:200]
            if install:
                console.print(f"ติดตั้ง LMDS บน {node.target} (ใช้เวลาสักพัก) …")
                result = install_lmds(node)
                _print_install_notice(result)
                if not result.ok:
                    err_console.print((result.stderr or result.stdout)[-800:])
                    err_console.print("[red]ติดตั้ง LMDS บนเครื่องนั้นไม่สำเร็จ[/red]")
                else:
                    info, reachable = probe(node), True
                    node.last_error = ""
        host_info = info.get("host") or {}
        for key, value in status_from_probe(info).items():
            setattr(node, key, value)
        node.last_seen = _now() if reachable else ""
        if reachable and not node.cluster_ip:
            # เสนอเฉย ๆ ไม่ตั้งให้เอง — เดา IP ผิดแล้ว stacked จะค้างตอน NCCL init โดยไม่บอกสาเหตุ
            suggestion = suggest_cluster_ip(host_info)
            if suggestion:
                console.print(f"[dim]พบสายเร็วที่ {suggestion} — ตั้งเป็น cluster IP ด้วย: "
                              f"lmds node set {chosen} --cluster-ip {suggestion}[/dim]")
        add(node)
    except NodeError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None

    if not reachable:
        console.print(f"\n[bold]เพิ่ม '{node.name}' แล้ว[/bold] — [yellow]แต่ยังอ่านสถานะไม่ได้[/yellow]")
        err_console.print(node.last_error)
        console.print(
            f"\n[dim]SSH key ใช้ได้แล้ว — ให้ระบบติดตั้ง LMDS ให้เลย:[/dim]\n"
            f"  lmds node install {node.name}\n"
            f"[dim](เครื่องนั้นต้องมี Docker + git อยู่แล้ว · ถ้ายังไม่มีต้องรัน ./install.sh "
            f"บนเครื่องนั้นเองเพราะขั้น sudo ต้องมีคนกรอกรหัสผ่าน)[/dim]"
        )
        return

    gpus = ", ".join(g["name"] for g in host_info.get("gpus", [])) or "ไม่พบ GPU"
    console.print(
        f"\n[bold]เพิ่ม '{node.name}' แล้ว[/bold] — {gpus} · "
        f"lmds {node.lmds_version} · โมเดล {len(info.get('models', []))} ตัว"
        + (f" · นอกระบบอีก {len(host_info['foreign'])}" if host_info.get("foreign") else "")
    )
    console.print("[dim]ดูทั้งหมด: lmds node list · สถานะรวมทุกเครื่อง: lmds ps --all[/dim]")


@node_app.command("list")
def node_list(
    check: bool = typer.Option(False, "--check", help="ต่อจริงเพื่อดูว่าเครื่องยังตอบไหม (ช้ากว่า)"),
) -> None:
    """เครื่องทั้งหมดที่อยู่ในทะเบียน — เรียงตามลำดับที่ลากจัดไว้ในหน้าเว็บ"""
    from lmds.config import Settings
    from lmds.nodes import (
        NodeError,
        in_saved_order,
        load,
        probe,
        status_from_probe,
        update,
    )

    nodes = in_saved_order(load(), Settings.load().ui.node_order)
    if not nodes:
        console.print("ยังไม่มีเครื่องในทะเบียน — เพิ่มด้วย: lmds node add <ip> --user <ชื่อ>")
        return

    # commit ของ hub ตัวนี้ — ไว้ป้าย "≠ hub" ให้เครื่องที่ยังรันโค้ดเก่า (เทียบแบบ prefix · ดู _same_commit)
    from lmds.inventory import source_commit

    hub_commit = source_commit()

    def row_for(node):
        # host ในทะเบียนคือ "ที่อยู่ที่ hub ใช้ SSH" ซึ่งเป็นชื่อได้ (`orb`, ชื่อบน Tailscale)
        # และเครื่องหลัง NAT มองจาก hub เป็นคนละที่อยู่กับที่เครื่องในวงเดียวกันใช้เรียกมัน
        local_ip = node.local_ip
        # คอลัมน์ bundles/llama.cpp ต้องมาจากรอบเดียวกับคอลัมน์สถานะ — เดิม --check probe แล้วเขียนทะเบียน แต่สองคอลัมน์นี้
        # ยังอ่านจาก Node ที่โหลดไว้ก่อน probe: "ต่อได้" คู่กับตัวเลข bundle ของรอบก่อน (หรือ "ตรง hub" คู่กับ "ต่อไม่ได้")
        shown = node
        if check:
            try:
                info = probe(node)
                fields = status_from_probe(info)
                version = _version_label(fields.get("lmds_version", node.lmds_version),
                                         fields.get("lmds_commit", node.lmds_commit))
                node_commit = fields.get("lmds_commit", node.lmds_commit)
                local_ip = fields.get("local_ip", local_ip)
                shown = update(node.name, last_seen=_now(), last_error="", **fields)
                status = f"[green]ต่อได้[/green] · โมเดล {len(info.get('models', []))} ตัว"
                # "0 ตัว" บนเครื่องที่มี inference server รันอยู่จริงคือคำตอบที่ผิด —
                # node รุ่นเก่าไม่ส่งคีย์นี้มา (ไม่มี = ไม่รู้ ไม่ใช่ไม่มี) จึงเงียบไว้
                outside = len((info.get("host") or {}).get("foreign") or [])
                if outside:
                    status += f" · [yellow]นอกระบบอีก {outside}[/yellow]"
            except NodeError as exc:
                shown = update(node.name, last_error=str(exc)[:200])
                version = _version_label(node.lmds_version, node.lmds_commit)
                node_commit = node.lmds_commit
                status = f"[red]ต่อไม่ได้[/red] {str(exc)[:60]}"
        else:
            version = _version_label(node.lmds_version, node.lmds_commit)
            node_commit = node.lmds_commit
            status = node.last_seen or "—"
        if version and hub_commit and node_commit and not _same_commit(node_commit, hub_commit):
            version += " [yellow]≠ hub[/yellow]"
        return (node.name, f"{node.target}:{node.port}", local_ip or "—",
                version or "—", _bundles_cell(shown), shown.llamacpp_build or "—", status, node.note)

    # จัดกลุ่มตาม site — เครื่องเยอะจากหลายไซต์จะได้ไม่กองรวมเป็นลิสต์ยาวจนหาไม่เจอ
    # เรียงให้ site ที่ยังไม่จัดกลุ่ม ("—") อยู่ท้ายสุด ที่เหลือเรียงตามชื่อไซต์
    from collections import OrderedDict
    groups: "OrderedDict[str, list]" = OrderedDict()
    for node in nodes:
        groups.setdefault(node.site or "", []).append(node)
    ordered = sorted(groups, key=lambda s: (s == "", s.lower()))

    multi = len([s for s in ordered if s]) > 0 and len(ordered) > 1
    for site in ordered:
        title = f"ไซต์: {site}" if site else ("เครื่องในทะเบียน" if not multi else "— ยังไม่จัดไซต์ —")
        table = Table(title=title)
        for col in ("ชื่อ", "ปลายทาง", "IP ของเครื่อง", "lmds", "bundles", "llama.cpp",
                    "สถานะ" if check else "เห็นล่าสุด", "โน้ต"):
            table.add_column(col)
        for node in groups[site]:
            table.add_row(*row_for(node))
        console.print(table)

    # ตารางนี้คือ "ทะเบียน" จึงไม่มีแถวของ hub — แต่ hub ก็ตั้งอยู่ที่ไซต์ใดไซต์หนึ่งเหมือนกัน
    # บอกคำสั่งของมันไว้ตรงนี้ ไม่งั้นไม่มีที่ไหนบนหน้าจอบอกเลยว่าตั้งไซต์ให้ hub ได้
    console.print("[dim]จัดกลุ่มตามไซต์: lmds node set <ชื่อ> --site <ไซต์>"
                  " · hub เครื่องนี้: lmds node cluster --self-site <ไซต์>"
                  + ("" if check else " · เช็กสถานะจริง: lmds node list --check")
                  + (f" · hub อยู่ที่ {hub_commit} — ≠ hub = อัปเดตด้วย lmds node install <ชื่อ>" if hub_commit else "")
                  + " · bundles/llama.cpp = controller ที่เก่ากว่า template ของ hub และ build ที่ไม่รู้จัก arch ของโมเดล"
                  " (จาก probe ล่าสุด) · ทั้งฟลีต: lmds fleet check"
                  + "[/dim]")


def _bundles_cell(node) -> str:
    """คอลัมน์ bundles ของ `lmds node list` — จากตัวนับที่ทะเบียนจำไว้ (ไม่ SSH)"""
    stale, rt, pend = node.controllers_stale, node.runtime_stale, node.restart_pending
    if stale is None and rt is None and pend is None:
        return "—"
    # "ตรวจไม่ได้" ต้องมีที่ของมันเอง — เดิมมีแต่ตัวนับ "ค้าง" ของที่ตรวจไม่ได้จึงเป็น 0 แล้วขึ้น "ตรง hub" เขียว
    # (audit 2026-10-06) · None = ทะเบียนจากรุ่นก่อนที่ยังไม่นับ → ยังไม่รู้ ไม่ใช่ไม่มี
    ctl_unknown = getattr(node, "controllers_unknown", None)
    rt_unknown = getattr(node, "runtime_unknown", None)
    parts = []
    if stale:
        parts.append(f"[yellow]controller ค้าง {stale}[/yellow]")
    if rt:
        parts.append(f"[red]runtime ค้าง {rt}[/red]")
    if ctl_unknown:
        parts.append(f"[yellow]controller ตรวจไม่ได้ {ctl_unknown}[/yellow]")
    if rt_unknown:
        parts.append(f"[yellow]runtime ตรวจไม่ได้ {rt_unknown}[/yellow]")
    if pend:
        parts.append(f"[yellow]รอ restart {pend}[/yellow]")
    if parts:
        return " · ".join(parts)
    if (stale is not None and ctl_unknown is None) or (rt is not None and rt_unknown is None):
        return "[yellow]ยังไม่รู้ — ใส่ --check[/yellow]"
    if node.last_error:
        # ต่อไม่ได้รอบล่าสุด: เลขศูนย์ที่จำไว้ไม่ใช่คำยืนยันของตอนนี้ — ไม่ขึ้นเขียว
        return "[dim]ไม่ค้าง (ที่จำไว้ · ต่อไม่ได้)[/dim]"
    return "[green]ตรง hub[/green]"


@node_app.command("remove")
def node_remove(
    name: str = typer.Argument(..., autocompletion=_complete_node),
    yes: bool = typer.Option(False, "--yes", "-y"),
) -> None:
    """เอาเครื่องออกจากทะเบียน — ไม่แตะอะไรบนเครื่องนั้น"""
    from lmds.nodes import NodeError, remove

    if not yes and not typer.confirm(f"เอา '{name}' ออกจากทะเบียน?", default=True):
        raise typer.Exit(code=1)
    try:
        node = remove(name)
    except NodeError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    console.print(f"เอา '{node.name}' ออกแล้ว")
    console.print(
        f"[dim]key ของ LMDS ยังอยู่บนเครื่องนั้น — ถอนเองได้ที่ {node.target}: "
        "ลบบรรทัดที่ลงท้ายด้วย lmds-hub ออกจาก ~/.ssh/authorized_keys[/dim]"
    )






@app.command("recipes")
def list_recipes(
    model: Optional[str] = typer.Argument(None, help="ดูสูตรของโมเดลนี้ (ว่าง = ทั้งหมด)"),
    sync: bool = typer.Option(False, "--sync", help="ดึงสูตรใหม่จากรีโป controller ของทีมก่อนแสดง"),
    publish: Optional[str] = typer.Option(
        None, "--publish", help="ส่ง controller ของ slug นี้ (ที่รันผ่าน + ทดสอบแล้ว) ขึ้นคลัง",
        autocompletion=_complete_slug),
    features: Optional[str] = typer.Option(
        None, "--features",
        help="publish: ความสามารถที่วัดได้จริง คั่นด้วย comma (เช่น tools,vision,reasoning) "
             "— ชนะค่า rule-based ของ profile"),
    repo: Optional[str] = typer.Option(None, "--repo", help="รีโป controller (ค่าเริ่มต้นคือของทีม)"),
    ref: Optional[str] = typer.Option(None, "--ref", help="branch/tag ที่จะดึง (ค่าเริ่มต้น main)"),
    no_push: bool = typer.Option(False, "--no-push", help="publish: commit ไว้ในเครื่องแต่ไม่ push ขึ้น remote"),
) -> None:
    """สูตรที่รันผ่านจริงแล้ว — ใช้อัตโนมัติเมื่อไม่มี LLM provider

    เครื่องที่ไม่มี API key จะได้ค่าเหล่านี้แทนการเดา: image ที่ถูกรุ่น, parser, และข้อบังคับ
    ของ quantization ที่ไม่ตั้งแล้ว start ไม่ขึ้น

    `--sync` ดึงจากรีโป controller ของทีมมาเพิ่ม (อ่านไฟล์อย่างเดียว ไม่รันสคริปต์) —
    แก้ที่รีโปแล้ว push จากนั้นสั่ง sync ที่ hub ทุกเครื่องก็ได้ชุดเดียวกัน
    """
    from lmds.recipes import find_recipe, load_catalog
    from lmds.recipes.sync import DEFAULT_REPO, SyncError
    from lmds.recipes.sync import sync as sync_recipes
    from lmds.recipes.sync import synced_source

    if publish:
        from pathlib import Path as _Path

        import yaml as _yaml

        from lmds.config.settings import Settings
        from lmds.fleet import find
        from lmds.recipes.publish import default_local_repo
        from lmds.recipes.publish import publish as publish_recipe

        server = find(publish)
        if server is None or not server.controller:
            err_console.print(f"[red]ไม่รู้จัก '{publish}'[/red] — ดู: lmds ps")
            raise typer.Exit(code=1)
        bundle_dir = _Path(server.controller).parent
        profile_path = bundle_dir / "MODEL_PROFILE.yaml"
        try:
            profile = _yaml.safe_load(profile_path.read_text(encoding="utf-8")) or {}
        except OSError:
            profile = {}
        settings = Settings.load()
        target = repo or settings.recipes.publish_repo or ""
        target_ref = ref or settings.recipes.publish_ref or "main"
        feat_list = ([f.strip() for f in features.split(",") if f.strip()]
                     if features is not None else None)
        try:
            result = publish_recipe(
                publish, server.controller, profile,
                features=feat_list, repo=target, ref=target_ref, now=_now(),
                push=not no_push,
            )
        except SyncError as exc:
            err_console.print(f"[red]{exc}[/red]")
            raise typer.Exit(code=1) from None
        if not result["features"]:
            console.print("[yellow]⚠ ไม่มี measured features[/yellow] — profile เป็น rule-based "
                          "อาจไม่ครบ · ระบุเองด้วย --features tools,vision,reasoning ให้สูตรพก "
                          "ความสามารถที่วัดจริงไปด้วย")
        if result.get("overrides"):
            folded = " · ".join(f"{k}={v[:60]}" for k, v in result["overrides"].items())
            console.print(f"[dim]พับค่าที่ lmds set ไว้ลง header แล้ว: {folded}[/dim]")
        if result.get("unfolded"):
            console.print(f"[yellow]⚠ พับไม่ได้ (controller รุ่นเก่าไม่มีบรรทัดรองรับ): "
                          f"{', '.join(result['unfolded'])}[/yellow] — lmds rebuild แล้ว publish ใหม่")
        where = result["target"] if result["remote"] else f"local: {result['target']}"
        if not result["committed"]:
            console.print(f"[yellow]ไม่มีอะไรเปลี่ยน[/yellow] — {publish} ตรงกับที่อยู่ในคลังแล้ว ({where})")
        else:
            console.print(f"[green]publish {publish} แล้ว[/green] → {where}")
            if result["remote"] and no_push:
                console.print("[dim]commit ไว้ในเครื่องแล้ว (--no-push) — push เองภายหลัง[/dim]")
            elif not result["remote"]:
                console.print(f"[dim]local store: {default_local_repo()} · "
                              f"ตั้ง publish_repo เป็นรีโป candidates เพื่อ push ขึ้น[/dim]")
        return

    if sync:
        try:
            # ไม่ใส่ --repo/--ref = ค่าที่ hub ตั้งไว้ (recipes.sync_repo ใน config.yaml · ว่าง = รีโปของทีม)
            # — ชุดเดียวกับที่ปุ่ม Sync บนหน้าเว็บใช้ ซึ่งรับค่าจาก request ไม่ได้
            from lmds.recipes.sync import configured_source

            set_repo, set_ref = configured_source()
            result = sync_recipes(repo or set_repo, ref or set_ref, now=_now())
        except SyncError as exc:
            err_console.print(f"[red]{exc}[/red]")
            raise typer.Exit(code=1) from None
        console.print(f"[green]ดึงมาแล้ว {result['count']} สูตร[/green] จาก "
                      f"{result['repo']} @ {result['commit']}")
        for line in result["skipped"]:
            console.print(f"  [yellow]ข้าม[/yellow] {line}")
        console.print()

    if model:
        recipe = find_recipe(model)
        if recipe is None:
            console.print(f"[yellow]ยังไม่มีสูตรของ '{model}'[/yellow] — จะใช้ rule-based ตามปกติ")
            console.print("[dim]ดูทั้งหมด: lmds recipes[/dim]")
            raise typer.Exit(code=1)
        console.print(f"[bold]{recipe.label or recipe.match}[/bold]")
        console.print(f"  engine    : {recipe.engine}")
        if recipe.image:
            console.print(f"  image     : {recipe.image}")
        for key, value in (recipe.serving or {}).items():
            console.print(f"  {key:10}: {value}")
        if recipe.tool_calling.get("parser"):
            console.print(f"  tools     : {recipe.tool_calling['parser']}")
        if recipe.reasoning.get("parser"):
            console.print(f"  reasoning : {recipe.reasoning['parser']}")
        for note in recipe.notes or []:
            console.print(f"  [dim]· {note}[/dim]")
        console.print(f"\n  ทดสอบบน : {recipe.validated_on or '—'}")
        console.print(f"  ที่มา    : {recipe.source or '—'}")
        return

    catalog = load_catalog()
    table = Table(title=f"สูตรที่รันผ่านจริง ({len(catalog)} รุ่น)")
    table.add_column("โมเดล")
    table.add_column("engine")
    table.add_column("สิ่งที่สูตรกำหนด")
    table.add_column("ทดสอบบน")
    for recipe in catalog:
        sets = []
        if recipe.image:
            sets.append("image")
        sets += list((recipe.serving or {}).keys())
        if recipe.tool_calling.get("parser"):
            sets.append("tools")
        if recipe.reasoning.get("parser"):
            sets.append("reasoning")
        table.add_row(recipe.label or recipe.match, recipe.engine, ", ".join(sets),
                      recipe.validated_on or "—")
    console.print(table)

    # คำสั่งที่ก๊อปไปใช้ต่อได้เลย — เดิมตารางบอกว่ามีสูตรอะไร แต่ไม่บอกว่าจะใช้ยังไง
    console.print("\n[bold]ใช้สูตรไหนก็สั่งได้เลย[/bold] (ไม่ต้องมี LLM):")
    for recipe in catalog[:5]:
        console.print(f"  [dim]lmds deploy {recipe.match} --no-llm[/dim]")
    if len(catalog) > 5:
        console.print(f"  [dim]… อีก {len(catalog) - 5} รุ่น — ดูรายตัว: lmds recipes <model>[/dim]")

    source = synced_source()
    if source:
        console.print(f"\n[dim]{source.get('count', 0)} สูตรมาจาก {source.get('repo', '?')} "
                      f"@ {source.get('commit', '?')} · ดึงเมื่อ {source.get('synced_at') or '—'} · "
                      f"ดึงใหม่: lmds recipes --sync[/dim]")
    else:
        console.print(f"\n[dim]ดึงสูตรจากรีโป controller ของทีมเพิ่มได้: lmds recipes --sync "
                      f"(ค่าเริ่มต้น {DEFAULT_REPO})[/dim]")


@app.command("prune")
def prune_registrations(
    yes: bool = typer.Option(False, "--yes", "-y"),
) -> None:
    """ล้างทะเบียนที่ชี้ไป bundle ที่ไม่มีแล้วและไม่ได้รันอยู่

    เครื่องที่ใช้ "จัดการ" อย่างเดียว (เช่นโน้ตบุ๊กที่ใช้สร้าง bundle ให้เครื่องอื่น) จะสะสมทะเบียน
    ของ bundle ที่ย้าย/ลบไปแล้ว ทำให้หน้าจอเต็มไปด้วยรายการที่กดอะไรก็ไม่ได้ และเสี่ยงสั่งผิดเครื่อง

    **ลบเฉพาะไฟล์ทะเบียน** ไม่แตะ weight, bundle หรือ container ใด ๆ
    """
    from pathlib import Path as _Path

    from lmds.fleet import discover, run_root

    dead = []
    for server in discover():
        if server.running or not server.controller:
            continue
        if not _Path(server.controller).exists():
            dead.append(server)

    if not dead:
        console.print("ไม่มีทะเบียนค้าง — ทุกตัวชี้ไป bundle ที่มีอยู่จริง")
        return

    table = Table(title="ทะเบียนที่ชี้ไปของที่ไม่มีแล้ว")
    table.add_column("ชื่อ")
    table.add_column("controller ที่หายไป")
    for server in dead:
        table.add_row(server.slug, server.controller)
    console.print(table)
    console.print("[dim]ลบเฉพาะไฟล์ทะเบียน — weight, bundle และ container ไม่ถูกแตะ[/dim]")

    if not yes and not typer.confirm(f"ล้าง {len(dead)} รายการ?", default=True):
        raise typer.Exit(code=1)

    root = run_root()
    removed = 0
    for server in dead:
        meta = root / server.slug / "server.meta"
        try:
            meta.unlink()
            if not any(meta.parent.iterdir()):
                meta.parent.rmdir()
            removed += 1
        except OSError as exc:
            err_console.print(f"[yellow]ลบ {meta} ไม่ได้: {exc}[/yellow]")
    console.print(f"[green]ล้าง {removed} รายการแล้ว[/green]")

@app.command("scan")
def scan_models(
    root: list[str] = typer.Option([], "--root", help="ที่ค้นเพิ่มเติม (ระบุซ้ำได้)"),
    all_nodes: bool = typer.Option(False, "--all", "-a", help="ค้นทุกเครื่องในทะเบียนด้วย"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """หา weight ที่มีอยู่แล้วบนเครื่อง ไม่ว่าจะถูกเก็บไว้แบบไหน

    เครื่องลูกค้ามักมีโมเดลอยู่ก่อนติดตั้ง LMDS และไม่ได้จัดระเบียบแบบเดียวกับเรา —
    คำสั่งนี้บอกว่ามีอะไรอยู่ตรงไหนแล้ว จะได้ไม่โหลดซ้ำหลายสิบ GB · **อ่านอย่างเดียว ไม่ย้ายไม่ลบ**
    """
    import json as json_module

    from lmds.scanner import scan

    def rows_for(models) -> list[dict]:
        return [
            {"kind": m.kind, "name": m.name, "path": m.path, "size_gb": m.size_gb,
             "shards": m.shard_count, "layout": m.layout, "revisions": m.revisions,
             "hub_cache_root": m.hub_cache_root}
            for m in models
        ]

    local = rows_for(scan(list(root)))
    payload = {"host": local}

    if all_nodes:
        from lmds.nodes import NodeError, load, run as run_remote

        for node in load():
            try:
                result = run_remote(node, "lmds scan --json", timeout=300)
                payload[node.name] = json_module.loads(result.stdout).get("host", []) \
                    if result.ok else []
            except (NodeError, json_module.JSONDecodeError):
                payload[node.name] = []

    if json_out:
        print(json_module.dumps(payload, ensure_ascii=False))
        return

    for where, models in payload.items():
        table = Table(title=f"weight ที่เจอบน {where}")
        table.add_column("ชนิด")
        table.add_column("โมเดล")
        table.add_column("ขนาด", justify="right")
        table.add_column("shard", justify="right")
        table.add_column("ที่เก็บ")
        if not models:
            console.print(f"[dim]{where}: ไม่พบ weight (หรือติดต่อไม่ได้)[/dim]")
            continue
        for m in models:
            note = ""
            if m["kind"] == "hf" and m["layout"] == "root":
                # เลย์เอาต์เก่า: ไลบรารีของ HF จะมองไม่เห็นถ้าไม่ตั้ง HF_HUB_CACHE ให้ตรง
                note = "  [yellow](เลย์เอาต์เก่า — ต้องตั้ง HF_HUB_CACHE)[/yellow]"
            table.add_row(m["kind"], m["name"], f"{m['size_gb']} GB",
                          str(m["shards"] or "—"), m["path"] + note)
        console.print(table)

    legacy = [m for rows in payload.values() for m in rows
              if m["kind"] == "hf" and m["layout"] == "root"]
    if legacy:
        console.print(
            "\n[dim]โมเดลที่อยู่เลย์เอาต์เก่า controller จะตั้ง HF_HUB_CACHE ให้เองตอน start "
            "— ไม่ต้องย้ายไฟล์[/dim]"
        )

@node_app.command("install")
def node_install(
    name: str = typer.Argument("", autocompletion=_complete_node,
                               help="ชื่อเครื่อง (เว้นว่างคู่กับ --all = ทุกเครื่องในทะเบียน)"),
    all_nodes: bool = typer.Option(False, "--all", help="อัปเดตทุกเครื่องในทะเบียน"),
    with_prereq: bool = typer.Option(
        False, "--with-prereq",
        help="ให้ติดตั้ง Docker/NVIDIA toolkit ด้วย (ต้องรัน sudo ได้โดยไม่ถามรหัสผ่าน)",
    ),
    runtimes: bool = typer.Option(
        True, "--runtimes/--no-runtimes",
        help="หลังอัปเดตโค้ด: build llama.cpp ใหม่ให้ bundle ที่รันไทม์เก่ากว่าโมเดล (10–15 นาที/เครื่อง · --no-runtimes = ข้าม)",
    ),
    force: bool = typer.Option(False, "--force", help="ส่งแม้ hub มีไฟล์แก้ค้างใน checkout (node จะได้ commit ไม่ใช่โค้ดที่ hub รัน)"),
) -> None:
    """ติดตั้งหรืออัปเดต LMDS บนเครื่องนั้นผ่าน SSH — แล้วตรวจว่า "ตรง hub" ครบ 3 มิติ

    ทุกเครื่องที่ hub คุมต้องมี `lmds` อยู่บนเครื่อง — hub ไม่ได้ส่ง agent ไปรันเอง แต่เรียก
    `lmds agent info` ผ่าน SSH คำสั่งนี้จึงเป็นวิธีทำให้เครื่องปลายทางพร้อมโดยไม่ต้อง ssh เข้าไปเอง

    "ตรง hub" (audit 2026-09-06) = code ตรง commit · controller ทุกใบตรง template ของ hub (สคริปต์บน node
    regenerate ให้เองแบบออฟไลน์) · runtime llama.cpp รู้จัก arch ของทุกโมเดล (build ใหม่ให้เมื่อไม่รู้จัก)
    — พิมพ์ "ตรง hub" เฉพาะเมื่อผ่านครบ · exit 1 เมื่อมีเครื่องไม่ตรงหรือติดตั้งไม่สำเร็จ
    """
    from lmds.fleet.consistency import fleet_summary_line, hub_facts, node_verdict, verdict_lines
    from lmds.nodes import (
        HubDirtyError,
        NodeError,
        find,
        install_lmds,
        load,
        probe,
        status_from_probe,
        update,
    )

    # อัปเดตทีละเครื่องด้วยมือแปลว่ามีวันลืมเครื่องหนึ่ง แล้วมันค้างเวอร์ชันเก่าอยู่เงียบ ๆ
    # จนกว่าจะมีคนสังเกตเห็น (เจอจริง: msi-6 ค้างที่ 0.1.0 อยู่หลายรอบ)
    hub = hub_facts()
    if force and hub["dirty"]:
        console.print(f"[yellow]hub มีไฟล์แก้ค้าง {len(hub['dirty'])} ไฟล์ — ส่ง commit {hub['commit']} ไปตามที่สั่ง (--force)[/yellow]")

    # ส่ง force เฉพาะเมื่อสั่ง — install_lmds รับ force ตั้งแต่ 0.6.1 · ตัวแทนเก่า (เทส/ปลั๊กอิน) ที่รับแค่ with_prereq ยังใช้ได้
    extra = {"force": True} if force else {}

    def settle(target) -> "object":
        """probe หลังติดตั้ง → build runtime ที่ค้าง (ถ้าเปิด) → probe ซ้ำ → พิมพ์ 3 มิติ · คืน Verdict"""
        info = probe(target)
        fields = status_from_probe(info)
        update(target.name, last_seen=_now(), last_error="", **fields)
        console.print(f"[green]พร้อมแล้ว[/green] — {target.name} รัน lmds "
                      f"{_version_label(fields.get('lmds_version', ''), fields.get('lmds_commit', '')) or '?'}")
        verdict = node_verdict(info, hub)
        if runtimes and verdict.runtimes.state == "stale" and verdict.runtimes.items:
            for slug in verdict.runtimes.items:
                console.print(f"  runtime     build llama.cpp ใหม่ให้ {slug} (LLAMA_CPP_UPDATE=1 prepare-runtime · ปกติ 10–15 นาที)…")
                code, output = _update_runtime_on_node(target, slug)
                tail = " · ".join(l for l in output.strip().splitlines()[-2:] if l.strip())
                console.print(f"              {'[green]เสร็จ[/green]' if code == 0 else f'[red]ไม่สำเร็จ (exit {code})[/red]'} {tail[:200]}")
            info = probe(target)
            update(target.name, last_seen=_now(), last_error="", **status_from_probe(info))
            verdict = node_verdict(info, hub)
        for line in verdict_lines(verdict):
            colour = "green" if line.startswith("  สรุป") and verdict.consistent else ("yellow" if line.startswith("  สรุป") else None)
            console.print(f"[{colour}]{line}[/{colour}]" if colour else line, highlight=False)
        return verdict

    if all_nodes:
        nodes = load()
        if not nodes:
            console.print("ยังไม่มีเครื่องในทะเบียน")
            return
        failed = []
        verdicts = {}
        for index, target in enumerate(nodes, 1):
            console.print(f"\n[bold]{index}/{len(nodes)}[/bold] {target.name}")
            try:
                result = install_lmds(target, with_prereq=with_prereq, **extra)
            except HubDirtyError as exc:
                err_console.print(f"[red]{exc}[/red]")
                raise typer.Exit(code=1) from None
            _print_install_notice(result)
            if not result.ok:
                failed.append(target.name)
                err_console.print(f"[red]ไม่สำเร็จ[/red] {(result.stderr or '').strip()[-200:]}")
                continue
            try:
                verdicts[target.name] = settle(target)
            except NodeError as exc:
                failed.append(target.name)
                err_console.print(f"[red]ติดตั้งแล้วแต่อ่านสถานะไม่ได้: {exc}[/red]")
        console.print("\n" + fleet_summary_line(verdicts) + (f" · ติดตั้งไม่สำเร็จ {len(failed)} ({', '.join(failed)})" if failed else ""))
        if failed or any(not v.consistent for v in verdicts.values()):
            raise typer.Exit(code=1)
        console.print("[green]ทุกเครื่องตรง hub ครบ 3 มิติ[/green]")
        return

    if not name:
        err_console.print("[red]ต้องระบุชื่อเครื่อง[/red] หรือใช้ --all เพื่ออัปเดตทุกเครื่อง")
        raise typer.Exit(code=1)
    node = find(name)
    if node is None:
        err_console.print(f"[red]ไม่รู้จักเครื่อง '{name}'[/red] — ดู: lmds node list")
        raise typer.Exit(code=1)

    console.print(f"ติดตั้ง/อัปเดต LMDS บน {node.target} — hub ส่งโค้ดไปให้ (หรือดึงจาก GitHub ถ้า hub ไม่มี checkout) แล้วรัน install.sh + regenerate controller เก่าบนเครื่องนั้น")
    if not with_prereq:
        console.print("[dim]ข้ามขั้น Docker/NVIDIA toolkit (ต้องใช้ sudo ซึ่งไม่มีคนกรอกรหัสผ่าน) "
                      "— ใส่ --with-prereq ถ้า sudo ผ่านโดยไม่ถาม[/dim]")

    try:
        result = install_lmds(node, with_prereq=with_prereq, **extra)
    except HubDirtyError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    tail = (result.stdout or "").strip().splitlines()[-6:]
    for line in tail:
        console.print(f"[dim]{line}[/dim]")
    _print_install_notice(result)
    if not result.ok:
        from lmds.nodes import explain_install_failure

        combined = (result.stdout or "") + (result.stderr or "")
        hint = explain_install_failure(combined, node)
        err_console.print(combined.strip()[-600:])
        err_console.print(f"[red]ติดตั้งไม่สำเร็จบน {node.target}[/red]")
        if hint:
            err_console.print(f"\n[yellow]{hint}[/yellow]")
        raise typer.Exit(code=1)

    try:
        verdict = settle(node)
    except NodeError as exc:
        err_console.print(f"[red]ติดตั้งแล้วแต่ยังอ่านสถานะไม่ได้: {exc}[/red]")
        raise typer.Exit(code=1) from None
    if not verdict.consistent:
        raise typer.Exit(code=1)


def _update_runtime_on_node(node, slug: str) -> tuple[int, str]:
    """`LLAMA_CPP_UPDATE=1 <controller> prepare-runtime` บนเครื่องนั้น — สคริปต์เดียวกับปุ่ม update runtime ของหน้าเว็บ"""
    from lmds.nodes import NodeError, ctl_script, run as run_remote

    try:
        result = run_remote(node, ctl_script(slug, node.name, "prepare-runtime", env_prefix="LLAMA_CPP_UPDATE=1 "),
                            timeout=5400)
    except NodeError as exc:
        return 1, str(exc)
    return result.exit_code, (result.stdout or "") + (result.stderr or "")


@node_app.command("set")
def node_set(
    name: str = typer.Argument(..., autocompletion=_complete_node),
    cluster_ip: Optional[str] = typer.Option(None, "--cluster-ip", help="IP บนสายเร็วที่ใช้ตอน stacked"),
    cluster_iface: Optional[str] = typer.Option(None, "--cluster-iface", help="ชื่อ interface ของสายเร็ว"),
    note: Optional[str] = typer.Option(None, "--note"),
    site: Optional[str] = typer.Option(
        None, "--site",
        help="ป้ายไซต์/ลูกค้าที่เครื่องนี้ไปตั้งอยู่ — ใช้จัดกลุ่มบนหน้าจอเท่านั้น (ว่าง = เอาป้ายออก) "
             "เป็นตัวบังคับตอนจับกลุ่ม stacked ด้วย — คนละไซต์จับคู่กันไม่ได้",
    ),
    cluster_name: Optional[str] = typer.Option(
        None, "--cluster-name",
        help="ชื่อคลัสเตอร์ — ใช้แบ่งหลายคลัสเตอร์ในไซต์เดียวกัน (ว่าง = ให้ระบบแบ่งเองตาม subnet)",
    ),
    alt_host: Optional[str] = typer.Option(
        None, "--alt-host",
        help="ที่อยู่สำรองของเครื่องเดียวกัน เช่น Tailscale (คั่นด้วย , ได้ · ว่าง = ลบทิ้ง)",
    ),
    stack: Optional[bool] = typer.Option(
        None, "--stack/--no-stack",
        help="ยอมให้เครื่องนี้ถูกเสนอเข้ากลุ่ม stacked ไหม (--no-stack = ไม่เอาเข้ากลุ่มไม่ว่าฮาร์ดแวร์จะตรงแค่ไหน)",
    ),
) -> None:
    """แก้ค่าของเครื่องในทะเบียน — cluster IP/interface, ที่อยู่สำรอง, โน้ต และเอาเข้ากลุ่มหรือไม่

    เปลี่ยน host/user/port ไม่ได้ที่นี่โดยตั้งใจ: ที่อยู่เปลี่ยน = คนละเครื่อง ให้ remove แล้ว add ใหม่
    """
    from lmds.nodes import NodeError, find, probe, suggest_cluster_ip, update

    node = find(name)
    if node is None:
        err_console.print(f"[red]ไม่รู้จักเครื่อง '{name}'[/red] — ดู: lmds node list")
        raise typer.Exit(code=1)

    changes = {k: v for k, v in
               (("cluster_ip", cluster_ip), ("cluster_iface", cluster_iface), ("note", note),
                ("site", site.strip() if site is not None else None), ("stack", stack),
                ("cluster_name", cluster_name.strip() if cluster_name is not None else None))
               if v is not None}
    if alt_host is not None:
        changes["alt_hosts"] = [h.strip() for h in alt_host.split(",") if h.strip()]
    if not changes:
        console.print(f"[bold]{node.name}[/bold] — {node.target}:{node.port}")
        console.print(f"site: {node.site or '—'}  คลัสเตอร์: {node.cluster_name or '— (แบ่งเองตาม subnet)'}")
        console.print(f"cluster IP: {node.cluster_ip or '—'}  interface: {node.cluster_iface or '—'}")
        console.print(f"ที่อยู่: {' → '.join(node.all_hosts)}")
        console.print("เข้ากลุ่ม stacked: " + ("ได้" if node.stack else "[yellow]ไม่เอาเข้ากลุ่ม[/yellow]"))
        try:
            suggestion = suggest_cluster_ip(probe(node).get("host") or {})
        except NodeError:
            suggestion = ""
        if suggestion and suggestion != node.cluster_ip:
            console.print(f"[dim]สายเร็วที่ตรวจพบ: {suggestion}[/dim]")
        console.print("[dim]ตั้งค่า: lmds node set <ชื่อ> --cluster-ip <ip>[/dim]")
        return

    try:
        node = update(name, **changes)
    except NodeError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    console.print(f"อัปเดต '{node.name}' แล้ว — cluster IP: {node.cluster_ip or '—'} · "
                  f"ที่อยู่: {' → '.join(node.all_hosts)}"
                  + ("" if node.stack else " · [yellow]ไม่เอาเข้ากลุ่ม stacked[/yellow]"))



@node_app.command(
    "ctl",
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
def node_ctl(
    name: str = typer.Argument(..., autocompletion=_complete_node),
    slug: str = typer.Argument(..., help="ชื่อ bundle บนเครื่องนั้น"),
    command: list[str] = typer.Argument(..., help="คำสั่งของ controller เช่น prepare-runtime, start"),
) -> None:
    """สั่งคำสั่งของ controller บนเครื่องปลายทาง — เช่น prepare-runtime / download / sync-worker

    ต่างจาก `lmds node run` ตรงที่อันนั้นสั่ง *คำสั่งของ lmds* ส่วนอันนี้สั่ง *สคริปต์ controller*
    ในตัว bundle ซึ่งมีขั้นตอนที่ lmds ไม่ได้ห่อไว้ (prepare-runtime, sync-worker, test-text ฯลฯ)
    """
    from lmds.nodes import NodeError, find, stream
    from lmds.nodes.ssh import follow_wrap, is_follow_argv

    node = find(name)
    if node is None:
        err_console.print(f"[red]ไม่รู้จักเครื่อง '{name}'[/red] — ดู: lmds node list")
        raise typer.Exit(code=1)

    # หา bundle บนเครื่องนั้นเอง — path ต่างกันไปตามที่ผู้ใช้ deploy ไว้
    quoted = " ".join(shlex.quote(c) for c in command)
    # `logs -f` ไม่จบเอง — ห่อให้ปลายทางหยุดทันทีที่ ssh ปิด (Ctrl-C ที่นี่) แทนที่จะค้างจนมีบรรทัดใหม่
    following = is_follow_argv(command)
    if following:
        quoted = follow_wrap(quoted)
        err_console.print(f"[dim]ตาม log ของ {slug} บน {name} แบบ realtime — Ctrl-C เพื่อออก (ไม่หยุดโมเดล)[/dim]")
    # cd เข้า bundle ก่อนแล้วค่อยหา controller — เดิมคำนวณ path ก่อน cd แล้วใช้หลัง cd
    # ซึ่ง path แบบ relative จะชี้ผิดที่ทันที
    script = (
        f"dir=\"$(ls -d ~/bundles/{slug} ~/*/bundles/{slug} ./bundles/{slug} 2>/dev/null | head -1)\"; "
        f"[ -n \"$dir\" ] || {{ echo 'ไม่พบ bundle {slug} บน {name}' >&2; exit 1; }}; "
        f"cd \"$dir\" || exit 1; "
        f"ctl=\"$(ls ./*-single.sh ./*-stacked.sh 2>/dev/null | head -1)\"; "
        f"[ -n \"$ctl\" ] || {{ echo 'ไม่พบ controller ใน '\"$PWD\" >&2; exit 1; }}; "
        f"\"$ctl\" {quoted}"
    )
    # gated repo ต้องมี HF_TOKEN ที่ฝั่ง node — hub มีอยู่แล้ว แต่ bundle จงใจไม่พกไปด้วย
    #
    # เคสจริง 2026-08-31: `node ctl spark-head <slug> download` ตกทันทีด้วย "เป็น gated
    # repo — ต้องมี HF_TOKEN" ทั้งที่ hub ถือ token ที่ใช้ได้อยู่ · หน้าเว็บให้ยืมได้ตั้งแต่
    # รอบก่อน (lmds.web.jobs) แต่เส้นทาง CLI ไม่เคยถูกต่อให้ — คนที่ทำงานผ่าน CLI จึง
    # deploy โมเดล gated ข้ามเครื่องไม่ได้เลย
    #
    # ความลับเดินทางทาง stdin ของ ssh เท่านั้น (stream() จัดการให้) ไม่ผ่าน argv ที่ `ps`
    # ของทุก user มองเห็น และไม่เขียนลงไฟล์บนเครื่องปลายทาง
    token = get_secret("hf")
    secret_env = {"HF_TOKEN": token} if token else None

    # สตรีมทีละบรรทัดแทนการรอทั้งก้อน — download 90 GB ใช้เวลาเป็นสิบนาที ของเดิมเงียบ
    # สนิทจนจบแล้วค่อยพ่นออกมาทีเดียว ระหว่างนั้นแยกไม่ออกว่ากำลังทำงานหรือค้างไปแล้ว
    try:
        proc = stream(node, script, secret_env, hold_stdin=True) if following else stream(node, script, secret_env)
    except NodeError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None

    assert proc.stdout is not None
    try:
        for raw in iter(proc.stdout.readline, b""):
            line = raw.decode("utf-8", "replace")
            # ปลายทางไม่ควรพิมพ์ token อยู่แล้ว — แต่ "ไม่ควร" กับ "ไม่เคย" คนละเรื่อง
            if token:
                line = line.replace(token, "***")
            print(line, end="", flush=True)
        code = proc.wait()
    except KeyboardInterrupt:
        # Ctrl-C ระหว่างตาม log = ผู้ใช้ดูพอแล้ว ไม่ใช่ความผิดพลาด — ปิด ssh ให้เรียบร้อย (ปลายทางเห็น
        # stdin ปิดแล้วหยุด controller ของตัวเอง) แล้วจบด้วย 0 ไม่ใช่ "Aborted!" กับ traceback
        for method in ("terminate", "kill"):
            try:
                getattr(proc, method)()
            except (OSError, AttributeError):
                pass
        code = 0
    raise typer.Exit(code=code)

@node_app.command("cluster")
def node_cluster(
    write: Optional[str] = typer.Option(
        None, "--write", "-w", metavar="SLUG",
        help="เขียน cluster.env ลง bundle ของโมเดลนั้น เพื่อให้ controller ไม่ต้องถาม IP ตอน start",
    ),
    worker: Optional[str] = typer.Option(
        None, "--worker", help="ชื่อเครื่องที่จะเป็น worker (ว่าง = ใช้เครื่องเดียวในกลุ่มที่พร้อม)",
    ),
    head: Optional[str] = typer.Option(
        None, "--head", help="ชื่อเครื่องที่จะเป็น head (ว่าง = เครื่องที่ใช้กับ --on หรือเครื่องนี้)",
    ),
    on: Optional[str] = typer.Option(
        None, "--on", metavar="NODE",
        help="เขียน cluster.env ลง bundle ที่อยู่บนเครื่องนั้นแทนเครื่องนี้ (bundle อยู่กับเครื่องที่รันจริง)",
    ),
    self_stack: Optional[bool] = typer.Option(
        None, "--self-stack/--no-self-stack",
        help="เอา 'เครื่องนี้' (hub) เข้ากลุ่ม stacked ด้วยไหม — จำค่าไว้ใน config (node อื่นใช้ node set --no-stack)",
    ),
    self_site: Optional[str] = typer.Option(
        None, "--self-site", metavar="SITE",
        help="ไซต์ที่ 'เครื่องนี้' (hub) ตั้งอยู่ — จำค่าไว้ใน config เพราะ hub ไม่มีแถวในทะเบียน "
             "(node อื่นใช้ node set <ชื่อ> --site · ว่าง = เอาป้ายออก) · ไซต์เป็นตัวบังคับตอนจับกลุ่ม stacked",
    ),
) -> None:
    """เครื่องไหนจับคู่ stacked กันได้บ้าง — ต่อทุกเครื่องจริงจึงช้ากว่า node list"""
    from lmds.config import Settings
    from lmds.inventory import host_payload
    from lmds.nodes import (
        NodeError, check_cluster_ip, cluster_groups, cluster_note, in_saved_order, load, probe,
        stack_ready, suggest_cluster_ip,
    )

    settings = Settings.load()
    dirty = False
    if self_stack is not None and self_stack != settings.cluster.stack_self:
        settings.cluster.stack_self = self_stack
        dirty = True
    # ไซต์ของ hub เอง — เก็บที่เดียวกับ stack_self ด้วยเหตุผลเดียวกัน (ไม่มีแถวในทะเบียน)
    if self_site is not None and self_site.strip() != settings.cluster.site:
        settings.cluster.site = self_site.strip()
        dirty = True
    if dirty:
        settings.save()
    stack_self = settings.cluster.stack_self

    local = host_payload()
    local_name = local.get("hostname") or "เครื่องนี้"
    machines = [{"name": local_name, "host": local, "cluster_ip": suggest_cluster_ip(local),
                 "site": settings.cluster.site, "cluster_name": "", "stack": stack_self}]

    table = Table(title="สายเชื่อมของแต่ละเครื่อง")
    table.add_column("เครื่อง")
    table.add_column("สายเร็วสุด")
    table.add_column("cluster IP")
    table.add_column("stacked ได้")

    def add_row(name: str, host: dict, cluster_ip: str, stack: bool = True) -> None:
        fabric = host.get("fabric") or {}
        best = fabric.get("best_gbps")
        check = check_cluster_ip(host, cluster_ip)
        ready = stack_ready(host)
        # ผู้ใช้สั่งไม่เอาเข้ากลุ่ม = คนละเรื่องกับ "เครื่องไม่พร้อม" ต้องอ่านแล้วแยกออกทันที
        if not stack:
            verdict = "[dim]ไม่เอาเข้ากลุ่ม (ตั้งไว้เอง)[/dim]"
        elif ready:
            verdict = "[green]ได้[/green]"
        else:
            verdict = f"[yellow]ไม่ได้[/yellow] {cluster_note(host)[:40]}"
        table.add_row(name, f"{best}G" if best else "—", cluster_ip or "[yellow]—[/yellow]", verdict)
        if stack and check["state"] in {"mismatch", "slow", "link-local"}:
            table.add_row("", "", "", f"[yellow]{check['message']}[/yellow]")
        warning = check.get("warning")
        if stack and warning and warning["kind"] == "under-negotiated":
            table.add_row("", "", "", (
                f"[yellow]{check['iface']} ขึ้นแค่ {warning['speed_gbps']}G — ConnectX ของ Spark "
                f"ควรได้ >={warning['expected_gbps']}G · ตั้ง port speed ที่ switch เป็น 200G เอง "
                f"(auto-negotiate มักลงมาเหลือ 50G)[/yellow]"
            ))

    add_row(local_name + " (hub)", local, machines[0]["cluster_ip"], stack_self)
    # ลำดับเดียวกับที่ลากจัดไว้ในหน้าเว็บ — สมาชิกตัวแรกของกลุ่มคือเครื่องที่ถูกเสนอเป็น head
    for node in in_saved_order(load(), settings.ui.node_order):
        try:
            host = probe(node).get("host") or {}
        except NodeError as exc:
            table.add_row(node.name, "—", node.cluster_ip or "—", f"[red]ต่อไม่ได้[/red] {str(exc)[:40]}")
            continue
        machines.append({"name": node.name, "host": host, "cluster_ip": node.cluster_ip,
                         "site": node.site, "cluster_name": node.cluster_name,
                         "stack": node.stack})
        add_row(node.name, host, node.cluster_ip, node.stack)

    console.print(table)
    opted_out = [m["name"] for m in machines if m.get("stack") is False]
    if opted_out:
        console.print(f"[dim]ไม่เอาเข้ากลุ่มตามที่ตั้งไว้: {', '.join(opted_out)} — "
                      f"เปิดคืนด้วย `lmds node set <ชื่อ> --stack` "
                      f"(เครื่องนี้เอง: `lmds node cluster --self-stack`)[/dim]")

    groups = cluster_groups(machines)
    if not groups:
        console.print(
            "\n[dim]ยังไม่มีคู่ที่ stacked ได้ — ต้องมีอย่างน้อย 2 เครื่องที่ GPU รุ่นเดียวกัน "
            "จำนวนเท่ากัน มีสายเร็วอย่างน้อย 25G ที่ตั้ง IP จริงแล้ว (ไม่ใช่ 169.254.x.x) "
            "และ IP นั้นต้องอยู่ subnet เดียวกัน[/dim]"
        )
        return

    console.print("\n[bold]กลุ่มที่ stacked ด้วยกันได้[/bold]")
    for group in groups:
        names = " + ".join(m["name"] for m in group["members"])
        mark = "[green]พร้อม[/green]" if group["ready"] else "[yellow]ยังไม่พร้อม[/yellow]"
        note = group["parallelism"]
        parallel = (f"TP={note['world_size']}" if note["kind"] == "tensor-parallel"
                    else f"TP={note['largest_tp']} + pipeline (TP={note['world_size']} หาร head ไม่ลง)")
        usable = group.get("usable_world_size")
        usable_text = (f" · ตั้ง cluster IP ครบแล้ว {usable}"
                       if usable is not None and usable != group["world_size"] else "")
        console.print(
            f"  {mark} {names} — {group['gpu']} x{group['gpus_per_node']}/เครื่อง · "
            f"world size {group['world_size']} ({parallel}){usable_text} · {group['link_gbps']}G "
            f"{'RDMA' if group['rdma'] else 'ethernet'}"
        )
        # ฮาร์ดแวร์ตรงกันแต่เข้ากลุ่มไม่ได้ — ไม่ใช่ blocker แต่ต้องบอก ไม่งั้นดูเหมือนเครื่องหาย
        for gone in group.get("excluded", []):
            text = (f"{gone['name']} คือเครื่องเดียวกับ {gone.get('same_as')} ที่ถูกเพิ่มไว้สองชื่อ — นับครั้งเดียว"
                    if gone["reason"] == "same-machine"
                    else f"{gone['name']} ฮาร์ดแวร์ตรงกัน แต่ไม่มี subnet ร่วมกับกลุ่มนี้ — ไม่ถูกนับใน world size")
            console.print(f"    [dim]· {text}[/dim]")
        # เตือน ≠ บล็อก · กลุ่มยังพร้อม แต่ถ้าไม่พูดตรงนี้จะไม่มีใครรู้ว่าวิ่งไม่เต็มสาย
        for warning in group.get("warnings", []):
            if warning["kind"] == "under-negotiated":
                console.print(
                    f"    [yellow]· สายวิ่งแค่ {warning['speed_gbps']}G "
                    f"(ควรได้ >={warning['expected_gbps']}G): {', '.join(warning['names'])} — "
                    f"stacked ได้อยู่ แต่ช้ากว่าที่ควร ตรวจ port speed ที่ switch[/yellow]"
                )
            elif warning["kind"] == "needs-switch":
                # กลุ่มเกิน max_direct เครื่องแต่สายที่เสียบอยู่ยังเป็นแบบต่อตรง = คลัสเตอร์นี้
                # ไม่มีวันครบ · ต้องบอกว่าต้องซื้ออะไรตรงนี้ ไม่ใช่ปล่อยให้ไปเจอ "unknown
                # topology" ตอน apply · รหัสนี้เคยมีใน payload แล้วแต่ไม่มีใครพิมพ์ออกมา
                console.print(
                    f"    [yellow]· {warning['node_count']} เครื่องต้องผ่าน switch — "
                    f"ต่อสายตรงถึงกันได้สูงสุด {warning['max_direct']} เครื่อง "
                    f"(QSFP 2 ช่อง/เครื่อง) แต่สายที่เสียบอยู่เป็นแบบต่อตรง: "
                    f"{', '.join(warning['names'])}[/yellow]"
                )
                for item in warning.get("shopping", []):
                    console.print(f"      [dim]· ต้องมี: {item}[/dim]")
            else:
                # รหัสใหม่ที่ CLI ยังไม่รู้จักต้องโผล่เป็นรหัส ไม่ใช่หายเงียบ — บทเรียนเดียวกับ
                # blocker ด้านล่างที่เคยทำให้ `cluster show` ตายทั้งตารางเพราะรหัสที่ไม่รู้จัก
                console.print(f"    [yellow]· {warning['kind']}: {', '.join(warning.get('names', []))}[/yellow]")
        for blocker in group["blockers"]:
            names = ", ".join(blocker["names"])
            # รหัสที่ยังไม่รู้จักต้องพิมพ์ออกมาเป็นรหัส ไม่ใช่ KeyError ทั้งคำสั่ง — `no-shared-fabric` ของกลุ่มที่ตั้งชื่อเอง
            # เคยทำให้ `lmds cluster show` ตายทั้งตาราง
            text = {
                "missing-ip": "ยังไม่ได้ตั้ง cluster IP: ",
                "duplicate-ip": "cluster IP ซ้ำกันระหว่างเครื่อง: ",
                "split-fabric": "cluster IP อยู่คนละวง ต่อกันไม่ติด: ",
                "no-shared-fabric": "ตั้งชื่อคลัสเตอร์ไว้แต่เครื่องไม่มีวงร่วมกันเลย (no-shared-fabric): ",
                "stale-ip": "cluster IP ในทะเบียนไม่มี interface ไหนถืออยู่แล้ว (ทะเบียนค้าง — ตั้งใหม่ตามที่เสนอ): ",
                "slow-link": "cluster IP อยู่บนสายที่ช้ากว่า 25G — ย้ายไป IP บนสาย ConnectX: ",
            }.get(blocker["kind"], f"{blocker['kind']}: ") + names
            console.print(f"    [yellow]· {text}[/yellow]")
        for member in group["members"]:
            if member["state"] == "unset" and member["suggested_ip"]:
                console.print(
                    f"    [dim]lmds node set {member['name']} --cluster-ip {member['suggested_ip']}[/dim]"
                )

    if write:
        _write_cluster_env(write, groups, head or on or local_name, worker, on)
    elif any(g["ready"] for g in groups):
        console.print(
            "\n[dim]ให้ controller ใช้ค่าเหล่านี้เลย: "
            "lmds node cluster --write <slug> --on <เครื่องที่มี bundle>[/dim]"
        )


def _write_cluster_env(slug, groups, head_name, worker_name, on_node=None) -> None:
    """เขียน cluster.env ลง bundle — controller จะ source ไฟล์นี้แทนการถาม IP ตอน start

    ตรรกะทั้งหมดอยู่ที่ `lmds.fleet.cluster_env` เพราะหน้าเว็บต้องเขียนไฟล์เดียวกันนี้ได้ด้วย
    ที่นี่เหลือแค่แปลง error เป็นข้อความบนเทอร์มินัลกับ exit code
    """
    from lmds.fleet.cluster_env import ClusterEnvError, write_cluster_env

    try:
        result = write_cluster_env(slug, groups, head_name, worker_name, on_node)
    except ClusterEnvError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None

    console.print(f"\n[green]เขียน {result.target} แล้ว[/green]")
    console.print(f"[dim]head {result.head_ip} · worker {' '.join(result.worker_ips)}"
                  f" · {result.nnodes} เครื่อง (TP={result.nnodes})"
                  f"{' · NCCL ' + result.iface if result.iface else ''}[/dim]")
    console.print("[dim]controller จะใช้ค่านี้เองตอน start — ไม่ถาม IP ซ้ำ[/dim]")


# ── lmds cluster … ──────────────────────────────────────────────────────────
def _live_cluster_groups(names: set[str] | None = None) -> tuple[dict, dict, dict, list]:
    """(ทะเบียน, host payload, error, กลุ่ม) จากการต่อเครื่องจริง — ชุดเดียวกับที่หน้า Cluster ใช้

    `names` = ต่อเฉพาะเครื่องเหล่านี้ (หมอ/pair สนใจแค่คู่เดียว ไม่ต้องรอทั้งฟลีต)
    """
    from lmds.config import Settings
    from lmds.nodes import NodeError, cluster_groups, in_saved_order, load, probe

    nodes = {n.name: n for n in in_saved_order(load(), Settings.load().ui.node_order)}
    hosts: dict[str, dict | None] = {}
    errors: dict[str, str] = {}
    machines = []
    for node in nodes.values():
        if names is not None and node.name not in names:
            continue
        try:
            host = probe(node).get("host") or {}
        except NodeError as exc:
            hosts[node.name], errors[node.name] = None, str(exc)
            continue
        hosts[node.name] = host
        machines.append({"name": node.name, "host": host, "cluster_ip": node.cluster_ip,
                         "site": node.site, "cluster_name": node.cluster_name, "stack": node.stack})
    return nodes, hosts, errors, cluster_groups(machines)


def _require_nodes(*names: str):
    from lmds.nodes import find

    found = []
    for name in names:
        node = find(name)
        if node is None:
            err_console.print(f"[red]ไม่รู้จักเครื่อง '{name}'[/red] — ดู: lmds node list")
            raise typer.Exit(code=1)
        found.append(node)
    return found


def _print_pair_steps(steps: list[dict]) -> bool:
    for step in steps:
        mark = "[green]✓[/green]" if step["ok"] else "[red]✕[/red]"
        console.print(f"  {mark} {step['step']}" + (f" — {step['detail']}" if step.get("detail") and not step["ok"] else ""))
    return bool(steps) and all(s["ok"] for s in steps)


def _pair_cluster_ssh(head, workers) -> bool:
    """กุญแจ head → worker ทุกตัว — พิมพ์ผลทีละขั้น คืน True เมื่อครบ"""
    from lmds.nodes import NodeError, run
    from lmds.nodes.cluster_ssh import pair_workers

    missing = [w.name for w in workers if not w.cluster_ip]
    if missing:
        err_console.print(f"[red]{', '.join(missing)} ยังไม่มี cluster IP[/red] — head ต้องเข้า worker ทางที่อยู่นั้น: "
                          f"lmds node set <ชื่อ> --cluster-ip <ip>")
        return False
    console.print(f"กุญแจ {head.name} → {', '.join(w.name for w in workers)} (สร้างบน head ไม่ผ่านเครื่องนี้)")
    try:
        steps = pair_workers(head, [(w, w.cluster_ip) for w in workers], runner=run)
    except NodeError as exc:
        err_console.print(f"[red]{exc}[/red]")
        return False
    return _print_pair_steps(steps)


@cluster_app.command("show")
def cluster_show(
    self_stack: Optional[bool] = typer.Option(
        None, "--self-stack/--no-self-stack",
        help="เอา 'เครื่องนี้' (hub) เข้ากลุ่ม stacked ด้วยไหม — จำค่าไว้ใน config"),
    self_site: Optional[str] = typer.Option(
        None, "--self-site", metavar="SITE",
        help="ไซต์ที่ 'เครื่องนี้' (hub) ตั้งอยู่ — จำค่าไว้ใน config (ว่าง = เอาป้ายออก)"),
) -> None:
    """เครื่องไหนจับคู่ stacked กันได้บ้าง (เหมือน `lmds node cluster`)"""
    # ส่งครบทุกอาร์กิวเมนต์ — เรียกฟังก์ชันตรง ๆ แบบนี้ ตัวที่ไม่ส่งจะได้ `OptionInfo` ของ typer
    # มาเป็นค่า ไม่ใช่ None แล้วไปพังข้างในตอนเอาไปใช้ (เจอจริงตอนเพิ่ม --self-site)
    node_cluster(write=None, worker=None, head=None, on=None,
                 self_stack=self_stack, self_site=self_site)


@cluster_app.command("write")
def cluster_write_cmd(
    slug: str = typer.Argument(..., help="ชื่อ bundle", autocompletion=_complete_slug),
    head: str = typer.Option(..., "--head", help="เครื่องที่จะเป็น head", autocompletion=_complete_node),
    worker: list[str] = typer.Option([], "--worker", help="worker เรียงตาม rank (ซ้ำได้หลายตัว · ว่าง = ตามกลุ่ม · "
                                                          "ระบุไม่ครบ = เติมที่เหลือจากกลุ่มตามลำดับ)"),
    on: Optional[str] = typer.Option(None, "--on", metavar="NODE",
                                     help="เขียนลง bundle บนเครื่องนั้น (ว่าง = head)"),
    nnodes: Optional[int] = typer.Option(None, "--nnodes", help="จำนวนเครื่อง (ว่าง = อ่านจาก bundle บนเครื่องนี้)"),
) -> None:
    """เขียน cluster.env ของ bundle ให้ตรงกับจำนวนเครื่องที่ bundle ถูก render มา"""
    from lmds.fleet import bundle_roots
    from lmds.fleet.cluster_env import ClusterEnvError, write_cluster_env
    from lmds.nodes.stacked import StackedError, bundle_node_count, select_members

    _require_nodes(head, *worker)
    if nnodes is None:
        local = next((r / slug for r in bundle_roots() if (r / slug).is_dir()), None)
        nnodes = bundle_node_count(local) if local is not None else None
        if nnodes == 1:
            nnodes = None      # ไม่ใช่ stacked บนเครื่องนี้ — เขียนตามทั้งกลุ่ม
    _, _, _, groups = _live_cluster_groups()
    try:
        trimmed = select_members(groups, head, workers=list(worker), nnodes=nnodes)
        result = write_cluster_env(slug, [trimmed], head, None, on or head)
    except (StackedError, ClusterEnvError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    console.print(f"[green]เขียน {result.target} แล้ว[/green]")
    console.print(f"[dim]head {result.head_ip} · worker {' '.join(result.worker_ips)} "
                  f"({', '.join(m['name'] for m in trimmed['members'][1:])}) · {result.nnodes} เครื่อง"
                  f"{' · NCCL ' + result.iface if result.iface else ''}[/dim]")


@cluster_app.command("pair")
def cluster_pair_cmd(
    head: str = typer.Argument(..., autocompletion=_complete_node),
    workers: list[str] = typer.Argument(..., help="worker หนึ่งตัวหรือมากกว่า"),
) -> None:
    """ให้ head ssh เข้า worker ได้โดยไม่ถามรหัส — สิ่งที่ controller stacked ต้องใช้ตอน sync/start

    `lmds node setup` ติดตั้งแต่กุญแจของเครื่องนี้ (hub) · controller บน head ใช้กุญแจของ head เอง
    จึงตายด้วย Permission denied ที่ sync-worker/start มาตลอด · กุญแจถูกสร้างบน head ไม่ผ่านเครื่องนี้
    """
    nodes = _require_nodes(head, *workers)
    if not _pair_cluster_ssh(nodes[0], nodes[1:]):
        raise typer.Exit(code=1)
    console.print("[green]head เข้า worker ได้แล้ว[/green]")


@cluster_app.command("doctor")
def cluster_doctor_cmd(
    head: str = typer.Argument(..., autocompletion=_complete_node),
    worker: str = typer.Argument(..., autocompletion=_complete_node),
    slug: Optional[str] = typer.Option(None, "--slug", help="ตรวจ bundle บน head ด้วย (cluster.env ตรงทะเบียนไหม)"),
) -> None:
    """ทำไมคู่นี้ยังใช้ stacked ไม่ได้ — ทีละข้อพร้อมคำสั่งแก้ · อ่านอย่างเดียว ไม่แตะอะไรบนเครื่อง"""
    from lmds.nodes import run
    from lmds.nodes.doctor import describe, diagnose_pair

    nodes, hosts, errors, _ = _live_cluster_groups({head, worker})
    report = diagnose_pair(head, worker, nodes=nodes, hosts=hosts, errors=errors,
                           runner=run, slug=slug or "")
    console.print(f"[bold]{head} ⇄ {worker}[/bold]")
    for finding in report["findings"]:
        mark = {"pass": "[green]✓[/green]", "warn": "[yellow]![/yellow]"}.get(finding["level"], "[red]✕[/red]")
        console.print(f"  {mark} {describe(finding, 'th')}")
        if finding.get("fix"):
            console.print(f"      [dim]แก้: {finding['fix']}[/dim]")
    if report["ok"]:
        console.print("[green]คู่นี้พร้อมสำหรับ stacked[/green]")
        # หมอตัวนี้ **อ่านอย่างเดียว** โดยตั้งใจ จึงมองไม่เห็นข้อเดียวที่ทำให้คู่ที่ "ผ่านทุกข้อ"
        # ยังช้าอยู่ดี: GPU clock latch ของ EC ซึ่งต้องใส่โหลดถึงจะเห็น (field notes §10) ·
        # ใน TP ทุก collective รอ rank ที่ช้าที่สุด เครื่องเดียวที่ latch จึงลากทั้งคู่
        console.print("[dim]ผ่านหมดแต่ยังช้า? ข้อที่หมอตัวนี้มองไม่เห็นคือคล็อก GPU ที่ถูก EC ล็อก "
                      "— ต้องใส่โหลดถึงจะเห็น: [bold]lmds burn --all[/bold][/dim]")
    else:
        console.print("[red]ยังไม่พร้อม — แก้ตามข้อที่ ✕ ก่อน[/red]")
        raise typer.Exit(code=1)


# ── lmds cluster inspect / plan / apply / remove-net — ตั้งค่าสาย ConnectX จาก hub ─────────
def _print_net_findings(findings: list[dict]) -> None:
    from lmds.nodes.doctor import describe

    for finding in findings:
        mark = {"pass": "[green]✓[/green]", "warn": "[yellow]![/yellow]"}.get(finding["level"], "[red]✕[/red]")
        console.print(f"  {mark} {describe(finding, 'th')}")
        if finding.get("fix"):
            console.print(f"      [dim]แก้: {finding['fix']}[/dim]")


def _print_ports(inspection: dict) -> None:
    table = Table(title="พอร์ต QSFP (ConnectX-7)")
    for column in ("เครื่อง", "พอร์ต", "สาย", "ความเร็ว", "interface", "IP ปัจจุบัน", "RDMA"):
        table.add_column(column)
    for name, info in inspection["nodes"].items():
        if not info["reachable"]:
            table.add_row(name, "—", f"[red]ต่อไม่ได้: {info['error']}[/red]", "", "", "", "")
            continue
        if not info["ports"]:
            table.add_row(name, "—", "[red]ไม่พบพอร์ต ConnectX[/red]", "", "", "", "")
        for port in info["ports"]:
            table.add_row(
                name, str(port["port"]),
                "[green]มี[/green]" if port.get("carrier") else "[dim]ไม่มี (NO-CARRIER)[/dim]",
                f"{port['speed_gbps']}G" if port.get("speed_gbps") else "—",
                port.get("configured") or " / ".join(port.get("ifaces") or []),
                f"{port['ip']}/{port['prefix']}" if port.get("ip") else "[dim]ยังไม่ตั้ง[/dim]",
                ", ".join(port.get("rdma_devices") or []) or "—",
            )
        if info.get("nvidia_sync"):
            table.add_row("", "", "[yellow]มีไฟล์ของ NVIDIA Sync[/yellow]", "", "", "", "")
    console.print(table)
    # ไฟล์ netplan ที่รวมพอร์ต QSFP กับ interface อื่นที่มี IP จริง (สายบริหาร) — apply จะหยุดก่อนแตะเครื่อง บอกตั้งแต่ตรงนี้
    for info in inspection["nodes"].values():
        for shared in info.get("netplan_shared") or []:
            console.print(f"  [yellow]![/yellow] {shared['text']}", highlight=False)


def _print_plan(plan: dict) -> None:
    if not plan.get("ok"):
        err_console.print(f"[red]วางแผนไม่ได้ — {plan.get('reason')}[/red]")
        return
    console.print(f"[bold]ผัง: {plan['topology']}[/bold] · วงเริ่มที่ {plan['base_subnet']} · "
                  f"ลำดับ {' → '.join(plan['order'])}")
    table = Table(title="ลิงก์")
    for column in ("ลิงก์", "วง", "ปลาย A", "ปลาย B"):
        table.add_column(column)
    for link in plan["links"]:
        ends = [f"{e['node']} p{e['port']} {e['iface']} {e['ip']}/{e['prefix']}"
                + ("" if e["changed"] else " (เดิม)") for e in link["ends"]]
        table.add_row(str(link["id"]), link["subnet"], ends[0], " · ".join(ends[1:]))
    console.print(table)
    for name, entry in plan["nodes"].items():
        console.print(f"[bold]{name}[/bold] → cluster_ip {entry['cluster_ip']} บน {entry['cluster_iface']}"
                      + ("" if entry["changed"] else " [dim](ไม่เปลี่ยน)[/dim]"))
    for warning in plan.get("warnings") or []:
        console.print(f"  [yellow]![/yellow] {warning}")


@cluster_app.command("inspect")
def cluster_inspect_cmd(
    nodes: list[str] = typer.Argument(..., help="เครื่อง 2–8 ตัว เรียงตามลำดับที่เสียบสาย (ตัวแรก = head) · เกิน 3 ต้องผ่าน switch"),
    topology: Optional[str] = typer.Option(None, "--topology", help="บังคับผัง: direct | ring | switch"),
) -> None:
    """ดูว่าพอร์ต QSFP ไหนมีสาย ตั้ง IP อะไรอยู่ และเสียบเป็นผังไหน — อ่านอย่างเดียว"""
    from lmds.nodes.doctor import diagnose_network
    from lmds.nodes.netplan import inspect_nodes

    _require_nodes(*nodes)
    reg, hosts, errors, _ = _live_cluster_groups(set(nodes))
    inspection = inspect_nodes(list(nodes), hosts, errors, topology or "")
    _print_ports(inspection)
    report = diagnose_network(list(nodes), nodes=reg, hosts=hosts, errors=errors, topology=topology or "")
    _print_net_findings(report["findings"])
    inferred = inspection["topology"]
    if inferred["topology"] == "unknown":
        err_console.print(f"[red]ผัง: ไม่รู้จัก — {inferred['reason']}[/red]")
        raise typer.Exit(code=1)
    console.print(f"[green]ผัง: {inferred['topology']}[/green] · ต่อไป: lmds cluster plan {' '.join(nodes)}")


@cluster_app.command("plan")
def cluster_plan_cmd(
    nodes: list[str] = typer.Argument(..., help="เครื่อง 2–8 ตัว เรียงตามลำดับที่เสียบสาย (ตัวแรก = head) · เกิน 3 ต้องผ่าน switch"),
    subnet: str = typer.Option("10.100.152.0/24", "--subnet", help="วงแรก — ลิงก์ถัดไปได้วงถัดไป (.153, .154)"),
    topology: Optional[str] = typer.Option(None, "--topology", help="บังคับผัง: direct | ring | switch"),
    as_json: bool = typer.Option(False, "--json", help="พิมพ์แผนเป็น JSON (ส่งต่อให้ apply/หน้าเว็บได้)"),
) -> None:
    """คำนวณ IP + netplan ต่อเครื่องจากสายที่เสียบอยู่ — ยังไม่แตะเครื่อง"""
    from lmds.nodes.netplan import NetplanError, build_plan

    _require_nodes(*nodes)
    reg, hosts, _errors, _ = _live_cluster_groups(set(nodes))
    try:
        plan = build_plan(list(nodes), hosts, base_subnet=subnet, topology=topology or "", nodes=reg)
    except NetplanError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    if as_json:
        console.print_json(json.dumps(plan, ensure_ascii=False))
    else:
        _print_plan(plan)
        for name, entry in plan.get("nodes", {}).items():
            console.print(f"[dim]── {name}: {'/etc/netplan/99-lmds-cluster.yaml'} ──[/dim]")
            console.print(entry["netplan"].rstrip(), highlight=False, markup=False)
    if not plan.get("ok"):
        raise typer.Exit(code=1)


@cluster_app.command("apply")
def cluster_apply_cmd(
    nodes: list[str] = typer.Argument(..., help="เครื่อง 2–8 ตัว เรียงตามลำดับที่เสียบสาย (ตัวแรก = head) · เกิน 3 ต้องผ่าน switch"),
    subnet: str = typer.Option("10.100.152.0/24", "--subnet", help="วงแรก — ลิงก์ถัดไปได้วงถัดไป"),
    topology: Optional[str] = typer.Option(None, "--topology", help="บังคับผัง: direct | ring | switch"),
    yes: bool = typer.Option(False, "--yes", "-y", help="ไม่ถามยืนยันแผน (ยังถามรหัส sudo)"),
    pair: bool = typer.Option(True, "--pair/--no-pair", help="ตั้งกุญแจ head→worker หลัง IP ขึ้น"),
    speed_test: bool = typer.Option(True, "--speed-test/--no-speed-test", help="วัดด้วย iperf3 ถ้ามีทั้งสองฝั่ง"),
) -> None:
    """เขียน /etc/netplan/99-lmds-cluster.yaml บนทุกเครื่องตามแผน แล้วยืนยันด้วย ping + กุญแจ head→worker

    ถามรหัส sudo ทีละเครื่อง (ไม่เก็บ ไม่โผล่ใน argv) · ล้มระหว่างทาง = ถอยกลับไปไฟล์เดิมของเครื่องนั้น
    """
    import getpass

    from lmds.nodes import run
    from lmds.nodes.netplan import NetplanError, apply_plan, build_plan

    _require_nodes(*nodes)
    reg, hosts, _errors, _ = _live_cluster_groups(set(nodes))
    try:
        plan = build_plan(list(nodes), hosts, base_subnet=subnet, topology=topology or "", nodes=reg)
    except NetplanError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    _print_plan(plan)
    if not plan.get("ok"):
        raise typer.Exit(code=1)
    if not yes and not typer.confirm("เขียน netplan ตามแผนนี้ลงทุกเครื่อง?", default=False):
        raise typer.Exit(code=1)
    passwords = {}
    for name in plan["order"]:
        passwords[name] = getpass.getpass(
            f"รหัส sudo ของ {name} ({reg[name].user}) — เว้นว่างถ้าเครื่องนั้น sudo ไม่ถามรหัส: ")

    def show(step: dict) -> None:
        mark = {"pass": "[green]✓[/green]", "warn": "[yellow]![/yellow]"}.get(step["level"], "[red]✕[/red]")
        console.print(f"  {mark} [{step['node'] or 'hub'}] {step['step']}"
                      + (f" — {step['detail']}" if step.get("detail") else ""))

    result = apply_plan(plan, passwords, nodes=reg, runner=run, progress=show, pair=pair, speed_test=speed_test)
    passwords.clear()
    if result["ok"]:
        console.print("[green]คลัสเตอร์พร้อม — IP ขึ้นครบ ping ถึงกัน กุญแจ head→worker ใช้ได้[/green]")
        console.print(f"[dim]ต่อไป: lmds cluster doctor {plan['order'][0]} {plan['order'][1]}[/dim]")
    elif result["applied"]:
        err_console.print("[yellow]IP ขึ้นครบแล้ว แต่ ping/กุญแจยังไม่ผ่านทุกข้อ — ดูบรรทัด ✕ ข้างบน[/yellow]")
        raise typer.Exit(code=1)
    else:
        err_console.print("[red]ตั้งค่าไม่สำเร็จ — เครื่องที่ล้มถูกถอยกลับไปไฟล์เดิมแล้ว (ถ้าถอยได้)[/red]")
        raise typer.Exit(code=1)


@cluster_app.command("remove-net")
def cluster_remove_net_cmd(
    node: str = typer.Argument(..., autocompletion=_complete_node),
) -> None:
    """ถอนไฟล์ netplan ของ LMDS บนเครื่องนั้น (ย้ายไป /root/netplan-disabled แบบ NVIDIA) และล้าง cluster_ip ในทะเบียน"""
    import getpass

    from lmds.nodes import run
    from lmds.nodes.netplan import remove_net

    (target,) = _require_nodes(node)
    password = getpass.getpass(f"รหัส sudo ของ {node} ({target.user}) — เว้นว่างถ้าเครื่องนั้น sudo ไม่ถามรหัส: ")
    result = remove_net(target, password, runner=run)
    password = ""
    for step in result["steps"]:
        mark = "[green]✓[/green]" if step["ok"] else "[red]✕[/red]"
        console.print(f"  {mark} {step['step']}" + (f" — {step['detail']}" if step.get("detail") else ""))
    if not result["ok"]:
        raise typer.Exit(code=1)
    console.print("[green]ถอนแล้ว[/green]" if result.get("removed") else "[dim]ไม่มีไฟล์ของ LMDS อยู่แล้ว[/dim]")


@node_app.command("clone")
def node_clone(
    slug: str = typer.Argument(..., help="ชื่อ bundle ที่จะทำสำเนา", autocompletion=_complete_slug),
    source: str = typer.Option(..., "--from", "-f", metavar="NODE",
                               help="เครื่องที่มีโมเดลอยู่แล้ว", autocompletion=_complete_node),
    target: str = typer.Option(..., "--to", "-t", metavar="NODE",
                               help="เครื่องที่อยากได้สำเนา", autocompletion=_complete_node),
    verify: bool = typer.Option(True, "--verify/--no-verify",
                                help="ตรวจ SHA-256 ที่ปลายทางหลังคัดลอกเสร็จ"),
    start: bool = typer.Option(False, "--start", help="สั่ง start ต่อทันทีถ้าตรวจผ่าน"),
    dry_run: bool = typer.Option(False, "--dry-run", help="ดูว่าจะคัดลอกอะไรบ้างโดยไม่แตะของจริง"),
    yes: bool = typer.Option(False, "--yes", "-y", help="ข้ามการถามยืนยัน"),
) -> None:
    """ทำสำเนาโมเดลจากเครื่องที่รันได้แล้ว ไปเครื่องอื่น — ไม่ต้องโหลดจาก Hugging Face ใหม่

    ใช้ตอนอยากได้ตัวสำรอง/กระจายโหลดหลายเครื่องในไซต์เดียวกัน · ไฟล์วิ่ง **ตรง**
    จากต้นทางไปปลายทางบนสายเร็วที่สุดที่ทั้งคู่มี ไม่ผ่าน hub และไม่ผ่านอินเทอร์เน็ต
    """
    from lmds.fleet.clone import (
        CloneError, build_rsync_command, check_target_space, inspect_source, make_marker,
        plan_clone, revoke_temp_key, _install_temp_key,
    )
    from lmds.nodes import NodeError, find, stream

    try:
        plan = inspect_source(plan_clone(slug, source, target))
    except CloneError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None

    gb = plan.total_bytes / (1024 ** 3)
    table = Table(title=f"clone {slug}: {source} → {target}")
    table.add_column("ไฟล์")
    table.add_column("ขนาด", justify="right")
    for name, size in sorted(plan.files, key=lambda f: -f[1])[:10]:
        table.add_row(name, f"{size / 1024 ** 3:.2f} GB")
    if len(plan.files) > 10:
        table.add_row(f"… อีก {len(plan.files) - 10} ไฟล์", "")
    console.print(table)
    console.print(f"[dim]รวม {gb:.1f} GB · เส้นทาง "
                  f"{plan.source_addr} → {plan.target_addr} "
                  f"({'สายคลัสเตอร์' if plan.link == 'cluster' else 'เส้นปกติ'})[/dim]")
    if not plan.same_site:
        console.print("[yellow]สองเครื่องนี้ไม่ได้อยู่ไซต์เดียวกัน — ข้อมูลอาจวิ่งข้ามเน็ตนอก[/yellow]")

    try:
        need, free = check_target_space(plan)
        console.print(f"[dim]เนื้อที่ปลายทาง: ว่าง {free / 1024 ** 3:.1f} GB · ต้องใช้ {need / 1024 ** 3:.1f} GB[/dim]")
    except CloneError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None

    if dry_run:
        console.print("[dim]--dry-run: ยังไม่แตะเครื่องปลายทาง[/dim]")
        raise typer.Exit(code=0)
    if not yes and not typer.confirm(f"คัดลอก {gb:.1f} GB ไป {target} เลยไหม", default=True):
        raise typer.Exit(code=1)

    # กุญแจชั่วคราวสำหรับงานนี้ครั้งเดียว — hub ไม่เคยส่ง key ของตัวเองให้ node
    marker = make_marker()
    target_node = find(target)
    source_node = find(source)
    key_dir = tempfile.mkdtemp(prefix="lmds-clone-")
    key_file = os.path.join(key_dir, "id")
    try:
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", marker,
                        "-f", key_file], check=True)
        private = pathlib.Path(key_file).read_text(encoding="utf-8")
        public = pathlib.Path(key_file + ".pub").read_text(encoding="utf-8")
    except (OSError, subprocess.CalledProcessError) as exc:
        err_console.print(f"[red]สร้างกุญแจชั่วคราวไม่ได้: {exc}[/red]")
        raise typer.Exit(code=1) from None
    finally:
        # อยู่บนดิสก์ของ hub แค่ช่วงที่อ่านเข้าหน่วยความจำ ไม่นานกว่านั้น
        shutil.rmtree(key_dir, ignore_errors=True)

    code = 1
    installed = False
    try:
        _install_temp_key(target_node, public, marker)
        installed = True
        console.print(f"[dim]ฝากกุญแจชั่วคราวไว้ที่ {target} ({marker})[/dim]")
        proc = stream(source_node, build_rsync_command(plan, target_node.user),
                      stdin_text=private)
        assert proc.stdout is not None
        for raw in iter(proc.stdout.readline, b""):
            print(raw.decode("utf-8", "replace"), end="", flush=True)
        code = proc.wait()
    except (CloneError, NodeError) as exc:
        err_console.print(f"[red]{exc}[/red]")
    finally:
        # ถอนกุญแจเสมอ แม้ copy จะล้มกลางคัน — กุญแจชั่วคราวที่ค้างคือประตูที่เปิดทิ้งไว้
        if installed and not revoke_temp_key(target_node, marker):
            err_console.print(
                f"[yellow]ถอนกุญแจชั่วคราวออกจาก {target} ไม่สำเร็จ — "
                f"ลบบรรทัดที่มี {marker} ใน ~/.ssh/authorized_keys ของเครื่องนั้นเองด้วย[/yellow]")
        elif installed:
            console.print(f"[dim]ถอนกุญแจชั่วคราวออกจาก {target} แล้ว[/dim]")

    if code != 0:
        err_console.print(f"[red]คัดลอกไม่สำเร็จ (exit {code})[/red]")
        raise typer.Exit(code=code)

    console.print(f"[green]คัดลอก {gb:.1f} GB ไป {target} แล้ว[/green]")
    if verify:
        console.print(f"[dim]ตรวจ SHA-256 ที่ {target} …[/dim]")
        node_ctl(target, slug, ["verify-files"])
    if start:
        node_ctl(target, slug, ["start"])


# flag ของคำสั่งปลายทางต้องผ่านไปทั้งดุ้น — ไม่งั้น `node run x logs y -n 100`
# จะโดน typer กินไปเป็น option ของ node run เอง

def _run_detached(node, command: str, log_name: str, timeout: int = 7200, poll: int = 15) -> int:
    """รันคำสั่งยาว ๆ บน node แบบ *ไม่ผูกกับ SSH session* แล้วคอยอ่าน log จนจบ

    เดิม push --download / node ctl download รันผ่าน `run()` ตรง ๆ — controller บน node เป็น
    ลูกของ session SSH · พอ session หลุด (เน็ตสะดุด, hub ปิดเทอร์มินัล, timeout) controller
    ตายแต่ container ที่มันสั่งไว้ยังอยู่ **โดยไม่มีใครเฝ้า** · watchdog กันค้าง (Xet) อยู่ใน
    controller จึงตายไปด้วย · เคสจริง spark-worker 2026-09-03: container โหลด scottgl ค้างที่
    "Fetching 33 files 0%" rx 0 MB/s อยู่ 90 นาทีหลัง session หลุด ส่วน hub ก็ค้างที่
    "โหลด weight บน spark-worker…" ตลอด

    ตอนนี้: setsid+nohup บน node → เขียน log + บรรทัด __RC=<code> ตอนจบ → hub อ่าน log
    เป็นช่วง ๆ · session หลุดกลางทางก็สั่ง `lmds node ctl <n> <slug> download` ซ้ำได้ มันจะ
    เห็นว่ายังรันอยู่หรือจบแล้วจากไฟล์เดียวกัน
    """
    import time

    from lmds.nodes import run

    log = f"~/.lmds/run/{log_name}.detached.log"
    launch = (
        f"mkdir -p ~/.lmds/run && rm -f {log} && "
        f"(setsid nohup bash -lc {shlex.quote(command + '; echo __RC=$? >> ' + log)} "
        f"> {log} 2>&1 < /dev/null &) ; sleep 1; echo started"
    )
    started = run(node, launch, timeout=60)
    if not started.ok:
        err_console.print(started.stderr.rstrip()[:400])
        return started.exit_code or 1
    shown = 0
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(poll)
        probe = run(node, f"cat {log} 2>/dev/null", timeout=60)
        # ssh สะดุดหนึ่งรอบ (probe ล้ม / stdout ว่าง) ไม่ใช่ "log ถูกล้าง" — เดิม shown ถูกรีเซ็ตเป็น 0
        # แล้วรอบถัดไปพิมพ์ log ทั้งก้อนซ้ำตั้งแต่บรรทัดแรก (รีวิว 2026-09-04)
        if not probe.ok:
            continue
        text = probe.stdout or ""
        if len(text) < shown:
            continue
        # พิมพ์เฉพาะส่วนใหม่ — ผู้ใช้เห็นความคืบหน้าเหมือนรันสด
        fresh = text[shown:]
        rc_at = fresh.find("__RC=")
        if rc_at != -1:
            print(fresh[:rc_at], end="")
            return int(fresh[rc_at + 5:].strip().splitlines()[0] or 1)
        print(fresh, end="", flush=True)
        shown = len(text)
    err_console.print(f"[yellow]เกิน {timeout}s — งานยังรันอยู่บน node · ดูต่อ: lmds node run {node.name} logs[/yellow]")
    return 124

@node_app.command("push")
def node_push(
    name: str = typer.Argument(..., help="ชื่อเครื่องปลายทาง", autocompletion=_complete_node),
    slug: str = typer.Argument(..., help="ชื่อ bundle ในเครื่องนี้", autocompletion=_complete_slug),
    start: bool = typer.Option(False, "--start", help="สั่ง start ต่อทันทีหลังส่งถึง"),
    download: bool = typer.Option(False, "--download", help="สั่งโหลด weight ต่อทันที (ใช้เวลานาน)"),
) -> None:
    """ส่ง bundle ที่สร้างไว้ในเครื่องนี้ไปติดตั้งบนเครื่องอื่น

    ใช้ตอนที่เครื่องที่คุณนั่งอยู่ไม่ใช่เครื่องที่จะรันโมเดล (เช่น controller ที่ไม่มี GPU)
    — สร้าง bundle ที่นี่ ตรวจแผนที่นี่ แล้วส่ง **ตัวเดียวกันนั้น** ไปรันที่เครื่องเป้าหมาย

    ต่างจาก `lmds node run <name> deploy ...` ตรงที่อันนั้นสั่งให้เครื่องปลายทาง**วางแผนใหม่เอง**
    ซึ่งอาจได้คนละค่ากับที่คุณเพิ่งอนุมัติไป
    """
    from lmds.fleet import bundle_roots
    from lmds.nodes import NodeError, find, push_file, run

    node = find(name)
    if node is None:
        err_console.print(f"[red]ไม่รู้จักเครื่อง '{name}'[/red] — ดู: lmds node list")
        raise typer.Exit(code=1)

    zips = [root / f"{slug}.zip" for root in bundle_roots()]
    archive = next((z for z in zips if z.is_file()), None)
    # zip ถูกสร้างตอน generate — ค่าที่ `lmds set` เขียนทีหลัง (bundle.env / bundle.args)
    # ไม่เคยไปถึงเครื่องปลายทาง · เคสจริง 2026-09-03: ตั้ง --engine-env ให้ Coder-Next แล้ว push
    # ไป spark-head container ขึ้นมาโดยไม่มี env สักตัว และ bundle.args ของ Sehyo ไม่ถึง
    # spark-worker ทั้งที่ hub บอกว่าบันทึกแล้ว · แพ็กใหม่จากโฟลเดอร์ทุกครั้งก่อนส่ง
    if archive is not None and archive.with_suffix("").is_dir():
        from lmds.packager.bundle import make_zip
        archive = make_zip(archive.with_suffix(""))
    if archive is None:
        err_console.print(f"[red]ไม่พบ {slug}.zip ในเครื่องนี้[/red] — ดูรายชื่อ: lmds list")
        err_console.print(f"[dim]ที่ค้นหา: {', '.join(str(z) for z in zips)}[/dim]")
        raise typer.Exit(code=1)

    size_mb = archive.stat().st_size / 1024**2
    console.print(f"ส่ง [bold]{archive.name}[/bold] ({size_mb:.1f} MB) → {name}…")
    try:
        result = push_file(node, str(archive), f"/tmp/{slug}.zip")
        if not result.ok:
            err_console.print(f"[red]ส่งไฟล์ไม่สำเร็จ[/red] {result.stderr.strip()[:300]}")
            raise typer.Exit(code=1)
        # แตกไฟล์ลง ~/bundles บนเครื่องนั้น แล้วลบ zip ชั่วคราวทิ้ง
        unpack = (
            f"mkdir -p ~/bundles && cd ~/bundles && "
            f"unzip -oq /tmp/{shlex.quote(slug)}.zip && rm -f /tmp/{shlex.quote(slug)}.zip && "
            f"chmod +x ~/bundles/{shlex.quote(slug)}/*.sh 2>/dev/null; "
            f"ls -d ~/bundles/{shlex.quote(slug)}"
        )
        unpacked = run(node, unpack, timeout=300)
        if not unpacked.ok:
            err_console.print(f"[red]แตกไฟล์บน {name} ไม่สำเร็จ[/red] {unpacked.stderr.strip()[:300]}")
            raise typer.Exit(code=1)
        console.print(f"[green]ติดตั้งแล้วที่[/green] {unpacked.stdout.strip()}")

        # stacked: bundle ที่ไปถึง head ยังไม่รู้ IP ของคู่ตัวเอง (start จะถาม IP ซึ่งไม่มีใครตอบ
        # ใน session ที่ไม่มี tty) · head ไม่มีกุญแจไป worker · และ download ที่ head อย่างเดียว
        # ไม่ทำให้ worker มี weight — เดิม `push --download --start` จบด้วย "สำเร็จ" ที่ head แล้ว
        # ตายที่ worker ทุกครั้ง
        download_cmd = f"lmds repair {shlex.quote(slug)}"
        local_bundle = archive.with_suffix("")
        if local_bundle.is_dir() and any(local_bundle.glob("*-stacked.sh")):
            if not _prepare_stacked_push(node, slug, local_bundle) and (download or start):
                raise typer.Exit(code=1)
            controller = (
                f"dir=\"$(ls -d ~/bundles/{shlex.quote(slug)} 2>/dev/null | head -1)\" && cd \"$dir\" && "
                f"ctl=\"$(ls ./*-stacked.sh 2>/dev/null | head -1)\""
            )
            download_cmd = f"{download_cmd} && {controller} && \"$ctl\" sync-worker && \"$ctl\" verify-worker"

        for flag, command, note in ((download, download_cmd, "โหลด weight"),
                                    (start, f"lmds start {shlex.quote(slug)}", "สั่งรัน")):
            if not flag:
                continue
            console.print(f"{note} บน {name}… (รันแยกจาก session นี้ — หลุดกลางทางงานยังเดินต่อ)")
            rc = _run_detached(node, command, f"{slug}.{command.split()[1]}")
            if rc != 0:
                raise typer.Exit(code=rc)
    except NodeError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None

    console.print(f"\n[dim]ต่อจากนี้สั่งจากที่นี่ได้เลย: "
                  f"[bold]lmds node run {name} doctor {slug}[/bold] · "
                  f"[bold]lmds node run {name} start {slug}[/bold][/dim]")


def _prepare_stacked_push(head, slug: str, local_bundle) -> bool:
    """หลัง push bundle stacked ถึง head: เขียน cluster.env ตามกลุ่มจริง + กุญแจ head→worker

    คืน False เมื่อทำไม่ครบ (พิมพ์เหตุผลแล้ว) — ผู้เรียกตัดสินว่าจะไปต่อไหม
    """
    from lmds.fleet.cluster_env import ClusterEnvError, write_cluster_env
    from lmds.nodes import find
    from lmds.nodes.stacked import StackedError, bundle_node_count, select_members

    nnodes = bundle_node_count(local_bundle)
    console.print(f"bundle นี้เป็น stacked {nnodes} เครื่อง — หา worker ของ {head.name} จากทะเบียน…")
    _, _, _, groups = _live_cluster_groups()
    try:
        trimmed = select_members(groups, head.name, nnodes=nnodes)
        result = write_cluster_env(slug, [trimmed], head.name, None, head.name)
    except (StackedError, ClusterEnvError) as exc:
        err_console.print(f"[red]เขียน cluster.env ไม่ได้: {exc}[/red]")
        err_console.print("[dim]ดูเหตุผลทีละข้อ: lmds cluster doctor <head> <worker>[/dim]")
        return False
    workers = [find(m["name"]) for m in trimmed["members"][1:]]
    console.print(f"[green]เขียน {result.target}[/green] [dim]head {result.head_ip} · worker "
                  f"{' '.join(result.worker_ips)} · {result.nnodes} เครื่อง[/dim]")
    return _pair_cluster_ssh(head, [w for w in workers if w is not None])


@node_app.command("setup")
def node_setup(
    name: str = typer.Argument("", autocompletion=_complete_node,
                               help="ชื่อเครื่อง (เว้นว่างคู่กับ --all = ทุกเครื่อง)"),
    all_nodes: bool = typer.Option(False, "--all", help="ทำกับทุกเครื่องในทะเบียน"),
    with_prereq: bool = typer.Option(False, "--with-prereq",
                                     help="ติดตั้ง Docker / NVIDIA toolkit ด้วย (ใช้เวลานาน)"),
) -> None:
    """ตั้งค่าที่ต้องใช้สิทธิ์ root บนเครื่องปลายทาง — ถามรหัสผ่านตอนนี้ ใช้ครั้งเดียว

    ขั้นพวกนี้ทำผ่าน SSH ตามปกติไม่ได้เพราะ sudo ไม่มี tty ให้กรอกรหัส เดิมจึงได้แค่
    พิมพ์คำสั่งให้ไป ssh ทำเอง ซึ่งขัดกับเหตุผลที่มี hub ตั้งแต่แรก

    **รหัสผ่านไม่ถูกเก็บ** — ส่งทาง stdin ของ ssh ใช้ครั้งเดียวแล้วหายไปกับ process
    ไม่เขียนลงดิสก์ ไม่อยู่ใน argv และทะเบียน node ไม่มีฟิลด์ให้เก็บ
    """
    from lmds.nodes import NodeError, find, load, run_privileged

    targets = load() if all_nodes else ([find(name)] if name else [])
    targets = [n for n in targets if n is not None]
    if not targets:
        err_console.print("[red]ต้องระบุชื่อเครื่อง[/red] หรือใช้ --all")
        raise typer.Exit(code=1)

    console.print(f"ตั้งค่าที่ต้องใช้ root บน {len(targets)} เครื่อง — "
                  "[dim]รหัสผ่านใช้ครั้งเดียว ไม่ถูกเก็บที่ไหน[/dim]")
    password = typer.prompt("รหัสผ่าน sudo ของ user บนเครื่องนั้น", hide_input=True)

    failed = []
    for node in targets:
        console.print(f"\n[bold]{node.name}[/bold]")
        try:
            outcomes = run_privileged(node, password, with_prereq=with_prereq)
        except NodeError as exc:
            failed.append(node.name)
            err_console.print(f"  [red]{exc}[/red]")
            continue
        for outcome in outcomes:
            if outcome.get("skipped"):
                console.print(f"  [dim]• {outcome['step']} — เรียบร้อยอยู่แล้ว[/dim]")
            elif outcome["ok"]:
                console.print(f"  [green]✓[/green] {outcome['step']}")
            else:
                failed.append(node.name)
                err_console.print(f"  [red]✕[/red] {outcome['step']} — {outcome['detail']}")

    if failed:
        err_console.print(f"\n[red]ไม่สำเร็จ:[/red] {', '.join(sorted(set(failed)))}")
        err_console.print("[dim]รหัสผ่านผิด หรือ user นั้นไม่อยู่ในกลุ่ม sudo[/dim]")
        raise typer.Exit(code=1)
    console.print("\n[green]ตั้งค่าครบทุกเครื่องแล้ว[/green]")


@node_app.command("rename-host")
def node_rename_host(
    name: str = typer.Argument(..., autocompletion=_complete_node),
    hostname: str = typer.Argument(..., help="hostname ใหม่ของ OS — a-z 0-9 '-' ไม่เกิน 63 ตัว"),
    yes: bool = typer.Option(False, "--yes", "-y", help="ไม่ถามยืนยัน (ยังถามรหัส sudo)"),
) -> None:
    """เปลี่ยน hostname ของ OS บนเครื่องนั้น (hostnamectl + /etc/hosts) — ถามรหัส sudo ตอนนี้

    เปลี่ยน **ชื่อของตัวเครื่อง** ไม่ใช่ชื่อในทะเบียน: ชื่อในทะเบียนคือป้ายที่ทุกคำสั่งและทุกปุ่มใช้เรียก
    เครื่องนี้ (`lmds node run <ชื่อ>`, ลำดับการ์ด, สมาชิกกลุ่ม stacked) จึงเปลี่ยนที่นี่ไม่ได้โดยตั้งใจ
    เหมือน host/user/port — ดู `lmds node set --help`

    ต้องสำรวจทั้งฟลีตก่อนเพราะต้องรู้ว่า hostname ไหนถูกใช้ไปแล้วบ้าง — การกันชื่อซ้ำคือเหตุผล
    ทั้งหมดของคำสั่งนี้ · ล้มกลางคัน = ถอยกลับให้เอง (สำเนาเดิมอยู่ที่ /root/lmds-hostname บนเครื่อง)
    """
    import getpass
    import platform

    from lmds.nodes import NodeError, probe, run
    from lmds.nodes.hostname import (
        HostnameError, blockers as hostname_blockers, read_hostname, rename_host, validate,
    )
    from lmds.nodes.netplan import sudo_needs_password

    (target,) = _require_nodes(name)
    try:
        wanted = validate(hostname)
    except HostnameError as exc:
        err_console.print(f"[red]ชื่อใช้ไม่ได้:[/red] {exc}")
        raise typer.Exit(code=1) from None

    console.print(f"สำรวจทั้งฟลีตเพื่อดูว่า '{wanted}' ซ้ำกับเครื่องไหนไหม — [dim]ใช้เวลาสักครู่[/dim]")
    nodes, hosts, _errors, _groups = _live_cluster_groups()
    # `_live_cluster_groups` เก็บแต่ `host` — ต้องการรายการโมเดลของเครื่องนี้ด้วยเพื่อดูว่ามี stacked
    # รันอยู่ไหม · ต่อไม่ติดก็ไม่ต้องล้มตรงนี้ rename_host ต่อเองอีกทีแล้วล้มพร้อมเหตุผลที่ตรงกว่า
    try:
        models = probe(target).get("models") or []
    except NodeError:
        models = []

    # อ่านชื่อจริงจากเครื่อง **ก่อน** ถามอะไรทั้งนั้น
    #
    # เดิมถามรหัส sudo ก่อนแล้วค่อยให้ `rename_host` ไปเจอเองว่าไม่ต้องทำอะไร — ผลคือ
    # ตั้งชื่อเดิมทับตัวเองก็ยังถูกถามรหัส (เจอจริง 2026-09-21 บน spark-head) และที่แย่กว่า
    # คือ **เครื่องที่จะถูกปฏิเสธอยู่แล้วก็ถูกถามรหัสก่อน** · หน้าเว็บไม่เจอเพราะมันเรียก
    # `preflight()` ก่อนโชว์ฟอร์ม — ทาง CLI เท่านั้นที่ข้ามขั้นนั้นไป
    #
    # ไม่ใช้ `preflight()` ตรงนี้เพราะมันอ่านชื่อจากแคชของ hub ซึ่งเร็วแต่เก่าได้ ·
    # การตัดสินว่า "ไม่ต้องทำอะไรแล้ว" จากแคชคือการเชื่อของที่อาจไม่จริง
    _raw, current = read_hostname(target, runner=run)
    if not current:
        err_console.print(f"[red]อ่าน hostname ปัจจุบันของ {name} ไม่ได้[/red] — ต่อเครื่องไม่ติดหรือ ssh ล้ม")
        raise typer.Exit(code=1)
    if current == wanted:
        console.print(f"[green]✓[/green] {name} ชื่อ '{current}' อยู่แล้ว — ไม่มีอะไรต้องเปลี่ยน")
        raise typer.Exit(code=0)

    stuck = hostname_blockers(target, current, wanted, nodes=nodes, hosts=hosts,
                              models=models, hub_hostname=platform.node())
    if stuck:
        err_console.print(f"[red]เปลี่ยนชื่อ {name} ไม่ได้:[/red]")
        for item in stuck:
            err_console.print(f"  · {item['text']}")
        err_console.print("[dim]ยังไม่ได้แตะอะไรบนเครื่องนั้นเลย[/dim]")
        raise typer.Exit(code=1)

    if not yes and not typer.confirm(
            f"เปลี่ยน hostname ของ {name} จาก '{current}' เป็น '{wanted}'?", default=False):
        raise typer.Exit(code=1)
    # ไม่ถามรหัสเลยเมื่อเครื่องนั้น NOPASSWD — เหมือน `lmds cluster apply` ที่รับค่าว่างได้
    password = ""
    if sudo_needs_password(target, runner=run) is not False:
        password = getpass.getpass(
            f"รหัส sudo ของ {name} ({target.user}) — เว้นว่างถ้าเครื่องนั้น sudo ไม่ถามรหัส: ")

    def show(step: dict) -> None:
        mark = {"pass": "[green]✓[/green]", "warn": "[yellow]![/yellow]"}.get(step["level"], "[red]✕[/red]")
        console.print(f"  {mark} {step['step']}" + (f" — {step['detail']}" if step.get("detail") else ""))

    try:
        result = rename_host(target, wanted, password, nodes=nodes, hosts=hosts, models=models,
                             hub_hostname=platform.node(), runner=run, progress=show)
    except HostnameError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    except NodeError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    finally:
        password = ""   # noqa: F841 — เคลียร์ทันที ไม่ให้ค้างในเฟรม

    for warning in result["warnings"]:
        console.print(f"[yellow]![/yellow] {warning}")
    if result["ok"] and result["changed"]:
        console.print(f"[green]{name} ชื่อ '{result['new']}' แล้ว[/green] "
                      f"[dim](ชื่อในทะเบียนยังเป็น '{name}' เหมือนเดิม)[/dim]")
        return
    if result["ok"]:
        console.print(f"[dim]{name} ชื่อ '{result['new']}' อยู่แล้ว — ไม่ได้แตะอะไร[/dim]")
        return
    if result["rolled_back"]:
        err_console.print(f"[yellow]ถอยกลับแล้ว — {name} ยังชื่อ '{result['old']}' เหมือนเดิม[/yellow]")
    else:
        err_console.print("[red]ไม่สำเร็จ[/red] — อ่านบรรทัดข้างบนก่อนลองใหม่")
    raise typer.Exit(code=1)


@node_app.command(
    "run",
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
def node_run(
    name: str = typer.Argument(..., autocompletion=_complete_node),
    command: list[str] = typer.Argument(..., help="คำสั่ง lmds ที่จะรันบนเครื่องนั้น เช่น: ps"),
) -> None:
    """รันคำสั่ง lmds บนเครื่องปลายทาง เช่น `lmds node run spark1 doctor my-model`"""
    from lmds.nodes import NodeError, find, run

    node = find(name)
    if node is None:
        err_console.print(f"[red]ไม่รู้จักเครื่อง '{name}'[/red] — ดู: lmds node list")
        raise typer.Exit(code=1)
    # quote ทุก argument — เดิม join ด้วยช่องว่างเฉย ๆ แล้ว shell ปลายทางแตกคำใหม่:
    # `lmds node run X set s --extra-args "--kv-cache-dtype fp8 --max-num-batched-tokens 8192"`
    # กลายเป็น 4 argument แยกกัน แล้ว typer ตอบ "No such option: --max-num-batched-tokens"
    # (เจอจริง RTX4000 2026-09-03) · node ctl ทำถูกอยู่แล้ว — ใช้กติกาเดียวกัน
    try:
        result = run(node, "lmds " + " ".join(shlex.quote(c) for c in command), timeout=900)
    except NodeError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        err_console.print(result.stderr.rstrip())
    raise typer.Exit(code=result.exit_code)



def _same_commit(a: str, b: str) -> bool:
    """hash ย่อสองตัวชี้ commit เดียวกันไหม — เทียบแบบ prefix ไม่ใช่เท่ากันเป๊ะ

    git เลือกความยาว hash ย่อเองตามจำนวน object ของแต่ละเครื่อง: spark-head รายงาน `0ad1a59e`
    ส่วน hub ได้ `0ad1a59` (2026-09-04) · เทียบเท่ากันเป๊ะ = เครื่องที่เพิ่งอัปเดตสำเร็จถูกป้ายว่า
    "ยังไม่ตรง hub" ตลอดกาล · หน้าเว็บมี sameCommit อยู่แล้ว — CLI ต้องใช้กติกาเดียวกัน
    สั้นกว่า 7 ตัวไม่ฟันธง (ชนกันได้ง่ายเกิน)
    """
    a, b = (a or "").strip().lower(), (b or "").strip().lower()
    n = min(len(a), len(b))
    return n >= 7 and a[:n] == b[:n]


def _hub_commit_note(commit: str, hub_commit: str) -> str:
    """ท้ายป้าย version ของ node: ตรง hub หรือยัง — ว่างเมื่อฝั่งใดฝั่งหนึ่งไม่รู้ commit"""
    if not commit or not hub_commit:
        return ""
    if _same_commit(commit, hub_commit):
        return " · [green]ตรง hub[/green]"
    return f" · [yellow]ยังไม่ตรง hub (hub: {hub_commit})[/yellow]"


def _version_label(version: str, commit: str = "") -> str:
    """'0.5.0 (f9181ab)' — เลข version อย่างเดียวบอกไม่ได้ว่า node ตามหลัง hub หรือยัง

    เคสจริง 2026-09-03: ทุก node โชว์ 0.5.0 เท่ากันหมดทั้งที่ 13 เครื่องอยู่ af01a1e และ hub
    อยู่ f9181ab (ต่างกัน 6 คอมมิตที่แก้บั๊ก restart/bundle.env) — ต้องไล่ `lmds node run
    <n> version` ทีละเครื่องถึงรู้ · host_payload ส่ง lmds_commit มาตลอด แค่ไม่มีใครแสดง
    """
    version = version or ""
    return f"{version} ({commit})" if version and commit else version

@app.command()
def version() -> None:
    """แสดงเวอร์ชันโปรแกรมและมาตรฐาน template"""
    from .banner import CREDIT

    from lmds.inventory import source_commit

    # เลข version ไม่ขยับทุกคอมมิต — ถามว่า "ฟลีตเท่ากันหรือยัง" ต้องดู commit
    commit = source_commit()
    console.print(f"lmds {lmds.__version__}" + (f"  ({commit})" if commit else ""))
    console.print(f"template standard: {lmds.TEMPLATE_STANDARD}")
    console.print(f"[dim]{CREDIT}[/dim]")


@app.command("set")
def set_defaults(
    slug: str = typer.Argument(..., help="ชื่อ bundle", autocompletion=_complete_slug),
    port: Optional[int] = typer.Option(None, "--port", help="พอร์ตที่จะเสิร์ฟ"),
    context: Optional[int] = typer.Option(None, "--context", help="context (tokens)"),
    slots: Optional[int] = typer.Option(None, "--slots", help="จำนวน request พร้อมกัน"),
    bind: Optional[str] = typer.Option(None, "--bind", help="ที่อยู่ที่ผูก (0.0.0.0 / 127.0.0.1)"),
    gpu_util: Optional[float] = typer.Option(None, "--gpu-util", help="สัดส่วนหน่วยความจำของ vLLM (0.3–0.98)"),
    model_id: Optional[str] = typer.Option(None, "--model-id", help="ชื่อที่ API เสิร์ฟออกไป"),
    image: Optional[str] = typer.Option(None, "--image", help="image ที่จะใช้แทนของ bundle"),
    engine_env: Optional[str] = typer.Option(
        None, "--engine-env",
        help='env ของ engine เอง เช่น "VLLM_NVFP4_GEMM_BACKEND=marlin" (หลายตัวคั่นด้วยช่องว่าง)'),
    tool_parser: Optional[str] = typer.Option(
        None, "--tool-parser", help="--tool-call-parser ของ vLLM/SGLang ที่จะใช้ทุกครั้งที่ start (เช่น qwen3_xml)"),
    reasoning_parser: Optional[str] = typer.Option(
        None, "--reasoning-parser", help="--reasoning-parser ที่จะใช้ทุกครั้งที่ start (เช่น qwen3)"),
    image_min_tokens: Optional[str] = typer.Option(
        None, "--image-min-tokens",
        help="--image-min-tokens ของ llama.cpp (vision): ตัวเลข เช่น 1024 สำหรับ Qwen-VL · "
             "auto = ใช้ค่าที่ฝังมากับ projector (Gemma-4 ต้องใช้ auto — เพดานแค่ 280)"),
    extra_args: Optional[str] = typer.Option(
        None, "--extra-args",
        help='แฟล็กเพิ่มของ engine เช่น \'--speculative-config {"method":"mtp","num_speculative_tokens":2}\' '
             '(คั่นด้วยช่องว่าง · JSON เขียนติดกันไม่มีช่องว่าง)'),
    auto: bool = typer.Option(
        False, "--auto",
        help="ให้ระบบเติม parser / image / env ตามโมเดล (สูตรที่รันผ่านจริง > กฎตระกูล) · flag ที่ระบุเองชนะ"),
    fit: bool = typer.Option(
        False, "--fit",
        help="ตั้ง slots/context ให้พอดีกับเครื่องนี้ตามสูตร (vLLM: เขียน --kv-cache-memory + gpu-util เทียบเท่า) · "
             "ใส่ --slots/--context มาด้วยได้ ไม่ใส่ = ค่าที่ตั้งอยู่ / native · ดูก่อนไม่เขียน: lmds fit <slug>"),
    as_json: bool = typer.Option(False, "--json", help="(กับ --fit) พิมพ์ตารางเป็น JSON — hub ใช้ผ่าน SSH"),
    clear: bool = typer.Option(False, "--clear", help="ลบค่าที่บันทึกไว้ทั้งหมด"),
) -> None:
    """บันทึกค่า start ไว้กับ bundle — ทุกทางที่เรียก controller จะได้ค่าเดียวกัน

    ค่าที่ใส่ตอน `lmds start --port …` มีผลครั้งนั้นครั้งเดียว · systemd ตอน autostart
    และคำสั่งอย่าง `test-text` เรียก controller เปล่า ๆ จึงตกไปใช้ค่าเริ่มต้นของ bundle
    — พอ reboot โมเดลหลายตัวบนเครื่องเดียวกันก็ไปชนกันที่พอร์ตเดียว

    คำสั่งนี้เขียน `bundle.env` ไว้ข้าง controller ซึ่ง controller อ่านก่อนตั้ง default
    ทุกตัว env จากภายนอกและ flag บรรทัดคำสั่งยังชนะไฟล์นี้เสมอ

    ไม่เก็บ API key — โฟลเดอร์ bundle ถูก zip แจกต่อได้ · key อยู่กับเครื่องแทน: `lmds key`

    `--fit`: ให้ระบบคิดให้ว่า slots/context เท่านี้ต้องใช้ RAM เท่าไรบนเครื่องนี้ (รวมโมเดลอื่นที่รันอยู่)
    แล้วเขียน slots · context · gpu-util เทียบเท่า · `--kv-cache-memory` ลง bundle — ไม่พอ = ไม่เขียน บอกว่าต้องลด
    slots เหลือเท่าไรหรือหยุดตัวไหน (ดู docs/USAGE.md "ตั้ง slots/context/KV ให้พอดี (Fit)")
    """
    from pathlib import Path as _Path

    from lmds.fleet import find
    from lmds.fleet.bundle_settings import (
        SettingsError,
        clear as clear_settings,
        ensure_controller_reads,
        foreign_names,
        read,
        write,
    )

    server = find(slug)
    if server is None or not server.controller:
        err_console.print(f"[red]ไม่รู้จัก '{slug}'[/red] — ดู: lmds ps")
        raise typer.Exit(code=1)
    bundle_dir = _Path(server.controller).parent
    # bundle ที่สร้างก่อนฟีเจอร์นี้ยังไม่รู้จัก bundle.env — เขียนไฟล์ไปก็ไม่มีใครอ่าน
    if ensure_controller_reads(_Path(server.controller)):
        console.print("[dim]เติมบรรทัดอ่าน bundle.env ให้ controller ตัวนี้แล้ว (สำรองไฟล์เดิมไว้)[/dim]")

    if clear:
        left = clear_settings(bundle_dir)
        console.print(f"ลบค่าที่ `lmds set` บันทึกไว้ของ [bold]{slug}[/bold] แล้ว — กลับไปใช้ค่าของ bundle")
        # --clear ไม่ใช่เจ้าของของสองอย่างนี้ — บอกว่ายังอยู่ ไม่ใช่ปล่อยให้เข้าใจว่า "ลบทั้งหมดแล้ว" (audit 2026-10-06:
        # เดิมลบทั้ง bundle.env และ bundle.args รวมบรรทัดที่ผู้ดูแลเพิ่มเอง เช่น STARTUP_TIMEOUT / HF_HOME)
        kept = foreign_names(bundle_dir)
        if kept:
            console.print(f"[dim]บรรทัดที่เพิ่มเองใน bundle.env ยังอยู่: {', '.join(kept)} (แก้/ลบในไฟล์เอง)[/dim]")
        if left.get("extra_args"):
            console.print(f"[dim]bundle.args ยังอยู่: {left['extra_args']} — ล้างด้วย: lmds set {slug} --extra-args \"\"[/dim]")
        return

    incoming = {
        "port": port, "context": context, "slots": slots, "bind": bind,
        "gpu_util": gpu_util, "served_name": model_id, "image": image,
        "engine_env": engine_env, "extra_args": extra_args,
        "tool_parser": tool_parser, "reasoning_parser": reasoning_parser,
        "image_min_tokens": image_min_tokens,
    }
    given = {k: v for k, v in incoming.items() if v is not None}
    fit_plan = None
    if fit:
        # สูตรเดียวกับปุ่ม Fit บนหน้าเว็บและ pin ตั้งต้นตอน deploy — ดู fit/sizing.py
        from lmds.fit.sizing import settings_for
        from lmds.fleet.sizing import FitError, preview, refusal

        try:
            fit_plan = preview(server, slots=slots, context=context)
        except FitError as exc:
            if as_json:
                print(json.dumps({"error": str(exc)}, ensure_ascii=False))
            else:
                err_console.print(f"[red]{exc}[/red]")
            raise typer.Exit(code=1) from exc
        why = refusal(fit_plan)
        if not as_json:
            _print_fit_table(fit_plan)
        if why:
            # ค่าที่ผู้ใช้สั่งมาเองและไม่เกี่ยวกับหน่วยความจำ (port/bind/ชื่อ/parser/image/env) ต้องถูกเขียนอยู่ดี —
            # เคสจริง 2026-09-09 dgx-spark03: `set --port 8355 --fit --slots 3` แล้ว fit บอกว่าไม่พอ → ไม่เขียนอะไรเลย
            # แม้แต่ port ที่สั่งไว้ชัด ๆ · คนสั่ง start ต่อจึงไปเปิดทับพอร์ตเดิมของอีกโมเดล
            memory_keys = {"slots", "context", "gpu_util", "extra_args"}
            keep = {k: v for k, v in given.items() if k not in memory_keys}
            not_written = ""
            if keep:
                # `write()` ตรวจค่าเอง (port 1-65535 ฯลฯ) — เดิมบรรทัดนี้อยู่นอก try ของคำสั่ง ค่าผิดบนทางนี้จึงหลุดเป็น
                # traceback ของ SettingsError (`set <slug> --fit --slots 100000 --port 99999999` · audit 2026-10-06)
                # · จับแล้วยังเล่าต่อว่า fit ปฏิเสธเพราะอะไร — สองเรื่องนี้ผู้ใช้ต้องแก้ทั้งคู่
                try:
                    write(bundle_dir, keep)
                except SettingsError as exc:
                    not_written, keep = str(exc), {}
            if as_json:
                payload = {"plan": fit_plan, "error": why, "written": keep}
                if not_written:
                    payload["not_written"] = not_written
                print(json.dumps(payload, ensure_ascii=False))
            else:
                if keep:
                    console.print("เขียนเฉพาะค่าที่ไม่เกี่ยวกับหน่วยความจำให้แล้ว: "
                                  + " · ".join(f"{k}={v}" for k, v in keep.items()))
                if not_written:
                    err_console.print(f"[red]ไม่ได้เขียนค่าอื่นให้ — {not_written}[/red]")
                err_console.print(f"[red]ไม่ได้ตั้ง slots/context/KV ให้ — {why}[/red]")
                err_console.print("[dim]ดูตารางข้างบนแล้วสั่งใหม่ด้วย --slots/--context ที่พอ หรือหยุดโมเดลที่ระบุก่อน[/dim]")
            raise typer.Exit(code=1)
        # แฟล็กที่ผู้ใช้ส่งมาเองในคำสั่งเดียวกันต้องไม่หาย — pin เขียนทับเฉพาะ --kv-cache-memory
        base_extra = extra_args if extra_args is not None else read(bundle_dir).get("extra_args", "")
        given.update(settings_for(fit_plan, base_extra))
    if auto:
        # ความรู้มีอยู่แล้ว (recipes / arch_notes) แต่ผู้ใช้ต้องอ่านคำเตือนแล้วพิมพ์ชื่อเอง
        # ซึ่งคนไม่รู้ก็ไม่กล้าพิมพ์ (2026-09-04) — เติมให้ พร้อมบอกที่มาทีละค่า
        from lmds.fleet import bundle_profile
        from lmds.fleet.suggest import suggest_settings

        prof = bundle_profile(server.controller) or {}
        model = prof.get("model") or {}
        sug = suggest_settings(
            model.get("id") or server.model_id or "",
            (prof.get("runtime") or {}).get("engine") or server.engine or "",
            architecture=model.get("architecture") or "",
            quantization=model.get("quantization") or "",
            memory_model=(prof.get("target") or {}).get("memory_model") or "",
            projector=bool((((prof.get("features") or {}).get("multimodal") or {}).get("projector_files"))),
        )
        for note in sug["notes"]:
            console.print(f"[dim]{note}[/dim]")
        table = Table("ค่า", "เติมให้", "ที่มา", box=None)
        for key, value in sug["values"].items():
            table.add_row(key, value, sug["sources"].get(key, ""))
            given.setdefault(key, value)   # flag ที่ผู้ใช้ระบุเองชนะ
        console.print(table)
    if not given:
        current = read(bundle_dir)
        if not current:
            console.print(f"[dim]{slug} ยังไม่มีค่าที่บันทึกไว้ — ใช้ค่าของ bundle ทั้งหมด[/dim]")
            return
        table = Table("ค่า", "ที่บันทึกไว้", box=None)
        for key, value in current.items():
            table.add_row(key, value)
        console.print(table)
        return

    # ส่งเฉพาะค่าที่เพิ่งสั่ง — write() แก้เฉพาะบรรทัดของค่านั้น ที่เหลือในไฟล์ (รวมของที่ผู้ดูแลเขียนเอง) อยู่ตามเดิม
    # และคืนค่าที่บันทึกไว้ทั้งหมดหลังเขียน · เดิม merge กับ read() แล้วเขียนทั้งไฟล์ใหม่ = บรรทัดที่ read() ไม่รู้จักหายหมด
    try:
        saved = write(bundle_dir, {k: str(v) for k, v in given.items()})
    except SettingsError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if as_json and fit_plan is not None:
        print(json.dumps({"plan": fit_plan, "saved": saved}, ensure_ascii=False))
        return
    console.print(f"บันทึกไว้กับ [bold]{slug}[/bold] แล้ว: " +
                  " · ".join(f"{k}={v}" for k, v in saved.items()))
    console.print("[dim]มีผลกับ start ทุกทาง รวมถึง autostart ตอน reboot และคำสั่ง test-*[/dim]")
    if server.running:
        # msi-6 2026-09-08: `lmds set --model-id` แล้ว API ยังตอบชื่อเก่า ผู้ใช้เข้าใจว่าไม่ติด — ค่าที่บันทึกมีผลรอบ start ถัดไป
        # เท่านั้น บอกให้ชัดว่าตัวที่รันอยู่ยังใช้ของเดิม (การ์ดบนหน้าเว็บ/`lmds ps` ติดป้าย restart to apply จนกว่าจะ restart)
        from lmds.inventory import pending_restart

        drift = pending_restart(server, saved=saved)
        running_name = server.model or ""
        renamed = "served_name" in given and running_name and running_name != str(given["served_name"])
        if renamed:
            console.print(f"[yellow]ตัวที่รันอยู่ยังเสิร์ฟชื่อเดิม `{running_name}` — client เรียก `{given['served_name']}` "
                          f"ได้หลัง restart เท่านั้น[/yellow]")
        changed = [c["field"] for c in (drift or {}).get("changes") or []]
        if renamed and "served_name" not in changed:
            changed.append("served_name")
        if changed:
            console.print(f"[yellow]ตัวที่รันอยู่ยังใช้ค่าเดิม ({', '.join(changed)}) — ให้มีผล: lmds restart {slug}[/yellow]")
        elif fit_plan is not None or drift is None:
            console.print(f"[dim]ตัวที่รันอยู่ยังใช้ค่าเดิม — ให้มีผล: lmds restart {slug}[/dim]")


def _print_fit_table(plan: dict) -> None:
    """ตาราง Fit — weights / overhead / KV ต่อคำขอ / pin / โมเดลอื่น / เหลือ / ค่าที่จะเขียน"""
    src = {"measured": "วัดจาก log", "profile": "จาก profile", None: "?"}
    table = Table(title=f"Fit · {plan.get('slug') or ''} · {plan.get('engine')} · context {plan.get('context') or 0:,} · slots {plan.get('slots')}",
                  box=None, show_header=False)
    table.add_column("รายการ", style="dim")
    table.add_column("GB", justify="right")
    table.add_column("ที่มา", style="dim")
    gb = lambda x: "?" if x is None else f"{x:.1f}"  # noqa: E731
    table.add_row("weights", gb(plan.get("weights_gb")), src.get(plan.get("weights_source"), "?"))
    table.add_row("overhead (activation/CUDA graph)", gb(plan.get("overhead_gb")), "")
    kv_req = plan.get("kv_per_request_gb")
    table.add_row(f"KV ต่อคำขอเต็ม context ({plan.get('kv_dtype')})",
                  "?" if kv_req is None else f"{kv_req:.2f}", src.get(plan.get("kv_source"), "?"))
    if plan.get("pin_supported"):
        table.add_row(f"KV pin = slots {plan.get('slots')} × {kv_req or 0:.2f} × 1.2",
                      gb(plan.get("kv_pin_gb")), f"--kv-cache-memory {plan.get('kv_pin_bytes') or '?'}")
    else:
        table.add_row(f"KV pool (ctx ทั้งก้อน ÷ {plan.get('slots')} slot = {plan.get('per_slot_context') or 0:,} ต่อ slot)",
                      gb(plan.get("kv_gb")), "")
    table.add_row("[bold]RAM ที่โมเดลนี้ต้องใช้[/bold]", f"[bold]{gb(plan.get('ram_needed_gb'))}[/bold]", "")
    table.add_row("", "", "")
    table.add_row("เครื่องมี", gb(plan.get("total_gb")), f"หัก OS {gb(plan.get('os_reserve_gb'))} → ใช้ได้ {gb(plan.get('usable_gb'))}")
    for other in plan.get("others") or []:
        table.add_row(f"  โมเดลอื่นที่รันอยู่: {other.get('slug')}", gb(other.get("gb")), "")
    if plan.get("running"):
        table.add_row("  (ตัวนี้เองถืออยู่ตอนนี้ — ไม่นับ)", gb(plan.get("own_gb_now")), "")
    after = plan.get("ram_after_gb")
    table.add_row("[bold]เหลือหลังวางทุกอย่าง[/bold]",
                  f"[bold]{gb(after)}[/bold]" if after is None or after >= 0 else f"[red]{after:.1f}[/red]", "")
    console.print(table)
    icon = {"fits": "✅", "tight": "🟡", "no-fit": "❌", "unknown": "❓"}.get(plan.get("verdict"), "❓")
    console.print(f"{icon} {plan.get('reason')}")
    if plan.get("gpu_util_equivalent") and plan.get("pin_supported"):
        console.print(f"[dim]gpu-util เทียบเท่า {plan['gpu_util_equivalent']:.2f} — vLLM เช็คตอน start ว่า free ≥ gpu-util × ทั้งเครื่อง "
                      f"แม้ pin KV แล้ว จึงตั้งให้พอดีกับที่ใช้จริง ไม่ใช่ 0.85[/dim]")
    for note in plan.get("notes") or []:
        console.print(f"[dim]{note}[/dim]")
    if plan.get("settings"):
        console.print("จะเขียน: " + " · ".join(f"{k}={v}" for k, v in plan["settings"].items()))


@app.command("optimize")
def optimize_cmd(
    slug: str = typer.Argument(..., help="ชื่อ bundle", autocompletion=_complete_slug),
) -> None:
    """การจูนที่รันผ่านจริงบนฟลีตนี้ ที่ bundle นี้ยังไม่ได้ใช้ — เสนออย่างเดียว ไม่บันทึก

    ค่าทุกตัวเก็บจากเครื่องจริง ไม่ได้คัดจากเอกสาร · กดใช้ด้วย `lmds set <slug> --extra-args ...`
    """
    from pathlib import Path as _Path

    from lmds.fleet import bundle_profile, find
    from lmds.fleet.bundle_settings import read
    from lmds.fleet.optimize import optimize_plan, running_argv

    server = find(slug)
    if server is None or not server.controller:
        console.print(f"[red]ไม่รู้จัก {slug}[/red]")
        raise typer.Exit(1)
    saved = read(_Path(server.controller).parent) or {}
    prof = bundle_profile(server.controller) or {}
    args = saved.get("extra_args") or ""
    env = saved.get("engine_env") or ""
    plan = optimize_plan(
        server.engine or "", current_args=args, current_env=env,
        model_id=((prof.get("model") or {}).get("id") or server.model_id or ""),
        node_count=2 if ("_WORLD=" in env or "WORLD_SIZE=" in env) else 1,
        has_draft_model=bool(prof.get("drafter") or "--drafter" in args),
        running_args=running_argv(server.container) if server.running else "",
        controller=server.controller or "",
    )

    console.print(f"[bold]{slug}[/bold]  engine [cyan]{server.engine or '?'}[/cyan]")
    for warning in plan["warnings"]:
        console.print(f"  [yellow]⚠ {warning}[/yellow]")

    if plan["already"]:
        console.print("\n[green]เปิดอยู่แล้ว[/green]")
        for item in plan["already"]:
            console.print(f"  [green]✓[/green] {item['title']}")

    if plan["apply"]:
        console.print("\n[bold]ยังไม่ได้ใช้[/bold]")
        for item in plan["apply"]:
            mark = {"safe": "[green]ปลอดภัย[/green]", "memory": "[yellow]แลกแรม[/yellow]",
                    "model": "[yellow]ขึ้นกับโมเดล[/yellow]"}.get(item["risk"], item["risk"])
            console.print(f"\n  [cyan]{item['title']}[/cyan]  {mark}")
            console.print(f"    ได้: {item['why']}")
            console.print(f"    [dim]เสีย: {item['cost']}[/dim]")
            console.print(f"    [dim]ผ่านจริงที่: {item['proven_on']}[/dim]")
            if item["flag"]:
                console.print(f"    [dim]lmds set {slug} --extra-args '{item['flag']}'[/dim]")

    if plan.get("defaults"):
        console.print("\n[green]engine เปิดให้เองอยู่แล้ว[/green]")
        for item in plan["defaults"]:
            console.print(f"  [green]✓[/green] {item['title']}")
            console.print(f"    [dim]{item['note']}[/dim]")

    for item in plan["skip"]:
        console.print(f"\n  [dim]— {item['title']}: {item['reason']}[/dim]")

    for prof_item in plan["profiles"]:
        fit = "[green]ตรงกับตระกูลโมเดลนี้[/green]" if prof_item["fits_model"] else "[dim]คนละตระกูล[/dim]"
        console.print(f"\n[bold]ชุดจูน:[/bold] {prof_item['title']}  {fit}")
        console.print(f"  ตั้งไว้แล้ว {prof_item['env_present']}/{prof_item['env_total']} ตัว"
                      f"  [dim]· ผ่านจริงที่ {prof_item['proven_on']}[/dim]")
        for note in prof_item["notes"]:
            console.print(f"  [yellow]·[/yellow] {note}")
        console.print(f"  [dim]lmds set {slug} --engine-env '{prof_item['env']}'[/dim]")

    if not plan["apply"] and not plan["profiles"]:
        console.print("\n[green]ไม่มีอะไรให้เสนอเพิ่ม[/green]")
    console.print("\n[dim]ทุกค่าต้อง restart ถึงมีผล · ไม่มีอะไรถูกบันทึกจากคำสั่งนี้[/dim]")


@app.command("fit")
def fit_cmd(
    slug: str = typer.Argument(..., help="ชื่อ bundle", autocompletion=_complete_slug),
    slots: Optional[int] = typer.Option(None, "--slots", callback=_at_least(1),
                                        help="จำนวน request พร้อมกันที่ต้องการ (ไม่ใส่ = ค่าที่ตั้งอยู่)"),
    context: Optional[int] = typer.Option(None, "--context", callback=_at_least(1),
                                          help="context ต่อคำขอ (ไม่ใส่ = ค่าที่ตั้งอยู่ / native)"),
    as_json: bool = typer.Option(False, "--json", help="พิมพ์เป็น JSON"),
) -> None:
    """ดูว่า slots/context เท่านี้ต้องใช้ RAM เท่าไรบนเครื่องนี้ และควรปักหมุด KV เท่าไร — ไม่เขียนอะไร

    เหมือน `lmds set <slug> --fit` แบบ dry run · โมเดลที่รันอยู่ใช้ตัวเลขจริงจาก log ของ vLLM
    ("Model loading took" / "GPU KV cache size") ตัวเลขจึงแก้ตัวเองได้เมื่อสูตรจาก config คลาด
    · เครื่องอื่น: lmds node run <node> fit <slug>
    """
    from lmds.fleet import find
    from lmds.fleet.sizing import FitError, preview

    server = find(slug)
    if server is None or not server.controller:
        err_console.print(f"[red]ไม่รู้จัก '{slug}'[/red] — ดู: lmds ps")
        raise typer.Exit(code=1)
    try:
        plan = preview(server, slots=slots, context=context)
    except FitError as exc:
        if as_json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    if as_json:
        print(json.dumps(plan, ensure_ascii=False))
        return
    _print_fit_table(plan)
    if plan.get("fits"):
        console.print(f"[dim]เขียนลง bundle: lmds set {slug} --fit"
                      + (f" --slots {slots}" if slots else "") + (f" --context {context}" if context else "") + "[/dim]")


@app.command()
def inspect(
    model: str = typer.Argument(..., help="ลิงก์ Hugging Face หรือ org/model"),
    revision: Optional[str] = typer.Option(None, "--revision", help="branch/tag/commit ที่ต้องการ"),
    targets: list[str] = typer.Option(
        [], "--target", help="ประเมิน fit กับ target ที่ระบุ (ซ้ำได้) เช่น rtx-pro-4000 — ค่าว่าง = เครื่องนี้ + dgx-spark-single",
        autocompletion=_complete_target,
    ),
    concurrency: int = typer.Option(1, "--concurrency", callback=_at_least(1),
                                    help="จำนวน request พร้อมกันที่ใช้คำนวณ KV cache (≥ 1)"),
    context: Optional[int] = typer.Option(
        None, "--context", callback=_at_least(1),
        help="ถามว่าค่านี้ควรตั้งไหม — บอกว่าได้กี่คนพร้อมกันและควรเลี่ยงอะไร (≥ 1)"),
    kv_dtype: str = typer.Option(
        "bf16", "--kv-dtype", callback=_one_of(_kv_dtypes),
        help="ชนิดของ KV cache ที่จะใช้ตอนรัน: bf16 | fp16 | fp8"),
    as_json: bool = typer.Option(False, "--json", help="พิมพ์ผลเป็น JSON (สำหรับ scripting)"),
) -> None:
    """วิเคราะห์โมเดลจากลิงก์ — ดึงเฉพาะ metadata ไม่ดาวน์โหลด weight

    ถ้าเป็น gated repo และยังไม่มี token จะถาม (กด Enter เพื่อข้ามได้)
    Exit codes: 0 สำเร็จ, 1 input ผิด, 4 ต้องการ token, 5 ปัญหาเครือข่าย/Hub
    """
    if as_json:
        print(json.dumps(inspect_json(model, revision=revision, targets=targets, concurrency=concurrency,
                                      context=context, kv_dtype=kv_dtype), indent=2, ensure_ascii=False))
        return

    _, report = _resolve_and_inspect(model, revision, interactive_ok=True)
    fit_reports = _compute_fits(report, targets, concurrency)
    _render_report(report)
    if _print_unsupported(report):
        # ตาราง fit/context ของ checkpoint ที่ไม่มี engine โหลดได้ คือตัวเลขที่ถูกแต่พาไปผิดทาง — ไม่แสดง
        return
    _render_fits(fit_reports)
    _render_context(report, fit_reports, context, kv_dtype)


def inspect_json(model: str, *, revision: Optional[str] = None, targets=(), concurrency: int = 1,
                 context: Optional[int] = None, kv_dtype: str = "bf16") -> dict:
    """ก้อนของ `lmds inspect --json` — ที่เดียว · CLI พิมพ์ก้อนนี้ และเครื่องมือ MCP `lmds_inspect` คืนก้อนนี้

    ไม่ถามอะไรทางคีย์บอร์ด (gated repo ที่ไม่มี token = exit 4 พร้อมเหตุผลบน stderr) · รูปแบบที่ไม่มี engine โหลดได้
    ไม่ใช่ error ของคำสั่งนี้: อยู่ใน `model.unsupported_format` และ verdict `unsupported` ของ fit
    """
    _, report = _resolve_and_inspect(model, revision, interactive_ok=False)
    fit_reports = _compute_fits(report, list(targets), concurrency)
    return {
        "model": report.model_dump(mode="json"),
        "fit": [f.model_dump(mode="json") for f in fit_reports],
        "context_advice": _context_payload(report, fit_reports, context, kv_dtype),
    }


def _print_unsupported(report) -> bool:
    """บอกสาเหตุ + ของที่ใช้แทนได้ เมื่อ weight เป็นรูปแบบที่ไม่มี engine โหลดได้ (MLX) — คืน True ถ้าเป็นเคสนั้น"""
    from lmds.inspector.formats import unsupported_alternatives, unsupported_reason

    why = unsupported_reason(report)
    if not why:
        return False
    err_console.print(f"[red]⛔ ไม่รองรับ:[/red] {why}")
    for alt in unsupported_alternatives(report):
        err_console.print(f"[yellow]→ {alt}[/yellow]")
    return True


def _refuse_unsupported(report) -> None:
    """plan/generate/deploy/rebuild หยุดตรงนี้ — ก่อน fit ก่อนเรียก LLM และก่อนมีไฟล์ไหนถูกเขียนหรือดาวน์โหลด"""
    if _print_unsupported(report):
        raise typer.Exit(code=1)


def _engine_choice(name):
    """แปลชื่อที่พิมพ์มาเป็น Engine — ชื่อผิดต้องหยุดตรงนี้ ไม่ใช่ไปโผล่เป็น bundle ที่ start ไม่ขึ้น"""
    from lmds.brain.plan_schema import Engine

    if not name:
        return None
    try:
        return Engine(name.strip().lower())
    except ValueError:
        allowed = ", ".join(e.value for e in Engine)
        err_console.print(f"[red]ไม่รู้จัก engine '{name}'[/red] — มีให้เลือก: {allowed}")
        raise typer.Exit(code=1) from None


def _plan_refused(exc) -> None:
    """แผนที่วางไม่ได้เพราะ *สิ่งที่สั่งมา* (embedding บน stacked · SGLang บน stacked · รูปแบบที่ไม่มี engine โหลดได้)

    ที่เดียวที่แปล `PlanError` เป็นสิ่งที่ผู้ใช้อ่านได้: ข้อความแดงบน stderr + exit 1 ("input ผิด" ตาม docs/CLI_SPEC.md)
    — stdout ไม่ถูกแตะ `--json` จึงยังว่างให้สคริปต์เช็ค exit code ได้ตรง ๆ
    """
    from rich.markup import escape

    err_console.print(f"[red]วางแผนไม่ได้:[/red] {escape(str(exc))}")
    raise typer.Exit(code=1) from None


def _build_plan_safe(report, fit, provider, engine=None):
    """วางแผนให้ทุกคำสั่ง (plan/generate/deploy/ใบ stacked ของ --also-stacked/rebuild) — ไม่มี `PlanError` หลุดออกไป

    - provider ล้ม (quota/เครือข่าย/schema) → สลับเป็น rule-based พร้อมแจ้งชัด (ทางเดิม)
    - input ที่ไม่มีทางวางแผนได้ → `_plan_refused()` · ตรวจด้วย decision matrix ของ rule-based **ก่อน** เรียก LLM:
      เดิม `plan <embedding> --target dgx-spark-stacked` เสียคำขอ LLM หนึ่งรอบ แล้วพิมพ์ "LLM ใช้ไม่ได้ … สลับเป็น
      rule-based" ทั้งที่ LLM ไม่ได้ผิดอะไร จากนั้น rule-based โยน PlanError ตัวเดิมซ้ำออกมาเป็น traceback (audit 2026-10-06)
    """
    from lmds.brain import PlanError, ProviderError, build_plan, rule_based_plan

    if provider is not None:
        try:
            # ตารางตัดสินล้วน ๆ — ไม่แตะเครือข่าย ไม่เขียน session log · ผลถูกทิ้ง ใช้แค่ว่ามันปฏิเสธไหม
            rule_based_plan(report, fit, engine)
        except PlanError as exc:
            _plan_refused(exc)
        try:
            return build_plan(report, fit, provider, engine=engine)
        except (PlanError, ProviderError) as exc:
            err_console.print(f"[yellow]LLM ใช้ไม่ได้: {exc}[/yellow]")
            err_console.print("[yellow]→ สลับเป็น rule-based mode อัตโนมัติ (plan จะไม่มีการวิเคราะห์เชิงลึก)[/yellow]")
    try:
        return build_plan(report, fit, None, engine=engine)
    except PlanError as exc:
        _plan_refused(exc)


def _resolve_and_inspect(model: str, revision: Optional[str], interactive_ok: bool):
    """flow ร่วมของ inspect/plan/deploy: parse source → inspect → จัดการ gated repo + token"""
    import sys

    from lmds.inspector import (
        AuthRequired,
        BudgetExceeded,
        HfClient,
        HfError,
        RepoNotFound,
        inspect_model,
    )
    from lmds.resolver import SourceError, parse_source

    try:
        source = parse_source(model)
    except SourceError as exc:
        err_console.print(f"[red]ผิดพลาด:[/red] {exc}")
        raise typer.Exit(code=1) from None
    # ลิงก์ที่กำกวม (branch ที่มี / · ลิงก์ชี้ไฟล์ที่ไม่ใช่ .gguf): บอกว่าตีความเป็นอะไร ไม่ใช่เลือกให้เงียบ ๆ
    for note in getattr(source, "notes", ()):
        err_console.print(f"[yellow]{note}[/yellow]")
    if revision:
        from dataclasses import replace

        source = replace(source, revision=revision)

    token = get_secret("hf")
    try:
        try:
            return source, inspect_model(source, HfClient(token=token))
        except AuthRequired as exc:
            interactive = sys.stdin.isatty() and interactive_ok
            if not interactive or exc.had_token:
                err_console.print(f"[red]{exc}[/red]")
                if not exc.had_token:
                    err_console.print("ตั้ง token ด้วย: lmds config set-hf-token หรือ env HF_TOKEN")
                raise typer.Exit(code=4) from None
            if getattr(exc, "reason", "gated") == "unknown":
                # 401 เปล่า ๆ = repo ไม่มีอยู่ หรือ private — ไม่อ้างว่า gated: คนที่พิมพ์ชื่อผิดต้องเห็นว่าอาจเป็นชื่อ
                err_console.print(
                    f"[yellow]ไม่พบ {source.repo_id} หรือเป็น repo private (Hub ตอบเหมือนกันเมื่อไม่มี token) — "
                    "เช็คชื่อก่อน · ถ้าเป็น repo private ใส่ token ด้านล่าง[/yellow]")
            else:
                err_console.print(f"[yellow]{source.repo_id} เป็น gated repo[/yellow]")
            entered = typer.prompt("Hugging Face token (Enter เพื่อข้าม)", hide_input=True, default="").strip()
            if not entered:
                err_console.print("ข้าม token — ไม่สามารถ inspect repo นี้ได้")
                raise typer.Exit(code=4) from None
            report = inspect_model(source, HfClient(token=entered))
            # token ที่พิมพ์ตรงนี้ใช้ได้แค่รอบนี้ — controller อ่านจาก env HF_TOKEN เสมอ
            # (ไม่ฝัง secret ลง bundle) ถ้าไม่บอกให้ชัด ผู้ใช้จะไปเจอ 401 ตอน download
            err_console.print(
                "[yellow]โมเดลนี้เป็น gated — ตอน download ต้องมี token ด้วย "
                "(ค่าที่เพิ่งพิมพ์ใช้แค่ขั้นวิเคราะห์)[/yellow]"
            )
            err_console.print(
                "  เก็บถาวร:  [bold]lmds config set-hf-token[/bold]\n"
                "  หรือชั่วคราว:  [bold]export HF_TOKEN=hf_xxx[/bold]  ก่อนรัน ./<controller>.sh download"
            )
            return source, report
    except RepoNotFound as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    except BudgetExceeded as exc:
        # ไม่ใช่ปัญหาเครือข่าย — ไฟล์ metadata ใหญ่เกินเพดานที่ตั้งไว้
        err_console.print(f"[red]ไฟล์ metadata ใหญ่ผิดปกติ:[/red] {exc}")
        err_console.print(
            "[yellow]ถ้าเป็นโมเดล MoE/quant ละเอียดที่ index ยาวจริง แจ้งทีมพัฒนาให้ปรับเพดาน "
            "(INDEX_FILE_CAP ใน inspector/hf_api.py)[/yellow]"
        )
        raise typer.Exit(code=5) from None
    except HfError as exc:
        err_console.print(f"[red]ปัญหาเครือข่าย/Hub:[/red] {exc}")
        raise typer.Exit(code=5) from None


def _pick_gguf_variant(variants, wanted: str):
    """หา variant จาก --gguf: ชื่อไฟล์เต็ม → ชื่อ quant (Q8_K_XL) → ส่วนของชื่อ · คืน (ตัวที่เจอ, ตัวที่ชนกัน)

    หน้าเว็บส่ง selected_gguf เป็นชื่อไฟล์เต็มอยู่แล้ว ส่วนคนที่พิมพ์เองจำได้แค่ quant — รับทั้งสองแบบ
    """
    key = (wanted or "").strip().lower()
    if not key:
        return None, []
    by_name = [v for v in variants
               if v.filename.lower() == key or v.filename.rsplit("/", 1)[-1].lower() == key]
    if by_name:
        return by_name[0], []
    by_quant = [v for v in variants if _quant_from_filename(v.filename).lower() == key]
    if len(by_quant) == 1:
        return by_quant[0], []
    if by_quant:
        return None, by_quant
    by_part = [v for v in variants if key in v.filename.lower()]
    if len(by_part) == 1:
        return by_part[0], []
    return None, by_part


def _reinspect_gguf(source, report, chosen):
    """inspect ซ้ำด้วยไฟล์ที่เลือก → ได้ GGUF header (architecture/context/kv dims) มาคำนวณ fit จริง"""
    from dataclasses import replace as dc_replace

    from lmds.inspector import HfClient, HfError, inspect_model

    try:
        return inspect_model(dc_replace(source, filename=chosen.filename), HfClient(token=get_secret("hf")))
    except HfError as exc:
        from lmds.inspector import ArtifactType

        err_console.print(f"[yellow]อ่าน header ของไฟล์ที่เลือกไม่ได้ ({exc}) — ใช้ขนาดไฟล์อย่างเดียว[/yellow]")
        # เลือกไฟล์ GGUF แล้ว = แผน llama.cpp แม้ repo จะมี safetensors อยู่ด้วย (mixed) — ชนิด/ขนาดต้องตามไฟล์ที่เลือก
        report.artifact_type = ArtifactType.GGUF
        report.selected_gguf = chosen.filename
        report.weight_bytes = chosen.size_bytes
        return report


def _refuse_unservable_choice(report):
    """ไฟล์ GGUF ที่เพิ่งเลือกเสิร์ฟไม่ได้ (split ไม่ครบชุด · สถาปัตยกรรมที่ไม่ใช่ LLM) — รู้ได้หลังอ่าน header ของไฟล์นั้น

    ด่าน `_refuse_unsupported` ของ plan/generate/deploy ผ่านไปแล้วตอน repo ยังไม่ได้เลือกไฟล์ จึงต้องตรวจซ้ำตรงนี้
    ไม่งั้นไปล้มเป็น PlanError กลางทาง
    """
    if _print_unsupported(report):
        raise typer.Exit(code=1)
    return report


def _ensure_gguf_selected(source, report, interactive: bool, wanted: str = ""):
    """repo GGUF หลาย variant ที่ยังไม่เลือกไฟล์ — ให้เลือกตั้งแต่ต้น flow ไม่ใช่ไปพังตอนท้าย

    wanted (--gguf): ชื่อไฟล์หรือชื่อ quant ที่ระบุมา — script/hub เลือกได้โดยไม่ต้องมี tty
    interactive: แสดงรายการให้เลือกหมายเลข แล้ว inspect ซ้ำด้วยไฟล์ที่เลือก (ได้ header/kv dims จริง)
    non-interactive: จบพร้อมวิธีระบุไฟล์ (--gguf หรือลิงก์ตรง)
    """
    from lmds.inspector import ArtifactType

    weight_variants = [v for v in report.gguf_variants if not v.is_mmproj and not v.is_mtp]
    if report.artifact_type not in (ArtifactType.GGUF, ArtifactType.MIXED) or not weight_variants:
        if wanted:
            err_console.print(f"[red]{report.repo_id} ไม่มีไฟล์ GGUF ของตัวโมเดล — --gguf ใช้กับ repo นี้ไม่ได้[/red]")
            raise typer.Exit(code=1)
        return report
    if report.artifact_type is ArtifactType.MIXED and not wanted:
        # repo มีทั้ง checkpoint safetensors และ GGUF: ไม่ระบุ --gguf = ใช้ safetensors กับ vLLM (ค่าตั้งต้นเดิม)
        # ไม่ถามให้เลือกไฟล์ — เดิมหน้าเว็บบังคับเลือกไฟล์ GGUF แล้ววางแผน vLLM อยู่ดี (ดู ModelReport.format_note)
        return report

    if wanted:
        # เคสจริง 2026-09-04: hub สั่ง `lmds deploy` แบบ non-interactive กับ repo 22 variant แล้วได้ exit 1
        # "ต้องระบุไฟล์" ทั้งที่หน้าเว็บให้ผู้ใช้เลือกไฟล์ไว้แล้ว — ต้องมีทางส่งชื่อนั้นมาโดยไม่ต้องมี tty
        chosen, clash = _pick_gguf_variant(weight_variants, wanted)
        if chosen is None:
            pool = clash or sorted(weight_variants, key=lambda v: v.size_bytes or 0)
            err_console.print(
                f"[red]--gguf '{wanted}' "
                + ("ตรงกับหลายไฟล์ — ระบุให้เจาะจงกว่านี้:" if clash else f"ไม่ตรงกับไฟล์ไหนใน {report.repo_id}:")
                + "[/red]"
            )
            for variant in pool:
                size = f"{variant.size_bytes / 1e9:.1f} GB" if variant.size_bytes else "?"
                err_console.print(f"  • {variant.filename} ({size})")
            raise typer.Exit(code=1)
        if report.selected_gguf == chosen.filename:
            return report
        return _refuse_unservable_choice(_reinspect_gguf(source, report, chosen))

    if report.selected_gguf or len(weight_variants) <= 1:
        return report

    variants = sorted(weight_variants, key=lambda v: v.size_bytes or 0)
    if not interactive:
        err_console.print(
            f"[red]repo นี้มี GGUF {len(variants)} variant — ต้องระบุไฟล์ (โหมด non-interactive)[/red]"
        )
        # เดิมตัดที่ 8 ตัวแรก ซึ่งเรียงจากเล็กไปใหญ่ = เห็นแต่ควอนต์ต่ำสุด และไม่บอกว่าตัดมา
        # เคสจริง spark-02 (2026-09-03): repo มี 22 variant คนอยากได้ Q8 แต่รายการหยุดแค่
        # Q3_K_XL จึงดูเหมือน repo นี้ไม่มี Q8 ขาย
        for variant in variants:
            size = f"{variant.size_bytes / 1e9:.1f} GB" if variant.size_bytes else "?"
            err_console.print(f"  • {variant.filename} ({size})")
        # ตัวอย่างเดิมเป็น variants[0] = ตัวเล็กสุด (IQ1_M) ซึ่งคุณภาพต่ำสุดใน repo
        # การยกตัวกลาง ๆ มาเป็นตัวอย่างสะท้อนความตั้งใจจริงมากกว่า
        example = variants[len(variants) // 2]
        err_console.print(
            f"\nระบุไฟล์ด้วย --gguf (ชื่อไฟล์ หรือชื่อ quant) เช่น:\n"
            f"  lmds deploy {report.repo_id} --gguf {_quant_from_filename(example.filename) or example.filename}\n"
            f'หรือลิงก์ตรง:\n  lmds deploy "https://huggingface.co/{report.repo_id}/blob/main/{example.filename}"'
        )
        raise typer.Exit(code=1)

    table = Table(title=f"เลือกไฟล์ GGUF ({report.repo_id})")
    table.add_column("#")
    table.add_column("ไฟล์")
    table.add_column("ขนาด")
    for i, variant in enumerate(variants, 1):
        size = f"{variant.size_bytes / 1e9:.1f} GB" if variant.size_bytes else "?"
        table.add_row(str(i), variant.filename, size)
    console.print(table)

    choice = typer.prompt("เลือกหมายเลขไฟล์", type=int)
    if not 1 <= choice <= len(variants):
        err_console.print("[red]หมายเลขไม่ถูกต้อง[/red]")
        raise typer.Exit(code=1)
    return _refuse_unservable_choice(_reinspect_gguf(source, report, variants[choice - 1]))


# สำนวนไทยของรหัสคำแนะนำ — หน้าเว็บมีสำนวนอังกฤษของตัวเอง และผู้ช่วย LLM ได้รหัส
# กับตัวเลขดิบไปเรียบเรียงเป็นภาษาที่ผู้ใช้พิมพ์มา · ที่เดียวกันสามภาษาไม่ได้
_ADVICE_TH = {
    "over-native": lambda f: (
        f"context {f['context']:,} เกิน native ของตัวโมเดล ({f['native']:,}) — "
        f"ตัวโมเดลรับไม่ได้ ไม่ใช่เรื่องหน่วยความจำ"),
    "over-memory": lambda f: (
        f"KV ที่ context {f['context']:,} ต้องใช้ {f['kv_gb']} GB "
        f"แต่เหลือแค่ {f['kv_budget_gb']} GB"),
    "single-user": lambda f: (
        f"ใส่ได้ แต่ได้ {f['concurrency']} คนพร้อมกัน — "
        f"หนึ่งคำสนทนากิน KV pool เกือบหมด คนที่สองต้องรอคิว"),
    "thin-margin": lambda f: (
        f"เหลือแค่ {f['spare_gb']} GB จาก {f['kv_budget_gb']} GB — "
        f"ไม่พอให้ CUDA graph, activation ของ chunked prefill และ NCCL buffer "
        f"ซึ่งไม่ได้อยู่ในงบนี้"),
    "fp8-would-help": lambda f: (
        f"เปลี่ยน KV เป็น fp8 (--kv-cache-dtype fp8_e5m2) → KV {f['kv_gb_now']} GB "
        f"เหลือ {f['kv_gb_fp8']} GB · พร้อมกันจาก {f['concurrency_now']} เป็น "
        f"{f['concurrency_fp8']} คน โดยไม่ต้อง quantize checkpoint ใหม่"),
    "room-to-grow": lambda f: (
        f"ยังขยับขึ้นเป็น {f['suggest']:,} ได้ และยังรับ {f['concurrency']} คนพร้อมกัน"),
    "odd-step": lambda f: (
        f"{f['context']:,} ไม่ใช่ค่ายกกำลังสองที่ engine ใช้เป็นขั้น — ตั้งได้ "
        f"แต่บางตัวปัดลงเอง"),
    "stacked-comms-unbudgeted": lambda f: (
        f"target {f['nodes']} เครื่อง — งบนี้ยังไม่รวม NCCL buffer ของ tensor parallel "
        f"ข้ามเครื่อง ให้เผื่อไว้"),
    "kv-dims-unknown": lambda f: "อ่านมิติ KV จาก config ไม่ได้ — คำนวณให้ไม่ได้",
    "weights-unknown": lambda f: "ยังไม่รู้ขนาด weight — คำนวณให้ไม่ได้",
}


def _context_payload(report, fit_reports: list, context: int | None, kv_dtype: str) -> list:
    """ตารางกับคำแนะนำในรูปข้อมูล — ใช้ทั้งฝั่งพิมพ์และฝั่ง --json"""
    from lmds.fit import advise, ladder

    out = []
    for fit in fit_reports:
        if report.kv_dims is None or fit.weights_gb is None:
            continue
        steps = ladder(fit, report.kv_dims, kv_dtype, report.context_length)
        asked = context or fit.recommended_context
        out.append({
            "target": fit.target_name,
            "kv_dtype": kv_dtype,
            "kv_bytes_per_token": steps[0].per_token_bytes if steps else None,
            "ladder": [
                {"context": p.context, "kv_gb": p.kv_gb,
                 "concurrency": round(p.concurrency, 1), "fits": p.fits}
                for p in steps
            ],
            "asked": asked,
            "advice": [
                {"kind": a.kind, "level": a.level, "facts": a.facts}
                for a in advise(fit, report.kv_dims, asked, kv_dtype,
                                report.context_length, fit.node_count)
            ] if asked else [],
        })
    return out


def _render_context(report, fit_reports: list, context: int | None, kv_dtype: str) -> None:
    """context กับจำนวนคนพร้อมกันเป็นของแลกกัน — ตัวเลขเดี่ยวทำให้ดูเหมือนมีคำตอบเดียว"""
    payload = _context_payload(report, fit_reports, context, kv_dtype)
    for entry in payload:
        if not entry["ladder"]:
            continue
        per_token = entry["kv_bytes_per_token"]
        table = Table(title=f"Context กับจำนวนคนพร้อมกัน — {entry['target']} "
                            f"(KV {kv_dtype} {per_token / 1024:.0f} KiB/token)")
        table.add_column("context", justify="right")
        table.add_column("KV ต่อคน", justify="right")
        table.add_column("พร้อมกัน", justify="right")
        for row in entry["ladder"]:
            mark = "" if row["fits"] else " [red]ไม่พอ[/red]"
            people = f"{row['concurrency']:.1f}" if row["fits"] else "—"
            highlight = "[bold]" if row["context"] == entry["asked"] else ""
            table.add_row(f"{highlight}{row['context']:,}",
                          f"{highlight}{row['kv_gb']:.1f} GB{mark}",
                          f"{highlight}{people}")
        console.print(table)
        for item in entry["advice"]:
            phrase = _ADVICE_TH.get(item["kind"])
            if phrase is None:
                continue
            colour = {"bad": "red", "warn": "yellow"}.get(item["level"], "dim")
            err_console.print(f"[{colour}]• {phrase(item['facts'])}[/{colour}]")


def _compute_fits(report, target_names: list[str], concurrency: int) -> list:
    from lmds.fit import PRESETS, analyze, from_hardware_report

    specs = []
    detected_spec = None            # สเปกที่มาจากการตรวจเครื่องนี้จริง (ไม่ใช่ preset)
    if target_names:
        for name in target_names:
            spec = PRESETS.get(name)
            if spec is None:
                err_console.print(
                    f"[red]ไม่รู้จัก target: {name}[/red] — มีให้เลือก: {', '.join(sorted(PRESETS))}"
                )
                raise typer.Exit(code=1)
            specs.append(spec)
    else:
        from lmds.hardware import probe

        detected = from_hardware_report(probe())
        if detected is not None:
            detected_spec = detected
            specs.append(detected)
        if not any(s.name.startswith("dgx-spark") for s in specs):
            specs.append(PRESETS["dgx-spark-single"])

    try:
        return [
            # หักเฉพาะกับสเปกที่ *ตรวจจากเครื่องนี้จริง* — preset เป็นเครื่องสมมติ การเอา
            # ของที่รันบนเครื่องนี้ไปหักออกจากมันคือการปนคนละเครื่องเข้าด้วยกัน
            analyze(report, spec, concurrency=concurrency,
                    reserved_gb=_memory_already_held_gb() if spec is detected_spec else 0.0)
            for spec in specs
        ]
    except ValueError as exc:
        # analyze() ปฏิเสธค่าที่คำนวณไม่ได้เอง (concurrency < 1) — option ถูกตรวจตอน parse แล้ว ตรงนี้คือชั้นกันพลาด
        # ของผู้เรียกที่ไม่ได้มาทาง option (rebuild · ใบ stacked ของ --also-stacked)
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None


def _memory_already_held_gb() -> float:
    """GPU memory ที่โมเดลอื่นถืออยู่บนเครื่องนี้ — ตัวเดียวกับที่หน้าเว็บใช้ (profiler.memory_held_gb)"""
    from lmds.hardware.profiler import memory_held_gb

    return memory_held_gb()


def _render_fits(fit_reports: list) -> None:
    from lmds.fit import Verdict

    if not fit_reports:
        return
    icons = {
        Verdict.FITS: "✅",
        Verdict.FITS_REDUCED_CONTEXT: "✅",
        Verdict.FITS_WITH_OFFLOAD: "🟡",
        Verdict.NEEDS_SMALLER_QUANT: "❌",
        Verdict.NO_FIT: "❌",
        Verdict.UNSUPPORTED: "⛔",
        Verdict.UNKNOWN: "❓",
    }
    table = Table(title="Fit Analysis")
    table.add_column("Target")
    table.add_column("ผล")
    table.add_column("รายละเอียด")
    for fit in fit_reports:
        details: list[str] = []
        if fit.weights_gb is not None:
            details.append(f"weights {fit.weights_gb} / budget {fit.budget_gb} GB")
        if fit.recommended_context:
            details.append(f"context แนะนำ {fit.recommended_context:,}")
        if fit.client_input_budget:
            details.append(f"client input {fit.client_input_budget:,} tokens")
        fitting = [v for v in fit.variant_fits if v.fits]
        if fit.variant_fits and not fit.weights_gb:
            details.append(f"variant ผ่าน {len(fitting)}/{len(fit.variant_fits)}")
        table.add_row(
            f"{fit.target_name} ({fit.engine_assumed})",
            f"{icons[fit.verdict]} {fit.verdict.value}",
            "\n".join(details) or "-",
        )
    console.print(table)
    for fit in fit_reports:
        for note in fit.notes:
            err_console.print(f"[dim]• {fit.target_name}: {note}[/dim]")
        for alt in fit.alternatives:
            err_console.print(f"[yellow]→ {fit.target_name}: {alt}[/yellow]")


def _render_report(report) -> None:
    from lmds.inspector import ArtifactType
    from lmds.inspector.formats import unsupported_label

    table = Table(title=f"Inspect: {report.repo_id}", show_header=False)
    table.add_row("Revision (pinned)", report.revision_sha)
    # นามสกุลไฟล์อย่างเดียวทำให้ checkpoint MLX ดูเป็น safetensors ธรรมดา — บอกในแถวเดียวกับที่คนอ่านชนิดไฟล์
    unsupported = f" · {unsupported_label(report.unsupported_format)} — ไม่รองรับ" if report.unsupported_format else ""
    table.add_row("Artifact", report.artifact_type.value + unsupported + ("  🔒 gated" if report.gated else ""))
    table.add_row("License", report.license or "ไม่ระบุ")
    if report.params_total:
        table.add_row("Parameters", f"{report.params_total / 1e9:.1f}B")
    if report.weight_bytes:
        table.add_row("Weight size", f"{report.weight_bytes / 1e9:.1f} GB")
    if report.shard_count:
        table.add_row("Shards", str(report.shard_count))
    if report.architecture or report.model_type:
        table.add_row("Architecture", report.architecture or report.model_type)
    if report.context_length:
        table.add_row("Native context", f"{report.context_length:,}")
    if report.quantization:
        table.add_row("Quantization", report.quantization)
    if report.has_chat_template is not None:
        table.add_row("Chat template", "✅ มี" if report.has_chat_template else "❌ ไม่พบ")
    if report.capabilities:
        # อยู่ในตารางเดียวกับที่เหลือ ไม่แยกออกไป — คนอ่านตรงนี้เพื่อตัดสินใจว่าจะเอา
        # โมเดลนี้ไหม และความสามารถคือเหตุผลหลักที่เขาจะเอาหรือไม่เอา
        marks = {"yes": "✅", "likely": "🟡", "no": "❌", "server": "⚙️", "unknown": "❔"}
        order = ("tool_calling", "vision", "reasoning", "system_prompt", "json_mode", "streaming")
        labels = {
            "tool_calling": "Tool calling", "vision": "Vision", "reasoning": "Reasoning",
            "system_prompt": "System prompt", "json_mode": "JSON mode", "streaming": "Streaming",
        }
        for name in order:
            cap = report.capabilities.get(name)
            if not cap:
                continue
            table.add_row(labels[name], f"{marks.get(cap['status'], '·')} {cap['evidence']}")
        # 🟡 คือ "ต้องมีอะไรบางอย่างเพิ่ม" ซึ่งเป็นข้อมูลที่ตัดสินใจได้จริงกว่าเครื่องหมาย
        caveats = [
            f"  {labels[n]}: {report.capabilities[n]['caveat']}"
            for n in order
            if report.capabilities.get(n, {}).get("caveat")
            and report.capabilities[n]["status"] in ("likely", "yes", "no")
        ]
        if caveats:
            console.print(table)
            console.print("[dim]อ่านจากไฟล์ของโมเดล ยังไม่ได้รัน — สิ่งที่ต้องยืนยันตอนรัน:[/dim]")
            for line in caveats:
                console.print(f"[dim]{line}[/dim]")
            return
    if report.artifact_type in (ArtifactType.GGUF, ArtifactType.MIXED) and report.gguf_variants:
        variants = [v for v in report.gguf_variants if not v.is_mmproj and not v.is_mtp]
        mmproj = [v for v in report.gguf_variants if v.is_mmproj]
        table.add_row("GGUF variants", str(len(variants)) + (f" (+mmproj {len(mmproj)})" if mmproj else ""))
        if report.selected_gguf:
            table.add_row("Selected GGUF", report.selected_gguf)
    console.print(table)
    for warning in report.warnings:
        err_console.print(f"[yellow]⚠ {warning}[/yellow]")


@app.command()
def plan(
    model: str = typer.Argument(..., help="ลิงก์ Hugging Face หรือ org/model"),
    revision: Optional[str] = typer.Option(None, "--revision"),
    target: Optional[str] = typer.Option(
        None, "--target", help="target preset (เช่น dgx-spark-single) — ว่าง = เครื่องนี้ หรือ dgx-spark-single",
        autocompletion=_complete_target,
    ),
    no_llm: bool = typer.Option(False, "--no-llm", help="rule-based mode: ไม่เรียก LLM"),
    concurrency: int = typer.Option(1, "--concurrency", callback=_at_least(1),
                                    help="จำนวน request พร้อมกันที่จะรองรับ (≥ 1) — ใช้คิด KV/context ต่อคำขอ"),
    as_json: bool = typer.Option(False, "--json"),
    engine: Optional[str] = typer.Option(
        None, "--engine",
        help="เลือกรันไทม์เอง: vllm | sglang — ว่าง = ตามชนิดไฟล์ (GGUF→llama.cpp, safetensors→vLLM)"),
) -> None:
    """สร้าง Deployment Plan (ขั้นวางแผนของ deploy) — ยังไม่ generate สคริปต์

    ตัวตัดสินเดียวกับ `generate`/`deploy`: โมเดลที่ไม่ fit กับ target ไม่มีแผนให้ — บอกเหตุผล + ทางเลือกบน stderr แล้ว exit 3
    (`--json`: stdout ว่าง) · แผนที่ออกมาบอก verdict ของ fit กำกับไว้ · คำนวณ fit ไม่ได้ (ไม่รู้ขนาด weight) = แผนยังออก
    พร้อมคำเตือนบน stderr ว่าตัวเลขไม่ได้มาจากการคำนวณ

    Exit codes: 0 สำเร็จ, 1 input ผิด/รูปแบบ weight ที่ไม่รองรับ (MLX), 3 โมเดลไม่ fit, 4 ต้องการ token,
    5 ปัญหา provider/เครือข่าย
    """
    deployment_plan, fit = _plan_and_fit(model, revision=revision, target=target, no_llm=no_llm,
                                         concurrency=concurrency, engine=engine, interactive_ok=not as_json)
    if as_json:
        print(deployment_plan.model_dump_json(indent=2))
        return
    _render_plan(deployment_plan, fit)
    gb = lambda value: "?" if value is None else f"{value:.1f}"  # noqa: E731
    console.print(
        f"Fit: [bold]{fit.verdict.value}[/bold] · target {fit.target_name} · weights {gb(fit.weights_gb)} / "
        f"budget {gb(fit.budget_gb)} GB"
        + (f" · context สูงสุดที่ปลอดภัย {fit.max_safe_context:,}" if fit.max_safe_context else ""), highlight=False)


def _plan_and_fit(model: str, *, revision: Optional[str] = None, target: Optional[str] = None, no_llm: bool = False,
                  concurrency: int = 1, engine: Optional[str] = None, interactive_ok: bool = False):
    """ทั้งเส้นของ `lmds plan` จนได้ (แผน, fit) — CLI เรียกตรงนี้ และเครื่องมือ MCP `lmds_plan` เรียกด้วย no_llm=True เสมอ

    ทุกเหตุที่ไม่มีแผนให้ออกทางเดิม: ข้อความบน stderr + `typer.Exit` (1 input ผิด/ไม่รองรับ · 3 ไม่ fit · 4 token · 5 เครือข่าย)
    """
    from lmds.brain import MissingKey, make_provider
    from lmds.config import Settings
    from lmds.fit import Verdict

    _, report = _resolve_and_inspect(model, revision, interactive_ok=interactive_ok)
    _refuse_unsupported(report)
    fits = _compute_fits(report, [target] if target else [], concurrency)
    fit = fits[0]
    # ก่อนตั้ง provider/เรียก LLM — เดิม `plan` ไม่ดู verdict เลย: `lmds plan openai/gpt-oss-120b --target rtx-4090 --no-llm`
    # พิมพ์แผน context 8,192 แล้ว exit 0 ทั้งที่ generate/deploy กับ input เดียวกันหยุดที่ exit 3 (audit 2026-10-06) —
    # คนที่ใช้ plan เป็น dry-run ของ deploy ได้คำตอบตรงข้ามกับของจริง
    _refuse_no_fit(fit)

    provider = None
    if not no_llm:
        settings = Settings.load()
        if settings.provider is None:
            err_console.print(
                "[yellow]ยังไม่ได้ตั้งค่า LLM provider (lmds config set-provider ...) — ใช้ rule-based mode[/yellow]"
            )
        else:
            try:
                provider = make_provider(settings.provider, get_secret(settings.provider.name.value))
            except MissingKey as exc:
                err_console.print(f"[yellow]{exc} — ใช้ rule-based mode[/yellow]")

    deployment_plan = _build_plan_safe(report, fit, provider, engine=_engine_choice(engine))

    if fit.verdict is Verdict.UNKNOWN:
        # แผนยังออก (deploy ก็ยอมเหมือนกัน) แต่ context/slots ในแผนเป็นค่าอนุรักษ์นิยมที่ตั้งเอา ไม่ใช่ผลคำนวณ — ต้องบอก
        # stderr เสมอ: `--json` ต้องได้ JSON ของแผนล้วน ๆ บน stdout
        err_console.print(f"[yellow]⚠ คำนวณ fit ไม่ได้ (verdict: unknown) กับ target {fit.target_name}[/yellow] — "
                          "แผนนี้ไม่ได้ยืนยันว่าโมเดลใส่เครื่องได้ · context ในแผนเป็นค่าตั้งต้นแบบอนุรักษ์นิยม")
        for note in fit.notes:
            err_console.print(f"[dim]· {note}[/dim]", highlight=False)
    return deployment_plan, fit


def _refuse_no_fit(fit) -> None:
    """โมเดลไม่ fit กับ target = ไม่มีแผน: เหตุผล + ทางเลือกบน stderr แล้ว exit 3 (ช่องเดียวกับ generate/deploy)

    UNSUPPORTED (รูปแบบที่ไม่มี engine โหลดได้) ปกติถูก `_refuse_unsupported` หยุดก่อนด้วย exit 1 ตั้งแต่ยังไม่คิด fit —
    อยู่ในรายการนี้เป็นชั้นกันพลาด เผื่อ fit ตอบ unsupported โดย report ไม่ได้บอก: ต้องไม่มีแผนหลุดออกไปเหมือนกัน
    """
    from rich.markup import escape

    from lmds.fit import Verdict

    if fit.verdict not in (Verdict.NO_FIT, Verdict.NEEDS_SMALLER_QUANT, Verdict.UNSUPPORTED):
        return
    err_console.print(f"[red]โมเดลไม่ fit กับ target {fit.target_name} ({fit.verdict.value})[/red] — ไม่มีแผนให้")
    for note in fit.notes:
        err_console.print(f"[dim]· {escape(str(note))}[/dim]", highlight=False)
    for alt in fit.alternatives:
        err_console.print(f"[yellow]→ {escape(str(alt))}[/yellow]", highlight=False)
    raise typer.Exit(code=3)


def _render_plan(deployment_plan, fit) -> None:
    from lmds.brain import Confidence

    table = Table(title=f"Deployment Plan: {deployment_plan.model_id}", show_header=False)
    table.add_row("Generator", deployment_plan.generator)
    table.add_row("Revision (pinned)", deployment_plan.revision)
    table.add_row("Runtime", f"{deployment_plan.runtime.engine.value} — {deployment_plan.runtime.image_ref}")
    table.add_row("Topology", deployment_plan.topology.value + f"  (target: {fit.target_name})")
    table.add_row("Served name", deployment_plan.served_model_name)
    if deployment_plan.selected_gguf:
        table.add_row("GGUF file", deployment_plan.selected_gguf)
    table.add_row(
        "Serving",
        f"context {deployment_plan.serving.context:,} | max output {deployment_plan.serving.max_output_tokens:,} "
        f"| util {deployment_plan.serving.gpu_memory_utilization} | seqs {deployment_plan.serving.max_num_seqs}",
    )
    features = []
    if deployment_plan.tool_calling.enabled:
        features.append(f"tools ({deployment_plan.tool_calling.parser})")
    if deployment_plan.reasoning.enabled:
        features.append(f"reasoning ({deployment_plan.reasoning.parser})")
    if deployment_plan.multimodal.modalities:
        features.append("multimodal: " + ",".join(deployment_plan.multimodal.modalities))
    if deployment_plan.moe.experts:
        active = deployment_plan.moe.experts_active
        features.append(
            f"MoE {deployment_plan.moe.experts} experts"
            + (f" (เปิด {active}/token)" if active else "")
        )
    if deployment_plan.speculative.draft_files:
        features.append("MTP speculative decoding")
    table.add_row("Features", ", ".join(features) or "ไม่เปิด (ยังไม่มีหลักฐานยืนยัน parser)")
    if deployment_plan.serving.extra_flags:
        table.add_row("Extra flags", " ".join(deployment_plan.serving.extra_flags))
    if deployment_plan.runtime_assets:
        table.add_row(
            "Runtime files", ", ".join(a.filename for a in deployment_plan.runtime_assets) + " (อนุมัติแล้ว)"
        )
    if deployment_plan.assets_needing_approval:
        table.add_row(
            "รออนุมัติ", ", ".join(a.filename for a in deployment_plan.assets_needing_approval)
        )
    counts = {c: 0 for c in Confidence}
    for fact in deployment_plan.facts:
        counts[fact.confidence] += 1
    table.add_row(
        "Facts",
        f"verified {counts[Confidence.VERIFIED]} | inferred {counts[Confidence.INFERRED]} "
        f"| unverified {counts[Confidence.UNVERIFIED]}",
    )
    console.print(table)

    if deployment_plan.runtime.rationale:
        console.print(f"[dim]เหตุผล: {deployment_plan.runtime.rationale}[/dim]")
    for warning in deployment_plan.warnings:
        err_console.print(f"[yellow]⚠ {warning}[/yellow]")
    if deployment_plan.flags_needing_approval:
        err_console.print(
            "[red]ต้องอนุมัติก่อนใช้:[/red] " + ", ".join(deployment_plan.flags_needing_approval)
        )


@app.command()
def generate(
    model: str = typer.Argument(..., help="ลิงก์ Hugging Face หรือ org/model"),
    revision: Optional[str] = typer.Option(None, "--revision"),
    target: Optional[str] = typer.Option(None, "--target", help="target preset — ว่าง = เครื่องนี้/dgx-spark-single · dgx-spark-stacked = multi-node (2 เครื่อง)", autocompletion=_complete_target),
    output: str = typer.Option("./bundles", "--output", help="โฟลเดอร์ output ของ bundle"),
    no_llm: bool = typer.Option(False, "--no-llm", help="rule-based mode: ไม่เรียก LLM"),
    concurrency: int = typer.Option(1, "--concurrency", callback=_at_least(1),
                                    help="จำนวน request พร้อมกันที่จะรองรับ (≥ 1) — ใช้คิด KV/context ต่อคำขอ"),
    engine: Optional[str] = typer.Option(
        None, "--engine",
        help="เลือกรันไทม์เอง: vllm | sglang — ว่าง = ตามชนิดไฟล์ (GGUF→llama.cpp, safetensors→vLLM)"),
    gguf: Optional[str] = typer.Option(
        None, "--gguf",
        help="repo GGUF หลาย variant: เลือกไฟล์ด้วยชื่อเต็ม หรือชื่อ quant เช่น Q8_K_XL / Q4_K_M"),
) -> None:
    """สร้าง deployment bundle โดยไม่ถามยืนยัน: plan → render → quality gates → ZIP (เหมือน deploy --yes แต่ไม่ต่อรอง flag)

    Exit codes: 0 สำเร็จ, 1 input ผิด, 3 โมเดลไม่ fit, 4 ต้องการ token, 5 ปัญหา provider
    """

    from lmds.brain import MissingKey, make_provider
    from lmds.config import Settings
    from lmds.fit import Verdict

    source, report = _resolve_and_inspect(model, revision, interactive_ok=True)
    _refuse_unsupported(report)
    report = _ensure_gguf_selected(source, report, interactive=False, wanted=gguf or "")
    fit = _compute_fits(report, [target] if target else [], concurrency)[0]

    if fit.verdict in (Verdict.NO_FIT, Verdict.NEEDS_SMALLER_QUANT):
        err_console.print(f"[red]โมเดลไม่ fit กับ target {fit.target_name} ({fit.verdict.value})[/red]")
        for alt in fit.alternatives:
            err_console.print(f"[yellow]→ {alt}[/yellow]")
        raise typer.Exit(code=3)

    provider = None
    if not no_llm:
        settings = Settings.load()
        if settings.provider is not None:
            try:
                provider = make_provider(settings.provider, get_secret(settings.provider.name.value))
            except MissingKey as exc:
                err_console.print(f"[yellow]{exc} — ใช้ rule-based mode[/yellow]")
        else:
            err_console.print("[yellow]ยังไม่ได้ตั้งค่า provider — ใช้ rule-based mode[/yellow]")

    deployment_plan = _build_plan_safe(report, fit, provider, engine=_engine_choice(engine))

    bundle, results, delivered = _render_and_package(deployment_plan, report, fit, output)
    _render_plan(deployment_plan, fit)
    _render_gates(results)
    _render_delivery(bundle, delivered, native_prepare=_is_native_prepare(deployment_plan, fit),
                     stacked=deployment_plan.topology.value == "stacked",
                     assets=bool(deployment_plan.runtime_assets))


@app.command()
def adopt(
    container: str = typer.Argument("", help="ชื่อ container ที่รันอยู่ (ดูจาก docker ps)"),
    port: int = typer.Option(0, "--port", help="รับ process ที่ฟังอยู่ที่พอร์ตนี้ (ไม่ใช่ container)"),
    pid: int = typer.Option(0, "--pid", help="รับ process ตาม PID"),
    slug: str = typer.Option("", "--slug", help="ชื่อที่จะใช้ใน lmds (ว่าง = ตั้งให้จากของที่เจอ)"),
    output: str = typer.Option("./bundles", "--output"),
    take_over: bool = typer.Option(
        False, "--take-over",
        help="หยุด+disable systemd unit เดิมแล้วให้ LMDS คุมแทน (ต้องใช้ sudo)"),
) -> None:
    """รับโมเดลที่รันอยู่ก่อน LMDS เข้ามาอยู่ในระบบ — สร้าง controller จากของที่รันจริง

    ลูกค้าที่มี vLLM/llama.cpp รันอยู่ก่อนแล้วเพิ่งมาติดตั้ง LMDS: `lmds ps` เห็น container
    พวกนั้นและ stop/restart/logs ได้ แต่ทำอย่างอื่นไม่ได้เพราะไม่มี controller

    อ่าน image/env/mount/port/args จาก container ที่รันอยู่ แล้วเขียนเป็นสคริปต์ที่
    **รันคำสั่งเดิมซ้ำได้เป๊ะ** · ของที่รันอยู่ตอนนี้ไม่ถูกแตะต้อง
    """
    from rich.markup import escape

    from lmds.fleet import FleetError
    from lmds.fleet.adopt import adopt_process, adopt_with_report

    if not container and not port and not pid:
        err_console.print(
            "[red]ต้องบอกว่าจะรับตัวไหน[/red] — ชื่อ container, หรือ --port / --pid "
            "สำหรับ process ที่รันตรง ๆ (ดูรายชื่อ: lmds ps)"
        )
        raise typer.Exit(code=1)

    # process ที่รันตรง ๆ ใต้ systemd ที่ลูกค้าเขียนเอง เจอพอ ๆ กับ container
    if port or pid:
        try:
            path, proc = adopt_process(pid=pid, port=port, slug=slug, output=Path(output))
        except FleetError as exc:
            err_console.print(f"[red]{exc}[/red]")
            raise typer.Exit(code=1) from None

        name = slug or (proc.model or f"pid-{proc.pid}").replace("_", "-").lower()
        console.print(f"[green]รับ process {proc.pid} เข้าระบบแล้ว[/green] → [bold]{name}[/bold]")
        console.print(f"[dim]engine:  {proc.engine} (native)[/dim]")
        console.print(f"[dim]binary:  {proc.exe}[/dim]")
        console.print(f"[dim]weights: {proc.model_path or '(ไม่ระบุใน argv)'}[/dim]")
        console.print(f"[dim]port:    {proc.port} · context: {proc.context or 'ไม่ระบุ'}[/dim]")
        console.print(f"[dim]สคริปต์: {path}[/dim]")
        for note in proc.notes:
            console.print(f"[yellow]  · {escape(note)}[/yellow]", soft_wrap=True)
        if proc.unit:
            console.print(f"\n[yellow]process นี้เป็นของ {proc.unit}[/yellow]")
            if take_over:
                _take_over_unit(proc.unit)
            else:
                console.print(
                    f"[dim]unit เดิมยังคุมอยู่ — LMDS start จะชน port {proc.port} · "
                    f"ให้ LMDS คุมแทนด้วย: lmds adopt --port {proc.port} --take-over[/dim]"
                )
        console.print(
            "\n[dim]ทำได้: start · stop · restart · status · logs · test-text · "
            "client-config · network-info[/dim]"
        )
        console.print(
            "[dim]ไม่มี download/verify-files — weight เป็น path ที่คุณจัดการเอง[/dim]"
        )
        return

    try:
        report = adopt_with_report(container, slug=slug, output=Path(output))
    except FleetError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    info, path = report.adopted, report.controller

    name = report.slug
    console.print(f"[green]รับ {info.container} เข้าระบบแล้ว[/green] → [bold]{name}[/bold]")
    console.print(f"[dim]image:   {info.image}[/dim]")
    console.print(f"[dim]model:   {info.model or '(อ่านจาก env/argv ไม่ได้)'}[/dim]")
    # ไม่มี "ชื่อเดิม" ให้เทียบเหมือนสาขา process: container ไม่ได้จดชื่อที่เสิร์ฟไว้ที่ไหน
    # ชื่อที่เปลี่ยนแล้วแสดงอยู่ในบรรทัด "รับ … เข้าระบบแล้ว → <slug>" ข้างบนอยู่แล้ว
    # port = ฝั่งเครื่อง (ตัวที่ health/gateway ใช้) · ข้างใน container ต่างเลขก็บอกด้วย จะได้ไม่งงกับ --port บน argv
    inside = f" (ใน container: {info.container_port})" if info.container_port not in (0, info.port) else ""
    console.print(f"[dim]port:    {info.port}{inside} · context: {info.context or 'ไม่ระบุ'}[/dim]")
    console.print(f"[dim]สคริปต์: {path}[/dim]")
    for note in report.notes:
        console.print(f"[dim]  · {escape(note)}[/dim]", soft_wrap=True)
    if report.replaced:
        # generator ของ adopt เปลี่ยนไปเรื่อย ๆ และสคริปต์เดิมอาจถูกแก้มือ — ต้อง diff ก่อนเชื่อ ไม่ใช่เขียนทับเงียบ ๆ
        console.print(f"\n[yellow]controller เดิมต่างจากตัวที่สร้างใหม่[/yellow] — เก็บของเดิมไว้ที่ "
                      f"{escape(report.replaced)}", soft_wrap=True)
        console.print(f"[dim]ดูว่าต่างตรงไหนก่อน restart: diff {escape(report.replaced)} {escape(str(path))}[/dim]",
                      soft_wrap=True)
    if report.not_reproduced:
        # ทุกข้อที่ docker run ในสคริปต์ไม่เหมือนของเดิม — stop ของสคริปต์ลบ container เดิมทิ้ง จึงต้องรู้ก่อนกด
        console.print(f"\n[yellow]⚠ ต่างจาก container เดิม {len(report.not_reproduced)} ข้อ[/yellow] "
                      f"[dim](จดไว้ที่หัวสคริปต์และใน MODEL_PROFILE.yaml ด้วย)[/dim]")
        for line in report.not_reproduced:
            console.print(f"[yellow]  · {escape(line)}[/yellow]", soft_wrap=True)
    console.print("\n[dim]ทำได้: start · stop · restart · status · logs · test-text · client-config[/dim]")
    console.print("[dim]ไม่มี download/verify-files — weight ของ container นี้เป็น path ที่คุณจัดการเอง[/dim]")




def _take_over_unit(unit: str) -> None:
    """หยุด+disable unit เดิมเพื่อให้ LMDS คุมแทน — ทำเมื่อผู้ใช้สั่งเท่านั้น

    unit ที่ตั้ง Restart=always จะแย่ง port กลับทุกครั้งที่ LMDS stop · ปล่อยไว้แล้ว
    ผู้ใช้จะเห็นอาการ "start แล้วแต่ตัวที่ตอบไม่ใช่ของ LMDS" ซึ่งไล่หาสาเหตุยากมาก
    """
    import subprocess

    console.print(f"หยุดและ disable [bold]{unit}[/bold] …")
    result = subprocess.run(
        ["sudo", "-n", "systemctl", "disable", "--now", unit],
        capture_output=True, text=True,
    )
    if result.returncode == 0:
        console.print(f"[green]{unit} ถูกปิดแล้ว[/green] — LMDS คุม port นี้ต่อได้")
        console.print(f"[dim]ย้อนกลับ: sudo systemctl enable --now {unit}[/dim]")
        return
    err_console.print(
        f"[yellow]ปิด {unit} ไม่สำเร็จ[/yellow] ({(result.stderr or '').strip()[:120]})\n"
        f"สั่งเองได้: sudo systemctl disable --now {unit}"
    )

def _rebuild_refused(slug: str, why: str, redeploy: bool = True) -> None:
    """rebuild ที่ทำให้ตรงของเดิมไม่ได้ต้อง *ไม่ทำ* — เดาแล้วเขียนทับคือได้ bundle อีกใบในชื่อเดิม"""
    from rich.markup import escape

    err_console.print(f"[red]rebuild {slug} ไม่ได้:[/red] {escape(why)}")
    err_console.print("[dim]ไม่มีไฟล์ไหนถูกเขียน"
                      + (f" · ตั้งใจเปลี่ยนจริง: lmds deploy <โมเดล> --name {slug} พร้อม --target/--engine/--task ที่ต้องการ"
                         if redeploy else "") + "[/dim]")
    raise typer.Exit(code=1)


def _recorded_assets(controller_text: str) -> list:
    """ไฟล์ runtime ภายนอกที่ผู้ใช้อนุมัติไว้กับ bundle นี้ — profile ไม่ได้จด อยู่ในตาราง ASSET_* ของ controller เดิม"""
    from lmds.brain import RuntimeAsset
    from lmds.fleet.refresh import _bash_array

    names = _bash_array(controller_text, "ASSET_FILES") or []
    urls = _bash_array(controller_text, "ASSET_URLS") or []
    shas = _bash_array(controller_text, "ASSET_SHAS") or []
    return [
        RuntimeAsset(filename=name, url=urls[i] if i < len(urls) else "",
                     sha256=(shas[i] if i < len(shas) and shas[i] not in ("", "None") else None))
        for i, name in enumerate(names)
    ]


def _carry_recorded_plan(plan, profile: dict, old_assets: list) -> None:
    """เอาสิ่งที่ profile จดไว้และเป็น *การตัดสินใจของผู้ใช้* หรือ *ข้อเท็จจริงของ bundle ใบนี้* กลับเข้าแผน (ก่อน harden)

    harden ยังเป็นด่านสุดท้ายเหมือนทุกทาง — ค่าที่เอากลับมาถูกบีบตาม fit/allowlist ปัจจุบันได้ ผู้เรียกจึงเทียบผลหลัง harden
    กับของเดิมแล้วบอกผู้ใช้ทุกค่าที่ไม่ตรง (ดู `rebuild`)
    """
    from lmds.brain.plan_schema import Multimodal, Serving

    model = profile.get("model") or {}
    serving = profile.get("serving") or {}
    features = profile.get("features") or {}

    if model.get("served_name"):
        plan.served_model_name = str(model["served_name"])
    recorded = {k: serving[k] for k in ("context", "max_output_tokens", "gpu_memory_utilization", "kv_cache_dtype",
                                        "max_num_seqs", "extra_flags") if serving.get(k) is not None}
    if isinstance(serving.get("extra_env"), dict):
        # ของเดิมชนะค่าที่ตรรกะปัจจุบันเสนอในคีย์เดียวกัน · คีย์ใหม่ที่ตรรกะปัจจุบันเพิ่ม (เช่น env ของ NVFP4 บน GB10) ยังได้มา
        recorded["extra_env"] = {**plan.serving.extra_env, **{str(k): str(v) for k, v in serving["extra_env"].items()}}
    # ผ่าน schema เดียวกับแผนทั่วไป — profile ที่แก้มือเป็นค่าที่เป็นไปไม่ได้ (context 0 · gpu-util 7) ต้องไม่ไหลลง controller
    plan.serving = Serving.model_validate({**plan.serving.model_dump(), **recorded})

    # parser: ตรรกะปัจจุบัน (สูตรที่รันผ่านจริง > กฎตระกูล) ชนะเมื่อมีคำตอบ — นั่นคือเหตุผลที่คนสั่ง rebuild · แต่ parser ที่ bundle
    # เดิมมี (LLM หาให้ตอน deploy) และตรรกะปัจจุบันไม่รู้จัก ต้องไม่หาย: tool calling ที่เคยใช้ได้จะดับเงียบ ๆ หลัง rebuild
    for key, cfg in (("tool_calling", plan.tool_calling), ("reasoning", plan.reasoning)):
        old = features.get(key) or {}
        if old.get("enabled") and old.get("parser") and not cfg.parser:
            cfg.enabled, cfg.parser = True, str(old["parser"])
            if key == "tool_calling" and old.get("chat_template_override"):
                cfg.chat_template_override = str(old["chat_template_override"])
    # projector ที่เลือกไว้เป็นของ bundle ใบนี้ — harden เก็บไว้ถ้าไฟล์ยังมีจริงใน repo ไม่มีแล้วถึงเลือกใหม่
    old_mm = features.get("multimodal") or {}
    if old_mm.get("projector_files") or old_mm.get("modalities"):
        plan.multimodal = Multimodal(modalities=list(old_mm.get("modalities") or []),
                                     projector_files=list(old_mm.get("projector_files") or []))
    native_dir = (profile.get("target") or {}).get("llamacpp_dir")
    if native_dir:
        plan.runtime.native_dir = str(native_dir)
    # ที่ยังรออนุมัติก็ยังรออยู่ · ไฟล์ runtime ที่ controller เดิมใช้ถูกเสนอกลับเข้าคิว ให้ harden ตรวจ URL/ชื่อไฟล์ซ้ำก่อน
    plan.flags_needing_approval = [str(f) for f in (profile.get("flags_needing_approval") or [])]
    known = {a.filename for a in [*plan.runtime_assets, *plan.assets_needing_approval]}
    plan.assets_needing_approval = [*plan.assets_needing_approval, *[a for a in old_assets if a.filename not in known]]


def _replay_recorded_approvals(plan, recorded_flags: list, old_assets: list) -> list[str]:
    """การอนุมัติที่ผู้ใช้ให้ไว้ตอน deploy ผูกกับ bundle ใบนี้ — harden รอบใหม่ย้ายทุกตัวกลับไปรออนุมัติ ต้องคืนให้

    คืนเฉพาะของที่ *อยู่ใน bundle เดิมจริง*: flag ที่ profile จดไว้ใน serving.extra_flags (ของนอก allowlist เข้าไปอยู่ตรงนั้นได้
    ทางเดียวคือผู้ใช้อนุมัติ) และไฟล์ที่ controller เดิมมีในตาราง ASSET_* ด้วย URL เดียวกัน · ของใหม่ที่ตรรกะปัจจุบันเสนอ
    (สูตรเพิ่มไฟล์) ไม่ถูกอนุมัติแทนผู้ใช้
    """
    from lmds.brain import apply_asset_approvals, apply_flag_approvals

    kept: list[str] = []
    flags = [f for f in recorded_flags if f in plan.flags_needing_approval]
    if flags:
        apply_flag_approvals(plan, flags)
        kept += flags
    urls = {a.filename: a.url for a in old_assets}
    names = [a.filename for a in plan.assets_needing_approval if urls.get(a.filename) == a.url]
    if names:
        apply_asset_approvals(plan, names)
        kept += names
    return kept


@app.command()
def rebuild(
    slug: str = typer.Argument(..., help="ชื่อ bundle ที่จะสร้างใหม่", autocompletion=_complete_slug),
    output: Optional[str] = typer.Option(
        None, "--output",
        help="ปลายทาง (ว่าง = ที่เดิมของ bundle · in-place — controller ที่ start/publish อ่านจะได้ตัวใหม่)"),
) -> None:
    """สร้าง bundle *ใบที่สั่ง* ใหม่ด้วยตรรกะปัจจุบัน ที่เดิม ชื่อเดิม — เก็บค่าที่เคยตัดสินใจไว้ ไม่ต้องเดินผ่าน wizard อีก

    ใช้เมื่อ bundle เก่าใช้ไม่ได้เพราะสิ่งที่อยู่นอกเหนือค่าที่ตั้ง เช่น image ที่ tag หายไป
    หรือ template รุ่นใหม่มีคำสั่ง/ตัวกันพลาดที่ของเก่าไม่มี

    คงไว้ตาม MODEL_PROFILE.yaml: ชื่อ/โฟลเดอร์ · target + topology · engine · task · ไฟล์ GGUF ที่เลือก · ชื่อที่เสิร์ฟ ·
    context / slots / max output / gpu-util / kv dtype / extra flags / env · flag และไฟล์ runtime ที่อนุมัติไว้ · projector ·
    parser ที่ bundle เดิมมีและตรรกะปัจจุบันไม่มีคำตอบ · `bundle.env` / `bundle.args` / `cluster.env` / API key ไม่ถูกแตะ
    (port และ image ที่ตั้งด้วย `lmds set` อยู่ในนั้น)

    คำนวณใหม่ตามตรรกะปัจจุบัน (ไม่เรียก LLM ซ้ำ): image + digest · parser เมื่อสูตร/กฎตระกูลมีคำตอบ · MoE/MTP จากไฟล์จริง ·
    ตัวกันพลาดในสคริปต์ · ทุกค่าที่ออกมาไม่ตรงของเดิมถูกพิมพ์บอก

    ทำให้ตรงของเดิมไม่ได้ (profile ไม่ได้จด engine · target เดิมหายแล้วเครื่องนี้ให้ topology/หน่วยความจำคนละแบบ · bundle จาก
    `lmds adopt`) = ปฏิเสธ exit 1 ไม่เขียนอะไร — ไม่เดา

    Exit codes: 0 สำเร็จ · 1 ไม่พบ bundle / rebuild ให้ตรงของเดิมไม่ได้ / input ที่วางแผนไม่ได้ · 2 ไม่ผ่าน gates ·
    4 ต้องการ token · 5 เครือข่าย/Hub
    """
    from pathlib import Path as _Path

    from pydantic import ValidationError

    from lmds.brain import PlanError
    from lmds.brain.orchestrator import harden_plan
    from lmds.brain.plan_schema import Engine
    from lmds.brain.rulebased import topology_for_target
    from lmds.fleet import bundle_profile, find
    from lmds.fleet.consistency import controller_state
    from lmds.inspector.report import ArtifactType

    server = find(slug)
    if server is None or not server.controller:
        err_console.print(f"[red]ไม่พบ bundle: {slug}[/red] — ดูรายชื่อ: lmds list")
        raise typer.Exit(code=1)
    controller = _Path(server.controller)
    # ตัวตนของ bundle คือ *โฟลเดอร์* ของมัน ไม่ใช่ slug ที่คิดจากชื่อ repo — เดิมไม่ส่งชื่อให้ renderer ชื่อจึงถูกคิดใหม่จาก
    # repo id: `rebuild qwen3-32b-stacked` ไปเขียนทับ `qwen3-32b` (ใบ single) เป็น stacked และ `rebuild prod-chat` (deploy ด้วย
    # --name) ไปงอกโฟลเดอร์ `qwen3-32b` ใหม่ ทั้งคู่รายงานสำเร็จโดยใบที่สั่งไม่ถูกแตะเลย (audit 2026-10-06)
    folder = controller.parent.name
    # in-place: controller = <output>/<slug>/<slug>-single.sh → output คือ parent ของโฟลเดอร์ slug
    output = output or str(controller.parent.parent)
    profile = bundle_profile(server.controller)
    if not profile:
        err_console.print(f"[red]อ่าน MODEL_PROFILE.yaml ของ {slug} ไม่ได้[/red] — สร้างใหม่ด้วย lmds deploy")
        raise typer.Exit(code=1)
    if controller_state(profile, controller)["state"] == "adopted":
        # bundle ที่รับช่วงมาไม่มี template — rebuild เคยวาง <slug>-single.sh ของ LMDS ลงข้าง -adopted.sh แล้วเขียนทับ profile
        # (ที่อยู่ weight / container ต้นทางหาย) = เปลี่ยนของที่เจ้าของเดิมตั้งไว้ให้ "เข้ารูป" โดยไม่มีใครสั่ง
        _rebuild_refused(slug, "bundle นี้มาจาก lmds adopt (รับช่วง container/process ที่มีอยู่เดิม) — ไม่มี template ให้ regenerate · "
                               "เขียน controller ของมันใหม่ด้วย lmds adopt", redeploy=False)

    model = (profile.get("model") or {})
    runtime = profile.get("runtime") or {}
    serving = profile.get("serving") or {}
    recorded_target = profile.get("target") or {}
    model_id, revision = model.get("id") or "", model.get("revision") or None
    target = recorded_target.get("name") or ""
    if not model_id:
        err_console.print("[red]profile ไม่มี model.id — สร้างใหม่ด้วย lmds deploy[/red]")
        raise typer.Exit(code=1)

    # target เดิมอาจไม่ใช่ preset — "this-machine" (deploy โดยไม่ใส่ --target บนเครื่องที่มี GPU) หรือชื่อที่เลิกใช้แล้ว ·
    # เมื่อก่อน _compute_fits จะโยน error แล้ว rebuild ตายทั้งคำสั่ง แปลว่า bundle พวกนั้นอัปเดตด้วย rebuild ไม่ได้เลย ·
    # ถอยไป auto-detect ได้ แต่ผลต้องให้ topology/หน่วยความจำแบบเดิม (ตรวจข้างล่าง) ไม่งั้นคือ bundle อีกใบ
    from lmds.fit import PRESETS
    if target and target not in PRESETS:
        console.print(f"[yellow]target เดิม '{target}' ไม่ใช่ preset ที่รู้จักแล้ว[/yellow] — "
                      f"ใช้ auto-detect ตามฮาร์ดแวร์เครื่องนี้แทน")
        target = ""

    old_image = runtime.get("image") or ""
    recorded_engine = str(runtime.get("engine") or "").strip().lower()
    recorded_topology = str(profile.get("topology") or "").strip().lower()
    # profile รุ่นก่อนมี embed/rerank ไม่ได้จด task — bundle พวกนั้นเป็น chat เสมอ จึงไม่ใช่การเดา
    recorded_task = model.get("task") if model.get("task") in ("generate", "embed", "rerank") else "generate"
    console.print(f"สร้าง [bold]{folder}[/bold] ใหม่ที่เดิมจากค่าเดิม — {model_id} · target {target or 'อัตโนมัติ'}"
                  + (f" · {recorded_engine}" if recorded_engine else "")
                  + (f" · {recorded_task}" if recorded_task != "generate" else ""))

    source, report = _resolve_and_inspect(model_id, revision, interactive_ok=True)
    _refuse_unsupported(report)
    if model.get("selected_gguf"):
        # inspect ซ้ำด้วยไฟล์ที่ profile เคยเลือกไว้ — repo ที่มีหลาย variant จะไม่เลือกให้เอง
        # แล้วไม่มีใครเปิด GGUF header เลย: architecture / context / kv dims / MoE หายหมด
        # (ตั้ง selected_gguf ทีหลังไม่ช่วย เพราะ header ถูกอ่านตอน inspect เท่านั้น)
        from dataclasses import replace as dc_replace

        from lmds.inspector import HfClient, HfError, inspect_model

        if report.selected_gguf != model["selected_gguf"]:
            try:
                report = inspect_model(
                    dc_replace(source, filename=model["selected_gguf"]),
                    HfClient(token=get_secret("hf")),
                )
            except HfError as exc:
                console.print(f"[yellow]อ่าน header ของ {model['selected_gguf']} ไม่ได้ ({exc}) — "
                              f"ใช้ค่าที่ profile เก็บไว้แทน[/yellow]")
        report.selected_gguf = model["selected_gguf"]
    report = _ensure_gguf_selected(source, report, interactive=False)

    # งานของโมเดล (generate/embed/rerank) ถูกตัดสินตอน deploy — `--task embed` ที่ผู้ใช้ใส่เพราะ inspector เดาผิดอยู่ใน profile
    # ไม่ได้อยู่ใน repo · เดิม rebuild เชื่อ inspector รอบใหม่ → bundle embedding กลับไปเสิร์ฟ chat (`--runner pooling` หาย)
    if report.task != recorded_task:
        console.print(f"[dim]· งานของ bundle นี้คือ {recorded_task} (inspector รอบนี้อ่านได้ {report.task}) — คงตามที่ bundle "
                      f"ถูกสร้างไว้ · จะเปลี่ยน: lmds deploy {model_id} --task {report.task} --name {folder}[/dim]")
        report.task = recorded_task

    # engine: safetensors เสิร์ฟได้ทั้ง vLLM และ SGLang — เดิมไม่ส่งต่อ engine ที่ profile จด bundle SGLang จึงกลายเป็น vLLM
    engine = None
    if report.artifact_type is not ArtifactType.GGUF:
        if not recorded_engine:
            _rebuild_refused(slug, "MODEL_PROFILE.yaml ไม่ได้จด runtime.engine — safetensors เสิร์ฟได้ทั้ง vLLM และ SGLang "
                                   "เลือกแทนให้ไม่ได้")
        try:
            engine = Engine(recorded_engine)
        except ValueError:
            _rebuild_refused(slug, f"runtime.engine ใน MODEL_PROFILE.yaml คือ '{recorded_engine}' ซึ่งไม่ใช่ engine ที่รู้จัก")

    # llama.cpp: --ctx-size คือก้อนรวมของทุก slot และเพดานของ harden = ค่าต่อ slot × concurrency ของ fit — คิด fit ที่จำนวน
    # slot เดิม ไม่งั้น bundle ที่ deploy ด้วย --concurrency 4 ถูกบีบ context เหลือหนึ่งในสี่โดย slot ยังเป็นสี่
    slots = serving.get("max_num_seqs")
    concurrency = slots if (recorded_engine == "llamacpp" and isinstance(slots, int) and not isinstance(slots, bool)
                            and slots >= 1) else 1
    fit = _compute_fits(report, [target] if target else [], concurrency)[0]

    now_topology = topology_for_target(fit.target_name).value
    if recorded_topology and now_topology != recorded_topology:
        _rebuild_refused(slug, f"bundle นี้เป็น {recorded_topology} แต่ target ที่ใช้ได้ตอนนี้ ({fit.target_name}) ให้ {now_topology} "
                               f"— target เดิม '{recorded_target.get('name') or '?'}' ไม่ใช่ preset ที่รู้จักแล้ว")
    recorded_memory = str(recorded_target.get("memory_model") or "")
    if recorded_memory and fit.memory_model.value != recorded_memory:
        _rebuild_refused(slug, f"bundle นี้สร้างให้เครื่องแบบ {recorded_memory} memory แต่ target ที่ใช้ได้ตอนนี้ ({fit.target_name}) "
                               f"เป็น {fit.memory_model.value} — image และวิธีรัน engine คนละชุดกัน · rebuild บนเครื่องที่ bundle นี้ใช้จริง")

    # ไม่เรียก LLM ซ้ำ — แผนเดิมถูกตรวจและอนุมัติไปแล้ว เอาค่ากลับมาแล้วให้ harden จัดการ
    # ส่วนที่ระบบเป็นเจ้าของ (image, ตัวกันพลาด) ตามตรรกะปัจจุบัน
    plan = _build_plan_safe(report, fit, None, engine=engine)
    old_assets = _recorded_assets(controller.read_text(encoding="utf-8", errors="replace"))
    try:
        _carry_recorded_plan(plan, profile, old_assets)
    except (ValidationError, TypeError, ValueError) as exc:
        _rebuild_refused(slug, f"ค่าใน MODEL_PROFILE.yaml ใช้ไม่ได้ ({str(exc).splitlines()[0][:160]}) — แก้ profile หรือ deploy ใหม่")
    # build_plan harden ไปรอบหนึ่งแล้วด้วยค่าที่มันคิดเอง — warning จากรอบนั้นพูดถึงตัวเลข
    # ที่เราเพิ่งเขียนทับไป การแสดงมันต่อคือเล่าการตัดสินใจที่ไม่ได้เกิดขึ้นจริง · ที่ถูกคือคำเตือนที่ bundle เดิมจดไว้
    # (มันพูดถึงค่าที่เราเพิ่งเอากลับมา) — เดิมล้างเป็น [] แล้ว profile/README หลัง rebuild ไม่เหลือแม้แต่ "โมเดล embedding —
    # ไม่มี chat" หรือที่มาของสูตร · ของใหม่จาก harden รอบนี้ต่อท้าย และเป็นชุดเดียวที่พิมพ์ให้ดู
    recorded_warnings = [str(w) for w in (profile.get("warnings") or [])]
    plan.warnings = list(recorded_warnings)
    try:
        plan = harden_plan(plan, report, fit)
    except PlanError as exc:
        _plan_refused(exc)
    recorded_flags = [str(f) for f in (serving.get("extra_flags") or [])]
    kept = _replay_recorded_approvals(plan, recorded_flags, old_assets)
    if kept:
        console.print("[dim]· คงการอนุมัติที่ให้ไว้กับ bundle นี้: " + ", ".join(kept) + "[/dim]")
    plan.warnings = list(dict.fromkeys(plan.warnings))

    # ด่านสุดท้ายก่อนเขียน: ตัวตนของ bundle ต้องออกมาเหมือนเดิม — harden แก้ engine/topology ตามข้อเท็จจริงได้ (repo เปลี่ยนชนิดไฟล์
    # · profile แก้มือ) ซึ่งถูกต้องสำหรับ deploy ใหม่ แต่สำหรับ rebuild แปลว่ากำลังจะเขียน bundle อีกใบทับใบนี้
    identity = [
        ("engine", recorded_engine, plan.runtime.engine.value),
        ("topology", recorded_topology, plan.topology.value),
        ("task", recorded_task, plan.task),
        ("ไฟล์ GGUF", str(model.get("selected_gguf") or ""), str(plan.selected_gguf or "")),
        ("ชื่อที่เสิร์ฟ", str(model.get("served_name") or ""), plan.served_model_name),
    ]
    broken = [f"{what}: {was} → {now}" for what, was, now in identity if was and was != now]
    if broken:
        _rebuild_refused(slug, "ผลที่ได้จะไม่ใช่ bundle ใบเดิม (" + " · ".join(broken) + ")")

    if plan.runtime.image_ref != old_image:
        console.print(f"[yellow]image เปลี่ยน:[/yellow] {old_image or '(ไม่มี)'} → "
                      f"[bold]{plan.runtime.image_ref}[/bold]")
    drift = [f"{label} {serving[key]} → {getattr(plan.serving, key)}"
             for key, label in (("context", "context"), ("max_num_seqs", "slots"), ("max_output_tokens", "max output"),
                                ("gpu_memory_utilization", "gpu-util"), ("kv_cache_dtype", "kv dtype"))
             if serving.get(key) is not None and serving[key] != getattr(plan.serving, key)]
    lost = [f for f in recorded_flags if f not in plan.serving.extra_flags]
    if lost:
        drift.append("flag ที่ไม่ได้ตามมา: " + " ".join(lost))
    if drift:
        console.print("[yellow]ต่างจากของเดิม:[/yellow] " + " · ".join(drift) + " — เหตุผลอยู่ในรายการข้างล่าง", highlight=False)
    for warning in plan.warnings:
        if warning not in recorded_warnings:
            console.print(f"[dim]· {warning}[/dim]", highlight=False)

    bundle, results, delivered = _render_and_package(plan, report, fit, output, slug=folder)
    _render_gates(results)
    _render_delivery(bundle, delivered, native_prepare=_is_native_prepare(plan, fit),
                     stacked=plan.topology.value == "stacked",
                     assets=bool(plan.runtime_assets))
    console.print(f"\n[dim]ส่งไปเครื่องอื่น: [bold]lmds node push <เครื่อง> {bundle.directory.name}[/bold][/dim]")


# ขั้นของ smoke test — เรียงตามที่ต้องเป็นจริง ล้มขั้นไหนก็หยุดตรงนั้น
# (verify ไฟล์ที่โหลดไม่จบ หรือ test-text กับ server ที่ยังไม่ขึ้น ไม่มีความหมาย)
SMOKE_STEPS = [
    ("download", "โหลด weight (resume ได้)"),
    ("verify-files", "ตรวจไฟล์ครบและถูกต้อง"),
    ("start", "สตาร์ต server"),
    ("test-text", "ถามจริงแล้วดูว่าตอบไหม"),
]
# ขั้นที่แตะไฟล์ weight หรือวงจรชีวิตของ server — ข้ามทั้งหมดเมื่อโมเดลเสิร์ฟอยู่ก่อน smoke เริ่ม (ดู _run_smoke)
_SMOKE_LIFECYCLE = ("download", "verify-files", "start")


@app.command()
def smoke(
    slug: str = typer.Argument(..., help="ชื่อ bundle", autocompletion=_complete_slug),
    node: str = typer.Option("", "--on", help="รันบนเครื่องอื่นในทะเบียน (ว่าง = เครื่องนี้)",
                             autocompletion=_complete_node),
    keep: bool = typer.Option(False, "--keep", help="ไม่ต้อง stop ตอนจบ (ปล่อยให้รันต่อ)"),
    skip_download: bool = typer.Option(False, "--skip-download", help="ข้ามขั้นโหลด (ไฟล์ครบแล้ว)"),
) -> None:
    """พิสูจน์ว่า bundle นี้รันได้จริง: download → verify → start → test-text → stop

    gate ทั้ง 12 ด่านตรวจได้แค่ว่า *สคริปต์ถูกต้อง* — ไม่ได้บอกว่ารันแล้วได้คำตอบจริง
    ทุกบั๊กใหญ่ที่เจอในรอบนี้ (image ที่ tag ไม่มีอยู่, head container ไม่เคยขึ้น,
    ชุดทดสอบไปโดนโมเดลอื่น) ผ่าน gate หมดแล้วไปตายตอนรัน

    โมเดลที่ **รันอยู่ก่อนแล้ว** ไม่ถูก start ซ้ำและไม่ถูก stop: ข้าม download/verify-files/start แล้วรันเฉพาะ test-text
    กับตัวที่เสิร์ฟอยู่ — smoke หยุดเฉพาะ server ที่รอบนี้ start เอง · อยากพิสูจน์ครบทั้งสาย: `lmds stop <slug>` ก่อน

    exit 0 ผ่านทุกขั้นที่รัน · 2 ล้มบางขั้น (บอกว่าขั้นไหนและ log ท้าย) หรืออ่านสถานะของเครื่องปลายทางไม่ได้
    """
    if _run_smoke(slug, node=node, keep=keep, skip_download=skip_download):
        raise typer.Exit(code=2)


def _smoke_was_running(slug: str, node: str) -> bool:
    """โมเดลนี้เสิร์ฟอยู่ *ก่อน* smoke แตะอะไรไหม — ตัวตัดสินเดียวกับที่ `lmds ps` และ hub ใช้

    เครื่องนี้: `fleet.find()` (pid/container จริง) · เครื่องอื่น: `lmds agent info` ของเครื่องนั้น · ถามไม่ได้ = NodeError
    ขึ้นไปให้ผู้เรียกหยุด — เดาว่า "ไม่ได้รัน" คือทางที่จบด้วยการ stop โมเดลของคนอื่น
    """
    if node:
        from lmds.nodes import find, probe

        target = find(node)
        if target is None:
            err_console.print(f"[red]ไม่รู้จักเครื่อง '{node}'[/red]")
            raise typer.Exit(code=1)
        models = (probe(target) or {}).get("models") or []
        return any(m.get("slug") == slug and m.get("running") for m in models if isinstance(m, dict))
    from lmds.fleet import find

    server = find(slug)
    if server is None or not server.controller:
        err_console.print(f"[red]ไม่พบ bundle: {slug}[/red]")
        raise typer.Exit(code=1)
    return bool(getattr(server, "running", False))


def _run_smoke(slug: str, node: str = "", keep: bool = False, skip_download: bool = False) -> str:
    """เดินทุกขั้นของ smoke แล้วคืน *ชื่อขั้นที่ล้ม* (ว่าง = ผ่านหมด)

    แยกตัวเดินออกจากคำสั่ง `smoke` เพราะ `deploy --smoke` ต้องเรียกของเดียวกัน แต่แปลผล
    เป็น exit code คนละชุด — ถ้า deploy ไปเรียกคำสั่ง `smoke()` ตรง ๆ typer.Exit(2) ของมัน
    จะโผล่ออกมาเป็น exit 2 ของ deploy ซึ่งสัญญาไว้ว่าแปลว่า "ไม่ผ่าน quality gates"
    คนละเรื่องกันคนละทางแก้ (ของ smoke คือรันแล้วพัง ของ gates คือสคริปต์ผิดตั้งแต่ยังไม่รัน)

    กติกาของ stop: **หยุดเฉพาะ server ที่รอบนี้สั่ง start เอง** · เดิมเรียก `stop` เสมอ "คืนเครื่องให้อยู่สภาพเดิม" โดยไม่เคยดูว่า
    สภาพเดิมคืออะไร — `lmds smoke <slug>` กับโมเดลที่เสิร์ฟอยู่: `start` ของ controller ปฏิเสธ ("กำลังรันอยู่ — รัน stop ก่อน")
    smoke จดว่าล้มแล้ว stop มันทิ้ง (audit 2026-10-06) · controller ที่ start ซ้ำได้ยิ่งแย่: รายงาน "ผ่านทุกขั้น" แล้วฆ่าเหมือนกัน
    """
    where = node or "เครื่องนี้"
    try:
        was_running = _smoke_was_running(slug, node)
    except typer.Exit:
        raise           # ไม่รู้จักเครื่อง / ไม่พบ bundle = input ผิด (exit 1) ตามเดิม
    except Exception as exc:  # noqa: BLE001 — NodeError/SSH: อ่านสถานะไม่ได้ = ไม่รู้ว่า stop ตอนจบจะฆ่าอะไร
        from rich.markup import escape

        err_console.print(f"[red]smoke test ไม่ได้เริ่ม — อ่านสถานะของ {slug} บน {where} ไม่ได้:[/red] {escape(str(exc))}")
        err_console.print("[dim]ไม่ได้สั่งอะไรไปที่เครื่องนั้น (ไม่รู้ว่าโมเดลรันอยู่ไหม จึงไม่เสี่ยง start/stop)[/dim]")
        return "status"

    steps = [s for s in SMOKE_STEPS if not (skip_download and s[0] in ("download", "verify-files"))]
    if was_running:
        # รันอยู่แล้ว = ไฟล์ครบพอให้ engine โหลดขึ้นมาเสิร์ฟ ซึ่งเป็นหลักฐานที่แรงกว่า verify-files · download/verify-files
        # ถูกข้ามด้วย: download เขียนไฟล์ใต้ server ที่ mmap/เปิดไฟล์นั้นอยู่ได้ (ไฟล์ที่ไม่ครบจะถูกโหลดทับ) และ verify-files
        # hash weight เป็นร้อย GB แย่ง page cache กับโมเดลบนเครื่อง unified memory — ไม่มีอะไรในสองขั้นนี้ที่คุ้มกับการ
        # รบกวนของที่ลูกค้าใช้อยู่ · อยากตรวจไฟล์: `lmds repair <slug>` ตอนหยุดแล้ว
        steps = [s for s in steps if s[0] not in _SMOKE_LIFECYCLE]
        console.print(f"[bold]smoke test {slug}[/bold] บน {where} — [yellow]โมเดลนี้รันอยู่ก่อนแล้ว[/yellow]: "
                      f"ทดสอบกับตัวที่เสิร์ฟอยู่ {len(steps)} ขั้น · ไม่ start ซ้ำ และไม่หยุดมันตอนจบ")
        console.print("[dim]ข้าม download / verify-files / start (ไม่แตะไฟล์ weight ใต้ server ที่เสิร์ฟอยู่) — "
                      f"พิสูจน์ครบทั้งสาย: lmds stop {slug} แล้วสั่ง smoke ใหม่[/dim]")
    else:
        console.print(f"[bold]smoke test {slug}[/bold] บน {where} — {len(steps)} ขั้น")

    def run_step(command: str) -> tuple[int, str]:
        if node:
            from lmds.nodes import NodeError, find, run as run_remote

            target = find(node)
            if target is None:
                err_console.print(f"[red]ไม่รู้จักเครื่อง '{node}'[/red]")
                raise typer.Exit(code=1)
            quoted = shlex.quote(slug)
            script = (
                f"dir=\"$(ls -d ~/bundles/{quoted} ~/*/bundles/{quoted} 2>/dev/null | head -1)\"; "
                f"[ -n \"$dir\" ] || {{ echo 'ไม่พบ bundle {slug} บน {node}' >&2; exit 1; }}; "
                f"cd \"$dir\" && ctl=\"$(ls ./*-single.sh ./*-stacked.sh 2>/dev/null | head -1)\" && "
                f"\"$ctl\" {shlex.quote(command)}"
            )
            try:
                result = run_remote(target, script, timeout=7200)
            except NodeError as exc:
                return 1, str(exc)
            return result.exit_code, result.stdout + result.stderr
        from lmds.fleet import find

        server = find(slug)
        if server is None or not server.controller:
            err_console.print(f"[red]ไม่พบ bundle: {slug}[/red]")
            raise typer.Exit(code=1)
        proc = subprocess.run([server.controller, command], cwd=str(Path(server.controller).parent),
                              capture_output=True, text=True)
        return proc.returncode, proc.stdout + proc.stderr

    failed_at = ""
    started_here = False        # รอบนี้สั่ง `start` ไปแล้วหรือยัง — สำเร็จหรือล้มก็นับ (ล้มกลางทางทิ้ง container ครึ่งตัวได้)
    for index, (command, what) in enumerate(steps, 1):
        console.print(f"\n[bold]{index}/{len(steps)}[/bold] {command} — [dim]{what}[/dim]")
        if command == "start":
            started_here = True
        code, output = run_step(command)
        tail = "\n".join(l for l in output.strip().splitlines() if l.strip())[-1200:]
        if code != 0:
            failed_at = command
            err_console.print(f"[red]ล้มที่ขั้น '{command}' (exit {code})[/red]")
            if tail:
                err_console.print(f"[dim]{tail}[/dim]")
            break
        last = tail.splitlines()[-1] if tail else ""
        console.print(f"[green]ผ่าน[/green] [dim]{last[:110]}[/dim]")

    # หยุด server ที่รอบนี้ start เองเสมอ แม้ขั้นหลังจากนั้นจะล้ม — ไม่งั้น smoke test ทิ้งของค้างไว้บนเครื่อง ·
    # ไม่เคยไปถึง start (download/verify ล้ม) = ไม่มีอะไรของเราให้หยุด: download ใช้เวลาเป็นชั่วโมง ของที่รันอยู่ตอนนั้น
    # คือของที่คนอื่นเปิดระหว่างรอ
    if started_here and not keep:
        console.print("\n[dim]stop — หยุดตัวที่ smoke รอบนี้ start เอง (ใช้ --keep ถ้าอยากให้รันต่อ)[/dim]")
        run_step("stop")

    if failed_at:
        err_console.print(f"\n[red]smoke test ไม่ผ่าน — ติดที่ '{failed_at}'[/red]")
        if was_running:
            err_console.print(f"[dim]{slug} ยังรันอยู่ตามเดิม — smoke ไม่ได้หยุดมัน[/dim]")
        return failed_at
    if was_running:
        ran = ", ".join(c for c, _ in steps) or "—"
        console.print(f"\n[green]smoke test ผ่าน ({ran})[/green] — {slug} ที่รันอยู่บน {where} ตอบได้จริง · ไม่หยุดมัน")
        console.print("[yellow]ที่พิสูจน์คือตัวที่รันอยู่ ซึ่งใช้ controller และค่าของรอบ start ก่อน[/yellow] — download / "
                      "verify-files / start ของ bundle บนดิสก์ตอนนี้ยังไม่ได้ถูกพิสูจน์ (มีผลเมื่อ restart)")
        return ""
    console.print(f"\n[green]smoke test ผ่านทุกขั้น[/green] — {slug} รันได้จริงบน {where}")
    return ""


def _render_and_package(deployment_plan, report, fit, output: str, slug: str | None = None):
    """render → gates → checksums → zip — ใช้ร่วมกันระหว่าง generate และ deploy"""
    from pathlib import Path

    from lmds.generator import render_bundle
    from lmds.packager import make_zip, write_checksums
    from lmds.validator import all_passed, run_gates

    try:
        bundle = render_bundle(deployment_plan, report, fit, Path(output), slug=slug)
    except ValueError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None

    results = run_gates(bundle.directory, include_checksums=False)
    if not all_passed(results):
        _render_gates(results)
        err_console.print("[red]bundle ไม่ผ่าน quality gates — ไม่สร้าง ZIP[/red]")
        raise typer.Exit(code=2)

    checksums_path = write_checksums(bundle.directory)
    zip_path = make_zip(bundle.directory)
    # ลงทะเบียนกับ fleet ทันที — เดิม lmds list ไม่เห็น bundle จนกว่าจะ start สำเร็จครั้งแรก
    from lmds.fleet import register_bundle

    register_bundle(bundle.controller)
    _mint_key_for_new_bundle(bundle)
    return bundle, results, [*bundle.files, checksums_path, zip_path]


def _mint_key_for_new_bundle(bundle) -> None:
    """bundle ใหม่ได้ API key ตั้งแต่เกิด — ค่าเริ่มต้นเดิมคือ bind 0.0.0.0 แบบไม่มี key

    ทำตรงนี้ไม่ใช่ใน `render_bundle()` เพราะ `bundles refresh` ก็เรียก render_bundle
    เหมือนกัน — mint ที่นั่นแปลว่า bundle ที่ติดตั้งไปแล้วจู่ ๆ ต้องใช้ key หลัง update
    แล้ว client ทุกตัวพังพร้อมกัน · ของเดิมจึงไม่ถูกแตะ เปลี่ยนแค่ "ของใหม่เกิดมาปิด"

    key อยู่ที่ ~/.lmds/keys/<slug> ของเครื่องนี้ ไม่ใช่ในโฟลเดอร์ bundle (ซึ่งถูก zip
    แจกต่อได้) — ย้าย bundle ไปเครื่องอื่นแล้วต้อง `lmds key new` ที่นั่น ไม่งั้น
    controller จะเตือนตอน start ว่าเปิดโล่ง
    """
    from lmds.fleet import apikey

    slug = bundle.directory.name
    if apikey.read(slug):
        return
    try:
        apikey.write(slug, apikey.mint())
    except (apikey.ApiKeyError, OSError) as exc:
        # เขียนไม่ได้ (โฮมอ่านอย่างเดียว/สิทธิ์ผิด) ไม่ควรทำให้ deploy ล้ม — เตือนแล้วไปต่อ
        err_console.print(f"[yellow]เก็บ API key ให้ '{slug}' ไม่ได้ ({exc}) — เซิร์ฟเวอร์จะขึ้นแบบเปิด[/yellow]")
        return
    console.print(f"[green]ตั้ง API key ให้ '{slug}' แล้ว[/green] — ดู: [bold]lmds key show {slug} --reveal[/bold]")
    console.print("[dim]key อยู่ที่เครื่องนี้ (~/.lmds/keys) ไม่ได้อยู่ในโฟลเดอร์ bundle จึงไม่ติดไปกับ zip[/dim]")


def _render_delivery(bundle, delivered, native_prepare: bool = False, stacked: bool = False,
                     assets: bool = False) -> None:
    table = Table(title="Bundle (static-validated ✅)")
    table.add_column("ไฟล์")
    for file_path in delivered:
        table.add_row(str(file_path))
    console.print(table)
    if stacked:
        steps = ["prepare-runtime", "download", "verify-files", "sync-worker", "verify-worker", "start"]
    else:
        steps = ["download", "verify-files"]
        if native_prepare or assets:
            steps.append("prepare-runtime")  # build llama.cpp / ดึงไฟล์ runtime ภายนอก (ครั้งแรกครั้งเดียว)
        steps += ["start", "test-text"]
    chain = " && ".join(f"./{bundle.controller.name} {s}" for s in steps)
    # path เต็มเสมอ — `--output ./bundles` ผูกกับ cwd ตอนสั่ง · เคสจริง 2026-09-09: deploy จาก cwd อื่นแล้ว bundle
    # ไปอยู่คนละโฟลเดอร์กับ ~/bundles ที่คนอื่นเปิดดู เลยงงว่าทำไม topology ไม่เปลี่ยน (มันคนละสำเนากัน)
    console.print(f"\nเริ่มใช้งาน:\n  cd {bundle.directory.resolve()}\n  {chain}")
    _warn_duplicate_bundle(bundle)
    if stacked:
        console.print(
            "[yellow]stacked (multi-node): แก้ MASTER_IP/WORKER_IP/SSH_USER/NCCL_SOCKET_IFNAME/NCCL_IB_HCA "
            "ใน CONFIG ของสคริปต์ก่อน + ตั้ง passwordless SSH master→worker[/yellow]"
        )
    if native_prepare:
        console.print("[dim]prepare-runtime จะติดตั้ง build dependencies (git/cmake/ninja) ให้เองผ่าน apt — ใช้ sudo ครั้งเดียว[/dim]")



def _warn_duplicate_bundle(bundle) -> None:
    """slug เดียวกันอยู่หลาย bundle root = คำสั่งถัดไปอาจหยิบคนละสำเนา — บอกให้รู้ทันที

    `bundle_roots()` ไล่ตั้งแต่ ./bundles ของ cwd ไปจนถึง ~/bundles · deploy จากคนละที่จึงได้คนละสำเนา
    แล้ว push/list/refresh หยิบตัวแรกที่เจอ (เคสจริง 2026-09-09 บน hub: ~/bundles เป็น stacked ของเก่า
    ส่วน ./bundles ที่เพิ่ง deploy เป็น single — คนละ topology กัน)
    """
    from lmds.fleet import bundle_roots

    here = bundle.directory.resolve()
    others = [r / bundle.directory.name for r in bundle_roots()
              if (r / bundle.directory.name).is_dir() and (r / bundle.directory.name).resolve() != here]
    if others:
        console.print(f"[yellow]slug นี้มีอยู่หลายที่: {here} และ {', '.join(str(o.resolve()) for o in others)}"
                      f" — คำสั่งอื่น (push/list/refresh) หยิบตัวแรกที่เจอ ลบตัวที่ไม่ใช้ทิ้งจะปลอดภัยกว่า[/yellow]")


def _is_native_prepare(deployment_plan, fit) -> bool:
    return deployment_plan.runtime.engine.value == "llamacpp" and fit.memory_model.value == "unified"


# target ของ bundle ใบที่สองเมื่อสั่ง `deploy --also-stacked` — 2 เครื่อง เพราะเป็นขนาดเดียว
# ที่ผ่าน hardware regression จริง (Llama 3.3 70B, 5 ส.ค. 2569) · อยาก 4 เครื่องให้ deploy อีกรอบ
# ด้วย --target dgx-spark-stacked-4 ตรง ๆ จะได้เห็นตาราง fit ของมันเองก่อนยืนยัน
STACKED_COMPANION_TARGET = "dgx-spark-stacked"


def _companion_slug(base: str) -> str:
    """slug ของ bundle stacked ที่คู่กับ single — ต้อง *คนละโฟลเดอร์* กันเสมอ

    `render_bundle()` เขียนลง <output>/<slug> และย้าย controller ที่ topology ไม่ตรงออกเป็น
    `.replaced-<เวลา>` (กันเคส 2026-09-05 ที่ download วิ่ง controller หนึ่ง start วิ่งอีกตัว) —
    ยิง render สอง topology ด้วย slug เดียวกันจึงไม่ได้ bundle สองชุด แต่ได้ชุดเดียวที่ทับตัวเอง
    โดยไม่มีใครรู้ · ตัดให้พอดี MAX_SLUG_LEN ก่อนต่อท้าย ไม่งั้นชื่อยาวจาก repo จะทำให้
    `check_slug_name` โยน ValueError ทิ้งงานทั้งรอบ *หลัง* bundle ใบแรกลงดิสก์ไปแล้ว
    """
    from lmds.brain.rulebased import MAX_SLUG_LEN

    suffix = "-stacked"
    return (base[: MAX_SLUG_LEN - len(suffix)].rstrip("-._") or "model") + suffix


def _reject_impossible_companion(target: str | None, engine: str | None, report=None) -> None:
    """ปฏิเสธ `--also-stacked` ที่ยังไงก็ไม่มีทางสำเร็จ — ตรวจ *ก่อน* ลงมือ ไม่ใช่หลัง

    เงื่อนไขพวกนี้ renderer/planner ปฏิเสธอยู่แล้ว แต่มันปฏิเสธตอนที่ bundle ใบแรก
    ถูกเขียน ลงทะเบียนกับ fleet และ mint key ไปเรียบร้อยแล้ว — ผู้ใช้เลยได้ทั้ง error
    ทั้งของครึ่งใบ แล้วต้องมานั่งเดาว่าที่ได้มาใช้ได้ไหม · ตรงนี้ตัดจบตั้งแต่ยังไม่มีอะไรบนดิสก์
    เรียกสองรอบ: รอบแรกด้วยสิ่งที่รู้จาก argv (ก่อนยิง Hub) รอบสองเมื่อรู้ชนิดไฟล์/งานจริงแล้ว
    """
    why = ""
    if target and "stacked" in target.lower():
        why = (f"--target {target} เป็น stacked อยู่แล้ว — --also-stacked ไม่มีอะไรให้เพิ่ม "
               f"(อยากได้ single ด้วย: deploy อีกรอบด้วย --target dgx-spark-single)")
    elif target and not target.lower().startswith("dgx-spark"):
        why = (f"stacked มีแต่ preset ของ DGX Spark — --target {target} จับคู่กับ "
               f"{STACKED_COMPANION_TARGET} ไม่ได้ (คนละเครื่องคนละสเปก)")
    elif (engine or "").strip().lower() == "sglang":
        why = "stacked ยังไม่มี controller ของ SGLang — ใบที่สองจะ render ไม่ได้"
    elif report is not None:
        from lmds.inspector.report import ArtifactType

        if report.artifact_type is ArtifactType.GGUF:
            why = "stacked (TP ข้ามเครื่อง) ยังมีแต่ controller ของ vLLM — GGUF บังคับ llama.cpp เสมอ"
        elif report.task in ("embed", "rerank"):
            why = f"โมเดล {report.task} รันเครื่องเดียวเสมอ (pooling ไม่มีเหตุผลให้กระจายข้ามเครื่อง)"
    if why:
        err_console.print(f"[red]--also-stacked ใช้กับงานนี้ไม่ได้: {why}[/red]")
        raise typer.Exit(code=1)


def _refuse_taken_name(output: str, name: str, model_id: str) -> None:
    """`deploy --name` ที่ใช้ไม่ได้ต้องรู้ *ก่อน* วางแผนและถามยืนยัน — ไม่ใช่ตอน render หลังผู้ใช้ตอบคำถามไปครบแล้ว

    ยามตัวจริงอยู่ใน `render_bundle()` (ทุกทางที่ส่ง slug เองผ่านที่นั่น) · ตรงนี้ถามคำถามเดียวกันให้เร็วขึ้น และเพิ่มอีกชั้น
    ที่ renderer มองไม่เห็น: ชื่อเดียวกันแต่คนละ `--output` — ทะเบียนของเครื่อง (`~/.lmds/run/<slug>/server.meta`) กับ API key
    ผูกกับ *ชื่อ* ไม่ใช่กับโฟลเดอร์ bundle ใหม่จึงได้ key + meta ของโมเดลเดิม และ `lmds start <ชื่อ>` ยังไปเปิดตัวเดิม
    """
    from rich.markup import escape

    from lmds.fleet import find
    from lmds.generator.renderer import check_slug_name, foreign_owner, taken_slug_message

    target = Path(output) / name
    try:
        check_slug_name(name, allow_long=target.is_dir())
    except ValueError as exc:
        err_console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(code=1) from None
    owner, where = foreign_owner(target, model_id), target
    if not owner:
        server = find(name)
        registered = Path(server.controller).parent if server is not None and server.controller else None
        if registered is not None and registered.resolve() != target.resolve():
            owner, where = foreign_owner(registered, model_id), registered
    if owner:
        err_console.print(f"[red]{escape(taken_slug_message(name, owner, model_id, where))}[/red]")
        raise typer.Exit(code=1)


def _companion_collides(output: str, slug: str, model_id: str) -> bool:
    """โฟลเดอร์ <slug>-stacked ถูกจองโดยโมเดล *คนละ repo* อยู่แล้วหรือเปล่า

    ส่ง slug ตรง ๆ ให้ render_bundle แปลว่าข้าม `resolve_slug()` ซึ่งเป็นตัวกันชนกันปกติ —
    ไม่ตรวจเองตรงนี้ bundle ของคนอื่นจะถูกทับเงียบ ๆ แบบเดียวกับเคส ucbye/nvidia (2026-09-05)
    """
    from lmds.generator.renderer import bundle_model_id

    existing = bundle_model_id(Path(output) / slug)
    return bool(existing) and existing.lower() != model_id.lower()


def _deploy_companion_stacked(report, provider, engine, concurrency: int, output: str, *,
                              base_slug: str, approved: list[str], approved_assets: list[str],
                              chosen_context: int | None) -> str:
    """render bundle ใบที่สองแบบ stacked จาก report เดิม — คืน slug ที่ได้

    วางแผนใหม่ทั้งใบแทนที่จะก๊อป plan เดิมมาสลับ topology: TP, image, ขนาด KV, เพดาน context
    และ flag ที่ controller เป็นเจ้าของ ล้วนขึ้นกับ fit ของ target · harden ก็บังคับ topology
    จาก `fit.target_name` อยู่แล้ว (orchestrator บรรทัด ~214) การแก้ field เองจึงได้ plan
    ที่ขัดกับ fit ที่มันอ้างอิง
    """
    from lmds.brain import apply_asset_approvals, apply_flag_approvals
    from lmds.fit import Verdict

    slug = _companion_slug(base_slug)
    console.print(f"\n[bold]ใบที่ 2/2 — stacked[/bold] ({STACKED_COMPANION_TARGET}) → slug [bold]{slug}[/bold]")
    if _companion_collides(output, slug, report.repo_id):
        err_console.print(f"[red]โฟลเดอร์ {slug} เป็นของโมเดลอื่นอยู่แล้ว — ไม่ทับให้ "
                          f"(ลบด้วย lmds remove {slug} ถ้าไม่ใช้แล้ว)[/red]")
        raise typer.Exit(code=1)

    fit = _compute_fits(report, [STACKED_COMPANION_TARGET], concurrency)[0]
    if fit.verdict in (Verdict.NO_FIT, Verdict.NEEDS_SMALLER_QUANT):
        err_console.print(f"[red]ใบ stacked ไม่ fit ({fit.verdict.value}) — ใบ single ที่ได้ไปแล้วยังใช้ได้ปกติ[/red]")
        for alt in fit.alternatives:
            err_console.print(f"[yellow]→ {alt}[/yellow]")
        raise typer.Exit(code=3)

    plan = _build_plan_safe(report, fit, provider, engine=_engine_choice(engine))
    # การอนุมัติผูกกับ *โมเดล* (flag ของ runtime, ไฟล์ที่จะ mount) ไม่ใช่กับจำนวนเครื่อง —
    # ผู้ใช้อ่าน URL และเหตุผลไปแล้วรอบหนึ่ง ถามซ้ำคือฝึกให้กด y รัว ๆ
    if approved:
        apply_flag_approvals(plan, approved)
    if approved_assets:
        apply_asset_approvals(plan, approved_assets)
    if chosen_context:
        ceiling = fit.max_safe_context or chosen_context
        plan.serving.context = min(chosen_context, ceiling)

    _render_plan(plan, fit)
    bundle, results, delivered = _render_and_package(plan, report, fit, output, slug=slug)
    _render_gates(results)
    _render_delivery(bundle, delivered, native_prepare=_is_native_prepare(plan, fit),
                     stacked=plan.topology.value == "stacked", assets=bool(plan.runtime_assets))
    return bundle.directory.name


def _smoke_after_deploy(slug: str, skipped_stacked: str = "") -> None:
    """รัน smoke ต่อท้าย deploy — ขั้นนี้คือขั้นเดียวที่พิสูจน์ว่า bundle *รัน* ได้ ไม่ใช่แค่ถูกไวยากรณ์

    stacked ไม่ถูก smoke ให้: controller ของมันอ่าน MASTER_IP/WORKER_IP/SSH_USER จาก CONFIG
    ที่คนต้องกรอกเอง + ต้องมีกุญแจ head→worker ก่อน — ยิงทันทีหลัง generate คือโหลด weight
    หลายสิบ GB ทิ้งแล้วไปล้มที่ sync-worker ทุกครั้ง · ใช้ `lmds cluster write` + `lmds smoke`
    เมื่อตั้งคู่เสร็จแทน
    """
    console.print("\n[bold]smoke test[/bold] — โหลด weight จริงแล้วลองรัน (นานเป็นสิบนาทีถึงชั่วโมง)")
    if skipped_stacked:
        console.print(f"[dim]ข้าม {skipped_stacked}: stacked ต้องตั้ง MASTER_IP/WORKER_IP + กุญแจ head→worker ก่อน "
                      f"(lmds cluster write … แล้วค่อย lmds smoke {skipped_stacked})[/dim]")
    if _run_smoke(slug):
        err_console.print(f"[red]bundle ผ่าน gate แบบ static แต่รันจริงไม่ผ่าน — ดู log ท้ายด้านบน "
                          f"หรือ lmds doctor {slug}[/red]")
        raise typer.Exit(code=6)


def _render_gates(results) -> None:
    table = Table(title="Quality Gates")
    table.add_column("Gate")
    table.add_column("ผล")
    table.add_column("รายละเอียด")
    for result in results:
        table.add_row(result.name, "✅" if result.passed else "❌", result.detail or "-")
    console.print(table)


@app.command()
def deploy(
    model: str = typer.Argument(..., help="ลิงก์ Hugging Face หรือ org/model"),
    revision: Optional[str] = typer.Option(None, "--revision"),
    target: Optional[str] = typer.Option(None, "--target", help="target preset — ว่าง = เครื่องนี้/dgx-spark-single · dgx-spark-stacked = multi-node (2 เครื่อง)", autocompletion=_complete_target),
    output: str = typer.Option("./bundles", "--output"),
    no_llm: bool = typer.Option(False, "--no-llm", help="rule-based mode: ไม่เรียก LLM"),
    concurrency: int = typer.Option(1, "--concurrency", callback=_at_least(1),
                                    help="จำนวน request พร้อมกันที่จะรองรับ (≥ 1) — ใช้คิด KV/context ต่อคำขอ"),
    engine: Optional[str] = typer.Option(
        None, "--engine",
        help="เลือกรันไทม์เอง: vllm | sglang — ว่าง = ตามชนิดไฟล์ (GGUF→llama.cpp, safetensors→vLLM)"),
    task: Optional[str] = typer.Option(
        None, "--task", callback=_one_of(("generate", "embed", "rerank")),
        help="generate | embed | rerank — ปกติเดาจาก repo (pipeline_tag/tags/ชื่อ/config) · ใส่เมื่อเดาผิด"),
    gguf: Optional[str] = typer.Option(
        None, "--gguf",
        help="repo GGUF หลาย variant: เลือกไฟล์ด้วยชื่อเต็ม หรือชื่อ quant เช่น Q8_K_XL / Q4_K_M "
             "(จำเป็นเมื่อไม่มี tty ให้เลือกหมายเลข — script/hub ใช้ทางนี้)"),
    name: Optional[str] = typer.Option(
        None, "--name",
        help="ตั้งชื่อ bundle (slug) เอง — ว่าง = มาจากชื่อ repo · ชื่อจาก repo ที่ยาวเกิน 64 ตัวถูกตัดให้พอดี"),
    yes: bool = typer.Option(False, "--yes", "-y", help="ข้ามขั้นยืนยัน (สำหรับ scripting; ไม่อนุมัติ flag ค้าง)"),
    also_stacked: bool = typer.Option(
        False, "--also-stacked",
        help=f"สร้าง bundle ของ {STACKED_COMPANION_TARGET} (2 เครื่อง) เพิ่มอีกใบในรอบเดียว — "
             "ได้ <slug> (single) และ <slug>-stacked · วิเคราะห์/ยืนยันครั้งเดียวใช้ทั้งสองใบ"),
    smoke_test: bool = typer.Option(
        False, "--smoke",
        help="รัน smoke test ต่อท้าย: download → verify-files → start → test-text → stop — "
             "โหลด weight จริงหลายสิบ GB ใช้เวลานาน (ไม่ใส่ = ได้แค่ bundle เหมือนเดิม)"),
) -> None:
    """Flow หลัก: วิเคราะห์ → วางแผน → ยืนยัน → generate → validate → ZIP

    Exit codes: 0 สำเร็จ, 1 input ผิด/ยกเลิก/รูปแบบ weight ที่ไม่รองรับ (MLX), 2 ไม่ผ่าน gates, 3 ไม่ fit,
    4 ต้องการ token, 5 provider, 6 bundle ผ่าน gate แต่ `--smoke` รันจริงไม่ผ่าน
    """
    import sys

    from lmds.brain import (
        MissingKey,
        apply_asset_approvals,
        apply_flag_approvals,
        make_provider,
    )
    from lmds.config import Settings
    from lmds.fit import Verdict

    interactive = sys.stdin.isatty() and not yes
    if also_stacked:
        # เช็คจาก argv ก่อนยิง Hub — `--also-stacked --target rtx-5090` ไม่ควรกิน inspect รอบหนึ่งก่อนถึงจะบอกว่าไม่ได้
        _reject_impossible_companion(target, engine)
    source, report = _resolve_and_inspect(model, revision, interactive_ok=not yes)
    if task:
        # ต้องตั้งก่อนด่าน "ไม่รองรับ": repo ที่ถูกปฏิเสธเพราะเดา task ไม่ออก (no-serving-mode) ข้อความบอกให้ใส่ --task
        # แต่เดิมด่านนั้นรันก่อนบรรทัดนี้ — ทางออกที่ข้อความชี้ไปจึงใช้ไม่ได้จริง (รอบตรวจ 2026-10-06)
        report.task = task
    _refuse_unsupported(report)
    if name:
        _refuse_taken_name(output, name, report.repo_id)
    report = _ensure_gguf_selected(source, report, interactive=interactive, wanted=gguf or "")
    if task:
        # การเลือกไฟล์ GGUF inspect ซ้ำแล้วได้รายงานใบใหม่ — ตั้งอีกรอบ · ค่าผ่าน `_one_of` มาแล้ว (ผิด = exit 1 ตั้งแต่ก่อน inspect — เดิมออก exit 2 ซึ่งเป็นช่องของ "ไม่ผ่าน gates")
        report.task = task
    if report.task == "embed":
        console.print("[cyan]โมเดล embedding[/cyan] — จะเสิร์ฟ /v1/embeddings ไม่มี chat · เดาผิด? --task generate")
    elif report.task == "rerank":
        console.print("[cyan]โมเดล reranker[/cyan] — จะเสิร์ฟ /v1/rerank (+ /v1/score บน vLLM) ไม่มี chat · เดาผิด? --task embed|generate")
    if also_stacked:
        _reject_impossible_companion(target, engine, report)
    fit = _compute_fits(report, [target] if target else [], concurrency)[0]

    if fit.verdict in (Verdict.NO_FIT, Verdict.NEEDS_SMALLER_QUANT):
        err_console.print(f"[red]โมเดลไม่ fit กับ target {fit.target_name} ({fit.verdict.value})[/red]")
        for alt in fit.alternatives:
            err_console.print(f"[yellow]→ {alt}[/yellow]")
        if also_stacked:
            # --also-stacked ต่อยอดจากใบ single — ใบแรกไม่ fit ก็ไม่มีใบให้ต่อยอด · โมเดลที่ใหญ่เกิน
            # เครื่องเดียวแต่ลง 2 เครื่องได้ ต้องสั่ง stacked ตรง ๆ จะได้เห็นตาราง fit ของมันก่อนยืนยัน
            err_console.print(f"[yellow]→ ใหญ่เกินเครื่องเดียว: ใช้ --target {STACKED_COMPANION_TARGET} "
                              f"(ไม่ใช่ --also-stacked ซึ่งต้องมีใบ single ที่ fit ก่อน)[/yellow]")
        raise typer.Exit(code=3)

    provider = None
    if not no_llm:
        settings = Settings.load()
        if settings.provider is not None:
            try:
                provider = make_provider(settings.provider, get_secret(settings.provider.name.value))
            except MissingKey as exc:
                err_console.print(f"[yellow]{exc} — ใช้ rule-based mode[/yellow]")
        else:
            err_console.print("[yellow]ยังไม่ได้ตั้งค่า provider — ใช้ rule-based mode[/yellow]")

    deployment_plan = _build_plan_safe(report, fit, provider, engine=_engine_choice(engine))

    _render_plan(deployment_plan, fit)

    # เก็บสิ่งที่ผู้ใช้ตัดสินใจไว้ใช้กับ bundle ใบที่สอง (--also-stacked) — คนอนุมัติ flag/ไฟล์
    # ให้ "โมเดลตัวนี้" ไม่ใช่ "ให้ topology นี้" การถามซ้ำชุดเดิมอีกรอบคือกดผ่านโดยไม่อ่าน
    approved: list[str] = []
    approved_assets: list[str] = []
    chosen_context: int | None = None
    if interactive:
        # อนุมัติ flag นอก allowlist รายตัว — การอนุมัติเป็นสิทธิ์ของผู้ใช้เท่านั้น
        for flag in list(deployment_plan.flags_needing_approval):
            if typer.confirm(f"อนุมัติ flag นอก allowlist: {flag} ?", default=False):
                approved.append(flag)
        if approved:
            apply_flag_approvals(deployment_plan, approved)

        # ไฟล์ runtime ภายนอก = โค้ดที่จะรันใน container — แสดง URL ให้เห็นเต็ม ๆ ก่อนถาม
        for asset in list(deployment_plan.assets_needing_approval):
            err_console.print(f"[yellow]ไฟล์ runtime ภายนอก:[/yellow] {asset.filename}")
            err_console.print(f"  จาก: {asset.url}")
            if asset.purpose:
                err_console.print(f"  ใช้ทำ: {asset.purpose}")
            err_console.print("  [dim]ไฟล์นี้จะถูก mount เข้า container และรันจริง — review ก่อนอนุมัติ[/dim]")
            if typer.confirm(f"อนุมัติดึง {asset.filename} ?", default=False):
                approved_assets.append(asset.filename)
        if approved_assets:
            apply_asset_approvals(deployment_plan, approved_assets)

        # เพดานจริงจาก fit มักสูงกว่าค่าที่แผนเสนอมาก (แผนถูก cap ไว้ที่ค่ามาตรฐาน v3.0.0)
        # ถ้าไม่บอก ผู้ใช้จะไม่มีทางรู้ว่าเครื่องรับได้อีกเยอะ — เคสจริง: เสนอ 65,536 แต่รันได้ 262,144
        ceiling = context_prompt_ceiling(deployment_plan, fit)
        if ceiling > deployment_plan.serving.context:
            console.print(
                f"[dim]หน่วยความจำรองรับได้ถึง {ceiling:,} tokens "
                f"(แผนเสนอ {deployment_plan.serving.context:,} ตามค่าเริ่มต้นมาตรฐาน) — พิมพ์ตัวเลขเองเพื่อใช้เพิ่ม[/dim]"
            )
        context_input = typer.prompt(
            "context (Enter = ใช้ค่าตามแผน)", default=str(deployment_plan.serving.context)
        ).strip()
        if context_input.isdigit() and int(context_input) > 0:
            requested = int(context_input)
            if requested > ceiling:
                err_console.print(f"[yellow]เกินเพดานที่ปลอดภัย — ใช้ {ceiling:,} แทน[/yellow]")
                requested = ceiling
            # จำไว้เฉพาะตอนที่ผู้ใช้ *เปลี่ยน* ค่า — กด Enter เฉย ๆ ได้ค่าเดิมกลับมาเป็นตัวเลขเหมือนกัน
            # แต่แปลว่า "ตามแผน" ไม่ใช่ "เอาเท่านี้" · เอาไปบังคับใบ stacked ด้วยคือตัดหน่วยความจำ
            # ของเครื่องที่สองทิ้งเปล่า ๆ
            if requested != deployment_plan.serving.context:
                chosen_context = requested
            deployment_plan.serving.context = requested

        if not typer.confirm("สร้าง bundle ตามแผนนี้?", default=True):
            console.print("ยกเลิกโดยผู้ใช้")
            raise typer.Exit(code=1)

    if also_stacked:
        console.print(f"\n[bold]ใบที่ 1/2 — single[/bold] ({fit.target_name})")
    bundle, results, delivered = _render_and_package(deployment_plan, report, fit, output, slug=name)
    _render_gates(results)
    _render_delivery(bundle, delivered, native_prepare=_is_native_prepare(deployment_plan, fit),
                     stacked=deployment_plan.topology.value == "stacked",
                     assets=bool(deployment_plan.runtime_assets))
    console.print("\n[dim]สถานะ: static-validated — รัน acceptance ตามลำดับด้านบนเพื่อยืนยันบนเครื่องจริง[/dim]")

    companion = ""
    if also_stacked:
        companion = _deploy_companion_stacked(
            report, provider, engine, concurrency, output,
            base_slug=bundle.directory.name, approved=approved,
            approved_assets=approved_assets, chosen_context=chosen_context,
        )

    if smoke_test:
        _smoke_after_deploy(bundle.directory.name, skipped_stacked=companion)


@app.command()
def validate(
    bundle_dir: str = typer.Argument(..., help="โฟลเดอร์ bundle ที่จะตรวจ"),
    fix: bool = typer.Option(False, "--fix", help="regenerate PACKAGE_SHA256SUMS ก่อนตรวจ"),
) -> None:
    """รัน quality gates กับ bundle ใด ๆ (รวม bundle ที่แก้มือ) — exit 0 ผ่าน, 2 ไม่ผ่าน"""
    from pathlib import Path

    from lmds.packager import write_checksums
    from lmds.validator import all_passed, run_gates

    directory = Path(bundle_dir)
    if not directory.is_dir():
        err_console.print(f"[red]ไม่พบโฟลเดอร์: {bundle_dir}[/red]")
        raise typer.Exit(code=1)

    if fix:
        write_checksums(directory)
        console.print("regenerate PACKAGE_SHA256SUMS แล้ว")

    results = run_gates(directory, include_checksums=True)
    _render_gates(results)
    if not all_passed(results):
        raise typer.Exit(code=2)
    console.print("[green]ผ่านทุก gate — static-validated[/green]")


def _ram_bar(used: float, total: float, width: int = 18) -> str:
    filled = min(width, round(width * used / total)) if total else 0
    percent = used / total * 100 if total else 0
    color = "green" if percent < 70 else ("yellow" if percent < 90 else "red")
    return f"[{color}]{'▰' * filled}[/{color}]{'▱' * (width - filled)} {percent:.0f}%"


def _address_label(address: dict) -> str:
    """`10.2.1.70/24 eth0` — prefix บอกวง ชื่อการ์ดบอกว่าเสียบอยู่เส้นไหน"""
    text = address["ip"]
    if address.get("prefix"):
        text += f"/{address['prefix']}"
    if address.get("iface"):
        text += f" [dim]{address['iface']}[/dim]"
    if address.get("link_local"):
        text += " [yellow](link-local)[/yellow]"
    return text


def _render_host_panel() -> None:
    from lmds.hardware import host_summary

    host = host_summary()
    parts = [f"[bold]{host.hostname}[/bold]", host.ip, host.arch, f"profile: {host.profile.value}"]
    console.print("🖥  " + " · ".join(parts))
    # เครื่องที่มีหลายเส้น (LAN + Tailscale + สายคลัสเตอร์) — บรรทัดบนบอกได้เส้นเดียวคือเส้นที่
    # ออกเน็ต ซึ่งบ่อยครั้งไม่ใช่เส้นที่คนอื่นใช้ยิงเข้ามา · เส้นเดียวก็ไม่ต้องพูดซ้ำ
    if len(host.addresses) > 1:
        console.print("🌐 IP: " + " · ".join(_address_label(a) for a in host.addresses))
    if host.gpus:
        gpu_bits = []
        for gpu in host.gpus:
            if gpu.vram_mib:
                mem = f"{gpu.vram_mib / 1024:.0f}GB"
            elif gpu.known is not None:
                mem = f"{gpu.known.vram_gb:.0f}GB {'unified' if gpu.known.memory_model.value == 'unified' else ''}".strip()
            else:
                mem = "?"
            gpu_bits.append(f"{gpu.name} ({mem})")
        console.print("🎮 GPU: " + " | ".join(gpu_bits))
    if host.ram_total_gb and host.ram_used_gb is not None:
        console.print(
            f"📊 RAM: {_ram_bar(host.ram_used_gb, host.ram_total_gb)}  "
            f"ใช้ไป {host.ram_used_gb} / {host.ram_total_gb} GB (เหลือ {host.ram_available_gb} GB)"
        )
    console.print()


def _status_symbol(server) -> str:
    """สัญลักษณ์สั้นสำหรับตารางแคบ (lmds list) — คำอธิบายอยู่ใต้ตาราง"""
    if server.healthy:
        return "[green]●[/green]"
    if server.running:
        return "[yellow]◐[/yellow]"
    return "[dim]○[/dim]"


def _status_label(server) -> str:
    """ป้ายสถานะที่ใช้ร่วมกันระหว่าง lmds ps และ lmds list — จะได้ไม่อ่านคนละภาษา"""
    if server.healthy:
        return "[green]● running[/green]"
    if server.running:
        return "[yellow]◐ loading[/yellow]"
    return "[dim]○ stopped[/dim]"


def _render_all_nodes() -> None:
    """สถานะรวมของเครื่องอื่นในทะเบียน — ถามทีละเครื่องผ่าน SSH

    เครื่องที่ต่อไม่ได้ต้องไม่ทำให้ทั้งตารางพัง แค่ขึ้นว่าติดต่อไม่ได้พร้อมเหตุผล
    """
    from lmds.nodes import NodeError, load, probe

    nodes = load()
    if not nodes:
        console.print("[dim]ยังไม่มีเครื่องอื่นในทะเบียน — เพิ่มด้วย: lmds node add <ip> --user <ชื่อ>[/dim]\n")
        return

    table = Table(title=f"เครื่องอื่นในทะเบียน ({len(nodes)})")
    table.add_column("เครื่อง")
    # ที่อยู่ที่ใช้ SSH ไม่ได้ตอบว่า "เครื่องนั้นอยู่ IP ไหนในวง" — เป็นชื่อได้ และเครื่องหลัง
    # NAT มองจาก hub เป็นคนละที่อยู่กับที่เครื่องข้าง ๆ มันใช้เรียกกันเอง
    table.add_column("IP")
    table.add_column("โมเดล (slug)")
    table.add_column("engine")
    table.add_column("port")
    table.add_column("สถานะ")

    for node in nodes:
        try:
            info = probe(node)
        except NodeError as exc:
            # ต่อไม่ได้ = ไม่มีค่าใหม่ · ค่าล่าสุดที่ทะเบียนจำไว้คือสิ่งเดียวที่ยังช่วยตามเครื่องได้
            table.add_row(f"[bold]{node.name}[/bold]", f"[dim]{node.local_ip or '—'}[/dim]",
                          "—", "—", "—",
                          f"[red]ติดต่อไม่ได้[/red] {str(exc).splitlines()[0][:60]}")
            continue
        host = info.get("host") or {}
        local_ip = host.get("ip") or node.local_ip or "—"
        models = info.get("models") or []
        gpu = ", ".join(g["name"].replace("NVIDIA ", "") for g in host.get("gpus", []))
        if not models:
            table.add_row(f"[bold]{node.name}[/bold]", local_ip,
                          "[dim](ยังไม่มีโมเดล)[/dim]", "—", "—",
                          f"[green]ต่อได้[/green] · {gpu or 'ไม่พบ GPU'}")
            continue
        for index, model in enumerate(models):
            if model.get("running"):
                status = "[green]● running[/green]" if model.get("healthy") else "[yellow]◐ loading[/yellow]"
            elif not model.get("downloaded"):
                status = "[yellow]○ ยังไม่โหลดไฟล์[/yellow]"
            else:
                status = "○ stopped"
            table.add_row(f"[bold]{node.name}[/bold]" if index == 0 else "",
                          local_ip if index == 0 else "",
                          model.get("slug", ""), model.get("engine", ""),
                          str(model.get("port") or "-"), status)

    console.print(table)
    console.print("[dim]สั่งงานเครื่องอื่น: lmds node run <เครื่อง> <คำสั่ง lmds>[/dim]\n")


@app.command()
def ps(
    all_nodes: bool = typer.Option(False, "--all", "-a", help="รวมเครื่องอื่นในทะเบียนด้วย (fleet)"),
) -> None:
    """แสดงเครื่อง + ทุกโมเดลที่ deploy ในเครื่องนี้ พร้อมสถานะจริง (running/health/endpoint)"""
    from lmds.fleet import discover

    _render_host_panel()
    if all_nodes:
        _render_all_nodes()
    servers = discover()
    if not servers:
        console.print("ยังไม่มีโมเดลที่เคย start ในเครื่องนี้ — deploy ก่อน: lmds deploy <model-url>")
        return
    table = Table(title="LMDS Fleet (เครื่องนี้)" if all_nodes else "LMDS Fleet")
    table.add_column("ชื่อ (slug)")
    table.add_column("โมเดล")
    table.add_column("engine")
    table.add_column("port")
    table.add_column("สถานะ")
    from lmds.inventory import pending_restart

    for server in servers:
        status = _status_label(server)
        if server.external:
            status += " [cyan]⚙ ไม่ได้มาจาก lmds[/cyan]"
        elif not server.registered:
            status += " [yellow]⚠ ไม่ลงทะเบียน[/yellow]"
        # ตั้งค่าแล้วยังไม่ restart (bundle.env ≠ argv ที่รันอยู่) — msi-6 2026-09-08 เปลี่ยนชื่อแล้วไม่รู้ว่าต้อง restart
        drift = pending_restart(server) if server.running else None
        if drift and drift.get("pending"):
            fields = ", ".join(c["field"] for c in drift["changes"])
            status += f" [yellow]⟳ restart to apply ({fields})[/yellow]"
        table.add_row(server.slug, server.model or server.model_id, f"{server.engine} ({server.mode})",
                      str(server.port or "-"), status)
    console.print(table)
    running = [s for s in servers if s.running]
    if running:
        example = running[0].slug
        console.print(
            "\n[dim]ใช้ชื่อจากคอลัมน์แรกกับทุกคำสั่ง — copy ไปใช้ได้เลย:[/dim]\n"
            f"  lmds logs {example} -f\n"
            f"  lmds restart {example}\n"
            f"  lmds stop {example}\n"
            f"  lmds restart {example} --port 8001   [dim]# flag ของ controller ส่งต่อได้เลย[/dim]\n"
            "\n"
            "[dim]logs -f[/dim] ดู log สด (Ctrl-C ออก ไม่หยุดโมเดล) · "
            "[dim]stop --all[/dim] หยุดทุกตัว · [dim]lmds list[/dim] ดู bundle ทั้งหมด + repair/remove"
        )
    if any(s.external for s in servers):
        console.print(
            "[cyan]⚙ ตัวที่ 'ไม่ได้มาจาก lmds' คือ container ที่คุณรันเอง — "
            "lmds stop/restart/logs/enable ใช้ได้ (stop = docker stop ไม่ลบ container ทิ้ง)[/cyan]"
        )
    if any(not s.registered and not s.external for s in servers):
        err_console.print(
            "[yellow]⚠ ตัวที่ 'ไม่ลงทะเบียน' มาจาก bundle รุ่นเก่า — lmds stop ใช้ได้ (fallback) "
            "แต่แนะนำ regenerate bundle (lmds deploy ลิงก์เดิม) เพื่อเข้าระบบเต็มรูป[/yellow]"
        )


@app.command()
def stop(
    slug: Optional[str] = typer.Argument(None, help="ชื่อ (slug) จาก lmds ps", autocompletion=_complete_slug),
    all_servers: bool = typer.Option(False, "--all", help="หยุดทุกตัวที่รันอยู่"),
) -> None:
    """หยุดโมเดล — ระบุชื่อ หรือ --all"""
    from lmds.fleet import FleetError, discover, find, stop_server

    if all_servers:
        running = [s for s in discover() if s.running]
        if not running:
            console.print("ไม่มีโมเดลรันอยู่")
            return
        failed: list[str] = []
        for server in running:
            try:
                method = stop_server(server)
                console.print(f"หยุด {server.slug} แล้ว ({method})")
            except FleetError as exc:
                failed.append(server.slug)
                err_console.print(f"[red]{exc}[/red]")
        if failed:
            # ตัวไหนไม่หยุดต้องอยู่บรรทัดสุดท้ายและออกด้วย exit ≠ 0 — เดิม error ของแต่ละตัวเลื่อนหาย
            # ไปกับผลของตัวถัดไป แล้วคำสั่งจบด้วย exit 0 (audit 2026-10-06) · สคริปต์ที่สั่ง
            # `lmds stop --all && lmds start <ตัวใหม่>` จึงเดินต่อทั้งที่หน่วยความจำยังไม่ว่าง
            err_console.print(f"[red]หยุดไม่ได้ {len(failed)} จาก {len(running)} ตัว — ยังรันอยู่: "
                              f"{', '.join(failed)}[/red]")
            raise typer.Exit(code=1)
        return

    if not slug:
        err_console.print("[red]ระบุชื่อ (lmds ps ดูรายชื่อ) หรือใช้ --all[/red]")
        raise typer.Exit(code=1)
    server = find(slug)
    if server is None:
        err_console.print(f"[red]ไม่พบ: {slug}[/red] — ดูรายชื่อ: lmds ps")
        raise typer.Exit(code=1)
    if not server.running:
        console.print(f"{slug} ไม่ได้รันอยู่")
        return
    try:
        method = stop_server(server)
        console.print(f"หยุด {slug} แล้ว ({method})")
    except FleetError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None


@app.command()
def logs(
    slug: str = typer.Argument(..., help="ชื่อ (slug) จาก lmds ps", autocompletion=_complete_slug),
    lines: int = typer.Option(200, "-n", "--lines"),
    follow: bool = typer.Option(False, "-f", "--follow", help="ตาม log แบบ realtime (Ctrl-C เพื่อออก)"),
) -> None:
    """ดู log ของโมเดลตามชื่อ — ไม่ต้องจำ path ของ bundle"""
    from lmds.fleet import FleetError, find, logs_server

    server = find(slug)
    if server is None:
        err_console.print(f"[red]ไม่พบ: {slug}[/red] — ดูรายชื่อ: lmds ps")
        raise typer.Exit(code=1)
    if follow:
        err_console.print(f"[dim]ตาม log ของ {slug} แบบ realtime — Ctrl-C เพื่อออก (ไม่หยุดโมเดล)[/dim]")
    # โมเดลที่ยังไม่เคยรันไม่มีไฟล์ log — เดิมปล่อย "tail: cannot open ..." ดิบ ๆ ออกไป
    # ซึ่งอ่านเหมือนระบบพัง ทั้งที่แค่ยังไม่เคยสตาร์ต
    # bundle ที่ยังไม่เคย start ไม่มีทั้ง log และ container — `mode` ของมันเป็นค่าเดา
    # (ออกมาเป็น "docker" เสมอ) จึงใช้ตัดสินไม่ได้ · เกณฑ์ที่เชื่อได้คือ "ไม่มีบันทึกว่าเคยรัน":
    # ไม่ได้รันอยู่ + ไม่มี started_at ในทะเบียน + ไม่มีไฟล์ log
    log_file = (server.run_dir / "server.log") if server.run_dir else None
    never_ran = (not server.running and not server.started_at
                 and not (log_file and log_file.exists()))
    if never_ran:
        err_console.print(f"[yellow]ยังไม่มี log ของ {slug}[/yellow] — โมเดลนี้ยังไม่เคยรันบนเครื่องนี้")
        err_console.print(f"[dim]เริ่มด้วย: [bold]lmds start {slug}[/bold] แล้วค่อยดู log[/dim]")
        raise typer.Exit(code=1)
    try:
        from lmds.mcp import seal

        if seal.is_sealed() and not follow:
            # อ่านอย่างเดียว (LMDS_READ_ONLY=1): ไม่รัน controller — อ่านจากแหล่งของ log ตรง ๆ (ดู fleet.logs_text)
            from lmds.fleet import logs_text

            sys.stdout.write(logs_text(server, lines, timeout=60, direct=True))
            raise typer.Exit(code=0)
        raise typer.Exit(code=logs_server(server, lines, follow=follow))
    except FleetError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    except KeyboardInterrupt:
        raise typer.Exit(code=0) from None


@app.command(context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def restart(
    ctx: typer.Context,
    slug: str = typer.Argument(..., help="ชื่อ (slug) จาก lmds ps / lmds list", autocompletion=_complete_slug),
) -> None:
    """restart โมเดลตามชื่อ — ใช้ได้กับ container ที่ไม่ได้มาจาก lmds ด้วย

    flag ที่ไม่ใช่ของ lmds ถูกส่งต่อให้ controller: lmds restart x --port 8001
    """
    from lmds.fleet import FleetError, find, restart_server

    server = find(slug)
    if server is None:
        err_console.print(f"[red]ไม่พบ: {slug}[/red] — ดูรายชื่อ: lmds ps")
        raise typer.Exit(code=1)
    try:
        method = restart_server(server, list(ctx.args))
    except FleetError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    console.print(f"restart {slug} แล้ว ({method})")


# flag ที่ lmds ไม่รู้จักถูกส่งต่อให้ controller — มันเป็นเจ้าของ flag พวกนั้นและตรวจค่าเอง
@app.command(context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def start(
    ctx: typer.Context,
    slug: str = typer.Argument(..., help="ชื่อ (slug) จาก lmds ps / lmds list", autocompletion=_complete_slug),
) -> None:
    """รันโมเดลที่เคย deploy ไว้แล้วตามชื่อ — ไม่ต้อง cd ไปหา bundle

    flag ที่ไม่ใช่ของ lmds จะถูกส่งต่อให้ controller ตรง ๆ:

        lmds start my-model --port 8001 --context 32768 --gpu-util 0.8

    controller เป็นเจ้าของ flag พวกนี้และตรวจค่าเอง (แต่ละ engine มีไม่เท่ากัน)
    """
    from lmds.fleet import FleetError, find, start_server

    server = find(slug)
    if server is None:
        err_console.print(f"[red]ไม่พบ: {slug}[/red] — ดูรายชื่อ: lmds ps หรือ lmds list")
        raise typer.Exit(code=1)
    if server.running:
        console.print(f"{slug} รันอยู่แล้ว (port {server.port})")
        return
    # --force เป็นของ lmds ไม่ใช่ของ controller — คัดออกก่อนส่งต่อ
    options = [arg for arg in ctx.args if arg != "--force"]
    force = len(options) != len(ctx.args)
    try:
        raise typer.Exit(code=start_server(server, options, force=force))
    except FleetError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None


@app.command()
def enable(
    slug: str = typer.Argument(..., help="ชื่อ (slug) จาก lmds ps / lmds list", autocompletion=_complete_slug),
    now: bool = typer.Option(False, "--now", help="สั่ง start ทันทีด้วย (ไม่รอ reboot)"),
    timeout: int = typer.Option(1800, "--timeout", help="วินาทีที่รอตอน start ใน service (โมเดลใหญ่ควรเพิ่ม)"),
    system_scope: bool = typer.Option(False, "--system", help="ติดตั้งเป็น system service (ต้อง sudo — ให้สิทธิ์เท่ากับ root)"),
) -> None:
    """ตั้งให้โมเดลกลับมาทำงานเองหลังเปิด-ปิดเครื่อง (systemd autostart)

    ค่าเริ่มต้นเป็น **user service ซึ่งไม่ต้องใช้ sudo เลย** — hub สั่งข้ามเครื่องผ่าน SSH
    ที่ไม่มี tty ให้กรอกรหัส การพึ่ง sudo จึงทำให้ปุ่มบนหน้าเว็บล้มเสมอ

    `--system` เขียนลง /etc/systemd/system ซึ่งต้อง sudo · ทางนั้นให้สิทธิ์เท่ากับ root
    เพราะ systemd unit รันคำสั่งอะไรก็ได้ในนามของ root
    """
    from lmds.fleet import FleetError, enable_autostart, find

    server = find(slug)
    if server is None:
        err_console.print(f"[red]ไม่พบ: {slug}[/red] — ดูรายชื่อ: lmds ps หรือ lmds list")
        raise typer.Exit(code=1)
    scope = "system" if system_scope else "user"
    password = ""
    if system_scope:
        console.print("[yellow]--system เขียน unit ของระบบ ต้องใช้ sudo[/yellow] "
                      "[dim](unit ของระบบรันคำสั่งอะไรก็ได้ในนามของ root)[/dim]")
        if sys.stdin.isatty():
            # ถามตรงนี้ ใช้ครั้งเดียว ไม่เก็บที่ไหน — ทะเบียน node ไม่มีฟิลด์รหัสผ่านโดยตั้งใจ
            password = typer.prompt("รหัสผ่าน sudo (Enter = ให้ sudo ถามเอง)",
                                    default="", hide_input=True, show_default=False)
    console.print(f"ติดตั้ง autostart สำหรับ [bold]{slug}[/bold] ({scope} service)…")
    try:
        name = enable_autostart(server, timeout=timeout, start_now=now, scope=scope, password=password)
    except FleetError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    console.print(f"[green]✅ เปิด autostart แล้ว[/green] ({name}) — โมเดลจะกลับมาเองหลัง reboot")
    if scope == "user":
        from lmds.fleet.manager import _linger_on

        if not _linger_on():
            console.print("[yellow]แต่ยังไม่ขึ้นตอนบูตจนกว่าจะเปิด linger[/yellow] — "
                          "รันครั้งเดียวบนเครื่องนั้น: "
                          f"[bold]sudo loginctl enable-linger {os.environ.get('USER', '$USER')}[/bold]")
    console.print(f"[dim]เช็ก: systemctl status {name} | ปิด: lmds disable {slug}[/dim]")
    if not now:
        console.print(f"[dim]start เดี๋ยวนี้เลย: lmds start {slug}  (หรือ lmds enable {slug} --now)[/dim]")


@app.command()
def disable(
    slug: str = typer.Argument(..., help="ชื่อ (slug) จาก lmds ps / lmds list", autocompletion=_complete_slug),
) -> None:
    """ยกเลิก autostart (systemd) ของโมเดล — ใช้ sudo · ไม่ได้หยุดตัวที่รันอยู่ตอนนี้"""
    from lmds.fleet import FleetError, disable_autostart

    try:
        name = disable_autostart(slug)
    except FleetError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    console.print(f"[green]ปิด autostart แล้ว[/green] ({name}) — ตัวที่รันอยู่ตอนนี้ยังไม่หยุด (ใช้ lmds stop {slug} ถ้าต้องการ)")


def context_prompt_ceiling(plan, fit) -> int:
    """เพดานของช่อง "context" ที่ `lmds deploy` ถามในเทอร์มินัล — หน่วยเดียวกับ plan.serving.context

    vLLM/SGLang: context เป็นค่าต่อคำขอ = เพดานจาก fit ตรง ๆ
    llama.cpp: context คือ --ctx-size = ก้อนรวมของทุก slot ส่วนเพดานจาก fit เป็นค่าต่อ 1 sequence
    → คูณจำนวน slot เหมือนที่ orchestrator ทำตอนวางแผน

    เดิมไม่คูณ: `lmds deploy <gguf> --concurrency 4` แล้วกด Enter รับค่าตามแผน (524,288) ถูกปัด
    เป็น 131,072 ว่า "เกินเพดานที่ปลอดภัย" คำขอเดียวจึงเหลือ 32,768 (ตรวจ 2026-10-05) ·
    โหมด --yes และหน้าเว็บไม่ผ่านทางนี้ จึงไม่โดน
    """
    ceiling = int(fit.max_safe_context or plan.serving.context)
    if plan.runtime.engine.value == "llamacpp":
        ceiling *= max(1, int(plan.serving.max_num_seqs or 1))
    # ค่าที่แผนเสนอเองต้องไม่ถูกปัดลงเพราะกด Enter
    return max(ceiling, int(plan.serving.context))


@app.command("list")
def list_bundles() -> None:
    """แสดง bundle ทั้งหมดที่รู้จักในเครื่อง (เคย start อย่างน้อยหนึ่งครั้ง)"""
    from lmds.fleet import (
        autostart_status,
        bundle_profile,
        discover,
        feature_summary,
    )

    servers = discover()
    if not servers:
        console.print("ยังไม่มี bundle ที่รู้จัก — deploy แล้ว start อย่างน้อยหนึ่งครั้งก่อน")
        return
    astat = {
        "enabled": "[green]● เปิด[/green]",
        "disabled": "[dim]○ ปิด[/dim]",
        "absent": "[dim]—[/dim]",
        "n/a": "[dim]n/a[/dim]",
    }
    from lmds.inventory import serving_now

    table = Table(title="Bundles ในเครื่องนี้")
    split_seen = False
    table.add_column("ชื่อ (slug)")
    # สถานะเป็นสัญลักษณ์ตัวเดียว — ตารางนี้มี 7 คอลัมน์อยู่แล้ว ใส่คำเต็มจะเบียดจนหัวตารางหาย
    # บนจอแคบ (มีคำอธิบายสัญลักษณ์ใต้ตาราง) · รายละเอียดเต็ม + endpoint ดูที่ lmds ps
    table.add_column("", no_wrap=True)
    table.add_column("โมเดล", max_width=32, overflow="fold")
    table.add_column("engine")
    table.add_column("port", justify="right")
    # ตัวเลขที่ "คำขอเดียว" ใช้ได้ — ไม่ใช่ --ctx-size ของ llama.cpp ซึ่งเป็นก้อนรวมของทุก slot
    table.add_column("context\nต่อคำขอ", justify="right", no_wrap=True)
    table.add_column("รองรับ (support)")
    table.add_column("autostart")
    for server in servers:
        profile = bundle_profile(server.controller) if server.controller_exists else None
        engine = ((profile or {}).get("runtime") or {}).get("engine") or server.engine or "-"
        serving = serving_now(server, profile)
        context = serving["context_per_request"]
        context_str = f"{context:,}" if context else "-"
        if context and serving["context"] and context < serving["context"]:
            context_str += f" [dim]×{serving['slots']}[/dim]"
            split_seen = True
        support = feature_summary(profile) if profile else "-"
        status = autostart_status(server.slug) if server.controller_exists else "absent"
        # controller หาย = สั่ง start/restart ไม่ได้ — ใช้สัญลักษณ์เตือนแทนคอลัมน์แยก
        state = _status_symbol(server)
        if not server.controller_exists and not server.running:
            state = "[red]⚠[/red]"
        table.add_row(
            server.slug,
            state,
            server.model_id or server.model,
            engine,
            str(server.port) if server.port else "-",
            context_str,
            support,
            astat.get(status, status),
        )
    console.print(table)
    first = servers[0].slug if servers else "<ชื่อ>"
    console.print(
        "\n[dim]สถานะ:[/dim] [green]●[/green] [dim]running ·[/dim] [yellow]◐[/yellow] [dim]loading ·[/dim] "
        "○ [dim]stopped ·[/dim] [red]⚠[/red] [dim]ไฟล์ controller หาย (start/restart ไม่ได้)[/dim]\n"
        "[dim]context/คำขอ = token ที่คำขอเดียวใช้ได้ (prompt + คำตอบ) ตามค่าที่รันอยู่/บันทึกไว้[/dim]"
        + ("[dim] · ×N = llama.cpp แบ่ง --ctx-size ให้ N slot เท่า ๆ กัน[/dim]" if split_seen else "")
        + "\n"
        "[dim]คอลัมน์แรก (slug) คือชื่อที่ใช้กับทุกคำสั่ง — copy ไปใช้ได้เลย:[/dim]\n"
        f"  lmds start {first}\n"
        f"  lmds start {first} --port 8001   [dim]# flag ของ controller ส่งต่อได้เลย[/dim]\n"
        f"  lmds stop {first}\n"
        f"  lmds restart {first}\n"
        f"  lmds logs {first} -f\n"
        f"  lmds enable {first}\n"
        f"  lmds repair {first}\n"
        f"  lmds remove {first}\n"
        "\n"
        "[dim]start[/dim] เปิดโมเดล · [dim]stop[/dim] หยุด · [dim]restart[/dim] เปิดใหม่ (ใช้ตอนเปลี่ยน option)\n"
        "[dim]logs -f[/dim] ดู log สด (Ctrl-C ออก ไม่หยุดโมเดล) · [dim]enable[/dim] ให้กลับมาเองหลัง reboot\n"
        "[dim]repair[/dim] โหลดไฟล์ที่ขาดกลับมา · [dim]remove[/dim] ลบทิ้งทั้งหมด "
        "([dim]--keep-weights[/dim] = เก็บ weight ไว้)\n"
        "\n"
        "[dim]endpoint + สถานะ health เต็ม ๆ: lmds ps[/dim]"
    )


@app.command()
def remove(
    slug: str = typer.Argument(..., help="ชื่อ (slug) จาก lmds list", autocompletion=_complete_slug),
    keep_weights: bool = typer.Option(False, "--keep-weights", help="ไม่ลบ weight (เก็บไว้ deploy ใหม่โดยไม่ต้องโหลดซ้ำ)"),
    yes: bool = typer.Option(False, "--yes", "-y", help="ไม่ต้องถามยืนยัน"),
    dry_run: bool = typer.Option(False, "--dry-run", help="แสดงว่าจะลบอะไรบ้าง แล้วจบ — ไม่ลบจริง"),
) -> None:
    """ลบโมเดลออกจากเครื่อง: หยุด → ยกเลิก autostart → ลบ bundle/ทะเบียน/log/weight

    `--dry-run` ใช้ดูรายการก่อนตัดสินใจ (และเป็นตัวที่หน้าเว็บเรียกก่อนถามยืนยัน)
    """
    from lmds.fleet import FleetError, find, removal_failed, removal_plan, remove_server

    server = find(slug)
    if server is None:
        err_console.print(f"[red]ไม่พบ: {slug}[/red] — ดูรายชื่อ: lmds list")
        raise typer.Exit(code=1)

    from lmds.fleet.manager import is_kept

    plan = removal_plan(server, include_weights=not keep_weights)
    # ของที่ bundle อื่นยังใช้ (weight ก้อนเดียวกัน) ไม่ถูกลบ — แยกตารางและบอกชื่อผู้ใช้ ไม่ปนกับ "จะลบทั้งหมดนี้"
    # (audit 2026-10-06: `remove qwen3-32b-stacked -y` ลบ weight ของ `qwen3-32b` ที่กำลังรัน)
    kept = [item for item in plan if is_kept(item)]
    items = [item for item in plan if not is_kept(item)]
    if not items:
        console.print(f"ไม่พบไฟล์ของ {slug} ที่ต้องลบ")
    else:
        table = Table(title=f"จะลบทั้งหมดนี้ ({slug})")
        table.add_column("รายการ")
        table.add_column("path")
        table.add_column("ขนาด", justify="right")
        total = 0
        for item in items:
            total += item.size_bytes
            table.add_row(item.label, str(item.path), _human_size(item.size_bytes))
        console.print(table)
        console.print(f"รวม [bold]{_human_size(total)}[/bold]")
    if kept:
        keep_table = Table(title="เก็บไว้ ไม่ลบ — bundle อื่นยังใช้อยู่")
        keep_table.add_column("รายการ")
        keep_table.add_column("path")
        keep_table.add_column("ขนาด", justify="right")
        keep_table.add_column("ยังใช้โดย")
        for item in kept:
            keep_table.add_row(item.label, str(item.path), _human_size(item.size_bytes),
                               ", ".join(item.shared_with))
        console.print(keep_table)
        console.print("[dim]ของก้อนนี้จะถูกลบเมื่อลบ bundle ตัวสุดท้ายที่ใช้มัน[/dim]")
    if server.running:
        err_console.print("[yellow]โมเดลนี้กำลังรันอยู่ — จะถูกหยุดก่อนลบ[/yellow]")
    if keep_weights:
        console.print("[dim]--keep-weights: weight จะไม่ถูกลบ (deploy ใหม่แล้วใช้ต่อได้เลย)[/dim]")

    if dry_run:
        console.print("[dim]--dry-run: ยังไม่ได้ลบอะไร · ลบจริง: "
                      f"[bold]lmds remove {slug} -y[/bold][/dim]")
        return

    # ไม่มี terminal ให้ตอบ (เช่นถูกเรียกผ่าน SSH จาก hub) — "Aborted." เฉย ๆ ไม่บอกอะไรเลย
    # ว่าทำไมและต้องทำยังไงต่อ ผู้ใช้จะคิดว่าคำสั่งทำงานแล้วไม่มีอะไรเกิดขึ้น
    if not yes and not sys.stdin.isatty():
        err_console.print("[red]ตอบยืนยันไม่ได้ — คำสั่งนี้ไม่ได้รันจาก terminal[/red]")
        err_console.print(f"[dim]ดูรายการก่อน: [bold]lmds remove {slug} --dry-run[/bold] · "
                          f"ลบจริง: [bold]lmds remove {slug} -y[/bold][/dim]")
        raise typer.Exit(code=2)

    if not yes and not typer.confirm("ยืนยันลบ? (กู้คืนไม่ได้)", default=False):
        console.print("ยกเลิก")
        raise typer.Exit(code=1)

    try:
        lines = remove_server(server, include_weights=not keep_weights)
    except FleetError as exc:
        # หยุดโมเดลไม่ได้ = ยังไม่ได้ลบอะไร — ไม่ใช่เรื่องสิทธิ์ไฟล์ จึงไม่พาไปที่ `sudo rm -rf` ข้างล่าง
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    for line in lines:
        console.print(f"  {line}")

    # "เรียบร้อย" ทั้งที่ยังเหลือของอยู่ = คำโกหกที่ผู้ใช้จะรู้ตัวตอนดิสก์ไม่ลด
    # (เคสจริง: weight ที่ container โหลดมาเป็น root เหลือ 23 GB)
    failed = removal_failed(lines)
    if failed:
        err_console.print(f"\n[red]ลบ {slug} ไม่ครบ — ยังเหลือของที่ลบไม่ได้[/red]")
        err_console.print("[dim]มักเป็นไฟล์ที่ container เขียนไว้ในนามของ root — ต้องใช้ sudo:[/dim]")
        for line in failed:
            path = line.rsplit(": ", 1)[-1]
            err_console.print(f"  [bold]sudo rm -rf {path}[/bold]")
        raise typer.Exit(code=2)
    console.print(f"[green]ลบ {slug} เรียบร้อย[/green]")


@app.command()
def web(
    port: int = typer.Option(8600, "--port", callback=_at_least(1, 65535), help="พอร์ตของหน้าเว็บ (1-65535)"),
    bind: str = typer.Option("127.0.0.1", "--bind", help="127.0.0.1 = เครื่องนี้เท่านั้น · 0.0.0.0 = ทั้งวง network"),
    token: str = typer.Option("", "--token", help="บังคับ token (ว่าง = สุ่มให้เมื่อ bind ออก network)"),
    background: bool = typer.Option(False, "--background", "-b", help="รันเบื้องหลัง — terminal ว่างใช้ CLI ต่อได้"),
    stop_web: bool = typer.Option(False, "--stop", help="หยุดตัวที่รันเบื้องหลังอยู่"),
    restart_web: bool = typer.Option(False, "--restart", help="หยุดตัวที่รันอยู่แล้วเปิดใหม่ (ลิงก์เดิมใช้ได้ต่อ)"),
    status_only: bool = typer.Option(False, "--status", help="บอกว่ามีตัวไหนรันอยู่ + ลิงก์ของมัน"),
    new_token: bool = typer.Option(False, "--new-token", help="สุ่ม token ใหม่ (ลิงก์เดิมใช้ไม่ได้ทันที)"),
    enable: bool = typer.Option(False, "--enable", help="ให้ขึ้นเองหลัง reboot และฟื้นเองถ้าตาย (systemd user service)"),
    disable: bool = typer.Option(False, "--disable", help="เลิกให้ขึ้นเอง"),
    no_auth: bool = typer.Option(False, "--no-auth",
                                 help="เปิดโดยไม่ต้องใช้ token — ใครที่ถึงพอร์ตนี้ได้คุมทั้งฟลีตได้"),
) -> None:
    """เปิดหน้าเว็บคุมโมเดล — ดูสถานะ, start/stop, doctor, logs ในหน้าเดียว"""
    from lmds.web import daemon

    # ค่าที่ผู้ใช้พิมพ์มาเองต้องถูกตรวจก่อนอย่างอื่น — flag ที่ผิดควรถูกบอกทันที
    # ไม่ใช่ไปโผล่ทีหลังหรือถูกบังด้วยข้อความเรื่องพอร์ตซึ่งไม่เกี่ยวกัน
    for value, where in ((token, "--token"), (os.environ.get(daemon.TOKEN_ENV, ""), f"${daemon.TOKEN_ENV}")):
        if value:
            try:
                daemon.validate_token(value)
            except daemon.TokenError as exc:
                err_console.print(f"[red]{where}: {exc}[/red]")
                raise typer.Exit(code=1) from None

    def show_running(state: dict, prefix: str) -> None:
        """พิมพ์ลิงก์ของ *ตัวที่เสิร์ฟจริง* — ลิงก์ที่ใช้ไม่ได้แย่กว่าไม่พิมพ์เลย"""
        from lmds.hardware.profiler import primary_ip

        console.print(f"{prefix} (PID {state['pid']} · พอร์ต {state['port']})")
        exposed_now = state.get("bind") not in {"127.0.0.1", "localhost", "::1"}
        hosts = [h for h in (primary_ip() if exposed_now else "", "127.0.0.1") if h]
        for h in dict.fromkeys(hosts):
            console.print(f"  [bold]{daemon.url(state, h)}[/bold]")

    if status_only:
        state = daemon.running()
        if state is None and daemon.service_active():
            token_now = daemon.remembered_token() or os.environ.get(daemon.TOKEN_ENV, "")
            console.print(f"หน้าเว็บรันอยู่ [dim](systemd — {daemon.UNIT_NAME})[/dim]")
            from lmds.hardware.profiler import primary_ip

            for host in dict.fromkeys(h for h in (primary_ip(), "127.0.0.1") if h):
                console.print(f"  [bold]http://{host}:{port}/[/bold]")
            if token_now:
                console.print(f"\n  token: [bold]{token_now}[/bold]")
            console.print("[dim]เปิดใหม่: lmds web --restart · หยุด: lmds web --stop · "
                          "เลิกให้ขึ้นเอง: lmds web --disable[/dim]")
            return
        if state is None:
            console.print("ไม่มีหน้าเว็บที่รันเบื้องหลังอยู่ — เปิดด้วย: [bold]lmds web -b --bind 0.0.0.0[/bold]")
            return
        show_running(state, "หน้าเว็บรันอยู่")
        if state.get("token"):
            console.print(f"\n  token: [bold]{state['token']}[/bold]")
        return

    # หน้าเว็บที่ systemd ดูแลอยู่ต้องสั่งผ่าน systemd — ไม่งั้น --restart ไปไม่ถึงตัวที่เสิร์ฟจริง
    # แล้วบ่นว่า "พอร์ตไม่ว่าง มีโปรแกรมอื่นยึดอยู่" ทั้งที่มันคือของเราเอง (เจอจริง: แก้โค้ดแล้ว
    # restart แต่ server ยังรันของเก่า → endpoint ใหม่ตอบ 404)
    if (stop_web or restart_web) and daemon.service_active():
        action = "stop" if stop_web else "restart"
        if not daemon.service_control(action):
            err_console.print(f"[red]สั่ง systemd {action} ไม่สำเร็จ[/red] — "
                              f"ดู: systemctl --user status {daemon.UNIT_NAME}")
            raise typer.Exit(code=1)
        console.print(f"{'หยุด' if stop_web else 'เปิดใหม่'}หน้าเว็บแล้ว "
                      f"[dim](ผ่าน systemd — {daemon.UNIT_NAME})[/dim]")
        if restart_web:
            state = daemon.running() or {}
            token_now = state.get("token") or daemon.remembered_token()
            if token_now:
                console.print(f"\n  token: [bold]{token_now}[/bold]")
        return

    if disable:
        import subprocess as _sp

        _sp.run(["systemctl", "--user", "disable", "--now", daemon.UNIT_NAME], capture_output=True)
        daemon.unit_path().unlink(missing_ok=True)
        _sp.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
        console.print("เลิกให้หน้าเว็บขึ้นเองแล้ว")
        return

    if enable:
        import shutil as _shutil
        import subprocess as _sp

        if _shutil.which("systemctl") is None:
            err_console.print("[red]เครื่องนี้ไม่มี systemd[/red] — ใช้ lmds web -b แทน "
                              "(รันจนกว่าเครื่องจะรีบูต)")
            raise typer.Exit(code=1)
        # service ก็ต้องมี token เหมือนกัน ไม่ว่าจะ bind ที่ไหน — เดิมสุ่มให้เฉพาะตอนเปิด
        # ออก network แล้วปล่อย 127.0.0.1 โล่ง · --no-auth คือทางเดียวที่จะไม่มี
        token = token or os.environ.get(daemon.TOKEN_ENV) or daemon.remembered_token()
        if not token and not no_auth:
            token = daemon.new_token()
            daemon.remember_token(token)
        # ตัวที่รันอยู่แบบ -b จะชนพอร์ตกับ service — หยุดให้ก่อน
        if daemon.running():
            daemon.stop()
            daemon.wait_until_free(bind, port)
        path = daemon.unit_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        # ไฟล์นี้มี token อยู่ข้างใน — เขียนแบบ 0600 ตั้งแต่แรก ไม่ใช่เขียนก่อนแล้ว chmod ทีหลัง
        daemon.write_private(path, daemon.render_unit(port, bind, token))
        _sp.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
        result = _sp.run(["systemctl", "--user", "enable", "--now", daemon.UNIT_NAME],
                         capture_output=True, text=True)
        if result.returncode != 0:
            err_console.print(f"[red]เปิดบริการไม่สำเร็จ[/red] {result.stderr.strip()[:300]}")
            raise typer.Exit(code=1)
        # ไม่มี linger = service ตายตอน logout และไม่ขึ้นตอนบูต ซึ่งขัดกับเหตุผลที่สั่ง --enable
        linger = _sp.run(["loginctl", "enable-linger"], capture_output=True, text=True)
        console.print(f"[green]หน้าเว็บขึ้นเองแล้ว[/green] — ฟื้นเองถ้าตาย ({daemon.UNIT_NAME})")
        if linger.returncode != 0:
            console.print("[yellow]แต่ยังไม่ขึ้นตอนบูต[/yellow] — รันเองครั้งเดียว: "
                          f"[bold]sudo loginctl enable-linger {os.environ.get('USER', '$USER')}[/bold]")
        if token:
            console.print(f"\n  token: [bold]{token}[/bold]")
        # ที่อยู่ให้ Prometheus scrape — ไม่ใช่ 0.0.0.0 (นั่นคือที่อยู่สำหรับ bind ไม่ใช่ที่อยู่ที่ต่อเข้ามา)
        # bind ออก network แล้วค่อยให้ IP จริงของเครื่อง · ไม่ออกก็ใช้ 127.0.0.1 (Prometheus ต้องรันเครื่องเดียวกัน)
        if bind not in {"127.0.0.1", "localhost", "::1"}:
            from lmds.hardware.profiler import primary_ip

            scrape_host = primary_ip() or "127.0.0.1"
        else:
            scrape_host = "127.0.0.1"
        console.print("\n[dim]ต่อ Prometheus (scrape เครื่องนี้เครื่องเดียว ได้ข้อมูลทั้งฟลีต):[/dim]")
        console.print(daemon.prometheus_scrape_config(scrape_host, port, token))
        console.print("[dim]ดูสถานะ: systemctl --user status lmds-web · เลิก: lmds web --disable[/dim]")
        return

    if stop_web or restart_web:
        stopped = daemon.stop()
        if stopped is not None:
            # "หยุดแล้ว" ต้องแปลว่าพอร์ตว่างจริง — SIGTERM ไม่ได้คืน socket ทันที ถ้าไม่รอ
            # คำสั่งถัดไปของผู้ใช้ (ทั้ง --restart และ `lmds web -b` ที่พิมพ์เอง) จะฟ้อง
            # "พอร์ตไม่ว่าง" จากตัวที่เขาเพิ่งสั่งหยุดไปเอง
            daemon.wait_until_free(stopped.get("bind") or bind, int(stopped.get("port") or port))
            console.print(f"หยุดหน้าเว็บแล้ว (PID {stopped['pid']})")
        elif stop_web:
            err_console.print("ไม่พบหน้าเว็บที่รันเบื้องหลังอยู่")
            # พอร์ตไม่ว่างทั้งที่ไม่มีของเรา = มีอย่างอื่นยึดอยู่ ต้องบอก ไม่งั้นสตาร์ตรอบหน้าจะงงซ้ำ
            if daemon.port_busy(bind, port):
                err_console.print(f"[yellow]แต่พอร์ต {port} ไม่ว่าง[/yellow] — มีโปรแกรมอื่นยึดอยู่: "
                                  f"[bold]ss -ltnp | grep {port}[/bold]")
            raise typer.Exit(code=1)
        if stop_web:
            return

    try:
        from lmds.web import serve
    except ImportError:
        err_console.print("[red]ยังไม่ได้ติดตั้งส่วนเว็บ[/red] — ติดตั้ง: "
                          "[bold]~/.local/share/lmds/venv/bin/pip install 'fastapi>=0.110' 'uvicorn>=0.27'[/bold]")
        raise typer.Exit(code=1) from None

    # มีตัวรันอยู่แล้วต้องไม่สตาร์ตซ้อน — รอบสองจะ bind ไม่ได้แล้วตาย แต่เราเผลอพิมพ์
    # token ใหม่ให้ไปแล้ว ผู้ใช้จึงเปิดลิงก์แล้วเจอ "ต้องมี token" ทั้งที่ copy มาถูก
    existing = daemon.running()
    if existing is not None:
        show_running(existing, "[yellow]มีหน้าเว็บรันอยู่แล้ว[/yellow] — ใช้ลิงก์นี้")
        console.print("[dim]เปิดใหม่/เปลี่ยนพอร์ต: [bold]lmds web --restart -b[/bold] · "
                      "หยุด: [bold]lmds web --stop[/bold] · "
                      "เปลี่ยน token: [bold]lmds web --restart -b --new-token[/bold][/dim]")
        # ออกด้วย EXIT_ALREADY_RUNNING ไม่ใช่ 0 — systemd unit ตั้ง Restart=always ไว้
        # ถ้าจบด้วย 0 มันอ่านว่า "ทำงานเสร็จสวย" แล้วปลุกใหม่ทุก RestartSec ไม่รู้จบ
        # เจอจริง: มีคนรัน `lmds web` ด้วยมือค้างถือพอร์ตไว้ ตัวของ service จึงเจอตัวนี้
        # ทุกครั้งแล้วจบ — วนไป 144 รอบเงียบ ๆ โดยไม่มีใครรู้ ส่วนที่เสิร์ฟจริงคือตัวมือ
        # ซึ่งรันโค้ดคนละรุ่นกับที่ติดตั้งไว้ · unit จับคู่ด้วย RestartPreventExitStatus
        raise typer.Exit(code=daemon.EXIT_ALREADY_RUNNING)
    if daemon.port_busy(bind, port):
        err_console.print(f"[red]พอร์ต {port} ไม่ว่าง[/red] — มีโปรแกรมอื่นยึดอยู่ (ไม่ใช่ของ lmds)")
        err_console.print(f"[dim]ดูว่าใคร: [bold]ss -ltnp | grep {port}[/bold] · "
                          f"หรือใช้พอร์ตอื่น: [bold]lmds web --port {port + 1}[/bold][/dim]")
        raise typer.Exit(code=1)

    # หน้านี้สั่ง start/stop/ลบโมเดลได้ทุกเครื่องในทะเบียน ผ่าน SSH ด้วยกุญแจของ hub —
    # ใครที่ยิงถึงพอร์ตนี้ได้โดยไม่ต้องยืนยันตัวตน คุมทั้งฟลีตได้
    #
    # เดิม token ถูกสุ่มให้เฉพาะตอน bind ออก network ส่วน 127.0.0.1 (ค่าปริยาย) ปล่อยโล่ง
    # โดยถือว่า "เครื่องนี้เท่านั้น" = ปลอดภัย ซึ่งไม่จริงสองทาง:
    #   · ผู้ใช้อื่นบนเครื่องเดียวกันเปิด localhost:8600 แล้วได้สิทธิ์ของ user ที่รัน hub
    #   · เพจใดก็ได้ที่ผู้ใช้เปิดในเบราว์เซอร์ยิง POST มาที่ 127.0.0.1 ได้ (CSRF/DNS rebinding)
    #     — token ปิดทางนี้เพราะเพจคนละ origin อ่าน localStorage ของหน้านี้ไม่ได้
    # ตอนนี้จึงต้องมี token เสมอ เว้นแต่สั่ง --no-auth มาเอง
    exposed = bind not in {"127.0.0.1", "localhost", "::1"}
    if new_token:
        daemon.forget_token()

    # ลำดับที่มาของ token — ตัวบนสุดที่มีค่าชนะ · ผู้ใช้ต้องเดาได้ว่ามันมาจากไหน
    #   1. --no-auth   2. --token   3. $LMDS_WEB_TOKEN   4. ที่จำไว้ในเครื่อง   5. ถามตอนสตาร์ต   6. สุ่มให้
    source = "--token"
    if no_auth:
        if token or os.environ.get(daemon.TOKEN_ENV):
            err_console.print("[red]--no-auth ใช้คู่กับ --token/$LMDS_WEB_TOKEN ไม่ได้ — เลือกอย่างใดอย่างหนึ่ง[/red]")
            raise typer.Exit(code=1)
        token, source = "", "--no-auth"
    elif token:
        token = daemon.validate_token(token)
    elif os.environ.get(daemon.TOKEN_ENV):
        token = daemon.validate_token(os.environ[daemon.TOKEN_ENV])
        source = f"${daemon.TOKEN_ENV}"
    elif daemon.remembered_token():
        token, source = daemon.remembered_token(), "ที่จำไว้ในเครื่อง"
    else:
        # ครั้งแรกของเครื่องนี้ — ถามก่อน ปล่อยว่างแล้วสุ่มให้ · ไม่มี terminal ก็สุ่มเลย
        if sys.stdin.isatty():
            console.print(f"[bold]ตั้ง token สำหรับเข้าหน้าเว็บ[/bold] "
                          f"(อย่างน้อย {daemon.MIN_TOKEN_LEN} ตัว · Enter เฉย ๆ = สุ่มให้)")
            while True:
                typed = typer.prompt("token", default="", show_default=False).strip()
                if not typed:
                    token, source = daemon.new_token(), "สุ่มให้"
                    break
                try:
                    token, source = daemon.validate_token(typed), "ที่กรอกเอง"
                    break
                except daemon.TokenError as exc:
                    err_console.print(f"[red]{exc}[/red]")
        else:
            token, source = daemon.new_token(), "สุ่มให้"
        daemon.remember_token(token)

    if not token:
        err_console.print("[red]--no-auth: หน้านี้เปิดโดยไม่ต้องยืนยันตัวตน[/red] — "
                          "ใครที่ยิงถึงพอร์ตนี้ได้ start/stop/ลบโมเดลได้ทุกเครื่องในทะเบียน")
        err_console.print("[dim]เอา --no-auth ออกเพื่อกลับไปใช้ token (จำไว้ให้แล้ว ไม่ต้องตั้งใหม่)[/dim]")

    # ไม่ใส่ token ใน URL อีกต่อไป — URL ไปอยู่ใน history/log/referrer ของเบราว์เซอร์
    # และคนที่ยืนดูจอก็อ่านได้ · หน้าเว็บมีช่องให้กรอก token เอง (จำไว้ให้ในเบราว์เซอร์)
    if not exposed:
        console.print(f"เปิดที่: [bold]http://127.0.0.1:{port}/[/bold]")
    else:
        # 0.0.0.0 เป็นที่อยู่สำหรับ bind ไม่ใช่ที่อยู่ที่เปิดในเบราว์เซอร์ได้ —
        # พิมพ์ IP จริงของเครื่องให้ ไม่งั้นผู้ใช้ต้องไปหา IP เอง
        from lmds.hardware.profiler import primary_ip

        hosts = [h for h in (primary_ip(), "127.0.0.1") if h]
        console.print("เปิดที่:")
        for h in dict.fromkeys(hosts):
            console.print(f"  [bold]http://{h}:{port}/[/bold]")
    if token:
        console.print(f"\n  token: [bold]{token}[/bold]  [dim]({source})[/dim]")
        console.print("[dim]กรอกในหน้าเว็บครั้งแรกครั้งเดียว เบราว์เซอร์จำให้ · "
                      "ดูอีกครั้ง: lmds web --status[/dim]")
    if exposed:
        console.print("[dim]ทุกคนที่เข้าถึงเครื่องนี้ในวง network เปิดหน้านี้ได้ — อย่าแชร์ token ออกนอกทีม[/dim]")
        console.print("[dim]เครื่องที่มีหลายวง (เช่น Tailscale/VPN) ใช้ IP ของวงนั้นแทนได้ พอร์ตและ token เดียวกัน[/dim]")
    if background:
        # หน้าเว็บกับ CLI ต้องใช้พร้อมกันได้ — รันค้าง terminal ไว้ทำให้เลือกได้อย่างเดียว
        import subprocess

        log_path = daemon.log_file()
        log_path.parent.mkdir(parents=True, exist_ok=True)
        # token ไปทาง environment ไม่ใช่ argv — `ps` อ่าน argv ของทุก process บนเครื่องได้
        # ส่วน /proc/<pid>/environ อ่านได้เฉพาะเจ้าของกับ root · เหตุผลเดียวกับที่ controller
        # ส่ง key ของโมเดลทาง --api-key-file และ `lmds key set` รับทาง stdin
        child_env = {**os.environ}
        if token:
            child_env[daemon.TOKEN_ENV] = token
        else:
            child_env.pop(daemon.TOKEN_ENV, None)
        with open(log_path, "ab") as log:
            proc = subprocess.Popen(
                [sys.executable, "-m", "lmds.cli.main", "web",
                 "--port", str(port), "--bind", bind, *([] if token else ["--no-auth"])],
                stdout=log, stderr=log, start_new_session=True, env=child_env,
            )
        # ต้องรอให้มันรับ connection ได้จริงก่อน — เคสที่พังคือ bind ไม่ได้แล้วตายใน 0.2 วิ
        # ซึ่ง Popen มองว่าสำเร็จ แล้วเราก็พิมพ์ลิงก์พร้อม token ที่ไม่มีใครถืออยู่ให้ผู้ใช้
        if not daemon.wait_until_serving(bind, port, proc.pid):
            proc.poll()
            err_console.print(f"[red]เปิดหน้าเว็บไม่สำเร็จ[/red] — log: {log_path}")
            tail = daemon.log_tail()
            if tail:
                err_console.print(f"[dim]{tail}[/dim]")
            raise typer.Exit(code=1)
        daemon.write_state(proc.pid, port, bind, token)
        console.print(f"[dim]รันเบื้องหลัง (PID {proc.pid}) · log: {log_path}[/dim]")
        console.print("[dim]ดูลิงก์อีกครั้ง: lmds web --status · หยุด: lmds web --stop[/dim]")
        return

    console.print("[dim]หยุดด้วย Ctrl-C · หรือรันเบื้องหลังด้วย: lmds web --background[/dim]")
    try:
        serve(host=bind, port=port, token=token)
    except KeyboardInterrupt:
        console.print("ปิดหน้าเว็บแล้ว")


@app.command()
def doctor(
    slug: str = typer.Argument(..., help="ชื่อ (slug) จาก lmds list", autocompletion=_complete_slug),
    as_json: bool = typer.Option(False, "--json", help="พิมพ์ผลเป็น JSON (โครงเดียวกับ GET /api/models/{slug}/doctor)"),
    no_probe: bool = typer.Option(
        False, "--no-probe",
        help="ไม่รัน container ชั่วคราวไปถาม image ว่ารู้จักสถาปัตยกรรมของโมเดลไหม และไม่จดผลลงดิสก์ — "
             "ข้อที่ข้ามอยู่ใน skipped ของ --json"),
) -> None:
    """ตรวจว่าทำไมโมเดลนี้ยัง download/start ไม่ผ่าน — บอกสาเหตุพร้อมคำสั่งแก้

    ตรวจด้วยข้อเท็จจริงบนเครื่องล้วน ไม่ใช้ LLM · exit 0 ผ่าน, 2 มีข้อที่ต้องแก้ (`--json` ใช้ exit code ชุดเดียวกัน)
    """
    from lmds.doctor import Status, diagnose

    result = diagnose(slug, probe=not no_probe)
    if as_json:
        # hub เรียกแบบนี้ผ่าน SSH ให้เครื่องมือ MCP (`lmds mcp`) — เดิม doctor มีแต่ตารางของ rich ที่ตัดคำตามความกว้างจอ
        print(json.dumps(result.payload(), ensure_ascii=False))
        if result.failed:
            raise typer.Exit(code=2)
        return
    icon = {Status.OK: "[green]✅[/green]", Status.WARN: "[yellow]⚠️ [/yellow]", Status.FAIL: "[red]❌[/red]"}

    table = Table(title=f"Doctor: {slug}", show_header=True)
    table.add_column("")
    table.add_column("ตรวจ")
    table.add_column("ผล")
    for finding in result.findings:
        table.add_row(icon[finding.status], finding.name, finding.detail)
    console.print(table)

    todo = result.failed + result.warnings
    if todo:
        console.print("\n[bold]วิธีแก้[/bold]")
        for finding in todo:
            if finding.fix:
                console.print(f"  {finding.name}: [cyan]{finding.fix}[/cyan]")

    if result.skipped:
        console.print(f"\n[dim]ไม่ได้ตรวจ (--no-probe): {', '.join(result.skipped)}[/dim]")
    if result.failed:
        err_console.print(f"\n[red]พบ {len(result.failed)} ข้อที่ต้องแก้ก่อนถึงจะรันได้[/red]")
        raise typer.Exit(code=2)
    console.print("\n[green]ไม่พบปัญหาที่บล็อกการรัน[/green]")


@app.command()
def repair(
    slug: str = typer.Argument(..., help="ชื่อ (slug) จาก lmds list", autocompletion=_complete_slug),
    force: bool = typer.Option(False, "--force", help="ยืนยันว่าเครื่องนี้รันโมเดลได้จริง ทั้งที่ตรวจไม่เจอ engine"),
) -> None:
    """ซ่อมไฟล์โมเดลที่ขาด/เสีย — โหลดเฉพาะส่วนที่หายแล้วตรวจซ้ำ (resume ได้)"""
    from lmds.fleet import FleetError, find, repair_server

    server = find(slug)
    if server is None:
        err_console.print(f"[red]ไม่พบ: {slug}[/red] — ดูรายชื่อ: lmds list")
        raise typer.Exit(code=1)
    try:
        from lmds.hardware import serving

        blocked = serving.guard(slug, "repair", force=force)
        if blocked:
            err_console.print(f"[red]{blocked}[/red]")
            raise typer.Exit(code=1)
        console.print(f"ซ่อม {slug}: download (resume) → verify-files → (llama.cpp เก่ากว่าโมเดล: build ใหม่)")
        code = repair_server(server, force=force)
    except FleetError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    if code == 0:
        console.print(f"[green]{slug} ไฟล์ครบและถูกต้อง · รันไทม์รู้จักโมเดลแล้ว[/green]")
    else:
        err_console.print(f"[red]ยังไม่ผ่าน — ดูข้อความด้านบน (exit {code})[/red]")
    raise typer.Exit(code=code)


@bundles_app.command("refresh")
def bundles_refresh(
    slugs: Optional[list[str]] = typer.Argument(None, help="bundle ที่จะ regenerate (ว่างคู่กับ --all = ทุกใบบนเครื่องนี้)",
                                                autocompletion=_complete_slug),
    all_bundles: bool = typer.Option(False, "--all", help="ทุก bundle บนเครื่องนี้"),
    if_older: bool = typer.Option(False, "--if-older", help="ข้ามใบที่ตรง template ของ lmds อยู่แล้ว (regenerate เฉพาะที่เก่ากว่า)"),
    json_out: bool = typer.Option(False, "--json", help="พิมพ์ผลเป็น JSON"),
) -> None:
    """regenerate controller จากแผนที่เก็บใน MODEL_PROFILE.yaml — ออฟไลน์ ไม่ถาม Hugging Face ไม่เรียก LLM

    ต่างจาก `lmds rebuild` ที่ inspect ใหม่ทุกครั้ง (ต้องมีเน็ต/token) · เก็บ controller เดิมเป็น `.replaced-<เวลา>` ·
    bundle.env / bundle.args / cluster.env ไม่แตะ · bundle จาก `lmds adopt` ข้าม · profile รุ่นเก่าที่ขาดคีย์ =
    รายงาน "ต้อง lmds rebuild ออนไลน์" ไม่ล้มทั้งงาน · `lmds node install` และปุ่ม Update เรียกให้เองบนทุกเครื่อง
    · exit 0 เสมอเมื่อทำงานได้ (ไม่มี bundle ก็ 0) · exit 1 เฉพาะเมื่อ regenerate ใบไหนล้มจริง (error)
    """
    from lmds.fleet.refresh import format_result, refresh_bundles

    if not slugs and not all_bundles:
        err_console.print("[red]ระบุชื่อ bundle หรือใช้ --all[/red]")
        raise typer.Exit(code=1)
    results = refresh_bundles(list(slugs) if slugs and not all_bundles else None, if_older=if_older)
    if json_out:
        print(json.dumps([r.payload() for r in results], ensure_ascii=False))
    else:
        if not results:
            console.print("[dim]ไม่มี bundle บนเครื่องนี้ — ไม่มีอะไรต้อง regenerate[/dim]")
        for r in results:
            colour = {"refreshed": "green", "current": "dim", "adopted": "dim", "needs-online": "yellow",
                      "error": "red", "missing": "red"}.get(r.action, "")
            line = format_result(r)
            console.print(f"[{colour}]{line}[/{colour}]" if colour else line, highlight=False)
        done = sum(1 for r in results if r.action == "refreshed")
        online = sum(1 for r in results if r.action == "needs-online")
        if results:
            console.print(f"[dim]regenerate {done} · ตรงอยู่แล้ว {sum(1 for r in results if r.action == 'current')} · "
                          f"adopted {sum(1 for r in results if r.action == 'adopted')} · ต้อง rebuild ออนไลน์ {online}"
                          + (" — lmds rebuild <slug> ทีละใบบนเครื่องที่มีเน็ต" if online else "") + "[/dim]")
    if any(r.action in ("error", "missing") for r in results):
        raise typer.Exit(code=1)


def _freshness(source: str, last_seen: str, probed: bool) -> str:
    """ข้อมูลของแถวนี้เก่าแค่ไหน — "สด" เฉพาะรอบที่เพิ่งต่อเข้าไปจริง"""
    if probed and source == "cache":
        return "[green]สด[/green]"
    if not last_seen:
        return "[yellow]ยังไม่เคย probe[/yellow]"
    from datetime import datetime

    try:
        then = datetime.fromisoformat(last_seen)
    except ValueError:
        return f"[dim]{last_seen[:16]}[/dim]"
    minutes = int((datetime.now(then.tzinfo) - then).total_seconds() // 60)
    if minutes < 2:
        return "[green]เมื่อครู่[/green]"
    if minutes < 90:
        return f"{minutes} นาทีก่อน"
    hours = minutes // 60
    if hours < 48:
        return f"[yellow]{hours} ชม.ก่อน[/yellow]"
    return f"[red]{hours // 24} วันก่อน[/red]"


def _probe_fleet(nodes: list, *, remember: bool = True, seen: dict | None = None) -> dict:
    """probe ทุกเครื่องพร้อมกันแล้วคืนรูปเดียวกับ snapshot ของหน้าเว็บ ({ชื่อ: {"data": …}})

    หน้าเว็บมีตัว refresh เบื้องหลังคอยอุ่นแคชไว้ให้ · CLI เป็น process ครั้งเดียวจบ
    จึงไม่มีแคชอะไรเลยและตกไปใช้ตัวนับจากทะเบียนเสมอ — ซึ่งเป็นของรอบที่ probe ล่าสุด
    ไม่ใช่ของตอนนี้ · เขียนผลกลับทะเบียนด้วย ครั้งถัดไปที่ไม่ใส่ --check จะได้ไม่เก่าเท่าเดิม

    remember=False (`lmds mcp` — สัญญาว่าอ่านอย่างเดียว): ไม่เขียนทะเบียน · สิ่งที่รอบนี้ *จะ* เขียนถูกใส่ลง `seen`
    ({ชื่อ: ฟิลด์ที่เปลี่ยน}) ให้ผู้เรียกเอาไปประกอบ Node ในหน่วยความจำเอง (ดู fleet_check_report)
    """
    from concurrent.futures import ThreadPoolExecutor

    from lmds.nodes import NodeError, probe, status_from_probe, update

    def one(node):
        try:
            info = probe(node, read_only=True) if not remember else probe(node)
        except NodeError as exc:
            changes = {"last_error": str(exc)[:200]}
            if seen is not None:
                seen[node.name] = changes
            if remember:
                update(node.name, **changes)
            return node.name, None
        try:
            changes = {"last_seen": _now(), "last_error": "", **status_from_probe(info)}
            if seen is not None:
                seen[node.name] = changes
            if remember:
                update(node.name, **changes)
        except Exception:  # noqa: BLE001 — เขียนทะเบียนไม่ได้ไม่ควรทำให้รายงานล้ม
            pass
        return node.name, info

    if not nodes:
        return {}
    with ThreadPoolExecutor(max_workers=min(8, len(nodes))) as pool:
        return {name: {"data": info} for name, info in pool.map(one, nodes) if info}


def fleet_check_report(check: bool = False, *, remember: bool = True, announce=None) -> tuple[dict, list]:
    """(รายงาน, ทะเบียนที่รายงานนี้ใช้) ของ `lmds fleet check [--check]` — ที่เดียว · CLI และเครื่องมือ MCP `lmds_fleet_check`

    รายงานคือก้อนของ `--json` (โครงเดียวกับ GET /api/fleet/consistency) · `announce(จำนวนเครื่อง)` ถูกเรียกก่อนเริ่ม probe

    remember=False: `--check` แบบไม่เขียนทะเบียน — ผลของรอบนี้ (last_seen · last_error · ตัวนับ) อยู่ใน Node ที่คืน
    เท่านั้น ไม่ลงไฟล์ · รายงานเท่ากับของ `--check` ทุกฟิลด์ เพราะตัดสินจาก Node ชุดที่ "ถ้าเขียนก็จะได้แบบนี้"
    """
    from dataclasses import replace

    from lmds.fleet import discover
    from lmds.fleet.consistency import fleet_report
    from lmds.inventory import host_payload, model_payload, with_runtimes
    from lmds.nodes import load

    models = [model_payload(s) for s in discover()]
    local = {"host": with_runtimes(host_payload(), models), "models": models}
    nodes = load()
    snapshot = {}
    if check:
        if announce is not None and nodes:
            announce(len(nodes))
        seen: dict = {}
        snapshot = _probe_fleet(nodes, remember=remember, seen=seen)
        # อ่านทะเบียนใหม่: _probe_fleet เพิ่งเขียน last_error ของเครื่องที่ต่อไม่ได้ลงไป · ใช้ Node ชุดเดิมที่โหลดก่อน
        # probe เครื่องที่เพิ่งดับจะยัง last_error ว่าง แล้วถูกนับเป็น "ตรง hub" จากตัวเลขที่จำไว้ (audit 2026-10-06)
        if remember:
            nodes = load()
        else:
            known = set(type(nodes[0]).__dataclass_fields__) if nodes else set()
            nodes = [replace(node, **{k: v for k, v in seen.get(node.name, {}).items() if k in known})
                     for node in nodes]
    return fleet_report(snapshot, nodes, local), nodes


@fleet_app.command("check")
def fleet_check(
    json_out: bool = typer.Option(False, "--json", help="พิมพ์รายงานเป็น JSON (โครงเดียวกับ GET /api/fleet/consistency)"),
    check: bool = typer.Option(False, "--check", "-c",
                               help="ต่อเข้าทุกเครื่องเพื่อดูสภาพ *ตอนนี้* (ช้ากว่า) — ไม่ใส่ = ใช้ของที่ทะเบียนจำไว้"),
) -> None:
    """ทุกเครื่องตรง hub ครบ 3 มิติไหม — code · controllers · runtime

    **ไม่ใส่ `--check` = ไม่ SSH** ตัวเลขมาจากทะเบียนซึ่งเป็นของรอบที่ probe ล่าสุด ·
    หลัง `lmds node install` เสร็จ ตัวเลขจึงยังเป็นของเก่าจนกว่าจะ probe ใหม่

    `--check` ต่อเข้าทุกเครื่องพร้อมกันแล้วรายงานสภาพตอนนี้ พร้อมเขียนผลกลับทะเบียนให้ด้วย

    exit 1 เมื่อมีเครื่องไม่ตรง (แดง) · เหลือง = ตรวจไม่ได้
    """
    def announce(count: int) -> None:
        if not json_out:
            console.print(f"[dim]ต่อเข้า {count} เครื่องเพื่อดูสภาพตอนนี้…[/dim]")

    report, nodes = fleet_check_report(check, announce=announce)
    if json_out:
        print(json.dumps(report, ensure_ascii=False))
    else:
        hub = report["hub"]
        console.print(f"hub: lmds {hub['version']} ({hub['commit'] or '?'}) · template {hub['template_hash']}"
                      + (f" · [yellow]ไฟล์แก้ค้าง {len(hub['dirty'])}[/yellow]" if hub.get("dirty") else ""))
        if hub.get("verdict"):
            v = hub["verdict"]
            console.print(f"  bundle บน hub: controllers {v['controllers']['detail']}")
        table = Table(title="Fleet consistency — code · controllers · runtime")
        for col in ("เครื่อง", "code", "controllers", "runtime", "สรุป", "ข้อมูลเมื่อ"):
            table.add_column(col)
        mark = {"ok": "[green]✓[/green]", "n/a": "[green]✓[/green]", "unknown": "[yellow]?[/yellow]"}
        seen_at = {node.name: getattr(node, "last_seen", "") for node in nodes}
        for n in report["nodes"]:
            cells = []
            for axis in ("code", "controllers", "runtimes"):
                a = n[axis]
                cells.append(f"{mark.get(a['state'], '[red]✗[/red]')} {a['detail'][:70]}")
            # สี่คำตอบ ไม่ใช่สาม: "ยังไม่ได้ตรวจตอนนี้" = ที่เห็นคือของที่ทะเบียนจำไว้ (ต่อไม่ได้/ข้อมูลเก่า) — อายุอยู่คอลัมน์ถัดไป
            verdict = ("[green]ตรง hub[/green]" if n["consistent"]
                       else "[red]ยังไม่ตรง[/red]" if n["level"] == "bad"
                       else "[yellow]ยังไม่ได้ตรวจตอนนี้[/yellow]" if n.get("unverified")
                       else "[yellow]ตรวจไม่ได้[/yellow]")
            table.add_row(n["name"], *cells, verdict, _freshness(n["source"], seen_at.get(n["name"], ""), check))
        console.print(table)
        # ตัวเลขที่เก่าอ่านเหมือนตัวเลขที่ใหม่ทุกประการ — ป้ายเล็ก ๆ ท้ายแถวไม่พอ
        # (เคสจริง: node install เสร็จแล้วแต่ fleet check ยังบอกเวอร์ชันเก่า คนอ่านคิดว่า install ไม่ติด)
        if not check and any(n["source"] == "registry" for n in report["nodes"]):
            console.print("[yellow]ตัวเลขข้างบนมาจากทะเบียน ไม่ได้ต่อเข้าเครื่องจริง[/yellow] — "
                          "เพิ่งติดตั้ง/อัปเดตไปแล้วเห็นของเก่าคือเรื่องปกติ · ของที่จำไว้เกิน 5 นาทีหรือของเครื่องที่ต่อไม่ได้ "
                          "ไม่นับว่า \"ตรง hub\" · ดูสภาพตอนนี้: [bold]lmds fleet check --check[/bold]")
        for n in report["nodes"]:
            # เครื่องที่ต่อไม่ได้: ตารางตัดข้อความ error ไม่พอดี — บอกเหตุผลเต็มบรรทัด (ของที่แค่เก่า คอลัมน์อายุบอกแล้ว)
            if n.get("unverified") and n.get("error"):
                console.print(f"[yellow]{n['name']}[/yellow]: ยังไม่ได้ตรวจตอนนี้ — {n['unverified']}", highlight=False)
        console.print(report["summary"]["line"])
        console.print("[dim]แก้: controller ค้าง → lmds node run <เครื่อง> bundles refresh --all · runtime ค้าง → ปุ่ม update runtime / "
                      "lmds node ctl <เครื่อง> <slug> prepare-runtime (LLAMA_CPP_UPDATE=1) · หรือ lmds node install --all ทำให้ทั้งหมด[/dim]")
    if any(n["level"] == "bad" for n in report["nodes"]):
        raise typer.Exit(code=1)


# ── คะแนนโมเดล ────────────────────────────────────────────────────────────────
bench_app = typer.Typer(help="วัดความเร็วและความสามารถของโมเดลที่รันอยู่", no_args_is_help=True)
app.add_typer(bench_app, name="bench")


def _bench_slug_or_exit(slug: str) -> str:
    """slug ที่จะกลายเป็น path ใต้ ~/.lmds/bench ต้องเป็นชื่อโฟลเดอร์ชั้นเดียว — ไม่ใช่ = exit 2

    เคสจริง (audit 2026-10-06): `lmds bench remove ../../myproject` ลบ package.json กับ
    tsconfig.json ของโฟลเดอร์นั้น · ตัวที่เก็บ (bench/store.py) ปฏิเสธเองอยู่แล้ว ตรงนี้แค่แปลง
    ข้อยกเว้นเป็นข้อความที่อ่านได้แทน traceback
    """
    from lmds.bench import BenchStoreError, check_slug

    try:
        return check_slug(slug)
    except BenchStoreError as exc:
        err_console.print(f"[red]{exc}[/red]", highlight=False)
        raise typer.Exit(code=2) from None


def _quant_from_filename(filename: str) -> str:
    """ดึงชื่อ quant ออกจากชื่อไฟล์ GGUF — Qwen3.8-27B-Uncensored-Q4_K_M.gguf → Q4_K_M"""
    import re as _re

    match = _re.search(r"[.-]((?:IQ|Q)\d[^.]*?|BF16|F16|F32)(?:\.gguf|-\d{5}-of-\d{5}\.gguf)$",
                       filename or "", _re.IGNORECASE)
    return match.group(1).upper() if match else ""


def _bench_environment(server, profile: dict, api_key: str = "") -> dict:
    """สภาพแวดล้อมที่ทำให้ตัวเลขความเร็วมีความหมาย — ขาดอันไหนไปก็เทียบข้ามรอบไม่ได้"""
    import httpx

    model = (profile or {}).get("model") or {}
    serving = (profile or {}).get("serving") or {}
    environment = {
        # ทาง GGUF ไม่ได้จด quantization ไว้ใน profile — ชื่อไฟล์บอกอยู่แล้ว (…-Q4_K_M.gguf)
        # การ์ดนำเสนอที่ช่อง quantization ว่างอ่านแล้วเหมือนข้อมูลไม่ครบ ทั้งที่รู้ได้
        "quant": (model.get("quantization") or model.get("quant")
                  or _quant_from_filename(model.get("selected_gguf") or profile.get("selected_gguf") or "")),
        "context": serving.get("context") or serving.get("context_tokens") or 0,
        "engine_build": "",
        "features": (profile or {}).get("features") or {},
    }
    # build ของ engine อ่านจากเซิร์ฟเวอร์ที่รันอยู่จริง ไม่ใช่จากที่จดไว้ตอน deploy
    try:
        # llama-server ที่ตั้ง --api-key ปิด /props ไว้หลัง key ด้วย — ไม่ส่งไปคือได้ 401 แล้วเก็บ
        # build ว่างกับ context จาก profile แทนของที่รันอยู่จริง โดยไม่มีอะไรบอก
        response = httpx.get(f"http://127.0.0.1:{server.port}/props", timeout=5.0,
                             headers={"Authorization": f"Bearer {api_key}"} if api_key else {})
        if response.status_code == 200:
            props = response.json()
            environment["engine_build"] = str(props.get("build_info") or "")
            environment["context"] = props.get("default_generation_settings", {}).get(
                "n_ctx") or environment["context"]
    except Exception:
        pass
    return environment


def _bench_burn_gate(skip: bool) -> dict:
    """burn check ก่อนวัด — คืนก้อนที่จะถูกเก็บไปกับผล (ดู `hardware.burn.stamp`)

    **เตือน ไม่บล็อก** โดยตั้งใจ: การวัดเป็นสิ่งที่ผู้ใช้สั่งเอง การปฏิเสธไม่ให้วัดเพราะคล็อกต่ำ
    จะทำให้คนที่ *กำลังพยายามพิสูจน์ว่าเครื่องช้า* ทำงานไม่ได้พอดี · สิ่งที่แก้ปัญหาจริงคือการ
    **ติดป้ายไว้กับตัวเลข** ไม่ใช่การห้ามวัด — ตัวเลขที่ถูกเก็บไว้เดินทางต่อไปนานกว่าคำเตือนบนจอ
    """
    from lmds.hardware import burn as burn_check

    if skip:
        return {"kind": "skipped", "ok": None,
                "reason": "ผู้ใช้สั่ง --skip-burn — ไม่มีหลักฐานว่าคล็อกของรอบนี้จริง"}
    console.print(f"[dim]burn check {burn_check.DEFAULT_SECONDS:.0f} วินาทีก่อนวัด — "
                  f"คล็อกที่ถูกล็อกทำให้ตัวเลขข้างล่างโกหกได้ทั้งหมด (field notes §10) · "
                  f"ข้าม: --skip-burn[/dim]")
    result = burn_check.check_local()
    if result.get("kind") == "ok":
        console.print(f"[green]✅ {result['summary']}[/green]")
    elif result.get("kind") != "not-applicable":
        console.print(f"[yellow]⚠ {result['summary']}[/yellow]")
        for line in result.get("remedy") or []:
            console.print(f"  {line}")
        if result.get("kind") == "latched":
            console.print("[red]ตัวเลขที่กำลังจะวัดต่อจากนี้ใช้เทียบกับรอบอื่นไม่ได้[/red] — "
                          "ผลจะถูกเก็บพร้อมป้ายกำกับไว้ให้")
    return burn_check.stamp(result)


@bench_app.command("run")
def bench_run(
    slug: str = typer.Argument(..., help="ชื่อ (slug) ของโมเดลที่รันอยู่", autocompletion=_complete_slug),
    quick: bool = typer.Option(False, "--quick", help="ชุดสั้น 2 งาน — ดูคร่าว ๆ ไม่ใช่ตัวเลขที่เอาไปเทียบ"),
    runs: int = typer.Option(3, "--runs", help="ยิงกี่รอบต่อหนึ่งงาน แล้วเอาค่ากลาง"),
    speed_only: bool = typer.Option(False, "--speed-only", help="วัดความเร็วอย่างเดียว"),
    caps_only: bool = typer.Option(False, "--caps-only", help="ตรวจความสามารถอย่างเดียว"),
    skip_burn: bool = typer.Option(False, "--skip-burn",
                                   help="ข้าม burn check 15 วินาทีก่อนวัด (ผลที่เก็บจะไม่มีหลักฐานว่าคล็อกจริง)"),
) -> None:
    """วัดโมเดลที่รันอยู่ แล้วเก็บผลไว้เทียบทีหลัง

    ทุกอย่างวัดจากเซิร์ฟเวอร์จริงผ่าน OpenAI API — ได้ตัวเลขที่เทียบข้าม engine ได้
    ต่างจากคำสั่ง bench ของ controller ที่แต่ละ engine มีไม่เท่ากันและวัดคนละวิธี

    **burn check 15 วินาทีก่อนวัดทุกครั้ง** (ข้ามด้วย `--skip-burn`): GB10 ที่ EC ล็อกคล็อกไว้
    ทำให้ตัวเลขทุกตัวในรายงานนี้โกหกโดยไม่มีอะไรบอก — และ `nvidia-smi` ก็ไม่บอก · ผลของ
    burn ถูก **เก็บไปกับผลวัด** ไม่ใช่แค่เตือนบนจอ เพราะคนที่เปิดดูตัวเลขนี้อีกสามเดือนให้หลัง
    ไม่ได้อยู่ตรงนี้ตอนมันเตือน
    """
    from lmds import bench
    from lmds.fleet import apikey, bundle_profile, find

    server = find(slug)
    if server is None:
        err_console.print(f"[red]ไม่พบ: {slug}[/red] — ดูรายชื่อ: lmds ps")
        raise typer.Exit(code=1)
    if not server.running:
        err_console.print(f"[red]{slug} ยังไม่ได้รัน[/red] — วัดได้เฉพาะโมเดลที่รันอยู่: lmds start {slug}")
        raise typer.Exit(code=1)

    # key ของ bundle — ลำดับเดียวกับที่ controller ใช้ตอน start: env `API_KEY` ชนะที่เก็บ `lmds key`
    # เดิมไม่ส่งเลย: ทุก bundle ใหม่ได้ key ตอน deploy และ controller บังคับใช้ → ทุกคำขอ 401 →
    # บันทึก "ความสามารถ 0/100" exit 0 (audit 2026-10-06) · ไม่พิมพ์ค่า key ออกจอไม่ว่ากรณีใด
    api_key = (os.environ.get("API_KEY") or "").strip() or apikey.read(slug)

    profile = bundle_profile(server.controller) or {}
    environment = _bench_environment(server, profile, api_key)
    served = server.model or ((profile.get("model") or {}).get("served_name")) or slug
    endpoint = server.endpoint
    features = profile.get("features") or {}
    has_projector = bool((features.get("multimodal") or {}).get("projector_files"))
    context_limit = int(environment.get("context") or 0)

    console.print(f"วัด [bold]{slug}[/bold] · {served} · {endpoint}")
    if environment.get("engine_build"):
        console.print(f"[dim]build {environment['engine_build']} · context {context_limit:,}[/dim]")

    environment["clocks"] = _bench_burn_gate(skip_burn)

    workload_rows: list[dict] = []
    if not caps_only:
        chosen = bench.select("quick" if quick else "full", context_limit)
        skipped = len(bench.select("quick" if quick else "full")) - len(chosen)
        if skipped:
            console.print(f"[dim]ข้าม {skipped} งานที่ยาวเกิน context ของโมเดลนี้[/dim]")

        def progress(workload, index, total):
            console.print(f"  {workload.label} ({workload.input_tokens} tok) — รอบ {index}/{total}")

        results = bench.measure(endpoint, served, chosen, runs=runs, api_key=api_key,
                                on_progress=progress)
        workload_rows = [r.as_dict() for r in results]

    probe_rows: list[dict] = []
    if not speed_only:
        console.print("ตรวจความสามารถ…")
        probes = bench.run_probes(endpoint, served, has_projector, context_limit, api_key=api_key,
                                  on_progress=lambda name: console.print(f"  {name}…"))
        probe_rows = [{"key": p.key, "label": p.label, "passed": p.passed,
                       "detail": p.detail, "skipped": p.skipped,
                       "unmeasured": p.unmeasured} for p in probes]

    missed = bench.unmeasured_summary(workload_rows, probe_rows)
    if missed["nothing_measured"]:
        # ไม่มีคำขอไหนไปถึงโมเดลเลย — ไม่มีอะไรให้เก็บ · เก็บไปคือเอาศูนย์ทั้งแถวไปทับรอบดี ๆ ก่อนหน้า
        _bench_not_measured(slug, served, endpoint, missed, sent_key=bool(api_key))
        raise typer.Exit(code=1)

    path = bench.record(slug, server.model_id or server.model, server.engine, served,
                        workload_rows, probe_rows, environment, bench.now_stamp())
    _print_bench(workload_rows, probe_rows)
    if missed["unmeasured"]:
        names = ", ".join(missed["workloads"] + missed["probes"])
        console.print(f"[yellow]⚠ ไม่ได้วัด {missed['unmeasured']} จาก {missed['attempted']} รายการ "
                      f"({names}) — {missed['cause_text']} · ไม่ถูกนับเป็นศูนย์ วัดซ้ำได้: "
                      f"lmds bench run {slug}[/yellow]", highlight=False)
    console.print(f"\n[dim]เก็บผลไว้ที่ {path}[/dim]")
    console.print(f"[dim]เทียบกับรอบก่อน: lmds bench show {slug}[/dim]")


def _bench_not_measured(slug: str, served: str, endpoint: str, missed: dict, *, sent_key: bool) -> None:
    """บอกว่ารอบนี้ไม่ได้วัดอะไรเลยและเพราะอะไร — ข้อความนี้คือสิ่งเดียวที่ผู้ใช้ได้กลับไป

    หน้าเว็บ (ปุ่ม Bench) เรียกคำสั่งเดียวกันเป็นงานเบื้องหลัง จึงเห็นข้อความกับ exit code ชุดนี้ด้วย
    """
    cause = missed["cause"]
    err_console.print(f"[red]ไม่ได้วัด {slug}[/red] — {missed['cause_text']} · ทุกคำขอ "
                      f"({missed['attempted']} รายการ) ล้มก่อนถึงโมเดล จึง[bold]ไม่เก็บผลรอบนี้[/bold]",
                      highlight=False)
    if missed["sample"]:
        err_console.print(f"  เซิร์ฟเวอร์/การเชื่อมต่อบอกว่า: {missed['sample'][:200]}",
                          highlight=False, markup=False)
    if cause == "auth":
        if sent_key:
            err_console.print(
                f"  key ที่ส่งไป (env API_KEY หรือที่เก็บของ lmds key) ไม่ตรงกับที่เซิร์ฟเวอร์ใช้อยู่ — "
                f"ถ้าเพิ่งตั้ง key ใหม่หลัง start: lmds restart {slug} · ถ้า start ด้วย API_KEY ของตัวเอง: "
                f"API_KEY=<key นั้น> lmds bench run {slug}", highlight=False, markup=False)
        else:
            err_console.print(
                f"  เซิร์ฟเวอร์บังคับ key แต่ไม่มี key เก็บไว้ให้ {slug} (lmds key show {slug}) — "
                f"เก็บ key ที่เซิร์ฟเวอร์ใช้: lmds key set {slug} · หรือส่งครั้งเดียว: "
                f"API_KEY=<key> lmds bench run {slug}", highlight=False, markup=False)
    elif cause == "unreachable":
        err_console.print(f"  ต่อ {endpoint} ไม่ได้ — เซิร์ฟเวอร์ยังไม่ฟังที่พอร์ตนี้ หรือผูกกับ IP อื่น "
                          f"(lmds doctor {slug})", highlight=False, markup=False)
    elif cause == "not-ready":
        err_console.print(f"  โมเดลอาจกำลังโหลดอยู่ — ดู: lmds logs {slug} -f แล้ววัดใหม่",
                          highlight=False, markup=False)
    elif cause == "not-found":
        err_console.print(f"  ชื่อที่ส่งไปคือ {served!r} ที่ {endpoint}/chat/completions — โมเดล embedding/"
                          f"rerank ไม่มีปลายทางนี้ และชื่อที่เสิร์ฟต้องตรงกับ lmds ps",
                          highlight=False, markup=False)
    elif cause == "timeout":
        err_console.print(f"  เซิร์ฟเวอร์รับคำขอแต่ไม่ตอบ — ดู: lmds logs {slug} -f",
                          highlight=False, markup=False)


@bench_app.command("remove")
def bench_remove(
    slug: str = typer.Argument(..., help="ชื่อ (slug)", autocompletion=_complete_slug),
    keep_last: int = typer.Option(0, "--keep-last", help="เก็บรอบล่าสุดไว้กี่รอบ (0 = ลบทั้งหมด)"),
) -> None:
    """ลบผลวัดที่เก็บไว้ของโมเดลหนึ่ง

    ผลสะสมเร็วกว่าที่คิด เพราะการวัดซ้ำเป็นเรื่องปกติ (ก่อน/หลังเปลี่ยน flag,
    ก่อน/หลังอัปเกรด engine) แล้วไม่มีใครกลับมาลบเอง
    """
    from lmds.bench import BenchStoreError, remove, runs_for

    _bench_slug_or_exit(slug)
    try:
        before = len(runs_for(slug))
        if not before:
            console.print(f"[dim]{slug} ไม่มีผลวัดเก็บไว้[/dim]")
            return
        removed = remove(slug, keep_last=max(0, keep_last))
    except BenchStoreError as exc:
        # ชื่อถูกรูปแบบแต่โฟลเดอร์เป็น symlink ชี้ออกนอกที่เก็บ — ไม่ลบอะไรทั้งนั้น
        err_console.print(f"[red]{exc}[/red]", highlight=False)
        raise typer.Exit(code=2) from None
    kept = before - removed
    console.print(f"ลบผลวัดของ [bold]{slug}[/bold] ไป {removed} รอบ"
                  + (f" · เหลือไว้ {kept} รอบล่าสุด" if kept else ""))


def _print_bench(workloads: list[dict], probes: list[dict]) -> None:
    from lmds.bench import capability_score, speed_summary

    if workloads:
        table = Table(title="ความเร็ว (ค่ากลางจากทุกรอบ)")
        table.add_column("งาน")
        table.add_column("input", justify="right")
        table.add_column("decode tok/s", justify="right")
        table.add_column("TTFT", justify="right")
        table.add_column("prefill tok/s", justify="right")
        for row in workloads:
            if row.get("error"):
                table.add_row(row["label"], str(row["target_input"]), "—", "—",
                              f"[red]{row['error'][:40]}[/red]")
                continue
            table.add_row(row["label"], f"{row['prompt_tokens']:,}",
                          f"{row['decode_tps']:.1f}", f"{row['ttft_s']:.2f}s",
                          f"{row['prefill_tps']:.0f}")
        console.print(table)
        summary = speed_summary(workloads)
        if summary["decode_tps_avg"]:
            console.print(f"[dim]เฉลี่ย {summary['decode_tps_avg']} tok/s · "
                          f"ที่ context ยาวสุด ({summary['longest_context']:,}) "
                          f"{summary['decode_tps_long']} tok/s[/dim]")
        # prefix cache ที่ยังกินอยู่ทำให้ TTFT/prefill ต่ำกว่าความจริงมาก — ต้องบอก ไม่ใช่ปล่อยผ่าน
        # ส่วนหัวของ chat template ถูก cache เสมอไม่ว่าจะทำอะไร (~50 token ต่อคำขอ)
        # เตือนเฉพาะตอนที่มันมากพอจะบิดตัวเลขจริง ไม่งั้นคำเตือนจะขึ้นทุกครั้งจนไม่มีใครอ่าน
        cached = sum(w.get("cached_tokens") or 0 for w in workloads)
        total_prompt = sum((w.get("prompt_tokens") or 0) * (w.get("runs") or 0) for w in workloads)
        if cached and total_prompt and cached / total_prompt > 0.10:
            console.print(f"[yellow]⚠ เซิร์ฟเวอร์ใช้ prompt cache ไป {cached:,} token "
                          f"({cached / total_prompt:.0%} ของ prompt ทั้งหมด) — "
                          f"TTFT/prefill ต่ำกว่าความจริง[/yellow]")

    if probes:
        table = Table(title="ความสามารถ")
        table.add_column("")
        table.add_column("ข้อ")
        table.add_column("ที่ได้")
        for probe in probes:
            # "ไม่ได้วัด" (คำขอไปไม่ถึงโมเดล) ต้องดูต่างจาก "ข้าม" (ไม่เกี่ยวกับโมเดลนี้) และจาก ❌
            mark = ("[yellow]?[/yellow]" if probe.get("unmeasured")
                    else "[dim]—[/dim]" if probe["skipped"] else ("✅" if probe["passed"] else "❌"))
            table.add_row(mark, probe["label"], probe["detail"][:60])
        console.print(table)
        score = capability_score(probes)
        unmeasured = len(score.get("unmeasured") or [])
        tail = f" · ไม่ได้วัด {unmeasured} ข้อ" if unmeasured else ""
        if score["score"] is not None:
            console.print(f"[dim]คะแนนความสามารถ {score['score']}/100 "
                          f"(นับ {score['counted']} ข้อที่วัดได้{tail})[/dim]")
        elif unmeasured:
            console.print(f"[yellow]ไม่มีคะแนนความสามารถ — ไม่ได้วัดทั้ง {unmeasured} ข้อ[/yellow]")


@bench_app.command("list")
def bench_list() -> None:
    """ตารางคะแนนของทุกโมเดลที่เคยวัด — เอารอบล่าสุดของแต่ละตัว"""
    from lmds.bench import all_runs, summarize

    runs = all_runs()
    if not runs:
        console.print("ยังไม่เคยวัดอะไรเลย — เริ่มที่: [bold]lmds bench run <slug>[/bold]")
        return
    rows = sorted((summarize(r) for r in runs),
                  key=lambda r: r["speed"]["decode_tps_avg"] or 0, reverse=True)
    table = Table(title="คะแนนโมเดล")
    table.add_column("โมเดล")
    table.add_column("engine")
    table.add_column("เครื่อง")
    table.add_column("tok/s", justify="right")
    table.add_column("ยาวสุด", justify="right")
    table.add_column("TTFT", justify="right")
    table.add_column("ความสามารถ", justify="right")
    table.add_column("วัดเมื่อ")
    for row in rows:
        speed = row["speed"]
        capability = row["capability"]
        table.add_row(
            row["slug"], row["engine"] or "", row["hostname"] or "",
            f"{speed['decode_tps_avg']:.1f}" if speed["decode_tps_avg"] else "—",
            f"{speed['decode_tps_long']:.1f}" if speed["decode_tps_long"] else "—",
            f"{speed['ttft_s_short']:.2f}s" if speed["ttft_s_short"] else "—",
            f"{capability['score']}/100" if capability["score"] is not None else "—",
            (row["stamped_at"] or "").replace("T", " ")[:16],
        )
    console.print(table)


@bench_app.command("show")
def bench_show(
    slug: str = typer.Argument(..., help="ชื่อ (slug)", autocompletion=_complete_slug),
    history: bool = typer.Option(False, "--history", help="ทุกรอบที่เคยวัด ไม่ใช่แค่ล่าสุด"),
) -> None:
    """ผลละเอียดของรอบล่าสุด (หรือทั้งประวัติด้วย --history)"""
    from lmds.bench import BenchStoreError, load, runs_for, speed_summary

    _bench_slug_or_exit(slug)
    try:
        paths = runs_for(slug)
    except BenchStoreError as exc:
        err_console.print(f"[red]{exc}[/red]", highlight=False)
        raise typer.Exit(code=2) from None
    if not paths:
        err_console.print(f"[red]ยังไม่เคยวัด {slug}[/red] — วัดเลย: lmds bench run {slug}")
        raise typer.Exit(code=1)

    if history:
        table = Table(title=f"ประวัติของ {slug}")
        table.add_column("วัดเมื่อ")
        table.add_column("build")
        table.add_column("tok/s", justify="right")
        table.add_column("ยาวสุด", justify="right")
        for path in paths:
            run = load(path)
            summary = speed_summary(run.get("workloads") or [])
            table.add_row(
                (run.get("stamped_at") or "").replace("T", " ")[:16],
                (run.get("environment") or {}).get("engine_build", "")[:20],
                f"{summary['decode_tps_avg']:.1f}" if summary["decode_tps_avg"] else "—",
                f"{summary['decode_tps_long']:.1f}" if summary["decode_tps_long"] else "—",
            )
        console.print(table)
        return

    run = load(paths[0])
    machine = run.get("machine") or {}
    console.print(f"[bold]{slug}[/bold] · {run.get('model_id')} · {run.get('engine')}")
    console.print(f"[dim]{machine.get('hostname')} · {', '.join(g['name'] for g in machine.get('gpus') or []) or 'ไม่มี GPU'}"
                  f" · วัดเมื่อ {(run.get('stamped_at') or '').replace('T', ' ')}[/dim]")
    _print_clock_stamp((run.get("environment") or {}).get("clocks") or {})
    _print_bench(run.get("workloads") or [], run.get("probes") or [])


def _print_clock_stamp(clocks: dict) -> None:
    """ป้ายกำกับความน่าเชื่อถือของตัวเลขในรอบนี้ — เงียบเมื่อคล็อกปกติหรือเรื่องนี้ไม่เกี่ยว

    รอบเก่าที่วัดก่อนมี burn gate ไม่มีคีย์นี้ · **ไม่พิมพ์อะไรเลย** ดีกว่าพิมพ์ว่า "ไม่รู้"
    ทุกบรรทัด — รอบเก่ามีเยอะกว่ารอบใหม่อยู่พักใหญ่
    """
    kind = (clocks or {}).get("kind")
    if kind in (None, "ok", "not-applicable"):
        return
    if kind == "skipped":
        console.print("[yellow]รอบนี้ข้าม burn check[/yellow] — ไม่มีหลักฐานว่าคล็อก GPU "
                      "ตอนวัดเป็นของจริง (lmds burn)")
        return
    tflops = clocks.get("tflops")
    measured = f" · {tflops:.1f} TFLOPS" if isinstance(tflops, (int, float)) else ""
    console.print(f"[red]ตัวเลขรอบนี้วัดตอนคล็อก GPU ไม่ปกติ ({kind}{measured})[/red] — "
                  "เทียบกับรอบอื่นไม่ได้ · ดู lmds burn")


def _human_size(num_bytes: int) -> str:
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} TB"


@app.command()
def hardware() -> None:
    """ตรวจฮาร์ดแวร์ของเครื่องนี้และแสดง target profile"""
    from lmds.hardware import probe

    report = probe()
    table = Table(title="Hardware Report", show_header=False)
    table.add_row("Arch", report.arch)
    if report.gpus:
        for i, gpu in enumerate(report.gpus):
            if gpu.vram_mib:
                vram = f"{gpu.vram_mib / 1024:.0f} GB"
            elif gpu.known is not None:
                vram = f"{gpu.known.vram_gb:.0f} GB ({'unified' if gpu.known.memory_model.value == 'unified' else 'spec'})"
            else:
                vram = "?"
            cc = f"SM{gpu.compute_capability.replace('.', '')}" if gpu.compute_capability else "?"
            tested = "✅ tested" if gpu.tested else "⚠️ conservative"
            table.add_row(f"GPU {i}", f"{gpu.name} ({vram}, {cc}) {tested}")
    else:
        table.add_row("GPU", "ไม่พบ")
    from lmds.hardware.profiler import detect_mem, local_addresses, primary_ip

    total_gb, available_gb = detect_mem()
    if total_gb and available_gb is not None:
        used_gb = round(total_gb - available_gb, 1)
        table.add_row("RAM", f"ใช้ไป {used_gb} / {total_gb} GB (เหลือ {available_gb} GB)")
    else:
        table.add_row("RAM", f"{report.ram_gb} GB" if report.ram_gb else "ตรวจไม่ได้")
    if report.disk_free_gb is not None and report.disk_total_gb:
        used_disk = round(report.disk_total_gb - report.disk_free_gb, 1)
        warn = " ⚠️" if report.disk_free_gb < 50 else ""
        table.add_row(
            "Disk ($HOME)",
            f"ใช้ไป {used_disk} / {report.disk_total_gb} GB (เหลือ {report.disk_free_gb} GB){warn}",
        )
    else:
        table.add_row("Disk ($HOME)", "ตรวจไม่ได้")
    # ทุกเส้น ไม่ใช่แค่เส้นที่ default route ออก — บนเครื่องที่ NAT ออกไป (คอนเทนเนอร์,
    # VM ของ OrbStack) เส้นนั้นไม่ใช่เส้นที่คนอื่นใช้ยิงเข้ามา และเป็นค่าที่คนก๊อปไปใช้ผิดบ่อย
    addresses = local_addresses()
    table.add_row("IP", "\n".join(_address_label(a) for a in addresses) or primary_ip())
    table.add_row("Docker", "✅" if report.docker else "❌")
    table.add_row("NVIDIA Container Toolkit", "✅" if report.nvidia_container_toolkit else "❌")
    table.add_row("Profile", report.profile.value)
    from lmds.hardware.profiler import suggest_target
    target = suggest_target(report.gpus)
    table.add_row("Target สำหรับ deploy", f"--target {target}" if target else "ไม่มี preset ตรงรุ่น — ดู lmds deploy --help")
    console.print(table)
    for note in report.notes:
        err_console.print(f"[yellow]• {note}[/yellow]")


# ── burn gate: คล็อก GPU ถูก EC ล็อกไว้หรือเปล่า ─────────────────────────────
# วางไว้เป็นคำสั่งระดับบนสุด ไม่ใช่ใต้ `doctor` หรือ `hardware` ด้วยเหตุผลเดียว: ของสองตัวนั้น
# **อ่านอย่างเดียว** ส่วนอันนี้ใส่โหลดเต็ม GPU 15 วินาที — คนสั่งต้องรู้ตัวว่ากำลังสั่งอะไร
def _burn_line(result: dict) -> str:
    colour = {"ok": "green", "latched": "red", "throttled": "red", "slow": "red",
              "contended": "yellow", "unknown": "yellow", "not-applicable": "dim"}
    mark = {"ok": "✅", "latched": "🔌", "throttled": "🌡", "slow": "🐢", "contended": "⏳",
            "unknown": "?", "not-applicable": "—"}
    kind = result.get("kind", "unknown")
    return f"[{colour.get(kind, 'yellow')}]{mark.get(kind, '?')} {result['summary']}[/{colour.get(kind, 'yellow')}]"


def _render_burn(results: list[dict]) -> None:
    for result in results:
        label = result.get("node") or "เครื่องนี้"
        console.print(f"[bold]{label}[/bold] · {_burn_line(result)}")
        for line in result.get("remedy") or []:
            console.print(f"  {line}")


@app.command()
def burn(
    node: str = typer.Option("", "--node", "-n", help="ตรวจเครื่องในทะเบียนแทนเครื่องนี้",
                             autocompletion=_complete_node),
    all_nodes: bool = typer.Option(False, "--all", help="ตรวจทุกเครื่องในทะเบียนพร้อมกัน"),
    force: bool = typer.Option(False, "--force",
                               help="วัดแม้ไม่ใช่ GB10 — ได้ตัวเลขดิบ แต่เกณฑ์ผ่าน/ตกใช้ไม่ได้"),
    seconds: float = typer.Option(0.0, "--seconds", help="ความยาว burn (ว่าง = 15 วินาทีตามบันทึกภาคสนาม)"),
    as_json: bool = typer.Option(False, "--json", help="พิมพ์ผลเป็น JSON"),
) -> None:
    """ใส่โหลดเต็ม GPU 15 วินาที แล้วดูว่าคล็อกขึ้นจริงไหม (DGX Spark / GB10)

    EC ของ GB10 ล็อก GPU ไว้ต่ำกว่า 1 GHz ได้โดยที่ `nvidia-smi` ไม่แสดงอะไรผิดเลย —
    ไม่มี clock event reason ไม่ power cap ไม่ thermal และ **รีบูตไม่หาย** (ต้องถอดปลั๊ก) ·
    อาการเดียวคือช้า ซึ่งแปลว่าตัวเลขจาก `lmds bench` ทุกตัวบนเครื่องที่โดนจะโกหก และถ้า
    เครื่องนั้นอยู่ในกลุ่ม stacked มันลากทั้งกลุ่ม (ทุก collective รอ rank ที่ช้าที่สุด)

    เครื่องที่ไม่ใช่ GB10 / ไม่มี NVIDIA ตอบว่า "ไม่เกี่ยว" ไม่ใช่ "ตก"

    exit 1 เมื่อเจอเครื่องที่ **ต้องไปทำอะไรกับมัน** (latched / throttled) เท่านั้น ·
    "GPU ไม่ว่าง" กับ "ตรวจไม่ได้" ขึ้นเหลืองแต่ exit 0 เพราะไม่ใช่ความผิดของเครื่อง

    **ต้องมี torch ที่เห็น CUDA อยู่บนเครื่องนั้น** — หาจาก interpreter ก่อน แล้วถอยไปใช้
    image ที่มีอยู่ในเครื่องแล้ว (ไม่ pull ให้ · ไซต์ที่ตัดขาดอินเทอร์เน็ตต้องใช้ได้)

    ในทางปฏิบัติแปลว่า **เครื่องที่รัน llama.cpp อย่างเดียวมักวัดไม่ได้** เพราะไม่เคยต้องมี
    image ของ vLLM · วัดจริงบนฟลีต 16 เครื่อง (2026-09-21): มี torch+CUDA บนเครื่องจริง
    เครื่องเดียว ที่เหลือวัดได้เพราะยืม image ของ vLLM และ 3 เครื่องวัดไม่ได้เลยเพราะไม่มีทั้งคู่
    · ทางแก้ที่ไม่ต้องต่อเน็ต: `docker save` จากเครื่องข้าง ๆ แล้ว `docker load` หรือชี้เอง
    ด้วย `LMDS_BURN_PYTHON` / `LMDS_BURN_IMAGE`
    """
    from lmds.hardware import burn as burn_check
    from lmds.nodes import find as find_node, load as load_nodes

    length = seconds if seconds > 0 else burn_check.DEFAULT_SECONDS
    if node and all_nodes:
        err_console.print("[red]เลือกอย่างใดอย่างหนึ่ง: --node หรือ --all[/red]")
        raise typer.Exit(code=1)

    if all_nodes:
        nodes = load_nodes()
        if not nodes:
            # --json ต้องได้ JSON เสมอ แม้เป็นลิสต์ว่าง — ผู้เรียกอีกฝั่งเป็นสคริปต์ ไม่ใช่คน
            if as_json:
                print("[]")
            else:
                console.print("ยังไม่มีเครื่องในทะเบียน — เพิ่มก่อน: lmds node add")
            raise typer.Exit(code=0)
        if not as_json:
            console.print(f"[dim]burn {len(nodes)} เครื่องพร้อมกัน เครื่องละ {length:.0f} วินาที — "
                          f"พร้อมกันโดยตั้งใจ เพราะอาการนี้แสดงตัวตอนทุกเครื่องมีโหลดพร้อมกัน[/dim]")
        results = burn_check.check_fleet(nodes, force=force, seconds=length,
                                         timeout=int(length) + 105)
    elif node:
        target = find_node(node)
        if target is None:
            err_console.print(f"[red]ไม่รู้จักเครื่อง '{node}'[/red] — ดู: lmds node list")
            raise typer.Exit(code=1)
        results = [burn_check.check_node(target, force=force, seconds=length,
                                         timeout=int(length) + 105)]
    else:
        if not as_json:
            console.print(f"[dim]burn เครื่องนี้ {length:.0f} วินาที (fp16 matmul "
                          f"{burn_check.DEFAULT_MATRIX}²) — GPU จะไม่ว่างระหว่างนี้[/dim]")
        results = [burn_check.check_local(force=force, seconds=length,
                                          timeout=int(length) + 105)]

    if as_json:
        print(json.dumps(results, ensure_ascii=False))
    else:
        _render_burn(results)
        if any(r.get("kind") == "ok" and r.get("suspect") for r in results):
            console.print("[yellow]ผ่านเกณฑ์แต่ต่ำกว่าช่วงปกติ (75-90 TFLOPS)[/yellow] — "
                          "วัดซ้ำตอนไม่มีโมเดลรันอยู่ก่อนสรุป")
    # ตกเพราะ "GPU ไม่ว่าง"/"ตรวจไม่ได้" ไม่ใช่เครื่องเสีย — ถ้าให้ exit 1 ด้วย คนจะเลิกสนใจ
    # รหัสออกภายในสัปดาห์เดียว แล้วเคสที่ต้องไปถอดปลั๊กจริงก็จะจมไปกับมัน
    raise typer.Exit(code=1 if any(r.get("kind") in {"latched", "throttled", "slow"} for r in results) else 0)


# ── watchdog: ยิง generate จริงเป็นระยะ ───────────────────────────────────────
watchdog_app = typer.Typer(
    help="เฝ้าโมเดลด้วยการยิง generate จริง (ไม่ใช่ /health) แล้ว restart ให้เมื่อไม่ตอบ — ต้องสั่งเปิดเอง",
    no_args_is_help=True)
app.add_typer(watchdog_app, name="watchdog")


def _watchdog_server(slug: str):
    from lmds.fleet import find

    server = find(slug)
    if server is None:
        err_console.print(f"[red]ไม่พบ: {slug}[/red] — ดูรายชื่อ: lmds ps หรือ lmds list")
        raise typer.Exit(code=1)
    return server


@watchdog_app.command("arm")
def watchdog_arm(
    slug: str = typer.Argument(..., help="ชื่อ (slug)", autocompletion=_complete_slug),
    interval: int = typer.Option(0, "--interval", help="ยิงทุกกี่วินาที (ว่าง = 120)"),
    failures: int = typer.Option(0, "--failures", help="พลาดติดกันกี่ครั้งถึง restart (ว่าง = 3)"),
    max_restarts: int = typer.Option(0, "--max-restarts", help="restart ได้ไม่เกินกี่ครั้งในกรอบเวลา (ว่าง = 3)"),
    window_hours: int = typer.Option(0, "--window-hours", help="กรอบเวลาของเพดาน (ว่าง = 6 ชั่วโมง)"),
    settle: int = typer.Option(0, "--settle", help="หลัง restart หยุดยิงกี่วินาทีให้โมเดลโหลดจบ (ว่าง = จาก controller)"),
    service: bool = typer.Option(False, "--service", help="ติดตั้ง systemd user service ให้รันเองเลย"),
    allow_adopted: bool = typer.Option(
        False, "--allow-adopted",
        help="ยอมให้เฝ้า bundle ที่ `lmds adopt` รับเข้ามา — restart ของมันคือ docker rm -f + รันคำสั่งใหม่"
             "บน container ของลูกค้า · ใส่เมื่อเจ้าของโมเดลนั้นตกลงแล้วเท่านั้น"),
) -> None:
    """เปิด watchdog ของโมเดลตัวหนึ่ง — **ไม่มีอะไรเปิดเอง ต้องสั่งทีละตัว**

    เหตุผลที่ต้องสั่งเอง: LMDS คุมเครื่องที่มีโมเดลของลูกค้ารันอยู่ก่อนได้ (`lmds adopt`) ·
    ของที่ restart โมเดลของคนอื่นได้เองโดยไม่มีใครสั่ง เป็นเรื่องใหญ่กว่าการปล่อยให้ค้าง

    ปฏิเสธตั้งแต่ตรงนี้: container ที่ LMDS ไม่ได้สร้าง · bundle ที่ adopt มา (เว้นแต่ใส่ `--allow-adopted`) ·
    ตัวที่ไม่มีทะเบียน · โมเดล embedding/rerank (ยิง generate ใส่มันไม่มีความหมาย ผลคือ restart เพราะเราถามผิด)

    คนสั่ง `lmds stop <slug>` = watchdog ของตัวนั้นพักจนกว่าจะ `lmds start`/`restart` — ไม่ปลุกของที่ตั้งใจหยุด
    """
    from lmds.fleet import FleetError, watchdog as wd

    server = _watchdog_server(slug)
    state = wd.load(slug)
    policy = wd.policy_of(state)
    if interval:
        policy.interval = interval
    if failures:
        policy.failures_before_restart = failures
    if max_restarts:
        policy.max_restarts = max_restarts
    if window_hours:
        policy.window_seconds = window_hours * 3600
    if settle:
        policy.settle_seconds = settle

    for line in wd.warnings_for(server):
        console.print(f"[yellow]⚠ {line}[/yellow]")
    try:
        state = wd.arm(server, policy=policy, allow_adopted=allow_adopted)
    except FleetError as exc:
        err_console.print(f"[red]เปิด watchdog ของ {slug} ไม่ได้:[/red]\n{exc}")
        raise typer.Exit(code=1) from None

    console.print(f"[green]เปิด watchdog ของ {slug} แล้ว[/green]")
    if state.allow_adopted:
        console.print("[yellow]⚠ bundle นี้ adopt มาจากโมเดลที่รันอยู่ก่อน LMDS — เปิดตามที่สั่ง "
                      "(--allow-adopted) · restart อัตโนมัติจะลบและสร้าง container ของมันใหม่[/yellow]")
    for line in wd.describe(state, info=server):
        console.print(f"  {line}")
    if service:
        try:
            name = wd.install_service(slug)
        except FleetError as exc:
            err_console.print(f"[yellow]{exc}[/yellow]")
            raise typer.Exit(code=1) from None
        console.print(f"[green]ติดตั้ง {name} แล้ว[/green] — เช็ก: systemctl --user status {name}")
        # "enable --now คืน 0" ไม่ใช่หลักฐานว่าลูปรันอยู่ — ถาม systemd อีกครั้งแล้วพิมพ์สิ่งที่มันตอบ
        for line in wd.service_lines(wd.service_state(slug), "th"):
            console.print(f"  {line}", markup=False, highlight=False)
    else:
        console.print("[yellow]สถานะถูกบันทึกแล้ว แต่ยังไม่มีอะไรรันลูปให้[/yellow] — เลือกทางใดทางหนึ่ง:")
        console.print(f"  systemd:       lmds watchdog arm {slug} --service")
        console.print(f"  ไม่มี systemd:  {wd.manual_command(slug)}")


@watchdog_app.command("disarm")
def watchdog_disarm(
    slug: str = typer.Argument(..., help="ชื่อ (slug)", autocompletion=_complete_slug),
) -> None:
    """ปิด watchdog — ลูปที่รันอยู่จะหยุดเองรอบถัดไป และ service (ถ้ามี) ถูกถอนออก"""
    from lmds.fleet import watchdog as wd

    wd.disarm(slug)
    wd.remove_service(slug)
    console.print(f"[green]ปิด watchdog ของ {slug} แล้ว[/green] — โมเดลที่รันอยู่ไม่ถูกแตะ")


def _watchdog_rows(slug: str = "") -> list[tuple]:
    """(สถานะ, ServerInfo, คำตอบของ systemd) ของ watchdog ที่ถาม — ว่าง = ทุกตัวที่เปิดไว้บนเครื่องนี้ · อ่านอย่างเดียว"""
    from lmds.fleet import discover, watchdog as wd

    slugs = [slug] if slug else wd.armed_slugs()
    if not slugs:
        return []
    servers = {s.slug: s for s in discover()}
    return [(wd.load(s), servers.get(s), wd.service_state(s)) for s in slugs]


def watchdog_status_json(slug: str = "", *, rows: list[tuple] | None = None) -> list[dict]:
    """ก้อนของ `lmds watchdog status [slug] --json` — ที่เดียว · CLI พิมพ์ก้อนนี้ และเครื่องมือ MCP คืนก้อนนี้"""
    from lmds.fleet import watchdog as wd

    rows = _watchdog_rows(slug) if rows is None else rows
    return [wd.report(state, info=info, service=service) for state, info, service in rows]


@watchdog_app.command("status")
def watchdog_status(
    slug: str = typer.Argument("", help="ว่าง = ทุกตัวที่เปิดไว้", autocompletion=_complete_slug),
    as_json: bool = typer.Option(False, "--json", help="พิมพ์เป็น JSON"),
) -> None:
    """watchdog ของเครื่องนี้เปิดไว้กี่ตัว · ยิงครั้งล่าสุดเมื่อไร · สำเร็จล่าสุดเมื่อไร · systemd ว่าอย่างไร

    "เปิดอยู่" มาจากไฟล์สถานะ — บอกแค่ว่าเคยสั่งเปิด · ที่บอกว่ามีใครเฝ้าจริงคือเวลาของ probe ล่าสุด
    กับคำตอบของ `systemctl --user is-active` ซึ่งคำสั่งนี้ถามให้ทุกครั้ง (ถามไม่ได้ = `unknown`)

    ประวัติการ restart แบบเต็ม (พร้อมเวลาและเหตุผล) อยู่ใน `lmds audit` ที่เดียวกับคำสั่งของคน
    """
    from lmds.fleet import watchdog as wd

    rows = _watchdog_rows(slug)
    if as_json:
        # ไม่มีตัวไหนเปิด = `[]` — เดิมพิมพ์ประโยคภาษาคนออก stdout ทั้งที่ขอ --json ผู้เรียกที่ parse (hub ผ่าน SSH
        # ให้เครื่องมือ MCP) ได้ JSONDecodeError จากเครื่องที่ปกติดีทุกอย่าง
        print(json.dumps(watchdog_status_json(rows=rows), ensure_ascii=False))
        return
    if not rows:
        console.print("ยังไม่มี watchdog ที่เปิดไว้บนเครื่องนี้ — เปิด: lmds watchdog arm <slug>")
        return
    for state, info, service in rows:
        console.print(f"[bold]{state.slug}[/bold]", markup=False, highlight=False)
        for line in wd.describe(state, info=info, service=service):
            console.print(f"  {line}", markup=False, highlight=False)


@watchdog_app.command("run")
def watchdog_run(
    slug: str = typer.Argument(..., help="ชื่อ (slug)", autocompletion=_complete_slug),
    rounds: int = typer.Option(0, "--rounds", help="จบหลังกี่รอบ (0 = ไม่จบเอง — ค่าที่ service ใช้)"),
    once: bool = typer.Option(False, "--once", help="ยิงรอบเดียวแล้วจบ (เท่ากับ --rounds 1)"),
) -> None:
    """ลูปเฝ้าจริง — ปกติ systemd เรียกให้ ไม่ต้องเรียกเอง

    รันมือได้เมื่อเครื่องไม่มี systemd (LXC/คอนเทนเนอร์): ให้ตัวคุม process ของเครื่องนั้น
    เป็นคนดูแลแทน · เพดาน restart อยู่ในไฟล์สถานะบนดิสก์ การ restart ตัวลูปเองจึงไม่ล้างโควตา
    """
    from lmds.fleet import FleetError, watchdog as wd

    def show(report: dict) -> None:
        probe = report.get("probe")
        detail = report.get("reason") or (getattr(probe, "detail", "") if probe else "")
        colour = {"ok": "green", "restart": "red", "gave-up": "red", "misconfigured": "yellow",
                  "blocked": "yellow", "paused": "yellow", "resumed": "green"}.get(report["action"], "dim")
        # restart ที่ล้มต้องเห็นในบรรทัดเดียวกับที่บอกว่า restart — ไม่ใช่ไปเจอทีหลังใน audit
        if report["action"] == "restart" and report.get("restart_ok") is False:
            detail = f"{detail} · RESTART FAILED: {report.get('error', '')}"
        console.print(f"[dim]{_now()}[/dim] [{colour}]{report['action']}[/{colour}]"
                      + (f" — {detail}" if detail else ""), highlight=False)

    try:
        wd.loop(slug, rounds=1 if once else rounds, on_tick=show)
    except FleetError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    except KeyboardInterrupt:
        console.print("[dim]หยุดแล้ว — watchdog ยังเปิดอยู่ในทะเบียน (ปิดจริง: lmds watchdog disarm)[/dim]")


@config_app.command("set-provider")
def set_provider(
    name: ProviderName = typer.Argument(..., help="openai | gemini | minimax | anthropic | openai-compat"),
    model: str = typer.Option("", "--model", help="ชื่อโมเดล (ว่าง = ใช้ default ของ provider)"),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="จำเป็นสำหรับ openai-compat"),
    from_model: Optional[str] = typer.Option(
        None, "--from-model", autocompletion=_complete_slug,
        help="(openai-compat) ใช้โมเดลที่รันอยู่ในฟลีตเป็นสมอง: slug ของ bundle — หา base URL/ชื่อให้เอง (คู่กับ --node สำหรับเครื่องอื่น)"),
    node: Optional[str] = typer.Option(None, "--node", autocompletion=_complete_node,
                                       help="(กับ --from-model) เครื่องที่ bundle นั้นรันอยู่ · ว่าง = เครื่องนี้"),
) -> None:
    """เลือก LLM provider ที่ใช้เป็นสมองของระบบ

    ไม่มี API key ก็ได้: `lmds config set-provider openai-compat --from-model <slug> [--node <เครื่อง>]`
    ชี้สมองไปที่โมเดล vLLM/llama.cpp ที่รันอยู่แล้ว (ปุ่ม "Use as assistant brain" บนการ์ดทำสิ่งเดียวกัน)
    """
    settings = Settings.load()
    if from_model:
        from lmds.assistant import brain as fleet_brain

        if name is not ProviderName.OPENAI_COMPAT:
            err_console.print("[red]--from-model ใช้ได้กับ openai-compat เท่านั้น[/red]")
            raise typer.Exit(code=1)
        try:
            chosen = fleet_brain.from_live(node or "this", from_model)
        except fleet_brain.BrainError as exc:
            err_console.print(f"[red]ผิดพลาด:[/red] {exc}")
            raise typer.Exit(code=1) from None
        model, base_url = model or chosen.model, chosen.base_url
        console.print(f"สมองจากฟลีต: [bold]{chosen.slug}[/bold] @ {chosen.node} → {chosen.base_url} (model {chosen.model})")
    try:
        provider = settings.set_provider(name, model=model, base_url=base_url)
    except ValueError as exc:
        err_console.print(f"[red]ผิดพลาด:[/red] {exc}")
        raise typer.Exit(code=1) from None
    settings.save()
    console.print(f"ตั้งค่า provider: [bold]{provider.name.value}[/bold] (model: {provider.model})")
    if provider.base_url:
        console.print(f"base URL: {provider.base_url}")
    if get_secret(provider.name.value) is None and provider.name is not ProviderName.OPENAI_COMPAT:
        console.print(f"[yellow]ยังไม่มี API key — รัน: lmds config set-key {provider.name.value}[/yellow]")


@config_app.command("set-key")
def set_key(
    provider: ProviderName = typer.Argument(..., help="provider ที่จะตั้ง key"),
    stdin: bool = typer.Option(False, "--stdin", help="อ่าน key จาก stdin (สำหรับ scripting)"),
) -> None:
    """เก็บ API key ของ provider (keyring ถ้ามี, ไม่งั้นไฟล์ 0600) — ไม่แสดงบนจอ"""
    if stdin:
        import sys

        value = sys.stdin.readline().strip()
    else:
        value = typer.prompt(f"API key ของ {provider.value}", hide_input=True).strip()
    if not value:
        err_console.print("[red]ไม่ได้ใส่ค่า — ยกเลิก[/red]")
        raise typer.Exit(code=1)
    backend = set_secret(provider.value, value)
    console.print(f"บันทึก key ของ {provider.value} แล้ว (เก็บใน: {backend})")


@config_app.command("set-hf-token")
def set_hf_token(
    stdin: bool = typer.Option(False, "--stdin", help="อ่าน token จาก stdin (สำหรับ scripting)"),
) -> None:
    """เก็บ Hugging Face token (optional — ใช้กับ gated/private repo เท่านั้น)"""
    if stdin:
        import sys

        value = sys.stdin.readline().strip()
    else:
        value = typer.prompt("Hugging Face token (Enter เพื่อยกเลิก)", hide_input=True, default="").strip()
    if not value:
        console.print("ยกเลิก — ไม่ได้บันทึก token (repo สาธารณะใช้งานได้ตามปกติ)")
        raise typer.Exit(code=0)
    backend = set_secret("hf", value)
    console.print(f"บันทึก HF token แล้ว (เก็บใน: {backend})")


@config_app.command("show")
def show() -> None:
    """แสดง config ปัจจุบัน — secret ถูก mask เสมอ"""
    settings = Settings.load()
    console.print(f"config dir: {config_dir()}")

    table = Table(title="LMDS Configuration")
    table.add_column("รายการ")
    table.add_column("ค่า")

    if settings.provider:
        table.add_row("provider", settings.provider.name.value)
        table.add_row("model", settings.provider.model)
        if settings.provider.base_url:
            table.add_row("base URL", settings.provider.base_url)
    else:
        table.add_row("provider", "(ยังไม่ได้ตั้งค่า — lmds config set-provider ...)")
    table.add_row("default target", settings.defaults.target)
    table.add_row("ภาษา", settings.defaults.language)

    for secret_name in [*[p.value for p in ProviderName], "hf"]:
        source = secret_source(secret_name)
        label = f"key: {secret_name}" if secret_name != "hf" else "HF token"
        if source:
            table.add_row(label, f"{mask_preview(get_secret(secret_name))}  (จาก {source})")
        else:
            table.add_row(label, "(ไม่ได้ตั้งค่า)")
    console.print(table)

    warning = check_credentials_permissions()
    if warning:
        err_console.print(f"[yellow]{warning}[/yellow]")


@config_app.command("defaults")
def defaults_list() -> None:
    """แสดง default models ต่อ provider"""
    table = Table(title="Default models")
    table.add_column("provider")
    table.add_column("model")
    for provider, model in DEFAULT_MODELS.items():
        table.add_row(provider.value, model or "(ต้องระบุเอง)")
    console.print(table)


# ── lmds license ───────────────────────────────────────────────────────────────
#
# สามคำสั่งเท่าที่จำเป็น: ดูว่าตอนนี้เป็นอะไร · เอาใบใหม่เข้าเครื่อง · นับเครื่องให้ดูว่าทำไมได้เลขนั้น
# ไม่มีคำสั่ง activate/deactivate เพราะไม่มีอะไรต้องติดต่อออกไปข้างนอก


@license_app.command("show")
def license_show() -> None:
    """สถานะไลเซนส์ของเครื่องนี้ — ไม่ต่อเน็ต ไม่ส่งอะไรออกไป"""
    from lmds import licensing
    from lmds.licensing import store as license_store

    status = licensing.load()
    colour = {"active": "green", "free": "cyan", "expired": "yellow", "invalid": "red"}
    table = Table(title="ไลเซนส์", show_header=False)
    table.add_column("", style="bold")
    table.add_column("")
    table.add_row("สถานะ", f"[{colour.get(status.state, 'white')}]{status.state}[/]")
    table.add_row("สรุป", status.describe())
    lic = status.license
    if lic is not None:
        table.add_row("ผู้ถือ", lic.licensed_to)
        table.add_row("license id", lic.id)
        table.add_row("ระดับ", lic.tier)
        table.add_row("เครื่องที่ครอบคลุม", "ไม่จำกัด" if lic.unlimited else str(lic.machines))
        table.add_row("ออกเมื่อ", lic.issued.isoformat())
        table.add_row("หมดอายุ", lic.expires.isoformat() if lic.expires else "ไม่มีวันหมดอายุ")
        if lic.contact:
            table.add_row("ติดต่อ", lic.contact)
    table.add_row("ไฟล์", str(status.path or licensing.license_path()))
    console.print(table)

    count = licensing.count_here()
    console.print(f"ตอนนี้นับได้: [bold]{count.serving}[/] · {count.explain()}")
    if status.state == "free":
        console.print("[dim]โหมดฟรีไม่ต้องมีไฟล์ไลเซนส์ ไม่ต้องลงทะเบียน และไม่มีอะไรหมดอายุ[/dim]")
    if status.state != "active":
        from lmds.licensing.enforce import CONTACT_EMAIL, CONTACT_URL

        console.print(f"[dim]ขอไลเซนส์: {CONTACT_EMAIL} · {CONTACT_URL}[/dim]")
    warning = license_store.permissions_warning(status.path)
    if warning:
        console.print(f"[yellow]⚠ {warning}[/yellow]")


@license_app.command("install")
def license_install(
    path: str = typer.Argument(..., help="ไฟล์ไลเซนส์ที่ได้รับมา (.yaml)"),
) -> None:
    """ติดตั้งไฟล์ไลเซนส์ลงเครื่องนี้ — ตรวจลายเซ็นก่อนเขียนเสมอ"""
    from lmds import licensing

    source = Path(path).expanduser()
    if not source.is_file():
        err_console.print(f"[red]ไม่พบไฟล์ {source}[/red]")
        raise typer.Exit(2)
    try:
        text = source.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        # ไฟล์ไบนารี/ก๊อปมาผิดไฟล์ — เดิมเป็น traceback ของ UnicodeDecodeError
        err_console.print(f"[red]อ่านไฟล์ {source} ไม่ได้ — ไม่ได้เขียนทับของเดิม[/red]\n"
                          f"{type(exc).__name__}: {exc}", highlight=False, markup=False)
        raise typer.Exit(2) from None
    try:
        status = licensing.install(text)
    except OSError as exc:
        err_console.print(f"เขียนไฟล์ไลเซนส์ไม่ได้ ({licensing.license_path()}): {exc}",
                          highlight=False, markup=False)
        raise typer.Exit(1) from None
    if status.state == "invalid":
        err_console.print("[red]ไลเซนส์ใช้ไม่ได้ — ไม่ได้เขียนทับของเดิม[/red]")
        # reason มาจากเนื้อไฟล์ของผู้ใช้ — มี [ ] ได้ จึงไม่ให้ rich ตีความเป็น markup
        err_console.print(status.reason, highlight=False, markup=False)
        raise typer.Exit(2)
    console.print(f"[green]ติดตั้งแล้ว[/green] → {status.path}")
    console.print(status.describe())


@license_app.command("seats")
def license_seats() -> None:
    """นับเครื่องที่ "เสิร์ฟได้" ตาม LICENSE §1.1 — แสดงให้เห็นว่านับใครบ้างและทำไม"""
    from lmds import licensing

    status = licensing.load()
    count = licensing.count_here()
    allowed = "ไม่จำกัด" if status.unlimited else str(status.machines_allowed)

    table = Table(title="เครื่องที่นับตามสัญญา")
    table.add_column("เครื่อง")
    table.add_column("นับ")
    for name in count.serving_names:
        table.add_row(name, "[green]1[/green]")
    for name in count.unknown_names:
        table.add_row(name, "[yellow]ยังไม่ได้ตรวจ — ไม่นับ[/yellow]")
    if count.control_plane:
        table.add_row(f"control plane {count.control_plane} เครื่อง", "[dim]0 — ฟรี[/dim]")
    console.print(table)
    console.print(f"รวมที่นับได้ [bold]{count.serving}[/] จากที่ครอบคลุม [bold]{allowed}[/]")
    if count.unknown:
        console.print("[dim]เครื่องที่ยังไม่ได้ตรวจไม่ถูกนับ — รัน lmds node list --check "
                      "เพื่อให้ตัวเลขครบ[/dim]")


# ── API key ของ model server ────────────────────────────────────────────────────
#
# key ไม่อยู่ใน bundle.env เพราะโฟลเดอร์ bundle ถูก zip แจกต่อได้ · แต่การไม่เก็บไว้ที่ไหนเลย
# แปลว่า systemd ตอน autostart ซึ่งเรียก controller เปล่า ๆ ไม่เคยได้ key → reboot แล้วโมเดล
# กลับมาเปิดโล่ง · ที่เก็บจึงอยู่ข้างเครื่อง (~/.lmds/keys/<slug> โหมด 0600) ไม่ใช่ข้าง bundle

def _key_warn_unknown_slug(slug: str) -> None:
    """bundle ที่ไม่รู้จักไม่ใช่ข้อผิดพลาด (ตั้ง key ล่วงหน้าก่อน deploy ได้) แต่ต้องบอก"""
    try:
        from lmds.fleet import find

        if find(slug) is None:
            err_console.print(f"[yellow]ยังไม่มี bundle ชื่อ '{slug}' บนเครื่องนี้ — key ถูกเก็บไว้รอแล้ว[/yellow]")
    except Exception:  # noqa: BLE001 — ทะเบียนอ่านไม่ได้ไม่ควรกันไม่ให้ตั้ง key
        pass


@key_app.command("show")
def key_show(
    slug: str = typer.Argument(..., help="slug ของ bundle"),
    reveal: bool = typer.Option(False, "--reveal", help="พิมพ์ตัว key ออกมาจริง (ระวัง shell history/บันทึกหน้าจอ)"),
) -> None:
    """มี key เก็บไว้ให้ bundle นี้ไหม — ไม่พิมพ์ตัว key ออกมาถ้าไม่สั่ง --reveal"""
    from lmds.fleet import apikey

    try:
        path = apikey.path_for(slug)
    except apikey.ApiKeyError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    value = apikey.read(slug)
    if not value:
        console.print(f"ไม่มี key เก็บไว้ให้ '{slug}' — เซิร์ฟเวอร์จะรันแบบไม่ต้องยืนยันตัวตน")
        console.print(f"[dim]ตั้งใหม่: lmds key new {slug}[/dim]")
        raise typer.Exit(code=1)
    console.print(f"มี key เก็บไว้ให้ '{slug}' ที่ {path}")
    if reveal:
        console.print(value)
    else:
        console.print(f"[dim]{value[:4]}…{value[-4:]} · ดูเต็ม: lmds key show {slug} --reveal[/dim]")


@key_app.command("new")
def key_new(
    slug: str = typer.Argument(..., help="slug ของ bundle"),
    force: bool = typer.Option(False, "--force", help="ทับ key เดิมที่มีอยู่"),
) -> None:
    """สร้าง key ใหม่ให้ bundle นี้แล้วเก็บไว้ — client ทุกตัวต้องเปลี่ยนตาม"""
    from lmds.fleet import apikey

    if apikey.read(slug) and not force:
        err_console.print(f"[red]'{slug}' มี key อยู่แล้ว — ทับด้วย --force (client ทุกตัวต้องเปลี่ยนตาม)[/red]")
        raise typer.Exit(code=1)
    try:
        value = apikey.mint()
        path = apikey.write(slug, value)
    except apikey.ApiKeyError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    _key_warn_unknown_slug(slug)
    console.print(f"[green]สร้าง key ให้ '{slug}' แล้ว[/green] → {path}")
    console.print(value)
    console.print(f"[dim]ตัวที่รันอยู่ยังใช้ key เดิมจนกว่าจะ restart: lmds restart {slug}[/dim]")


@key_app.command("set")
def key_set(
    slug: str = typer.Argument(..., help="slug ของ bundle"),
) -> None:
    """ตั้ง key ที่มีอยู่แล้วให้ bundle นี้ — อ่านจาก stdin

    ไม่รับทาง argv โดยตั้งใจ: `ps` อ่าน argv ของทุก process บนเครื่องได้ และ shell
    เก็บบรรทัดคำสั่งลง history — เหตุผลเดียวกับที่ controller ส่ง key ทาง
    --api-key-file ไม่ใช่ --api-key

        echo -n "$KEY" | lmds key set my-model
    """
    import sys

    from lmds.fleet import apikey

    value = sys.stdin.read().strip()
    if not value:
        err_console.print("[red]ไม่ได้รับ key ทาง stdin — ใช้: echo -n \"$KEY\" | lmds key set <slug>[/red]")
        raise typer.Exit(code=1)
    try:
        path = apikey.write(slug, value)
    except apikey.ApiKeyError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    _key_warn_unknown_slug(slug)
    console.print(f"[green]เก็บ key ให้ '{slug}' แล้ว[/green] → {path}")
    console.print(f"[dim]ตัวที่รันอยู่ยังใช้ key เดิมจนกว่าจะ restart: lmds restart {slug}[/dim]")


@key_app.command("clear")
def key_clear(
    slug: str = typer.Argument(..., help="slug ของ bundle"),
) -> None:
    """เอา key ที่เก็บไว้ออก — bundle นี้จะกลับไปเสิร์ฟแบบไม่ต้องยืนยันตัวตน"""
    from lmds.fleet import apikey

    if not apikey.clear(slug):
        console.print(f"ไม่มี key เก็บไว้ให้ '{slug}' อยู่แล้ว")
        raise typer.Exit(code=0)
    err_console.print(f"[yellow]เอา key ของ '{slug}' ออกแล้ว — หลัง restart จะเสิร์ฟแบบเปิด[/yellow]")
    console.print(f"[dim]ตัวที่รันอยู่ยังใช้ key เดิมจนกว่าจะ restart: lmds restart {slug}[/dim]")


@key_app.command("list")
def key_list() -> None:
    """bundle ไหนบนเครื่องนี้มี key เก็บไว้บ้าง — ไม่พิมพ์ตัว key"""
    from lmds.fleet import apikey

    found = apikey.listing()
    if not found:
        console.print(f"ยังไม่มี key เก็บไว้เลย ({apikey.key_root()})")
        return
    table = Table(title=f"API key ที่เก็บไว้ ({apikey.key_root()})")
    table.add_column("bundle")
    table.add_column("key")
    for slug, has in found.items():
        table.add_row(slug, "[green]มี[/green]" if has else "[red]ไฟล์ว่าง[/red]")
    console.print(table)


@app.command("mcp")
def mcp_server() -> None:
    """MCP server (stdio) ให้ผู้ช่วย AI ถาม hub เรื่องโมเดลและเครื่อง — **อ่านอย่างเดียว** ไม่มีเครื่องมือไหนเปลี่ยนสถานะ

    ไม่ได้รันเองในเทอร์มินัล: ผู้ช่วยเป็นคนเปิด process นี้แล้วคุยด้วย JSON-RPC ทาง stdin/stdout — ลงทะเบียนครั้งเดียว
    บนเครื่อง hub:  claude mcp add lmds -- lmds mcp   (client อื่นและ hub ที่เป็น OrbStack VM: docs/MCP_SERVER.md)

    คืน JSON ก้อนเดียวกับ `--json` ของคำสั่งนั้น ๆ (version · node list · agent info · inspect · plan --no-llm · fit ·
    fleet check · watchdog status · logs · doctor) — ไม่ต้องแกะตารางที่ถูกตัดตามความกว้างจอ · process ถูกผนึกไม่ให้
    เขียนไฟล์หรือสั่งคำสั่งที่เปลี่ยนสถานะ ทั้งบน hub และเครื่องอื่น (lmds/mcp/seal.py)
    """
    from lmds.mcp import serve

    raise typer.Exit(code=serve())


@app.command()
def audit(
    lines: int = typer.Option(40, "--lines", "-n", help="จำนวนรายการล่าสุด"),
    failed_only: bool = typer.Option(False, "--failed", help="เฉพาะที่ถูกปฏิเสธ (401/403/429)"),
    as_json: bool = typer.Option(False, "--json", help="พิมพ์เป็น JSON บรรทัดละรายการ"),
) -> None:
    """ใครสั่งอะไรกับคอนโซลเว็บของเครื่องนี้บ้าง

    คอนโซลสั่ง start/stop/ลบโมเดลได้ทุกเครื่องในทะเบียน และติดตั้ง LMDS ลง node ใหม่ได้
    ผ่าน SSH ด้วยกุญแจของ hub — เวลามีอะไรผิดปกติ คำถามแรกคือ "ใครสั่ง"

    เก็บเฉพาะคำสั่งที่เปลี่ยนสถานะ (POST/PUT/DELETE) กับคำขอที่ถูกปฏิเสธ · ไม่เก็บ body
    และไม่เก็บ query string เพราะ token เดินทางมาทางนั้นได้

    ปิดด้วย $LMDS_AUDIT=0 · ย้ายไฟล์ด้วย $LMDS_AUDIT_LOG
    """
    from lmds.web import audit as audit_log

    if not audit_log.enabled():
        err_console.print("[yellow]audit ถูกปิดอยู่ ($LMDS_AUDIT=0)[/yellow]")

    # ขอเผื่อไว้แล้วค่อยกรอง — ไม่งั้น --failed กับ -n 10 ได้ไม่ครบ 10 เมื่อของส่วนใหญ่ผ่าน
    items = audit_log.read(lines * 20 if failed_only else lines)
    if failed_only:
        items = [i for i in items if int(i.get("status") or 0) in {401, 403, 429}]
    items = items[-lines:]

    if as_json:
        for item in items:
            print(json.dumps(item, ensure_ascii=False))
        return
    if not items:
        console.print(f"ยังไม่มีรายการ [dim]({audit_log.log_path()})[/dim]")
        return

    table = Table(title=f"Audit — {audit_log.log_path()}")
    for col in ("เมื่อ", "จาก", "คำสั่ง", "ผล", "ใช้เวลา"):
        table.add_column(col)
    for item in items:
        status = int(item.get("status") or 0)
        colour = "green" if 200 <= status < 300 else ("yellow" if status in {401, 403, 429} else "red")
        # รายการที่ "ระบบสั่งเอง" (watchdog) มี reason ติดมาด้วย — คำสั่งของคนไม่มี · พิมพ์ต่อท้าย
        # เฉพาะเมื่อมีจริง เพื่อไม่ให้ตารางของทุกคนสูงขึ้นเป็นสองเท่าเพราะคอลัมน์ที่ว่างเกือบตลอด
        reason = str(item.get("reason") or "")
        actor = str(item.get("actor") or "")
        command = f"{item.get('method', '')} {item.get('path', '')}"
        if actor and item.get("ip") == "-":
            command += f"  [dim](โดย {actor})[/dim]"
        if reason:
            command += f"\n[dim]{reason}[/dim]"
        table.add_row(str(item.get("at", ""))[:19].replace("T", " "),
                      str(item.get("ip", "?")),
                      command,
                      f"[{colour}]{status}[/{colour}]",
                      f"{item.get('ms', 0)} ms")
    console.print(table)
    if any(str(i.get("actor") or "") == "watchdog" for i in items):
        console.print("[dim]บรรทัดที่ขึ้นว่า WATCHDOG-* คือระบบสั่งเอง ไม่มีคนกด — "
                      "ดูว่าเปิดไว้ตัวไหนบ้าง: lmds watchdog status[/dim]")
    refused = sum(1 for i in items if int(i.get("status") or 0) in {401, 403, 429})
    if refused:
        console.print(f"[yellow]ถูกปฏิเสธ {refused} รายการ[/yellow] — "
                      "ไล่เดา token จะเห็นเป็นชุดจาก IP เดียวกัน · ดูเฉพาะพวกนี้: lmds audit --failed")


if __name__ == "__main__":
    app()
