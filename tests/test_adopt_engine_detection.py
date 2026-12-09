"""adopt ต้องรู้จักเครื่องยนต์จากคำสั่งที่รันจริง ไม่ใช่เดาจากชื่อ image คำเดียว

เคสจริง 2026-09-01: MiniMax M3 รันบน image `scitrera/dgx-spark-sglang-mm:v0` ด้วยคำสั่ง
`python3 -m sglang.launch_server --model-path … --context-length 524288` · หน้าเว็บขึ้น

    minimax-m3-sglang   unknown      :8000   running

ไม่มีทั้งชื่อเครื่องยนต์ ไม่มี context ไม่มีป้ายความสามารถ ต่างจาก bundle อื่นที่ขึ้นครบ
เพราะ adopt เขียน engine ด้วย `"vllm" if "vllm" in image else "unknown"` และอ่าน
context จาก env อย่างเดียว ทั้งที่ SGLang ส่งมาทาง argv

ยังมีอีกจุด: ชื่อรุ่นขึ้นว่า "sglang.launch_server" เพราะตัวอ่านเจอ `-m` ก่อน
`--model-path` — `-m` ของ python คือชื่อโมดูล ไม่ใช่โมเดล
"""

import json
from unittest.mock import patch

import importlib

# ต้องดึงผ่าน import_module — `from lmds.fleet import adopt` คืน **ฟังก์ชัน** ไม่ใช่โมดูล
# ด้วยเหตุผลเดียวกับที่อธิบายไว้ข้างล่าง (แพ็กเกจผูกชื่อทับ) · import_module อ่านจาก
# sys.modules จึงได้ตัวโมดูลจริงเสมอ
adopt_mod = importlib.import_module("lmds.fleet.adopt")

from lmds.fleet.adopt import inspect_container


def _adopted(image: str, args: list[str], env=None, entrypoint=None):
    class R:
        returncode = 0
        stdout = json.dumps([{
            "Name": "/srv",
            "Args": args,
            "Config": {"Image": image, "Env": env or [],
                       "Entrypoint": entrypoint or ["python3"]},
            "HostConfig": {"Binds": [], "PortBindings": {}, "NetworkMode": "host",
                           "Runtime": "nvidia", "IpcMode": "host", "ShmSize": 0},
        }])
    # หมายเหตุ: patch ผ่าน `patch.object(adopt_mod.subprocess, ...)` ไม่ใช่สตริง
    # "lmds.fleet.adopt.subprocess.run"
    #
    # `lmds/fleet/__init__.py` ทำ `from .adopt import adopt` ซึ่งผูก *ฟังก์ชัน* ชื่อ adopt
    # ทับ attribute ของแพ็กเกจหลังระบบ import ตั้ง `lmds.fleet.adopt = <โมดูล>` ไว้แล้ว
    # ชื่อนั้นจึงชี้ไปที่ฟังก์ชันถาวร · mock ของ Python 3.10 หาเป้าหมายด้วยการไล่ getattr
    # จึงเจอฟังก์ชันแล้วตาย "No module named 'lmds.fleet.adopt.subprocess'"
    # ส่วน 3.11+ เปลี่ยนไปใช้ pkgutil.resolve_name (อ่านจาก sys.modules) จึงไม่เจอปัญหา
    # — เทสนี้เลยแดงเฉพาะ 3.10 บน CI มาตลอดโดยที่เครื่อง dev (3.12) เขียวเสมอ
    with patch.object(adopt_mod.subprocess, "run", return_value=R()):
        return inspect_container("srv")


SGLANG_ARGS = ["-m", "sglang.launch_server", "--model-path",
               "/cache/models--org--M3/snapshots/abc", "--tp", "2",
               "--context-length", "524288", "--served-model-name", "minimax-m3"]


def test_sglang_is_recognised_from_the_command_not_the_image_name():
    a = _adopted("scitrera/dgx-spark-sglang-mm:v0", SGLANG_ARGS)
    assert a.engine == "sglang", "ขึ้น unknown ทั้งที่คำสั่งเขียนว่า sglang.launch_server"


def test_sglang_context_comes_from_argv():
    """SGLang ส่ง --context-length ทาง argv — อ่านแต่ env จะได้ 0 แล้วหน้าเว็บว่างเปล่า"""
    assert _adopted("img:v0", SGLANG_ARGS).context == 524288


