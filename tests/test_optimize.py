"""เมนู Optimize — เสนอการจูนที่รันผ่านจริงบนฟลีตนี้

ค่าทุกตัวในเทสนี้เป็นของจริงที่เก็บจากเครื่อง 2026-12-30 ไม่ได้แต่งขึ้น
"""

from lmds.fleet.optimize import (
    duplicate_flags,
    extra_args_after,
    engine_env_after,
    knobs_for,
    optimize_plan,
    profiles_for,
)

# argv จริงของ dgx-spark04 (ตัวที่จูนครบที่สุดในฝั่ง vLLM)
SPARK04 = ("--max-model-len 262144 --gpu-memory-utilization 0.35 --max-num-seqs 4 "
           "--async-scheduling --enable-prefix-caching --load-format fastsafetensors "
           "--kv-cache-dtype fp8 --kv-cache-memory 16106127360 "
           "--attention-backend flashinfer --moe-backend marlin "
           "--max-num-batched-tokens 8192 "
           '--speculative-config {"method":"mtp","num_speculative_tokens":3}')
# argv จริงของ dgx-spark03 — vLLM บน GB10 เหมือนกันแต่จูนน้อยกว่า
SPARK03 = ("--max-model-len 262144 --gpu-memory-utilization 0.73 --max-num-seqs 3 "
           "--kv-cache-memory 5368709120 --kv-cache-dtype fp8 --kv-cache-memory 8053063680")


def test_a_fully_tuned_node_has_nothing_left_to_turn_on():
    plan = optimize_plan("vllm", current_args=SPARK04)
    assert plan["apply"] == [], f"ยังเสนออะไรอยู่: {[i['key'] for i in plan['apply']]}"
    assert {i["key"] for i in plan["already"]} == {
        "prefix_cache", "async_sched", "fp8_kv", "fast_load", "mtp_spec",
        "flashinfer_attn", "marlin_moe", "batched_tokens"}


def test_the_less_tuned_node_gets_exactly_what_it_is_missing():
    """เคสจริงที่ทำให้ต้องมีเมนูนี้ — สองเครื่องควรเหมือนกันแต่ไม่เหมือน"""
    plan = optimize_plan("vllm", current_args=SPARK03)
    assert {i["key"] for i in plan["apply"]} == {
        "async_sched", "fast_load", "mtp_spec",
        "flashinfer_attn", "marlin_moe", "batched_tokens"}
    assert [i["key"] for i in plan["already"]] == ["fp8_kv"]
    # prefix caching ไม่อยู่ใน apply เพราะ engine เปิดให้เองอยู่แล้ว
    assert [i["key"] for i in plan["defaults"]] == ["prefix_cache"]


def test_the_duplicate_kv_cache_memory_on_spark03_is_reported():
    """`--kv-cache-memory` ถูกใส่สองครั้งจริงบน dgx-spark03 — ตัวหลังทับตัวหน้าเงียบ ๆ"""
    assert duplicate_flags(SPARK03) == ["--kv-cache-memory"]
    assert any("--kv-cache-memory" in w for w in optimize_plan("vllm", current_args=SPARK03)["warnings"])


def test_a_clean_argv_raises_no_duplicate_warning():
    assert duplicate_flags(SPARK04) == []


def test_every_knob_says_what_it_costs_and_where_it_was_proven():
    """ห้ามมี knob ที่โฆษณาอย่างเดียว — ต้องบอกราคาและที่มาเสมอ"""
    for engine in ("vllm", "sglang"):
        for knob in knobs_for(engine):
            assert knob.why and knob.cost, f"{knob.key} ไม่ได้บอกราคา"
            assert knob.proven_on, f"{knob.key} ไม่ได้บอกว่าพิสูจน์ที่ไหน"


def test_speculative_is_not_offered_without_a_draft_model():
    """FT04 ใช้ draft model แยก — ไม่มีไฟล์แล้วใส่ธง = start ล้ม"""
    plan = optimize_plan("sglang", current_args="--mem-fraction-static 0.78",
                         has_draft_model=False)
    assert "dspark_spec" not in {i["key"] for i in plan["apply"]}
    assert "dspark_spec" in {i["key"] for i in plan["skip"]}

    plan = optimize_plan("sglang", current_args="--mem-fraction-static 0.78",
                         has_draft_model=True)
    assert "dspark_spec" in {i["key"] for i in plan["apply"]}


def test_sglang_on_ft04_already_has_its_whole_set():
    """argv จริงของ FT04"""
    ft04 = ("--mamba-ssm-dtype float16 --mem-fraction-static 0.78 "
            "--cuda-graph-max-bs-decode 4 --speculative-algorithm DSPARK "
            "--speculative-dspark-block-size 3 --enable-metrics --enable-cache-report")
    plan = optimize_plan("sglang", current_args=ft04, has_draft_model=True)
    assert plan["apply"] == []


