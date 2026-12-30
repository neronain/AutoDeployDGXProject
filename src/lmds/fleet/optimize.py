"""เมนู Optimize — เสนอการจูนที่ **รันผ่านจริงบนฟลีตนี้** ให้กับ bundle ที่มีอยู่

ที่มา: เจ้าของงานจูนโมเดลหลายตัวด้วยมือจนได้ค่าที่ใช้ได้ดี แต่ความรู้นั้นอยู่ใน argv/env
ของคอนเทนเนอร์ที่รันอยู่เท่านั้น — ลูกค้าและทีมงานที่อยากได้แบบเดียวกันไม่มีทางรู้ว่า
ต้องใส่อะไร · โมดูลนี้ย้ายความรู้ออกมาเป็นรายการที่กดใช้ได้ผ่านหน้าเว็บ

**ทุกค่าในตารางนี้เก็บมาจากเครื่องจริง ไม่ได้มาจากเอกสาร** (สำรวจ 2026-12-30)

    vLLM      dgx-spark04 qwen3.6-35b-a3b-nvfp4 · dgx-spark03 nemotron-3-super-120b
    SGLang    FT04 nemotron-3.5-lightning-30b-a3b-nvfp4
    TensorFold FT01/FT02 GLM-5.3-Flash-EXL3 (2 เครื่อง) · FT03 · msi-4 · dgx-veerasiam

ทำไมถึงต้องมี — ตอนสำรวจพบว่าเครื่องที่ควรจูนเหมือนกันกลับไม่เหมือนกัน:
dgx-spark04 มี `--enable-prefix-caching` กับ `--async-scheduling` แต่ dgx-spark03
ไม่มีทั้งคู่ ทั้งที่เป็น vLLM บน GB10 เหมือนกัน · ไม่มีอะไรในระบบบอกให้รู้เลย

รูปคำตอบเหมือน `suggest_settings` ตั้งใจ: คืน *ข้อเสนอ* พร้อมที่มาของแต่ละข้อ ผู้เรียก
ตัดสินใจเองว่าจะบันทึกไหม · ดู fleet/suggest.py

ขอบเขตที่ตั้งใจไม่ทำ:
  - ไม่ restart ไม่แตะคอนเทนเนอร์ที่รันอยู่ · คืนรายการอย่างเดียว
  - ไม่เดาค่าตัวเลขที่ขึ้นกับแรมว่าง (`--kv-cache-memory`, `--mem-fraction-static`)
    ให้เป็นค่าตายตัว — บอกวิธีคิดแทน เพราะเครื่องหนึ่งแชร์แรมกับโมเดลอื่นกี่ตัวไม่เท่ากัน
  - ไม่เสนอ speculative decoding ถ้ายังไม่มี draft model อยู่บนเครื่อง
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path

# ระดับความเสี่ยง — ใช้จัดกลุ่มในหน้าเว็บ ไม่ใช่แค่ป้ายสวย
#   safe    เปิดแล้วแย่ลงไม่ได้ในทางปฏิบัติ · ยังต้อง restart เพื่อให้มีผล
#   memory  แลกแรมกับความเร็ว — ต้องดูแรมว่างก่อน ไม่งั้น start ไม่ขึ้น
#   model   ขึ้นกับว่าโมเดล/ฮาร์ดแวร์รองรับไหม · ผิดตัว = start ล้ม
RISK_SAFE, RISK_MEMORY, RISK_MODEL = "safe", "memory", "model"


@dataclass(frozen=True)
class Knob:
    """การจูนหนึ่งข้อ"""
    key: str
    engine: str
    flag: str                     # สิ่งที่จะต่อท้าย extra_args ("" = เป็น env ล้วน)
    env: str = ""                 # knob ที่อ่านจาก environment เท่านั้น
    title: str = ""
    why: str = ""                 # ได้อะไร
    cost: str = ""                # เสียอะไร — ต้องบอกเสมอ ไม่ใช่โฆษณา
    proven_on: str = ""           # เครื่องจริงที่ค่านี้รันผ่าน
    risk: str = RISK_SAFE
    # ธงที่ถือว่า "มีอยู่แล้ว" — รวมชื่อเก่า/ชื่อพ้องด้วย
    detect: tuple[str, ...] = field(default_factory=tuple)
    needs_multi_node: bool = False
    needs_draft_model: bool = False
    # knob ที่มีความหมายเฉพาะตอน generate ข้อความ — embedding/reranker ไม่ decode ทีละโทเคน
    decode_only: bool = False
    # engine เปิดให้เองอยู่แล้ว — ห้ามเสนอ แค่บอกว่าเปิดอยู่ และบอกวิธีปิดถ้าอยากปิด
    default_on: str = ""

    @property
    def probes(self) -> tuple[str, ...]:
        if self.detect:
            return self.detect
        head = self.flag.split()[0] if self.flag else ""
        return (head,) if head else ((self.env.split("=")[0],) if self.env else ())


# ───────────────────────────────── vLLM ──────────────────────────────────────
_VLLM: tuple[Knob, ...] = (
    Knob("prefix_cache", "vllm", "--enable-prefix-caching",
         title="Prompt cache (prefix caching)",
         why="prompt ท่อนหน้าที่ซ้ำกันไม่ต้อง prefill ใหม่ — system prompt ยาว ๆ "
             "และบทสนทนาต่อเนื่องได้ประโยชน์มากที่สุด",
         cost="กิน KV cache เพิ่มเพื่อเก็บ prefix ที่ใช้ซ้ำ · ถ้า KV ตึงอยู่แล้วจะได้ "
              "slot พร้อมกันน้อยลง",
         proven_on="dgx-spark04 (qwen3.6-35b-a3b-nvfp4)", risk=RISK_MEMORY,
         decode_only=True,
         # ตรวจบนเครื่องจริง 2026-12-30: dgx-spark03 **ไม่ได้ส่งธงนี้** แต่ engine รายงาน
         # `enable_prefix_caching=True` · vLLM V1 เปิดให้เอง — เสนอธงนี้คือเสนอของที่เปิดอยู่
         default_on="vLLM V1 เปิด prefix caching เป็นค่าเริ่มต้น (ยืนยันบน 0.28.1: "
                    "engine รายงาน enable_prefix_caching=True ทั้งที่ไม่ได้ส่งธง) · "
                    "ปิดด้วย --no-enable-prefix-caching ถ้า KV ตึงจนอยากได้ slot เพิ่ม"),
    Knob("flashinfer_attn", "vllm", "--attention-backend flashinfer",
         title="Attention backend FlashInfer",
         why="kernel attention ของ FlashInfer เร็วกว่าตัว default บน Blackwell/GB10",
         cost="ต้องมี FlashInfer ใน image · บาง head/โมเดลยังไม่รองรับ ตกไปใช้ตัว default เอง",
         proven_on="dgx-spark04 (attention_backend=flashinfer)", risk=RISK_MODEL,
         detect=("--attention-backend",)),
    Knob("marlin_moe", "vllm", "--moe-backend marlin",
         title="MoE backend Marlin",
         why="kernel MoE ที่เร็วกว่าสำหรับน้ำหนักควอนไทส์ (NVFP4) บนการ์ดรุ่นใหม่",
         cost="ใช้ได้เฉพาะโมเดล MoE ที่ควอนไทส์มา · โมเดล dense ไม่มีผล",
         proven_on="dgx-spark04 (moe_backend=marlin, NVFP4)", risk=RISK_MODEL,
         detect=("--moe-backend",)),
    Knob("batched_tokens", "vllm", "--max-num-batched-tokens 8192",
         title="เพดานโทเคนต่อรอบ scheduler",
         why="จำกัดขนาด prefill ต่อรอบ ทำให้ stream ที่กำลัง decode ไม่ถูกบล็อกยาว "
             "ตอนมีคำขอ prompt ยาวเข้ามาใหม่",
         cost="ตั้งต่ำไป prefill ของ prompt ยาวจะถูกหั่นหลายรอบและช้าลง",
         proven_on="dgx-spark04 (max_num_batched_tokens=8192)", risk=RISK_MEMORY,
         detect=("--max-num-batched-tokens",)),
    Knob("async_sched", "vllm", "--async-scheduling",
         title="Async scheduling",
         why="ซ้อนการจัดคิวรอบถัดไปกับการคำนวณรอบนี้ ลดช่วง GPU ว่างระหว่าง step",
         cost="ไม่มีผลกับงานที่มี request เดียว ๆ · ช่วยตอนมีหลาย request พร้อมกัน",
         proven_on="dgx-spark04", risk=RISK_SAFE, decode_only=True),
    Knob("fp8_kv", "vllm", "--kv-cache-dtype fp8",
         title="KV cache แบบ fp8",
         why="KV ใช้แรมครึ่งเดียวของ fp16 — แลกเป็น context ยาวขึ้นหรือ slot มากขึ้น",
         cost="ความแม่นยำลดเล็กน้อย · บาง kernel ยังไม่รองรับ fp8 KV กับทุกโมเดล",
         proven_on="dgx-spark03 + dgx-spark04", risk=RISK_MODEL, decode_only=True),
    Knob("fast_load", "vllm", "--load-format fastsafetensors",
         title="โหลด weight เร็วขึ้น",
         why="อ่าน safetensors แบบขนาน ลดเวลา start ของโมเดลใหญ่",
         cost="ไม่มีผลกับความเร็วตอนใช้งาน มีผลแค่ตอน start",
         proven_on="dgx-spark04", risk=RISK_SAFE),
    Knob("mtp_spec", "vllm",
         '--speculative-config {"method":"mtp","num_speculative_tokens":3,"moe_backend":"triton"}',
         title="Speculative decoding (MTP)",
         why="โมเดลที่มีหัว MTP ทายโทเคนล่วงหน้าได้เอง decode เร็วขึ้นโดยไม่ต้องมีโมเดลที่สอง",
         cost="ต้องเป็นโมเดลที่เทรนหัว MTP มาด้วย · ใส่กับโมเดลที่ไม่มีหัวนี้ = start ล้ม",
         proven_on="dgx-spark04 (qwen3.6-35b-a3b)", risk=RISK_MODEL, decode_only=True,
         detect=("--speculative-config", "--speculative-model", "--speculative_config")),
)

# ──────────────────────────────── SGLang ─────────────────────────────────────
_SGLANG: tuple[Knob, ...] = (
    Knob("cache_report", "sglang", "--enable-metrics --enable-cache-report",
         title="เปิด metrics + รายงาน cache hit",
         why="ได้ตัวเลข cache hit จริงไว้ตัดสินใจ แทนการเดาว่า prompt cache ช่วยไหม · "
             "และ /metrics ต่อเข้า Prometheus ของ LMDS ได้",
         cost="แทบไม่มี — เป็นการนับ ไม่ได้เปลี่ยนการคำนวณ",
         proven_on="FT04 (nemotron-3.5-lightning)", risk=RISK_SAFE),
    Knob("decode_graph", "sglang", "--cuda-graph-max-bs-decode 4",
         title="จำกัด CUDA graph ของ decode",
         why="จับ graph เฉพาะ batch เล็กที่ใช้จริง ลดเวลา warm-up และแรมที่ graph กิน",
         cost="batch ใหญ่กว่าค่านี้จะไม่ได้ใช้ graph · ตั้งต่ำไปเสียความเร็วตอนคนใช้เยอะ",
         proven_on="FT04", risk=RISK_MEMORY, decode_only=True),
    Knob("dspark_spec", "sglang", "--speculative-algorithm DSPARK",
         title="Speculative decoding (DSPARK)",
         why="ใช้ draft model แยกช่วยทายโทเคน — เร็วขึ้นชัดกับงาน decode ยาว",
         cost="ต้องมี draft model อยู่บนเครื่องและชี้ path ให้ถูก · ขาดไฟล์ = start ล้ม",
         proven_on="FT04 (+ NVFP4-DSpark draft, block size 3)", risk=RISK_MODEL,
         needs_draft_model=True, decode_only=True,
         detect=("--speculative-algorithm", "--speculative-draft-model-path")),
    Knob("mamba_fp16", "sglang", "--mamba-ssm-dtype float16",
         title="Mamba SSM เป็น float16",
         why="โมเดลลูกผสม (Nemotron hybrid) ใช้ float16 ในชั้น SSM แล้วนิ่งกว่า",
         cost="ใช้ได้เฉพาะโมเดลที่มีชั้น Mamba/SSM — ตระกูลอื่นไม่มีผล",
         proven_on="FT04", risk=RISK_MODEL),
)

# ─────────────────────────────── TensorFold ──────────────────────────────────
# LMDS ไม่ได้ deploy TensorFold เอง (เจ้าของงาน/ลูกค้ารันด้วยมือแล้ว adopt เข้ามา)
#
# **ทำไมตรงนี้เป็น "โปรไฟล์" ไม่ใช่ checkbox ทีละอัน** — สำรวจ 2026-12-30 พบว่า TensorFold
# ถูกจูนด้วยตัวแปร TF_FLASHNEXT_* ยี่สิบกว่าตัวพร้อมกัน และ **แต่ละเครื่องคนละชุด**:
# spark-head ใช้ CHUNK=4352 DRAFTS=6 DRAFT  ส่วน FT03 ใช้ CHUNK=3072 DRAFT_HEAD=affine4
# ตัวแปรพวกนี้ไม่มีเอกสารสาธารณะ และค่าที่ดีขึ้นกับโมเดล+การ์ด — หยิบไปทีละตัวจึงไม่มี
# ความหมาย · สิ่งที่ยกไปใช้ซ้ำได้คือ **ทั้งชุด บนโมเดลตระกูลเดียวกัน** เท่านั้น
#
# เราจึงเก็บไว้แบบ "คัดลอกจากเครื่องที่ใช้ได้" ตรง ๆ ไม่แปลความหมายรายตัวที่เดาไม่ได้


@dataclass(frozen=True)
class Profile:
    """ชุดจูนที่พิสูจน์แล้วว่าทำงานด้วยกัน — ยกไปทั้งชุด"""
    key: str
    engine: str
    title: str
    model_hint: str              # ตระกูลโมเดลที่ชุดนี้จูนมาให้
    argv: str
    env: str
    proven_on: str
    notes: tuple[str, ...] = field(default_factory=tuple)


_PROFILES: tuple[Profile, ...] = (
    Profile(
        "tf_flashnext_qwen4", "tensorfold",
        "FlashNext — Qwen4-35B-A3B (ชุดของ spark-head)",
        "qwen4",
        argv="--context 1048576 --kv-cache fp8 --parallel 8 --max-tokens 16384 "
             "--prompt-cache-gib 24 --prompt-cache-disk /prompt-cache "
             "--loop-guard --tool-think-close",
        env="TF_FLASHNEXT_GRAPH_TAIL=1 TF_FLASHNEXT_WINDOW_GRAPH_PARITY=1 "
            "TF_FLASHNEXT_GATHER_EARLY=1 TF_FLASHNEXT_PREFILL_MTP_LEAN=1 "
            "TF_FLASHNEXT_ATTN_LANES=1 TF_FLASHNEXT_CHUNK=4352 TF_FLASHNEXT_DRAFTS=6 "
            "TF_FLASHNEXT_DRAFTS_GREEDY=8 TF_FLASHNEXT_CONFIDENCE=-0.35 "
            "TF_FLASHNEXT_HEAD_FP8=1 TF_FLASHNEXT_MOE_DECODE_FP8=1 TF_QMMF_HALF_BN=1 "
            "TF_FLASHNEXT_DECODE_GRAPH=0 TF_FLASHNEXT_KV_PAGES=256 "
            "TF_FLASHNEXT_WARM_AHEAD=1 TF_FLASHNEXT_TAP=6 TF_FLASHNEXT_GDN_CHAIN_TPR=0 "
            "TF_FLASHNEXT_FUSED_SPLIT=1 TF_FLASHNEXT_HC_FP8=1 TF_FLASHNEXT_POOLED_FP8=1",
        proven_on="spark-head (qwen4-35b-a3b-fp8 · context 1,048,576)",
        notes=(
            "`--prompt-cache-disk /prompt-cache` ทำให้ prompt cache ล้นลงดิสก์ได้ — ต้อง mount "
            "โฟลเดอร์นั้นเข้าคอนเทนเนอร์ก่อน ไม่งั้น cache หายทุกครั้งที่ restart",
            "`--prompt-cache-gib 24` กินแรม 24 GiB ทันที · เครื่องที่แรมน้อยกว่าให้ลดลงก่อน",
            "`--drafter` ต้องชี้ไปที่ไฟล์ draft model (ของ spark-head คือ Qwen4-35B-A3B-Dflash2) "
            "— ไม่มีไฟล์ = start ไม่ขึ้น จึงไม่ใส่มาในชุดนี้",
        ),
    ),
    Profile(
        "tf_flashnext_qwen38", "tensorfold",
        "FlashNext — Qwen3.8 FP4 (ชุดของ FT03)",
        "qwen3",
        argv="--kv-cache fp8",
        env="TF_FLASHNEXT_DRAFTS=6 TF_FLASHNEXT_PROMPT_MX128=1024 TF_FLASHNEXT_KEEP_LATE=1 "
            "TF_FLASHNEXT_GDN_LANES=1 TF_FLASHNEXT_HEAD_TWOSTAGE=1 TF_FLASHNEXT_HC_UPMIX=1 "
            "TF_FLASHNEXT_CONFIDENCE=-0.4 TF_FLASHNEXT_SHARED_SIDE=1 TF_FLASHNEXT_TABLE_WARM=1 "
            "TF_FLASHNEXT_SHARED_DRAFTS=0 TF_FLASHNEXT_MOE_B16=0 TF_FLASHNEXT_CHUNK=3072 "
            "TF_FLASHNEXT_ATTN_RAW=1 TF_FLASHNEXT_GDN_WY=0 TF_FLASHNEXT_QSA_TC=0 "
            "TF_FLASHNEXT_WARM_AHEAD=1 TF_FLASHNEXT_DRAFT_HEAD=affine4 "
            "TF_FLASHNEXT_SAMPLED_HEADS=1 TF_FLASHNEXT_PROMPT_FP4_TC=0 TF_FLASHNEXT_WARM_ASYNC=1",
        proven_on="FT03 (qwen38-fp4-tf · context 262,144)",
        notes=(
            "ชุดนี้ต่างจากของ spark-head ชัดเจน (CHUNK 3072 ไม่ใช่ 4352 · DRAFT_HEAD=affine4) "
            "— เป็นคนละ FP จึงจูนคนละทาง ห้ามสลับชุดกัน",
        ),
    ),
    Profile(
        "tf_glm53_2node", "tensorfold",
        "GLM-5.3-Flash EXL3 — แบ่งสองเครื่องผ่าน RoCE (ชุดของ FT01+FT02)",
        "glm",
        argv="--context 1048576 --parallel 8 --max-tokens 32768 --kv-cache fp8 "
             "--thinking --reasoning-effort xhigh",
        env="TF_GLM_DENSE_BITS=8 TF_GLM_HEAD_BITS=8 TF_GLM_L2PF=1 TF_GLM_ABSORB_MMA=1 "
            "TF_GLM_CE_EXCHANGE=0 TF_GLM_W8A8=0 TF_GLM_CLEAR_THINKING=1 "
            "TF_GLM_HOST_CACHE_GIB=0 TF_KV_PAGES=on TF_PROMPT_CACHE_FIRST=1 "
            "TF_ROCE=1 TF_ROCE_MAX_KB=4096 NCCL_MIN_NCHANNELS=4 NCCL_IB_GID_INDEX=3",
        proven_on="FT01 (rank 0, เสิร์ฟ :8888) + FT02 (rank 1)",
        notes=(
            "ชุดนี้ใช้ได้เฉพาะโมเดลที่แบ่งสองเครื่องจริง — ต้องตั้ง TF_GLM_RANK / TF_GLM_WORLD / "
            "TF_GLM_KV_SHARD และ NCCL_COMM_ID ต่อเครื่องเอง ซึ่งไม่ใช่ค่าที่คัดลอกได้",
            "NCCL_SOCKET_IFNAME ต้องเป็นชื่อการ์ดของเครื่องนั้น (FT01 ใช้ enp1s0f1np1) "
            "— ใส่ผิดชื่อ = สองเครื่องคุยกันไม่ได้ จึงไม่ใส่มาในชุดนี้",
            "`TF_PROMPT_CACHE_FIRST=1` ให้ prompt cache มาก่อน KV ตอนแย่งแรมกัน",
        ),
    ),
)


def profiles_for(engine: str, model_id: str = "") -> tuple[Profile, ...]:
    """โปรไฟล์ที่เข้ากับ engine นี้ · ถ้าบอกชื่อโมเดลมาด้วยจะเรียงตัวที่ตระกูลตรงกันขึ้นก่อน"""
    engine = (engine or "").strip().lower()
    matched = tuple(p for p in _PROFILES if p.engine == engine)
    if not model_id:
        return matched
    needle = model_id.lower()
    return tuple(sorted(matched, key=lambda p: p.model_hint not in needle))


# knob เดี่ยว ๆ มีเฉพาะ engine ที่ธงมีเอกสารและเปิดทีละตัวได้จริง
# TensorFold ไม่อยู่ในนี้โดยตั้งใจ — ดู _PROFILES ข้างบนว่าทำไม
_CATALOG: dict[str, tuple[Knob, ...]] = {
    "vllm": _VLLM, "sglang": _SGLANG,
}


def running_argv(container: str) -> str:
    """argv ที่คอนเทนเนอร์กำลังรันอยู่จริง — "" ถ้าอ่านไม่ได้

    ต่างจาก extra_args ที่บันทึกไว้กับ bundle: ของที่รันอยู่คือสิ่งที่ "ทำงานตอนนี้"
    ส่วนที่บันทึกไว้คือสิ่งที่ "จะได้ตอน start ครั้งหน้า" · สองอันนี้ไม่ตรงกันได้ และเมื่อไม่ตรง
    การจูนที่ทำไว้ด้วยมือจะหายตอน restart โดยไม่มีอะไรเตือน (เคสจริง dgx-spark03
    2026-12-30: รันด้วย --kv-cache-dtype fp8 แต่ bundle ไม่ได้บันทึกไว้)
    """
    if not container:
        return ""
    import subprocess
    try:
        done = subprocess.run(
            ["docker", "inspect", container, "--format", "{{join .Args \" \"}}"],
            capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


# ธงที่ controller ทุกตัวใส่ให้เองแน่นอน — ชั้นสำรองตอนอ่านไฟล์ controller ไม่ได้
# (ไฟล์หาย · สิทธิ์ไม่ถึง · โมเดลที่ไม่ได้ deploy ผ่าน LMDS) · ไม่ใช่การจูนของใคร
_ROUTINE_FLAGS = frozenset({
    "--host", "--port", "--model", "--model-path", "--served-model-name", "--revision",
    "--tokenizer", "--trust-remote-code", "--max-model-len", "--context", "--ctx-size",
    "--gpu-memory-utilization", "--max-num-seqs", "--parallel", "--mem-fraction-static",
    "--enable-auto-tool-choice", "--tool-call-parser", "--reasoning-parser",
    "--name", "--backend", "--no-update-check", "--max-tokens",
})


def controller_flags(controller: str) -> set[str]:
    """ธงที่ตัว controller ใส่ให้เองทุกครั้งที่ start — อ่านจากสคริปต์ตรง ๆ

    `bundle.args` (extra_args) เป็นแค่ **ชั้นบนสุด** ที่ผู้ใช้เติม · ธงส่วนใหญ่ถูกฝังไว้ใน
    สคริปต์ตั้งแต่ตอน generate และสร้างใหม่ทุกครั้งที่ start — ไม่ได้หายไปไหน
    """
    if not controller:
        return set()
    try:
        text = Path(controller).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set()
    return {m.group(0) for m in re.finditer(r"--[a-z0-9][a-z0-9-]*", text)}


def drift_between(saved_args: str, live_args: str,
                  controller: str = "", known: set[str] | None = None) -> list[str]:
    """ธงที่รันอยู่จริงแต่ไม่มีใครบันทึกไว้ — จะหายตอน restart ครั้งหน้า

    ต้องเทียบกับ **ทั้งสองชั้น**: extra_args ที่ผู้ใช้เติม *และ* ธงที่ฝังอยู่ใน controller
    เอง · ตรวจบนฟลีตจริง 2026-12-30 แล้วพบว่าเทียบชั้นเดียวคือการร้องหมาป่า — ธงอย่าง
    `--kv-cache-dtype` (dgx-spark03) และ `--runner` / `--convert` (embedding/reranker
    ของ dgx-spark04) อยู่ใน controller ครบ ไม่เคยเสี่ยงหายเลย
    """
    def flags(text: str) -> set[str]:
        try:
            tokens = shlex.split(text or "")
        except ValueError:
            tokens = (text or "").split()
        return {t.split("=", 1)[0] for t in tokens if t.startswith("--")}

    recorded = (flags(saved_args) | _ROUTINE_FLAGS | (known or set())
                | controller_flags(controller))
    return sorted(flags(live_args) - recorded)


def knobs_for(engine: str) -> tuple[Knob, ...]:
    return _CATALOG.get((engine or "").strip().lower(), ())


def duplicate_flags(args: str, *, overrides: str = "") -> list[str]:
    """ธงที่ถูกใส่ซ้ำใน argv เดียวกัน — ตัวหลังทับตัวหน้าเงียบ ๆ

    `overrides` คือ extra_args: ธงที่ซ้ำเพราะ extra_args ต่อท้ายทับค่าของ controller
    **ไม่ใช่บั๊ก** แต่เป็นกลไกที่ `lmds set --extra-args` ออกแบบไว้แบบนั้น (ตรวจบน
    dgx-spark03 2026-12-30: controller ใส่ --kv-cache-memory 5368709120 แล้ว bundle.args
    ต่อท้าย 8053063680 — ตัวหลังชนะตามเจตนา) · จึงไม่ฟ้องธงที่อยู่ใน overrides
    """
    try:
        tokens = shlex.split(args or "")
    except ValueError:
        tokens = (args or "").split()
    seen: dict[str, int] = {}
    for token in tokens:
        if token.startswith("--"):
            name = token.split("=", 1)[0]
            seen[name] = seen.get(name, 0) + 1
    try:
        skip = {t.split("=", 1)[0] for t in shlex.split(overrides or "") if t.startswith("--")}
    except ValueError:
        skip = set()
    return sorted(name for name, count in seen.items() if count > 1 and name not in skip)


def _present(probe: str, haystack: str) -> bool:
    """ธง/ตัวแปรนี้ถูกตั้งไว้แล้วหรือยัง — เทียบทั้งคำ ไม่ใช่ substring

    `--kv-cache` ต้องไม่ไปตรงกับ `--kv-cache-memory` · `TF_ROCE` ต้องไม่ตรงกับ
    `TF_ROCE_MAX_KB` ซึ่งเป็นคนละ knob
    """
    if not probe:
        return False
    return re.search(rf"(?:^|\s){re.escape(probe)}(?:[\s=]|$)", haystack or "") is not None


def is_pooling_model(args: str) -> bool:
    """โมเดล embedding/reranker — ไม่ decode ทีละโทเคน จึงไม่มี prefix cache หรือ speculative

    vLLM บอกผ่าน `--runner pooling` หรือ `--convert embed|classify`
    เคสจริง dgx-spark04 2026-12-30: เมนูเสนอ MTP speculative ให้ qwen3-embedding-8b กับ
    qwen3-reranker-4b ซึ่งใส่ไปแล้ว start ไม่ขึ้นเลย — ข้อผิดที่เจอตอนเอาไปลองกับของจริง
    """
    text = (args or "").lower()
    return ("--runner pooling" in text or "--convert embed" in text
            or "--convert classify" in text)


def optimize_plan(engine: str, *, current_args: str = "", current_env: str = "",
                  model_id: str = "", node_count: int = 1,
                  has_draft_model: bool = False, running_args: str = "",
                  controller: str = "") -> dict:
    """→ {"apply", "already", "skip", "profiles", "warnings"}

    `apply` คือ knob ที่ยังไม่มีและใส่ได้ · `already` คือที่ตั้งไว้แล้ว (ต้องแสดงด้วย ไม่งั้น
    ผู้ใช้ไม่รู้ว่าอะไรเปิดอยู่) · `skip` คือที่ไม่เหมาะกับเครื่อง/โมเดลนี้ พร้อมเหตุผล ·
    `profiles` คือชุดจูนยกชุดสำหรับ engine ที่จูนเป็นชุด (TensorFold)
    """
    # ของที่รันอยู่จริงนับว่า "มีแล้ว" ด้วย — ไม่งั้นเมนูจะเสนอสิ่งที่เปิดอยู่ตรงหน้า
    haystack = f"{current_args or ''} {current_env or ''} {running_args or ''}"
    pooling = is_pooling_model(f"{current_args or ''} {running_args or ''}")
    apply_now: list[dict] = []
    already: list[dict] = []
    skipped: list[dict] = []
    defaults: list[dict] = []

    for knob in knobs_for(engine):
        item = {
            "key": knob.key, "title": knob.title, "flag": knob.flag, "env": knob.env,
            "why": knob.why, "cost": knob.cost, "proven_on": knob.proven_on,
            "risk": knob.risk,
        }
        if any(_present(probe, haystack) for probe in knob.probes):
            already.append(item)
            continue
        if knob.default_on:
            defaults.append({**item, "note": knob.default_on})
            continue
        if knob.decode_only and pooling:
            skipped.append({**item, "reason": "เป็นโมเดล embedding/reranker — ไม่ได้ generate "
                                              "ทีละโทเคน knob นี้จึงไม่มีความหมาย"})
            continue
        if knob.needs_multi_node and node_count < 2:
            skipped.append({**item, "reason": "โมเดลนี้รันเครื่องเดียว — knob นี้มีไว้ให้โมเดลที่กระจายหลายเครื่อง"})
            continue
        if knob.needs_draft_model and not has_draft_model:
            skipped.append({**item, "reason": "ยังไม่มี draft model บนเครื่องนี้ — ใส่ไปแล้ว start ไม่ขึ้น"})
            continue
        apply_now.append(item)

    profiles = []
    for prof in profiles_for(engine, model_id):
        # บอกว่าชุดนี้ "ตรงกับที่ตั้งอยู่แล้วกี่ตัว" — ไม่ใช่แค่มี/ไม่มี เพราะชุดมี 20 ตัว
        keys = [piece.split("=", 1)[0] for piece in prof.env.split() if "=" in piece]
        have = sum(1 for k in keys if _present(k, haystack))
        profiles.append({
            "key": prof.key, "title": prof.title, "model_hint": prof.model_hint,
            "argv": prof.argv, "env": prof.env, "proven_on": prof.proven_on,
            "notes": list(prof.notes), "env_total": len(keys), "env_present": have,
            "fits_model": bool(model_id) and prof.model_hint in model_id.lower(),
        })

    warnings = [
        f"ธง {name} ถูกใส่ซ้ำ — ตัวหลังทับตัวหน้าเงียบ ๆ ตรวจว่าตั้งใจหรือเปล่า"
        for name in sorted(set(duplicate_flags(current_args))
                           | set(duplicate_flags(running_args, overrides=current_args)))
    ]
    drift = drift_between(current_args, running_args, controller) if running_args else []
    if drift:
        warnings.append(
            "กำลังรันด้วย " + " ".join(drift) + " แต่ bundle ไม่ได้บันทึกไว้ — "
            "การจูนนี้จะหายตอน start ครั้งหน้า · บันทึกด้วย lmds set <slug> --extra-args")
    if not knobs_for(engine) and not profiles:
        warnings.append(
            f"ยังไม่มีสูตรจูนของ engine '{engine}' — ตารางนี้เก็บเฉพาะค่าที่รันผ่านจริงบนฟลีตนี้ "
            "ไม่ได้คัดมาจากเอกสาร")
    return {"apply": apply_now, "already": already, "skip": skipped,
            "defaults": defaults, "profiles": profiles,
            "warnings": warnings, "drift": drift}


def extra_args_after(current_args: str, keys: list[str], engine: str) -> str:
    """argv ใหม่หลังเติม knob ที่เลือก — ต่อท้ายเสมอ ไม่เขียนทับของเดิม

    SKILL.md ของทีมเตือนไว้: ของเดิมมักมี `--kv-cache-memory` ฯลฯ อยู่แล้ว เขียนทับ
    ทั้งก้อนคือวิธีลบการจูนของคนอื่นทิ้งโดยไม่ตั้งใจ
    """
    chosen = {k: n for k, n in ((knob.key, knob) for knob in knobs_for(engine)) if k in set(keys)}
    pieces = [(current_args or "").strip()]
    for key in keys:                       # เรียงตามที่ผู้ใช้เลือก ไม่ใช่ตามตาราง
        knob = chosen.get(key)
        if knob is not None and knob.flag and not any(
                _present(p, " ".join(pieces)) for p in knob.probes):
            pieces.append(knob.flag)
    return " ".join(p for p in pieces if p).strip()


def engine_env_after(current_env: str, keys: list[str], engine: str) -> str:
    """engine_env ใหม่หลังเติม knob ที่เป็น env — ต่อท้าย ไม่ทับของเดิม"""
    chosen = {knob.key: knob for knob in knobs_for(engine)}
    pieces = [(current_env or "").strip()]
    for key in keys:
        knob = chosen.get(key)
        if knob is not None and knob.env and not any(
                _present(p, " ".join(pieces)) for p in knob.probes):
            pieces.append(knob.env)
    return " ".join(p for p in pieces if p).strip()