def test_python_dash_m_module_is_not_mistaken_for_the_model():
    a = _adopted("img:v0", SGLANG_ARGS)
    assert a.model != "sglang.launch_server"
    assert a.model.endswith("/snapshots/abc")


def test_vllm_and_llamacpp_still_detected():
    v = _adopted("nvcr.io/nvidia/vllm:26.08-py3",
                 ["serve", "org/m", "--max-model-len", "8192"], entrypoint=["vllm"])
    assert v.engine == "vllm" and v.context == 8192
    l = _adopted("local/llamacpp:1", ["-m", "/models/x.gguf", "-c", "4096"],
                 entrypoint=["/usr/bin/llama-server"])
    assert l.engine == "llamacpp" and l.context == 4096
    assert l.model == "/models/x.gguf", "llama.cpp ใช้ -m เป็นโมเดลจริง ต้องยังอ่านได้"


def test_an_engine_we_do_not_know_still_says_unknown():
    """เดาไม่ออกต้องบอกว่าไม่รู้ ไม่ใช่ทายมั่ว"""
    assert _adopted("acme/mystery:1", ["--serve"], entrypoint=["/app/run"]).engine == "unknown"


def test_capabilities_are_read_from_the_real_config_not_guessed(tmp_path):
    """หน้าเว็บติดป้าย vision/MoE จาก profile["features"] — adopt ไม่เคยเขียนคีย์นี้

    bundle ที่ adopt มาจึงโล่งทั้งแถว ทั้งที่ config.json อยู่บนดิสก์ให้อ่านอยู่แล้ว
    path ที่ adopt เห็นเป็นของฝั่งคอนเทนเนอร์ ต้องแปลงกลับด้วย -v ที่มันถูกรันมา
    """
    import json as _json

    from lmds.fleet.adopt import Adopted, _features_from_model

    snap = tmp_path / "hf" / "models--org--m" / "snapshots" / "abc"
    snap.mkdir(parents=True)
    (snap / "config.json").write_text(_json.dumps({
        "architectures": ["MiniMaxM3SparseForConditionalGeneration"],
        "text_config": {"num_local_experts": 64, "num_experts_per_tok": 8},
        "vision_config": {"model_type": "minimax_vit"},
    }), encoding="utf-8")

    a = Adopted(container="c", image="i",
                args=["-m", "sglang.launch_server", "--model-path",
                      "/cache/models--org--m/snapshots/abc"],
                binds=[f"{tmp_path / 'hf'}:/cache"])
    f = _features_from_model(a)
    assert f["moe"] == {"experts": 64, "experts_active": 8}
    # modalities ต้องมาด้วย — feature_summary/การ์ดอ่านคีย์นี้ ไม่ใช่ projector (gemma-4-31B-it adopt ขึ้น text ล้วน · audit 2026-09-08)
    assert f["multimodal"] == {"projector": True, "modalities": ["image", "text"]}


def test_a_model_path_we_cannot_reach_is_left_empty(tmp_path):
    """แปลง path ไม่ได้ก็ต้องเงียบ ไม่ใช่เดาป้ายมั่วหรือระเบิด"""
    from lmds.fleet.adopt import Adopted, _features_from_model
    a = Adopted(container="c", image="i", args=["--model-path", "/nowhere/x"], binds=[])
    assert _features_from_model(a) == {}


# ── TensorFold ────────────────────────────────────────────────────────────────
#
# เจอจริง 2026-12-09: TensorFold รันอยู่ 5 เครื่อง (FT01 · FT02 · FT03 · dgx-veerasiam ·
# dgx-spark01) แล้วหน้าเว็บขึ้น engine "unknown" กับ context 0 ทั้งหมด — อาการเดียวกับ
# เคส SGLang ข้างบนเป๊ะ ต่างแค่ตารางจับคำยังไม่มีคำนี้ และ context อยู่ที่ธง `--context`
# ซึ่งไม่อยู่ในรายการที่อ่าน
#
# คำสั่งจริงบนเครื่อง (ตัดให้สั้น):
#   /usr/local/bin/tensorfold-native serve /model --name GLM-5.3-Flash-EXL3 \
#     --host 0.0.0.0 --port 8888 --context 1048576 --parallel 8 --kv-cache fp8
TF_ARGS = ["serve", "/model", "--name", "GLM-5.3-Flash-EXL3", "--host", "0.0.0.0",
           "--port", "8888", "--context", "1048576", "--parallel", "8",
           "--max-tokens", "32768", "--kv-cache", "fp8"]