# ───────────────────────────── โปรไฟล์ TensorFold ─────────────────────────────

def test_tensorfold_is_offered_as_whole_profiles_not_single_knobs():
    """ตัวแปร TF_FLASHNEXT_* จูนมาเป็นชุด — หยิบทีละตัวไม่มีความหมาย"""
    assert knobs_for("tensorfold") == ()
    plan = optimize_plan("tensorfold", current_args="--kv-cache fp8")
    assert plan["apply"] == [] and plan["skip"] == []
    assert {p["key"] for p in plan["profiles"]} == {
        "tf_flashnext_qwen4", "tf_flashnext_qwen38", "tf_glm53_2node"}


def test_the_profile_matching_the_model_family_comes_first():
    assert profiles_for("tensorfold", "GLM-5.3-Flash-EXL3")[0].key == "tf_glm53_2node"
    assert profiles_for("tensorfold", "Qwen4-35B-A3B-FP8")[0].key == "tf_flashnext_qwen4"


def test_a_profile_reports_how_much_of_it_is_already_set():
    """ชุดมียี่สิบกว่าตัว — บอกแค่ "มี/ไม่มี" ไม่พอ ต้องบอกว่าตรงกี่ตัว"""
    ft01_env = ("TF_GLM_DENSE_BITS=8 TF_GLM_HEAD_BITS=8 TF_GLM_L2PF=1 TF_GLM_ABSORB_MMA=1 "
                "TF_ROCE=1 TF_ROCE_MAX_KB=4096 NCCL_MIN_NCHANNELS=4")
    glm = next(p for p in optimize_plan("tensorfold", current_env=ft01_env)["profiles"]
               if p["key"] == "tf_glm53_2node")
    assert glm["env_present"] == 7 and glm["env_total"] == 14

    fresh = next(p for p in optimize_plan("tensorfold")["profiles"]
                 if p["key"] == "tf_glm53_2node")
    assert fresh["env_present"] == 0


def test_tf_roce_does_not_count_as_tf_roce_max_kb():
    """เทียบทั้งคำ — `TF_ROCE` กับ `TF_ROCE_MAX_KB` เป็นคนละตัว"""
    only_max = next(p for p in optimize_plan("tensorfold", current_env="TF_ROCE_MAX_KB=4096")["profiles"]
                    if p["key"] == "tf_glm53_2node")
    assert only_max["env_present"] == 1


def test_every_profile_warns_about_what_cannot_be_copied():
    """ค่าที่ขึ้นกับเครื่อง (NCCL_COMM_ID, ชื่อการ์ด, path ของ drafter) ต้องไม่อยู่ในชุด"""
    for prof in profiles_for("tensorfold"):
        assert prof.notes, f"{prof.key} ไม่ได้เตือนอะไรเลย"
        assert "NCCL_COMM_ID" not in prof.env, f"{prof.key} ใส่ค่าที่คัดลอกข้ามเครื่องไม่ได้"
        assert "NCCL_SOCKET_IFNAME" not in prof.env
        assert "--drafter " not in prof.argv


# ─────────────────────────── เขียนค่ากลับโดยไม่ทับของเดิม ───────────────────────

def test_adding_a_knob_keeps_everything_that_was_there():
    out = extra_args_after(SPARK03, ["prefix_cache", "async_sched"], "vllm")
    assert out.startswith(SPARK03)
    assert "--enable-prefix-caching" in out and "--async-scheduling" in out
    assert out.count("--kv-cache-dtype") == 1, "ของเดิมหาย"


def test_a_knob_already_present_is_not_added_twice():
    out = extra_args_after(SPARK04, ["prefix_cache"], "vllm")
    assert out.count("--enable-prefix-caching") == 1


def test_env_of_an_engine_without_env_knobs_is_left_alone():
    """TensorFold ไม่มี knob เดี่ยวแล้ว (เป็นโปรไฟล์) — ต้องคืนของเดิมเป๊ะ ไม่ใช่ล้างทิ้ง

    เทสนี้มีไว้กันการ regress แบบเงียบ: ถ้าใครเผลอทำให้ฟังก์ชันคืนค่าว่าง
    engine_env ของ bundle ที่จูนไว้ยี่สิบกว่าตัวจะหายทั้งก้อน
    """
    ft01 = "TF_GLM_DENSE_BITS=8 TF_GLM_L2PF=1 TF_ROCE=1"
    assert engine_env_after(ft01, ["tf_glm53_2node"], "tensorfold") == ft01
    assert engine_env_after(ft01, [], "vllm") == ft01


def test_empty_input_produces_just_the_new_flags():
    assert extra_args_after("", ["async_sched"], "vllm") == "--async-scheduling"
    assert extra_args_after("   ", [], "vllm") == ""


def test_an_unknown_engine_says_so_instead_of_pretending():
    plan = optimize_plan("ollama")
    assert plan["apply"] == [] and plan["profiles"] == []
    assert any("ollama" in w for w in plan["warnings"])


# ──────────────── บันทึกไว้ vs รันอยู่จริง (เคส dgx-spark03) ─────────────────

from lmds.fleet.optimize import drift_between  # noqa: E402

# argv ที่ dgx-spark03 **รันอยู่จริง** — มี fp8 KV แต่ bundle ไม่ได้บันทึกไว้
SPARK03_LIVE = ("--revision ff433f54 --served-model-name nemotron --max-model-len 262144 "
                "--gpu-memory-utilization 0.73 --max-num-seqs 3 --host 0.0.0.0 --port 8000 "
                "--kv-cache-memory 5368709120 --kv-cache-dtype fp8 --kv-cache-memory 8053063680 "
                "--enable-auto-tool-choice --tool-call-parser hermes")


def test_flags_the_controller_itself_emits_are_not_called_drift(tmp_path):
    """เคสจริง dgx-spark03 2026-12-30 — `--kv-cache-dtype` อยู่ใน controller ไม่เคยเสี่ยงหาย

    เทียบกับ extra_args ชั้นเดียวคือการร้องหมาป่า: extra_args เป็นแค่ชั้นบนสุดที่ผู้ใช้เติม
    ธงส่วนใหญ่ถูกฝังในสคริปต์ตั้งแต่ตอน generate และสร้างใหม่ทุกครั้งที่ start
    """
    ctl = tmp_path / "single.sh"
    ctl.write_text('ARGS="--kv-cache-dtype fp8 --kv-cache-memory 5368709120"\n')
    assert drift_between("--kv-cache-memory 8053063680", SPARK03_LIVE, str(ctl)) == []

    # ไม่มี controller ให้ดู = เทียบได้แค่ชั้นเดียว ต้องยังฟ้องอยู่
    assert "--kv-cache-dtype" in drift_between("", SPARK03_LIVE)


def test_a_flag_nobody_recorded_is_still_reported(tmp_path):
    """ของที่ควรฟ้องจริง ๆ ต้องไม่หายไปพร้อมกับการแก้ false positive"""
    ctl = tmp_path / "single.sh"
    ctl.write_text('ARGS="--kv-cache-memory 5368709120"\n')
    live = SPARK03_LIVE + " --enable-prefix-caching"
    assert drift_between("", live, str(ctl)) == ["--enable-prefix-caching", "--kv-cache-dtype"]


def test_a_missing_controller_file_does_not_raise(tmp_path):
    assert drift_between("", SPARK03_LIVE, str(tmp_path / "ไม่มีจริง.sh"))


def test_extra_args_overriding_the_controller_is_not_called_a_duplicate():
    """กลไกที่ออกแบบไว้: controller ใส่ค่าของมัน แล้ว bundle.args ต่อท้ายทับ ตัวหลังชนะ

    ตรวจบน dgx-spark03 จริง: controller มี --kv-cache-memory 5368709120 · bundle.args มี
    8053063680 · argv ที่รันจึงมีสองครั้งโดยตั้งใจ ไม่ใช่ความผิดพลาดที่ต้องเตือน
    """
    assert duplicate_flags(SPARK03_LIVE) == ["--kv-cache-memory"]
    assert duplicate_flags(SPARK03_LIVE, overrides="--kv-cache-memory 8053063680") == []
    plan = optimize_plan("vllm", current_args="--kv-cache-memory 8053063680",
                         running_args=SPARK03_LIVE)
    assert not any("ซ้ำ" in w for w in plan["warnings"]), plan["warnings"]


def test_a_real_duplicate_inside_one_layer_is_still_reported():
    """ซ้ำกันเองในชั้นเดียวกัน = ของจริงที่ต้องเตือน"""
    assert duplicate_flags("--max-num-seqs 3 --max-num-seqs 8") == ["--max-num-seqs"]


def test_what_is_running_counts_as_already_on():
    """ห้ามเสนอสิ่งที่เปิดอยู่ตรงหน้า แม้ bundle จะไม่ได้บันทึกไว้"""
    plan = optimize_plan("vllm", current_args="", running_args=SPARK03_LIVE)
    assert "fp8_kv" in {i["key"] for i in plan["already"]}
    assert "fp8_kv" not in {i["key"] for i in plan["apply"]}