def test_tensorfold_is_recognised_from_the_binary_name():
    a = _adopted("tensorfold-glm53-spark:748a4e4e3e89", TF_ARGS,
                 entrypoint=["/usr/local/bin/tensorfold-native"])
    assert a.engine == "tensorfold", "ขึ้น unknown ทั้งที่ binary ชื่อ tensorfold-native"


def test_tensorfold_is_recognised_from_the_image_name_alone():
    """บางเครื่องเรียกผ่าน nvidia_entrypoint.sh — ชื่อ binary ไม่ได้อยู่ต้น argv"""
    a = _adopted("tensorfold:source-imagelibs", TF_ARGS,
                 entrypoint=["/opt/nvidia/nvidia_entrypoint.sh"])
    assert a.engine == "tensorfold"


def test_the_one_million_context_is_read_not_left_at_zero():
    a = _adopted("tensorfold:source-imagelibs", TF_ARGS,
                 entrypoint=["/usr/local/bin/tensorfold-native"])
    assert a.context == 1048576, "context 0 ทำให้ fit/plan คิดขนาดผิดทั้งหมด"


def test_context_flag_does_not_collide_with_context_length():
    """`--context` กับ `--context-length` ต้องแยกกัน — `_argv_value` เทียบ token ตรงตัว

    ถ้าวันหนึ่งมีใครเปลี่ยนไปเทียบแบบ prefix เทสนี้จะจับได้ทันที
    """
    sg = _adopted("org/sglang:v1",
                  ["-m", "sglang.launch_server", "--context-length", "524288"])
    assert sg.engine == "sglang" and sg.context == 524288


def test_other_engines_are_untouched():
    """เพิ่มคำใหม่ต้องไม่ไปแย่งของเดิม — tensorfold ไม่มีสตริงของ engine ไหนอยู่ข้างใน"""
    assert _adopted("vllm/vllm-openai:v1", ["--max-model-len", "8192"]).engine == "vllm"
    assert _adopted("org/llama.cpp:b1", ["--ctx-size", "4096"]).engine == "llamacpp"
    assert _adopted("acme/mystery:1", ["--serve"], entrypoint=["/app/run"]).engine == "unknown"


def test_a_model_named_tensorfold_does_not_make_the_engine_tensorfold():
    """ชื่อ repo HF ที่มีคำว่า TensorFold = "ควอนไทส์มาสำหรับ TF" ไม่ใช่ตัวเสิร์ฟ

    เจอจริงบน FT01 2026-12-09: bundle รัน image `ghcr.io/miaai-lab/…:exl3-instanttensor`
    และอ้างโมเดล `Mia-AiLab/GLM-5.3-Flash-EXL3-4bpw-TensorFold` · ถ้าจับคำลอย ๆ จะติดป้าย
    engine=tensorfold ทั้งที่ไม่ใช่ — กับดักเดียวกับ sglang/vllm ที่โค้ดนี้ระวังไว้แล้ว
    """
    a = _adopted("ghcr.io/miaai-lab/glm-5.3-flash-2x-dgx-sparks:exl3-instanttensor",
                 ["--model", "/hub/models--Mia-AiLab--GLM-5.3-Flash-EXL3-4bpw-TensorFold/x"],
                 entrypoint=["/opt/start.sh"])
    assert a.engine == "unknown", "ชื่อโมเดลไม่ควรตัดสินเครื่องยนต์"


def test_a_tensorfold_model_served_by_vllm_stays_vllm():
    a = _adopted("vllm/vllm-openai:v0.11.0",
                 ["--model", "/hub/models--Mia-AiLab--GLM-5.3-Flash-EXL3-4bpw-TensorFold/x"])
    assert a.engine == "vllm"


def test_the_binary_name_alone_is_enough_even_with_a_neutral_image():
    """เครื่องจริงบางตัวเรียกผ่าน entrypoint ของ nvidia — ชื่อ image อาจไม่บอกอะไร"""
    a = _adopted("nvcr.io/nvidia/cuda:12.6-runtime", TF_ARGS,
                 entrypoint=["/usr/local/bin/tensorfold-native"])
    assert a.engine == "tensorfold"