def test_no_running_argv_means_no_drift_claim():
    """โมเดลที่ไม่ได้รันอยู่ — ห้ามเดาว่า drift"""
    plan = optimize_plan("vllm", current_args=SPARK04, running_args="")
    assert plan["drift"] == []
    assert not any("จะหายตอน start" in w for w in plan["warnings"])


# ──────────── embedding / reranker ไม่ใช่โมเดลที่ generate (เคส dgx-spark04) ────────────

from lmds.fleet.optimize import is_pooling_model  # noqa: E402

# argv จริงของ qwen3-reranker-4b บน dgx-spark04
RERANKER_LIVE = ("--served-model-name qwen3-reranker-4b --runner pooling --convert classify "
                 "--hf-overrides {} --chat-template /x.jinja --host 0.0.0.0 --port 8011")


def test_a_pooling_model_is_recognised():
    assert is_pooling_model(RERANKER_LIVE)
    assert is_pooling_model("--runner pooling")
    assert is_pooling_model("--convert embed")
    assert not is_pooling_model(SPARK04)


def test_decode_knobs_are_not_offered_to_an_embedding_model():
    """ใส่ MTP speculative ให้โมเดล embedding = start ไม่ขึ้น

    ข้อผิดที่เจอตอนเอา `lmds optimize` ไปลองกับ bundle จริงบน dgx-spark04 2026-12-30
    """
    plan = optimize_plan("vllm", current_args="", running_args=RERANKER_LIVE)
    offered = {i["key"] for i in plan["apply"]}
    assert "mtp_spec" not in offered, "เสนอ speculative ให้โมเดลที่ไม่ generate"
    assert "prefix_cache" not in offered
    assert "fp8_kv" not in offered
    reasons = {i["key"]: i["reason"] for i in plan["skip"]}
    assert "embedding/reranker" in reasons["mtp_spec"]


def test_a_pooling_model_still_gets_the_knobs_that_apply():
    """`--load-format fastsafetensors` ช่วยตอนโหลด weight — ไม่เกี่ยวกับ decode"""
    plan = optimize_plan("vllm", current_args="", running_args=RERANKER_LIVE)
    assert "fast_load" in {i["key"] for i in plan["apply"]}


def test_a_generative_model_is_unaffected_by_the_pooling_guard():
    """โมเดลที่ generate ต้องยังได้ knob ของการ decode ครบ — ยกเว้นที่ engine เปิดให้เอง"""
    plan = optimize_plan("vllm", current_args=SPARK03)
    offered = {i["key"] for i in plan["apply"]}
    assert {"async_sched", "mtp_spec", "flashinfer_attn"} <= offered
    assert plan["skip"] == [], "ไม่ควรมีอะไรถูกข้ามสำหรับโมเดลที่ generate"


# ─────────── knob ที่ engine เปิดให้เองอยู่แล้ว (เคส dgx-spark03) ───────────

def test_prefix_caching_is_never_offered_because_vllm_v1_enables_it():
    """เคสจริง 2026-12-30: dgx-spark03 ไม่ได้ส่ง --enable-prefix-caching แต่ engine
    รายงาน enable_prefix_caching=True · เสนอธงนี้คือเสนอของที่เปิดอยู่ตรงหน้า
    """
    plan = optimize_plan("vllm", current_args="")
    assert "prefix_cache" not in {i["key"] for i in plan["apply"]}
    d = {i["key"]: i for i in plan["defaults"]}
    assert "prefix_cache" in d
    assert "ค่าเริ่มต้น" in d["prefix_cache"]["note"]
    assert "--no-enable-prefix-caching" in d["prefix_cache"]["note"]


def test_the_knobs_harvested_from_the_effective_config_are_offered():
    """flashinfer · marlin · max-num-batched-tokens — เก็บตกมาจาก non-default args ของ vLLM เอง"""
    plan = optimize_plan("vllm", current_args="")
    offered = {i["key"] for i in plan["apply"]}
    assert {"flashinfer_attn", "marlin_moe", "batched_tokens"} <= offered


def test_a_knob_already_set_is_not_listed_as_a_default():
    """ถ้าผู้ใช้ส่งธงมาเอง ต้องขึ้น "เปิดอยู่แล้ว" ไม่ใช่ "ค่าเริ่มต้น" """
    plan = optimize_plan("vllm", current_args="--enable-prefix-caching")
    assert "prefix_cache" in {i["key"] for i in plan["already"]}
    assert "prefix_cache" not in {i["key"] for i in plan["defaults"]}
