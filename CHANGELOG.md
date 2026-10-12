# Changelog

รูปแบบตาม [Keep a Changelog](https://keepachangelog.com/) · เวอร์ชันตาม [SemVer](https://semver.org/) ·
เรียงใหม่ก่อนเก่า · **งานที่ยังไม่ปล่อยจะอยู่บนสุดของไฟล์นี้เสมอ**

## ยังไม่ปล่อย

### เพิ่ม

- **`/dashboard` — หน้า monitoring แบบ sparkDash (React+Vite) แยกจากคอนโซลหลัก** (2026-10-12 · sparkDash
  (MiaAI-Lab, Apache-2.0) มี UI ให้ดู health/usage/กราฟเทรนด์ ส่วน LMDS พอร์ตมาแค่ backend เมื่อวาน
  (`health.py`/`usage.py`/`prometheus.py`) แล้วไม่มีหน้าให้ดูเลยสักช่อง — เขียนหน้าใหม่ขึ้นเองตามแนว UX
  ของ sparkDash ไม่ได้ copy โค้ดมา)
  - **ทำไมแยกเป็นหน้าใหม่ ไม่รวมเข้า `/`**: `index.html` เดิมไม่ใช่แค่หน้าแสดงผล มี 41 action buttons
    และ ~201 ฟังก์ชันคุมฟลีต (start/stop, fix-docker, cluster pairing ฯลฯ) พร้อมเทสที่ยืนยันข้อความ/
    ฟังก์ชันเฉพาะในไฟล์นั้น — รวมเข้าหน้าเดียวจะต้องเขียน control logic ทั้งหมดใหม่เป็น React และรื้อเทสเดิม
    ใหญ่กว่า sparkDash เองทำเยอะ (sparkDash เป็น monitoring ล้วน ไม่มีปุ่มคุมเครื่อง) จึงทำเป็น `/dashboard`
    แยก คุยกับ `/api/health/fleet` · `/api/usage/fleet` · `/api/history/fleet` (endpoint ใหม่) ที่มี guard
    เดิมอยู่แล้ว ไม่แตะ `/` เลยนอกจากเพิ่มลิงก์เดียวที่หัวคอนโซล
  - **`src/lmds/web/history.py`** — time-series สั้น ๆ ของ GPU temp/power/util, RAM ว่าง, ดิสก์ว่าง, usage
    เก็บในหน่วยความจำ (ไม่มี TSDB ระยะยาว) สุ่มทุก 2 นาทีจากแคชของ refresher เดิม (ไม่ยิง SSH เพิ่ม) เก็บ
    48 ชม. ไม่มี rollup — รีสตาร์ต `lmds-web` แล้วประวัติหายไป (ยอมรับได้สำหรับ v1 ดูเหตุผลเต็มในไฟล์)
  - **`frontend/`** — ซอร์สของ React+Vite build output ที่ใช้จริงถูก commit เข้า
    `src/lmds/web/dashboard_static/` เพราะเครื่องที่ติดตั้งผ่าน pip/uv ไม่มี node/npm ให้ build เอง (ดู
    `frontend/README.md` สำหรับขั้นตอน build + เหตุผลทางเลือกอื่น ๆ ที่ตั้งใจเลือก เช่น hash routing,
    plain JS ไม่ใช่ TypeScript, ไม่มีไลบรารีชาร์ต)
  - `tests/test_dashboard_build_parses.py` — `node --check` บน build output ที่ commit ไว้ (แบบเดียวกับ
    `test_console_html_parses.py`) กัน build เก่า/parse ไม่ผ่านหลุดเข้า commit เงียบ ๆ
  - แก้ caching bug ที่เจอตอน verify: `StaticFiles` ปล่อยให้เบราว์เซอร์แคช `index.html` แบบ heuristic จน
    deploy ใหม่แล้วยังเห็นของเก่า (asset hash ไม่ตรงกับที่ index.html อ้างถึง) — เพิ่ม route เฉพาะให้
    `/dashboard/`, `/dashboard`, `/dashboard/index.html` ตั้ง `Cache-Control: no-store` แบบเดียวกับ `/`
    ส่วนไฟล์ใน `assets/` (ชื่อมี content hash จาก Vite) ยังปล่อยให้แคชได้ตามปกติ

- **`lmds web --enable` พิมพ์ Prometheus scrape config ให้พร้อมใช้** (2026-10-12) · มี token จริงใส่ให้แล้ว copy
  ไปวางได้เลย ไม่ต้องเขียน YAML เอง — scrape hub เครื่องเดียวได้ข้อมูลทั้งฟลีต (ดู `/metrics` ด้านบน) · bind ออก
  network ได้ IP จริงของเครื่อง (`primary_ip()`) · bind 127.0.0.1 (ค่าเริ่มต้น) ได้ `127.0.0.1` เพราะ Prometheus
  ต้องรันเครื่องเดียวกัน · `--no-auth` ไม่มี token ก็ไม่มีบรรทัด `params` ให้สับสน
- **`GET /api/usage` + `GET /api/usage/fleet` — token/request usage รวมทั้งฟลีต** (2026-10-12 · อีกไอเดียจาก
  sparkDash's token ledger — แต่ของจริงมีอยู่แล้ว: `inventory.request_usage()` แปะ `usage` (requests/prompt/
  generated tokens ใน 24 ชม.) ไว้ในทุก model dict อยู่แล้วทั้งเครื่องนี้และทุก node ผ่าน `lmds agent info` — งานนี้
  แค่รวมยอดจากของที่แคชไว้แล้ว ไม่ได้เก็บอะไรใหม่เลย ไม่ยิง SSH เพิ่ม)
  - `web/usage.py` — `fleet_usage()` รวมยอดทั้งฟลีตแยกฟิลด์ (โมเดลที่มีแต่ requests เพราะไม่มี `/metrics` ไม่ปนกับ
    ตัวที่มี token ครบ) · โมเดลที่ไม่ได้รัน (`usage: None`) ไม่ถูกรวมเป็นศูนย์ — แค่ไม่ถูกนับ
  - เพิ่ม `lmds_model_requests_24h` / `lmds_model_prompt_tokens_24h` / `lmds_model_generated_tokens_24h` ใน
    `GET /metrics` — เป็น gauge ของค่าหน้าต่าง 24 ชม. ไม่ใช่ counter สะสมตลอดชีพแบบ Prometheus ปกติ (แหล่งข้อมูล
    บางทาง เช่น docker-log ของ vLLM/SGLang คำนวณใหม่ทุกครั้ง ไม่ใช่เส้นปีนขึ้นตลอด)
- **Health findings + `GET /metrics` (Prometheus)** (2026-10-11 · แนวคิดจาก sparkDash ของ MiaAI-Lab, Apache-2.0 — ดูที่
  เครื่องมาก่อนว่าเก็บ telemetry อะไรอยู่แล้ว ไม่ได้ก๊อปโค้ดมา) · ทั้งคู่อ่านจากแคชของ refresher เดิม (`web/state.py`)
  ไม่ยิง SSH เพิ่มแม้ Prometheus จะ scrape ถี่แค่ไหน
  - `lmds.hardware.health.evaluate_host()` — ฟังก์ชัน pure เหนือ payload รูปเดียวกับ `host_payload()`: อุณหภูมิ GPU
    (เตือน 85°C · วิกฤต 90°C), RAM ว่าง (เตือน 2GB · วิกฤต 1GB), ดิสก์ว่าง (เตือน 20GB · วิกฤต 5GB) — ค่าเริ่มต้นแบบ
    อนุรักษ์นิยม **ยังไม่ผ่านการยืนยันกับฮาร์ดแวร์จริงสักเครื่อง** ต่างจากกฎใน `doctor/checks.py` ที่มาจาก failure ที่เจอจริง
    ทุกข้อ · None (การ์ด/เครื่องไม่รายงานค่า เช่น GB10 หลายฟิลด์) ถูกข้าม ไม่ใช่ตีความเป็นปกติหรือศูนย์
  - `GET /api/health` (เครื่องนี้) และ `GET /api/health/fleet` (เครื่องนี้ + ทุก node ที่ refresher สำรวจได้) — เครื่องที่
    ต่อไม่ได้ตอนนี้ไม่มี findings เพราะไม่มีข้อมูลให้ประเมิน ไม่ใช่เพราะมันปกติ (เห็น `error`/`stale` แทน)
  - `GET /metrics` — รูปแบบ text 0.0.4 มาตรฐาน node_exporter/DCGM-exporter: `lmds_up`, `lmds_gpu_temperature_celsius`,
    `lmds_gpu_power_watts`, `lmds_gpu_utilization_ratio`, `lmds_gpu_vram_{used,total}_bytes`,
    `lmds_host_{ram,disk}_*_bytes`, `lmds_model_{running,healthy}`, `lmds_health_finding` · ผ่าน `guarded` เหมือนทุก
    endpoint อื่น (Prometheus ส่ง token ทาง `?token=` หรือ header `x-lmds-token` ได้)
- **`lmds mcp` — MCP server แบบอ่านอย่างเดียว ให้ผู้ช่วย AI ถาม hub ผ่านเครื่องมือที่คืน JSON** (2026-10-09 · แนวคิดจาก
  `tools/strata_mcp.py` ของโปรเจกต์ Strata) · เจ้าของคุม LMDS ผ่านผู้ช่วยเขียนโค้ดซึ่งรัน `lmds …` แล้วแกะตารางของ rich ที่ถูกตัด
  ตามความกว้างจอ (โน้ตเก่า: "`lmds node list` ตัดชื่อจนอ่านไม่ออก อย่า parse") · `claude mcp add lmds -- lmds mcp` บน hub ·
  JSON-RPC 2.0 ทาง stdio ด้วย standard library ล้วน ไม่มี dependency ใหม่ · เอกสาร: `docs/MCP_SERVER.md`
  - เครื่องมือ 10 ตัว คืนก้อนเดียวกับ `--json` ของ CLI (ฟังก์ชันเดียวกัน): `lmds_version` · `lmds_nodes` · `lmds_models` ·
    `lmds_inspect` · `lmds_plan` (rule-based เสมอ) · `lmds_fit` (dry run เสมอ) · `lmds_fleet_check` · `lmds_watchdog_status` ·
    `lmds_logs` (≤ 500 บรรทัด) · `lmds_doctor` · ถามเครื่องอื่นผ่าน SSH ทางเดิม timeout เดิม · เครื่องที่ต่อไม่ได้ = error ของเครื่องนั้น
  - **อ่านอย่างเดียวเป็นโครงสร้าง**: ทะเบียนเครื่องมือผูกได้เฉพาะฟังก์ชันใน `reads.READ_ALLOWLIST` · process ถูกผนึกด้วย audit hook
    (`mcp/seal.py`) — เขียนไฟล์/ลบ/ย้ายไม่ได้ · spawn ได้เฉพาะคำสั่งอ่านตามรายการ (controller ของ bundle ไม่ถูกรันเลย) ·
    `ssh` ออกได้เฉพาะคำสั่งอ่านของ `lmds` ตามรายการตายตัว · เทสเรียกทุกเครื่องมือบนฟลีตจำลองแล้วเทียบทุกไฟล์ของ hub
  - **ทางเขียนที่ซ่อนในคำสั่ง "อ่าน" ซึ่งเจอระหว่างทำ** (CLI/หน้าเว็บยังทำเหมือนเดิม — เครื่องมือ MCP ไม่ทำ): `fleet.discover()`
    ลบทะเบียนที่ตายแล้ว · `agent info` เขียน `usage.samples` · `plan --no-llm` เขียน session log · `doctor` รัน container ถาม
    image แล้วจดผล · `fleet check --check` เขียนทะเบียนเครื่อง · `<controller> logs` ของ llama.cpp native ลบ `server.pid` ที่ค้าง
  - **`LMDS_READ_ONLY=1`** — `lmds` ทุกคำสั่งที่เห็นตัวแปรนี้ผนึก process ของตัวเองแบบเดียวกัน · hub ใช้กับคำสั่งที่ส่งไปเครื่องอื่นแทน
    เครื่องมือ MCP · เครื่องที่ `lmds` เก่ากว่ารุ่นนี้ไม่รู้จักตัวแปรและทำ bookkeeping ของ `agent info`/`logs` ตามเดิม (อัปเดตด้วย
    `lmds node install`)
  - argument จากผู้ช่วยถูกตรวจก่อนประกอบคำสั่ง (ชื่อเครื่องต้องอยู่ในทะเบียน · slug ตาม `shellsafe.BUNDLE_SLUG` ซึ่งย้ายมาจาก
    `web/api` ให้ใช้ร่วมกัน) · คำตอบผ่านตัวปิดความลับ (`secrets.redact` + ค่าที่ hub รู้ + ค่าที่ตามหลังชื่อลับใน log ของเครื่องอื่น)
  - **ยังไม่มีและรอการตัดสินใจ**: เครื่องมือที่เปลี่ยนสถานะ (ถ้าจะมี ต้องเป็น server คนละตัว มีการยืนยันของคน และลง `lmds audit`) ·
    transport แบบ HTTP/SSE · auth ของตัวเอง (ตอนนี้ = ใครรัน `lmds mcp` บน hub ได้) · `lmds scan` ยังไม่เป็นเครื่องมือ
- **`lmds doctor --json`** และ **`--no-probe`** — เดิม doctor มีแต่ตาราง · `--json` พิมพ์ก้อนเดียวกับ `GET /api/models/{slug}/doctor`
  (exit code ชุดเดิม) · `--no-probe` ไม่รัน container ชั่วคราวไปถาม image และไม่จดผลลงดิสก์ ข้อที่ข้ามอยู่ใน `skipped`

### แก้

- **`status` / `start` ที่ `--bind <IP>` ค้าง ~2 นาทีเมื่อ IP นั้นไม่ตอบ** (CI บน main แดง 5 commit ติด 2026-10-06 → 10-09) ·
  controller ของ vLLM / SGLang / llama.cpp ถามพอร์ตด้วย `/dev/tcp` ของ bash ซึ่งไม่มีเพดานเวลา — ที่อยู่ที่ทิ้ง SYN เงียบ ๆ
  (การ์ดที่สายหลุด · IP ที่ย้ายวง · runner ของ CI ที่อยู่ในวง 10.1.x.x) ค้างจน kernel เลิกลอง · ตอนนี้ถามผ่าน `timeout 3`
  (วัดบน hub: พอร์ตที่ฟังอยู่ตอบ 0 · พอร์ตปิดตอบ 1 ทันที · ที่อยู่ที่ไม่ตอบจบใน 3 วินาที จากเดิมค้างเกิน 20 วินาที)
- **controller ที่ adopt มารายงาน `api: ยังไม่ตอบ` กับ server ที่บังคับ API key ทั้งที่มันตอบอยู่** (AI-Local-ISIT 2026-10-10 ·
  adopt container ของ Strata ที่รันด้วย `-e API_KEY=…`) · `status` / `test-text` / `client-config` ถาม `/v1/models` เปล่า ๆ
  ได้ 401 ทุกครั้ง ทั้งที่ `start` ของไฟล์เดียวกันรู้จัก key ตัวนั้น — `test-text` ล้มกับ server ที่ดีอยู่ และ `client-config`
  ตกไปใช้ slug เป็นชื่อโมเดล · vLLM/SGLang ที่ตั้ง `--api-key` เป็นแบบเดียวกัน (llama.cpp ไม่เป็นเพราะเปิด `/v1/models` สาธารณะ)
  - ทุกคำถามที่สคริปต์ถาม server ของตัวเองแนบ key จาก `~/.lmds/keys/<slug>` (ทั้งทาง container และ native)
  - `status` แยก "ยังไม่ตอบ" ออกจาก "ตอบอยู่ แต่ไม่รับ key ที่ LMDS เก็บไว้ (HTTP 401)" — แก้กันคนละที่
  - **bundle ที่ adopt ไว้ก่อนหน้านี้ยังเป็นสคริปต์เดิม** — สั่ง `lmds adopt <container> --slug <ชื่อเดิม>` ซ้ำเพื่อสร้างใหม่ (ของที่รันอยู่ไม่ถูกแตะ)
- **`lmds watchdog status --json` พิมพ์ประโยคภาษาคนเมื่อไม่มีตัวไหนเปิด** — ผู้เรียกที่ parse JSON (hub ผ่าน SSH) พังบนเครื่องที่
  ปกติดีทุกอย่าง · ตอนนี้พิมพ์ `[]` (แบบไม่ใส่ `--json` ยังบอกเป็นภาษาคนเหมือนเดิม)
- **log ที่หน้าเว็บ/สคริปต์ขอผ่าน `fleet.logs_text` รับ stdin ต่อจากผู้เรียก** — ลูก (`docker logs`/controller) ที่อ่าน stdin กินข้อมูลของ
  ผู้เรียกได้ · ปิด stdin ของลูก · ไบต์ที่ถูกตัดกลางอักขระไม่ทำให้ทั้งคำขอล้ม (`errors=replace`)
- **ปุ่ม Update บนหน้าเว็บล้ม `There is no tracking information for the current branch`** (ลูกค้า 2026-10-09 · บางเครื่อง)
  ดึงโค้ดมาได้แล้วแต่ exit 1 · เครื่องที่ติดตั้งครั้งแรกจากโค้ดที่ hub ส่งมา (git bundle) ได้ branch `main` ที่ไม่มี upstream
  (`git checkout -B main HEAD`) แล้ว `git pull --ff-only` เปล่า ๆ ไม่รู้ว่าจะตาม branch ไหน — เครื่องที่ clone จาก GitHub ตรง ๆ ไม่เป็น
  - ปุ่ม Update และทาง GitHub ของ `lmds node install` ระบุ `origin` + branch เอง แล้วตั้ง upstream ให้เครื่องนั้น
  - สคริปต์ติดตั้งจาก bundle ตั้ง upstream ตั้งแต่สร้าง checkout และซ่อมเครื่องเดิมทุกครั้งที่ hub อัปเดตให้
  - checkout ที่อยู่ detached HEAD (ปักหมุดเวอร์ชัน) ได้ข้อความบอกสาเหตุและทางออก แทน `You are not currently on a branch` · ไม่ถูกย้ายให้เอง
  - **เครื่องที่ค้างอยู่รุ่นเก่าปลดเองไม่ได้จากหน้าเว็บ** — ครั้งเดียวบนเครื่องนั้น: `git branch --set-upstream-to=origin/main main`
    ใน `~/AutoDeployDGXProject` แล้วกด Update อีกครั้ง (ตาราง "ปัญหาตอนติดตั้ง / อัปเดต" ใน `docs/INSTALL.md`)
- **`lmds adopt` ทิ้งของที่ container ถูกสั่งรันมาไปเงียบ ๆ** (audit 2026-10-06 · ฟลีต TKC มี container
  ของลูกค้าที่ adopt ไว้ 3 ตัว) · controller ที่ adopt เขียน `stop` ด้วย `docker rm -f` แล้ว `start` ด้วย
  `docker run` ที่ประกอบใหม่ — อะไรที่ไม่ได้ยกมาจึงหายในวันแรกที่มีคนกด restart · หลักใหม่:
  **คำสั่งที่สร้างต้องเท่ากับของเดิม หรือ adopt ต้องบอกว่าตรงไหนไม่เท่า** (เทส: `tests/test_adopt_*.py` ชุดใหม่
  รันสคริปต์จริงใต้ bash แล้วอ่าน argv ที่ docker ได้รับ)
  - ยกมาครบ: `HostConfig.Mounts` (`--mount` · volume แบบ long syntax ของ compose) · GPU ที่เจาะจง
    (`--gpus device=1` เคยกลายเป็น `all`) · `--runtime` · `--ulimit` `--cap-add/--cap-drop` `--device`
    `--user` `--workdir` `--add-host` `--memory*` `--cpus/--cpuset-*` `--security-opt` `--tmpfs` `--group-add`
    `--sysctl` `--pid/--uts/--userns` `--privileged` `--read-only` `--init` `--log-driver/--log-opt` label ·
    alias/IP บน network · restart policy เดิม (เคยถูกบังคับเป็น `unless-stopped`) · host binding ทุกตัวและ `/udp`
  - **env**: เลิกเดาจาก prefix ของชื่อ — ถาม image (`docker image inspect`) แล้วเอา env ของ container
    ลบด้วยของ image · `NVIDIA_VISIBLE_DEVICES` `OMP_NUM_THREADS` `PYTORCH_CUDA_ALLOC_CONF` `HTTPS_PROXY`
    `TRANSFORMERS_OFFLINE` และ `LLAMA_ARG_*` ทั้งชุดไม่หายแล้ว (llama.cpp ที่ตั้งค่าผ่าน env เคยได้คำสั่งที่ไม่มีโมเดล
    และ `model: '' context: 0`) · ถาม image ไม่ได้ = ใช้รายการ prefix เดิมและ **บอกชื่อ** ตัวที่ไม่ได้ใส่
  - image ที่ไม่มี ENTRYPOINT (`docker run img vllm serve …`): ตัว executable (`Path`) เคยหายจากคำสั่ง
  - **พอร์ตที่จดคือพอร์ตฝั่งเครื่อง** · `-p 8001:8000` เคยถูกจดเป็น 8000 ลง `API_PORT`/profile/`server.meta`
    แล้ว health/status/watchdog ไปเคาะ 127.0.0.1:8000 ซึ่งอาจเป็นบริการอื่น
  - **ความลับบน argv** (`--api-key sk-…` `--hf-token …` · ทั้ง container และ process · รวมที่อยู่ในสตริงของ
    `bash -c`) ไม่ลงสคริปต์ 0755/`MODEL_PROFILE.yaml`/zip ที่ `node push` ส่งอีก · API key ที่ของเดิมใช้อยู่ถูกเก็บลง
    `~/.lmds/keys/<slug>` (0600) ตอน adopt แล้วเติมกลับตอน start · ไม่มี key = **ไม่ start** (ไม่ขึ้นแบบเปิดโล่ง)
  - ชื่อโมเดล/ค่าจาก argv ที่มี `"` หรือ `$(…)` ไม่ถูกรันเป็นคำสั่งในสคริปต์อีก (ทั้งสองแบบของ controller)
  - **รายการ "ต่างจาก container เดิม"** (network ที่สอง · container ของ compose · `--rm` · HEALTHCHECK ที่ถูกปิด ·
    HostConfig ที่ LMDS ไม่รู้จัก ฯลฯ) ขึ้นสามที่: หน้าจอของ `lmds adopt` · `not_reproduced` ใน
    `MODEL_PROFILE.yaml` · หัว controller
  - สั่ง `lmds adopt` ทับของเดิมที่ต่างกัน: ของเดิมถูกเก็บเป็น `<ชื่อ>.replaced-<เวลา>` (0600 · ถอดค่าความลับ) และบอกบนหน้าจอ
  - controller ที่ adopt มา: คำสั่งที่ไม่มี (`download` `prepare-runtime`) คืน exit ≠ 0 แทนการพิมพ์วิธีใช้แล้วคืน 0
- **bundle ที่ adopt มาหายจาก `lmds list` เมื่อ container หยุด** · `lmds adopt` จด controller เป็น path สัมพัทธ์
  (`--output ./bundles`) — จาก cwd อื่น "ไม่พบ controller" และ `discover()` ลบทะเบียนทิ้ง โดยตัวสแกน bundle
  มองหาแค่ `*-single.sh`/`*-stacked.sh` จึงกลับมาเองไม่ได้ · ตอนนี้จด path เต็ม · ทะเบียนเก่าที่เป็น path สัมพัทธ์
  ถูกอ่านออก · `*-adopted.sh` ถูกสแกนเจอ (ด้วยชื่อ container เดิม ไม่ใช่ `lmds-<slug>`) · hub ตาม log ของ bundle
  ที่ adopt ไว้บนเครื่องอื่นได้ · `lmds clone` ของ bundle ที่ adopt มาบอกเหตุผลแทน "ไม่พบ controller"
- **ทะเบียนเปลี่ยน "ตรวจไม่ได้" เป็น "ตรง hub ✓" และนับเครื่องที่ต่อไม่ได้ว่าตรง** (audit 2026-10-06) · probe ก้อนเดียวกัน
  ทางเต็ม (การ์ดบนเว็บ) บอก `ยังไม่ตรง hub — controller ตรวจไม่ได้ … (code ✓ · controller ? · runtime ?)` แต่ทางทะเบียน
  (`lmds fleet check` ไม่ใส่ `--check` · ทางสำรองของเครื่องที่แคชไม่มีข้อมูล) บอก `ตรง hub ✓` เพราะจำแค่จำนวน stale
  - ทะเบียนจำ `controllers_unknown` / `runtime_unknown` แยกจากตัวนับ stale · นับจากฝั่งที่ **รู้ว่าผ่าน** (state ที่ไม่ใช่
    ok/adopted/stale = ไม่รู้) และเลือกใบด้วยกติกาเดียวกับทางเต็ม (ข้าม container ที่ค้นพบเอง · control plane ไม่มี runtime)
  - `nodes.yaml` จากรุ่นก่อน (ไม่มีฟิลด์ใหม่) อ่านได้ตามเดิม และขึ้น `?` จนกว่าจะ probe ใหม่ — ไม่ใช่ ✓ และไม่ล้ม
  - **ของที่จำไว้ไม่ใช่ของที่ตรวจตอนนี้**: เครื่องที่ต่อไม่ได้ หรือข้อมูลในทะเบียนเก่ากว่า 5 นาที ไม่นับเข้า "ตรง hub N" —
    ขึ้น `ยังไม่ได้ตรวจตอนนี้` (เหลือง) พร้อมอายุข้อมูล · `fleet check --json` / `GET /api/fleet/consistency` มี
    `verified` · `unverified` ต่อเครื่อง และ `summary.unverified` · บรรทัดสรุปมี `ยังไม่ได้ตรวจตอนนี้ N (ชื่อ)`
  - `lmds fleet check --check`: เครื่องที่เพิ่งต่อไม่ได้ในรอบนั้นไม่ถูกนับว่าตรงจากตัวเลขที่จำไว้
  - `lmds node list`: คอลัมน์ bundles มี `controller/runtime ตรวจไม่ได้ N` · ไม่ขึ้น "ตรง hub" เขียวให้ของที่ไม่รู้หรือ
    เครื่องที่ต่อไม่ได้ · `--check` ใช้ตัวเลขของรอบที่เพิ่ง probe (เดิมโชว์ของรอบก่อน)

- **คำสั่งที่ช้าเกิน timeout ถูกรันซ้ำบนที่อยู่สำรองของเครื่องเดียวกัน** (audit 2026-10-06) · `ssh.run` ถือว่า
  exit 124 (timeout ของผู้เรียกเอง) และ 255 ที่ stderr ว่างคือ "ต่อไม่ถึง" — repro: `lmds start qwen3-coder
  --port 8001` ไป 10.2.1.11 แล้วซ้ำที่ 100.64.0.11 ของ msi-1 (ขอ timeout 3 วิ ได้ 6 วิ · ตัวแรกยังรันอยู่) ·
  start/install/remove และขั้น `sudo -S` ที่ถือรหัสผ่านโดนเหมือนกัน
  - ย้ายทางเฉพาะเมื่อ ssh รายงานเองว่าต่อ **ที่อยู่ที่เราต่อ** ไม่ถึง (`ssh: connect to host <นั้น> …` /
    `ssh: Could not resolve hostname <นั้น>`) — ไม่ย้ายเพราะ timeout · ไม่ย้ายเพราะ 255 เปล่า ·
    ไม่ย้ายเพราะ ssh ของ *คำสั่งปลายทางเอง* (head→worker) ล้ม · `push_file` ใช้กติกาเดียวกัน
  - ผู้เรียกที่รอสั้นกว่า 12 วิได้ `ConnectTimeout` สั้นลงตาม ให้ ssh ยอมแพ้เรื่องการต่อก่อนถูกฆ่า
  - `ssh.stream` (download · install · `logs -f` · job จากหน้าเว็บ) เดิมใช้ที่อยู่หลักอย่างเดียว — เครื่องที่เข้าได้
    ทาง Tailscale ทางเดียวทำงานยาวไม่ได้ · ตอนนี้ถามทางด้วย `true` ก่อน (เฉพาะเครื่องที่มีมากกว่าหนึ่งที่อยู่)
  - ข้อความ timeout เปลี่ยนจาก "เครื่องอาจปิดอยู่หรือเน็ตช้า" เป็น "เครื่องตอบช้าหรือคำสั่งยังไม่จบ
    (อาจยังรันอยู่บนเครื่องนั้น)"

- **`lmds node install` หลาย process พร้อมกัน ถอยไป GitHub เงียบ ๆ แทนโค้ดของ hub** (audit 2026-10-06) ·
  วิธี rollout ของทีมคือยิง 15 process พร้อมกัน · แคช bundle เป็นแบบ "ดูว่ามีไหม → ไม่มีก็
  `git bundle create` ลงชื่อนั้นเลย" และ git ถือ `<ชื่อ>.lock` — แคชเย็น 14 ใน 15 ตัวตายด้วย exit 128
  แล้วสคริปต์ถอยไป `git pull --ff-only` จาก GitHub โดยไม่มีบรรทัดไหนบอก · hub ที่ HEAD ยังไม่ push /
  ยืนที่ tag / node ที่ออกเน็ตไม่ได้ จึงจบที่คนละ commit หรือล้ม
  - `source_bundle()` pack ลงชื่อชั่วคราวของตัวเองแล้ว `os.replace` + ล็อกไฟล์ให้ pack รอบเดียว —
    ทุก process ได้ bundle เดียวกัน · ไม่เชื่อของที่วางรอไว้ที่ชื่อแคช (symlink / ไฟล์ของ user อื่น)
  - **ถอยไป GitHub ไม่เงียบอีก**: `⚠ ไม่ได้ติดตั้งจากโค้ดของ hub — <เหตุผล>` พิมพ์ทั้งใน CLI
    (`node install`, `--all`, `node add --install`) และเป็นบรรทัดแรกของ log งานบนหน้าเว็บ ·
    API ใหม่ `nodes.plan_install()` คืน (สคริปต์, notice) · `Result.notice`
  - ทางติดตั้งจาก GitHub (hub ไม่มี checkout · `$LMDS_REPO_REF` · ถอยมา) ต่อด้วย
    `lmds bundles refresh --all --if-older` เหมือนทาง bundle — เดิมข้าม จบที่ code ใหม่ controller เก่า
  - bundle ที่ส่งไป node วางที่ `~/.lmds-src.bundle` ของ user นั้น แทน `/tmp/lmds-src.bundle`
    (ชื่อตายตัวในโฟลเดอร์ที่ทุก user เขียนได้ แล้วถูก clone มารัน install.sh)

- **`lmds remove` ลบ weight ที่ bundle อื่นกำลังเสิร์ฟอยู่ — ข้อมูลหาย** (audit 2026-10-06) · weight ถูกหาจากชื่อโมเดล
  (`$HF_HOME/hub/models--org--name`) และไม่มีใครเช็คว่ามี bundle อื่นชี้โฟลเดอร์เดียวกันไหม (FlashInfer cache มียามนี้
  weight ไม่มี) · `lmds deploy … --also-stacked` สร้าง `<slug>` + `<slug>-stacked` บน weight ก้อนเดียวเสมอ →
  `remove qwen3-32b-stacked -y` ลบ weight ของ `qwen3-32b` ที่รันอยู่ · เช่นเดียวกับสองใบจาก `--name` และ weight บน worker
  ของ stacked · ตอนนี้แผนลบ**เก็บ**ก้อนที่ bundle อื่น (มีทะเบียน / บนดิสก์ / adopt) ยังใช้ — path ทับกันก็นับ — บอกชื่อผู้ใช้
  ในตาราง "เก็บไว้ ไม่ลบ" ของ `lmds remove [--dry-run]`, ในผลลัพธ์ (`เก็บ … ไว้ทั้งก้อน — ยังใช้โดย …`) และในกล่องยืนยัน
  ของหน้าเว็บ (`/api/models/<slug>/removal-plan` มี `kept` + `shared_with` · `total_bytes` ไม่นับของที่เก็บ) · ใบสุดท้ายที่ใช้
  ลบตามเดิม · เทส: `tests/test_shared_weights_remove.py`
- **`lmds cluster apply` ย้ายไฟล์ netplan ที่ถือสายบริหารออกจาก `/etc/netplan` แล้วรายงาน pass ทุกขั้น** (audit 2026-10-06) ·
  ไฟล์ที่ประกาศ interface ของคลัสเตอร์ถูกย้ายทั้งไฟล์ด้วย grep โดยเชื่อว่า "ไฟล์สายบริหารไม่เอ่ยถึง ConnectX" — ไม่จริงกับ
  `50-cloud-init.yaml` ที่ installer ของ Ubuntu Server รวมทุก NIC ไว้ (`eno1` + default route + `enp1s0f1np1`): หลัง apply
  เหลือ `99-lmds-cluster.yaml` ไฟล์เดียว · ตอนนี้มี **preflight ทุกเครื่องก่อนแตะเครื่องแรก** (python3 + YAML parser จริงใต้
  sudo อ่านอย่างเดียว): ไฟล์ที่ต้องย้ายตั้งค่า interface อื่นอยู่ด้วย = ขั้น `safe to write netplan …` **ล้ม** บอกไฟล์ ·
  interface · วิธีแก้ และไม่มีอะไรถูกเปลี่ยนบนเครื่องไหน · apply ย้ายเฉพาะไฟล์ที่ preflight ตั้งชื่อ (ไม่ glob+grep อีก) ·
  ยกเว้น stanza ที่มีแต่ link-local (`40-cx7.yaml` ตามคู่มือ NVIDIA) และไฟล์ของ NVIDIA Sync · อ่านไม่ออก/ไม่มี python3-yaml =
  หยุด · `cluster inspect`/`plan`/wizard เตือนล่วงหน้าเมื่อ inventory เห็น (`netplan_shared`) · เทส: `tests/test_netplan_shared_file.py`
  รันสคริปต์จริงกับ `/etc/netplan` ในแซนด์บ็อกซ์
- **`99-lmds-cluster.yaml`: `renderer: networkd` ย้ายจากระดับ `network:` ไปอยู่ใต้ interface แต่ละตัว** · ค่าระดับบนสุดเป็น
  scalar คีย์เดียวกับไฟล์อื่น และ netplan ให้ไฟล์ที่ชื่อเรียงหลังทับ (netplan-generate(8)) — ไฟล์ `99-…` ของเราจึงเปลี่ยน backend
  ของทั้งเครื่องจาก NetworkManager (DGX OS) เป็น networkd · ผลต่อพอร์ตคลัสเตอร์เท่าเดิม · เครื่องที่ apply ไปแล้วได้ไฟล์รูปใหม่
  เมื่อ `lmds cluster apply` รอบถัดไป
- **`lmds set` / บันทึกจากหน้าเว็บลบทุกอย่างใน `bundle.env` ที่มันไม่รู้จัก และการเขียนไม่ครบลบ `bundle.args`** (audit 2026-10-06) ·
  `write()` เขียนไฟล์ใหม่ทั้งไฟล์จากสิ่งที่ `read()` อ่านกลับได้ (เฉพาะ `NAME="${NAME:-v}"` ของ knob ที่รู้จัก) ทั้งที่หัวไฟล์บอกว่าแก้
  ด้วยมือได้และ `manager.py` อ่าน `STARTUP_TIMEOUT`/`HF_HOME`/`WORKER_HF_HOME` จากไฟล์นี้ — หลัง `lmds set --port 8001`:
  STARTUP_TIMEOUT 6906 → 1800 · HF_HOME ว่าง · บรรทัด `API_HOST=…` หาย · `PUT /api/models/<slug>/settings` ที่ body ไม่ครบและ
  deploy จากหน้าเว็บลบ `bundle.args` (flag ของ tokenizer/engine) · ตอนนี้การเขียนแก้ **เฉพาะคีย์ที่สั่ง**: บรรทัดอื่นคงเดิมไบต์ต่อไบต์ ·
  ตั้งทับแทนที่บรรทัดเดิมไม่ว่าเดิมเขียนรูปไหน · `bundle.args` แตะเมื่อสั่ง `extra_args` เท่านั้น (ค่าว่างตรง ๆ = ลบ) · `read()` เห็นรูป
  `NAME=value` ที่เขียนด้วยมือ · `--clear` / ปุ่ม Reset เอาเฉพาะ knob ของ `lmds set` ออก (ไม่ลบ `bundle.args` และบรรทัดของผู้ดูแล —
  บอกว่าเหลืออะไร) · ฟอร์ม Manage ส่งช่องว่างเป็น "เอาออก" · เทส: `tests/test_bundle_settings_preserve.py`
- **`lmds set --gpu-util` รับค่าที่ controller ปฏิเสธ — แล้ว `stop`/`status`/`logs` ก็รันไม่ได้** (audit 2026-10-06) · `_clean` รับ
  (0, 1] และช่องบนหน้าเว็บรับ 0.1–0.98 แต่ controller ของ vLLM/SGLang/stacked รับ 0.3–0.98 และตรวจในทุกคำสั่ง · ตอนนี้ช่วงเดียว
  **0.3–0.98** ทั้ง `lmds set`, API และช่อง gpu-util บนการ์ด node (ปฏิเสธพร้อมบอกช่วง · ไม่เขียนอะไร) · ค่าที่ค้างอยู่จากรุ่นก่อนยังโชว์
  ใน `lmds set <slug>` เพื่อให้แก้ได้ · เทส `tests/test_bundle_settings_engine_contract.py` รันบรรทัด awk ของ controller จริงเทียบ
- **`lmds set --image` บน bundle SGLang ไม่มีผล** · บันทึกแค่ `VLLM_IMAGE`/`LLAMACPP_IMAGE` — เพิ่ม `SGLANG_IMAGE`
- **context ต่อคำขอ · slot · ก้อนรวม ของ llama.cpp ถูกเอามาปนกัน** (ตรวจ 2026-10-05) ·
  `serving.context` ของ llama.cpp คือ `--ctx-size` = ก้อนรวมที่หารให้ทุก slot ส่วนเพดานของ
  โมเดล (native) เป็นเพดานต่อคำขอ · planner รู้ (ตั้งก้อนรวม = ต่อคำขอ × slot) แต่ที่เหลือไม่รู้:
  - `lmds fit` / `set --fit` ปัดก้อนรวมลงเหลือ native — GGUF native 131,072 ที่ deploy ด้วย
    `--concurrency 4` (ก้อนรวม 524,288) ถูกรายงาน KV ต่ำไป 4 เท่า แล้วเขียน 131,072 ลง
    bundle คำขอเดียวจึงเหลือ 32,768
  - `lmds set --context 524288` ถูกปฏิเสธว่า "เกินเพดานที่โมเดลเทรนมา" และ controller เตือน
    RoPE ทุกครั้งที่ start · ตอนนี้ทั้งสามจุดเทียบค่า **ต่อ slot**
  - `lmds deploy <gguf> --concurrency N` ในเทอร์มินัล: กด Enter ที่ช่อง context แล้วค่าตามแผน
    ถูกปัดลงเหลือเพดานต่อ sequence (`--yes` และหน้าเว็บไม่โดน)
  - README ของ bundle บอกงบ input ของก้อนรวม (251,904) ไม่ใช่ของคำขอเดียว (55,296)
- **ทุกหน้าจอแสดงค่าที่คำขอเดียวได้ จากชั้นข้อมูลเดียวกัน** · `lmds list` เคยขึ้นค่าที่แผนจดไว้
  ตอน deploy (gemma บน spark-head ขึ้น 251,904 ขณะที่ `/props` ตอบ 32,768 ต่อคำขอ) ·
  ตอนนี้ CLI และ payload ของหน้าเว็บใช้ `inventory.serving_now()` ตัวเดียวกัน (ที่กำลังรัน >
  ที่บันทึกด้วย `lmds set` > ที่แผนจดไว้) · `lmds list` ขึ้น `32,768 ×2` · การ์ดโมเดลในหน้าเว็บ
  และตาราง Fleet models มีค่าต่อคำขอ (เดิมมีเฉพาะการ์ด node) · ช่องกรอก context ของ
  llama.cpp ไม่ถูกจำกัดที่ native อีก และบอกว่าเป็นก้อนรวม
- **vLLM/SGLang: `--concurrency N` เกิน 4 ได้ context ที่หาร N แต่เสิร์ฟแค่ 4** ·
  `max_num_seqs` ตอนนี้เป็น `max(4, N)`
- **audit หน้าคอนโซล (2026-10) — จอที่พูดไม่ตรงกับสิ่งที่เกิด** · เทสทั้งหมดอยู่ที่
  `tests/test_audit_console_dom.py` (รันสคริปต์จริงของหน้า · ล้มก่อนแก้ทุกข้อ)
  - **เปลี่ยน token ที่ hub แล้วแท็บเก่าล็อกทั้ง IP** — หน้า login ถูกวาดทับทุก 5 วิ และวง poll ยื่น token เก่าซ้ำ ๆ
    จน token ที่ถูกต้องได้ 429 · หน้าเว็บหยุดทุกวงรอบที่ 401 แรก · hub นับ "การเดา" (ค่าที่ยังไม่เคยเห็น) ไม่ใช่
    คำขอที่ถูกปฏิเสธ — `POST /api/auth` ยังนับทุกครั้ง
  - **XSS จาก payload ของ node** — ฟิลด์ที่ template เชื่อว่าเป็นตัวเลข (port · slots · cores · score · size_gb …)
    ถูกแปะลง `innerHTML` ตรง ๆ ~89 จุด · กติกาเดียว: `esc()` หรือ `num()/nloc()/nfix()` · เทสแทนทุกใบของ
    payload ตัวอย่างด้วย markup (`tests/console_xss_walk.js`)
  - **การ์ดแช่แข็งเพราะคีย์ "เมนูเปิดอยู่" ที่ค้าง** — เครื่องที่ดับแล้วยังขึ้น running บนการ์ด/rail/ภาพรวม ·
    ตอนนี้ rail กับภาพรวมตามทุก frame และป้าย paused นับจากเวลาที่การ์ดถูกวาด
  - **ตัวตาม job / wizard เครือข่าย: poll หลุดรอบเดียว** = เลิกตามเงียบ ๆ หรือขึ้น "failed — rolled back" ทั้งที่งาน
    ยังเดิน · ตอนนี้ถอยแล้วถามใหม่ บอกว่าติดต่อ hub ไม่ได้ และอ้าง rollback เฉพาะที่ hub รายงาน
  - **wizard deploy ยิง `/api/recipes` ~176 ครั้ง/วินาที** เมื่อคำตอบไม่มีสูตร · ถามครั้งเดียวต่อการเปิด
  - **โมเดล stacked ตัวเดียวถูกนับเป็นสอง** บนภาพรวม · ตาราง Fleet models · ไทล์ Models running
  - **"Deploy stacked to this group" ที่ hub เป็น head** ไม่เคยเขียน cluster.env หรือจับคู่ SSH · ตอนนี้ทำครบ
    (`/api/cluster/pair` และ `/api/deploy/analyze` รับ hub เป็น head)
  - **JSON ของ error ถูกอ่านเป็นข้อมูล** (500 → "served open" · "No stackable pair yet" · `[object Object]` ·
    การ์ด Unreachable) · ผล Rename host/setup ถูกลบโดย frame ถัดไป · "Rebuilds started" ทั้งที่ไม่มีอะไรเริ่ม ·
    token ของ repo ที่ต้องขอสิทธิ์ส่งไม่ถึง · session หมดอายุถูกโทษโมเดล · ยอดลบรวม weight ทั้งที่ติ๊กเก็บไว้ ·
    wizard เครือข่ายบอก 2–8 เครื่องแต่ให้แค่ 4

## 0.10.0 — 2026-09-21

รอบที่เก็บงานต่อยอดที่ค้างใน ROADMAP เฟส 2 มานาน · ทำขนานกันห้าสาย แบ่งตามไฟล์ที่เป็น
เจ้าของเพื่อไม่ให้ชนกัน แล้วรวมทีละก้อนพร้อมรีวิว — ไม่ใช่ merge รวดเดียว

**สิ่งที่ได้เรียนรู้ระหว่างทาง**: โน้ตสถานะในเอกสารผิดสองที่ (wizard เครือข่ายคลัสเตอร์
และ command palette ต่างก็ "เสร็จแล้ว" ทั้งคู่ แต่ ROADMAP ยังเขียนว่าค้าง) — เสียเวลา
วางแผนงานผิดไปหนึ่งรอบก่อนจะจับได้

### เพิ่ม

- **Anthropic provider ใช้งานได้จริง** — เดิม `Settings.set_provider()` ปฏิเสธตั้งแต่ตอน
  ตั้งค่าด้วยข้อความ "อยู่ใน roadmap เฟส 2" · ตอนนี้ `lmds config set-provider anthropic`
  ใช้ได้ · Messages API พร้อม stream · ไม่ส่ง `temperature` (รุ่น 4.6+ ถอดออก ส่งไป = 400)
  และอ่านคำตอบจาก block ที่ `type=="text"` เพราะรุ่นใหม่เปิด adaptive thinking เอง
- **`lmds deploy --also-stacked`** — สร้าง bundle single + stacked ในคำสั่งเดียว คนละโฟลเดอร์
  คนละ controller คนละ API key · ใบที่สอง re-plan จากศูนย์กับ fit ของ stacked ไม่ใช่ก๊อปแผน
  เดิมมาพลิกฟิลด์ (ชื่อ flag ไม่ใช่ `--topology both` เพราะใน `deploy` topology ตั้งไม่ได้
  อยู่แล้ว — อนุมานจาก target เสมอ)
- **`lmds deploy --smoke`** — download → verify → start → test-text → stop ต่อท้าย deploy
  เป็น opt-in เพราะ deploy บน hub มักสร้าง bundle ให้ *เครื่องอื่น* (hub อาจไม่มี GPU)
  · ล้มได้ exit 6 แยกจาก exit 2 ที่แปลว่า "สคริปต์ผิดตั้งแต่ยังไม่ได้รัน"
- **i18n ไทยของคอนโซล** — เดิมหน้าเว็บอังกฤษล้วนขณะที่ CLI เป็นไทย · ปุ่มลูกโลกบนแถบหัว
  เก็บค่าแบบเดียวกับธีม/ขนาดตัวอักษร · 269 คีย์ ครอบเมนู ภาพรวม การ์ดเครื่อง/โมเดล และ
  ข้อความ error · ไม่มีคำแปล = คืนอังกฤษ ไม่ใช่หน้าพัง
- **command palette ค้นได้ทั้งฟลีต** — เดิมค้นได้แค่โมเดลกับคำสั่ง 6 ตัว ตอนนี้ค้นหน้า
  ในเมนูซ้าย ไซต์ และเครื่องทุกเครื่องรวม hub
- **preset `dgx-spark-stacked-3` / `-8`** และระบบรู้ว่ากลุ่มขนาดนี้ต้องต่อแบบไหน — ต่อสายตรง
  ถึงกันได้สูงสุด 3 เครื่อง เกินนั้นต้องมี switch · คนที่มี 4 เครื่องแต่ไม่มี switch รู้ตั้งแต่
  ตอน `lmds fit` ว่าต้องซื้ออะไร ไม่ใช่ไปเจอ "unknown topology" ตอน apply
  · **ทั้งสอง preset เป็น `tested=False`** และ `stacked-4` ไม่ถูกแตะ — `tested=True` แปลว่า
  ทีมเรารันบนเครื่องจริงแล้ว ตั้งตาม README ของคนอื่นคือลูกค้า deploy แล้วพังตอนรัน

### แก้

- **`needs-switch` เงียบมาตลอด** — รหัสเตือนนี้อยู่ใน payload ของ `cluster show` แล้ว แต่ลูป
  ที่พิมพ์ warning รู้จักแค่ `under-negotiated` และหน้าเว็บโชว์เป็นรหัสดิบ · ตอนนี้บอกว่า
  ต้องซื้ออะไร และรหัสที่ยังไม่รู้จักโผล่เป็นรหัสแทนที่จะหายเงียบ
- **`observed_cabling()` โยน KeyError แทนที่จะคืน `"unknown"`** ตามที่ docstring สัญญา เมื่อ
  สมาชิกยังไม่เคย probe — ซึ่งมีจริงในทะเบียน และฟังก์ชันนี้ถูก export ออกไปแล้ว
- ข้อความ "คลัสเตอร์ 2–4 เครื่อง" ที่ค้างอยู่ใน help ของ `lmds cluster`, `nodes/doctor.py`
  และหน้าเว็บ ทั้งที่ `infer_topology` รับถึง 8 แล้ว
- ROADMAP เขียนว่า command palette เป็นงานค้าง ทั้งที่มีอยู่ในไฟล์แล้ว

## 0.9.1 — 2026-09-21

### แก้

- **docker pull ที่ล้มรายงานสาเหตุไม่ได้** (vLLM เดี่ยวและ stacked) · `docker pull … 2> >(tee "$errlog" >&2)`
  ใช้ process substitution ซึ่ง `wait` ของ bash ไม่รับประกันว่ารอให้จบ — บรรทัดถัดไปอ่าน
  `$errlog` ตอน `tee` ยังเขียนไม่เสร็จ จึงได้ไฟล์ว่าง แล้ว controller พิมพ์ `docker บอกว่า:`
  เปล่า ๆ และหาสาเหตุไม่เจอสักข้อ ทั้งที่ docker บอกมาแล้ว · ข้อความจริงไปโผล่ท้าย stderr
  หลังทุกอย่างจบ · **คือปัญหาเดียวกับที่บล็อกนี้ถูกเขียนขึ้นมาแก้** (ลูกค้า cynbangkok 2026-09-05)
  · เปลี่ยนเป็นเขียนลงไฟล์ตรง ๆ แล้วค่อย `cat` ออกจอ
- **`mktemp` ที่ล้มทำให้ทั้งบล็อกวินิจฉัยพังเงียบ** · `$errlog` ว่าง → `2> ""` ล้มทุกครั้ง แล้ว
  `grep`/`tail` พ่น "No such file or directory" แทนสาเหตุ · ของเดิมถูกบังไว้ด้วย `tee ""`
  ซึ่งกลืน error ไปเฉย ๆ จึงไม่เคยมีใครเห็น · เลิกฝัง `/tmp` ตายตัว (เครื่องที่ `/tmp` เต็ม
  หรือ mount อ่านอย่างเดียวมีจริง) และถ้าสร้างไม่ได้จริง ๆ ก็ยังดึง image ต่อได้
  แค่บอกสาเหตุละเอียดไม่ได้

เจอเพราะเทส `test_prepare_runtime_retries_a_dropped_pull_and_names_the_real_cause`
สุ่มแดงบน CI สามครั้งในวันเดียว · สองครั้งแรก rerun แล้วเขียวจึงเข้าใจว่าเป็น flake
ครั้งที่สาม log เต็มบอกชัดว่าไม่ใช่ — เป็นบั๊กของ controller ที่เทสจับได้ถูกแล้ว

**controller ทุกตัวกลายเป็น stale** (template เปลี่ยน) — `lmds bundles refresh --all --if-older`
ออฟไลน์ ไม่แตะ `bundle.env`

## 0.9.0 — 2026-09-21

รอบที่ปิดรายการ "ต้องแก้ก่อนรีลีสเชิงพาณิชย์จริง" ทั้งห้าข้อใน `docs/RELEASE.md` §9
สามข้อเป็นเรื่องความปลอดภัยที่พังแบบ *เงียบ*: ค่าเริ่มต้นเปิดโล่ง, key ที่หายทุก reboot,
และคอนโซลที่ไม่ถามอะไรเลยบน localhost — ไม่มีข้อไหนที่ผู้ใช้จะเห็นเองจากหน้าจอ

ข้อ 2 ปิดแค่ครึ่ง: auth กับ audit เสร็จ แต่ **RBAC (บัญชีผู้ใช้รายคน) ยังไม่มี** —
เหตุผลอยู่ใน `docs/RELEASE.md` §9

### เพิ่ม

- **`lmds key` ใช้กับ bundle ที่ adopt มาได้แล้ว** · adopted controller เขียนมือใน `adopt.py`
  ไม่ได้มาจาก template จึงไม่เคยรู้จักที่เก็บ key · การถอดค่าความลับออกยังเหมือนเดิม (ไฟล์
  เป็น 0755) แต่ `--env ชื่อ` เฉย ๆ ให้ docker หยิบจาก environment ของเชลล์ที่สั่ง start ซึ่ง
  systemd ตอน autostart ไม่มีให้ → container ขึ้นมาแบบไม่มี auth ทุก reboot · ตอนนี้ controller
  ไปอ่าน `~/.lmds/keys/<slug>` เองตอน start และเติมเฉพาะตัวแปรชื่อ `*API_KEY*` (HF token /
  รหัสผ่าน เป็นคนละเรื่อง ไม่แตะ) · env จากภายนอกยังชนะเสมอ · container ที่ไม่มีตัวแปรแบบนั้น
  เลย สคริปต์เขียนไว้ตรง ๆ ว่า `lmds key` ไม่มีผลกับมัน แทนที่จะเงียบ

- **คอนโซลเว็บต้องยืนยันตัวตนเสมอ** · เดิม token ถูกสุ่มให้เฉพาะตอน bind ออก network
  ส่วน `127.0.0.1` ซึ่งเป็นค่าปริยายถูกปล่อยโล่ง (`require_token`: `if not token: return`)
  โดยถือว่า "เครื่องนี้เท่านั้น" = ปลอดภัย ซึ่งไม่จริงสองทาง: ผู้ใช้อื่นบนเครื่องเดียวกัน
  เปิด `localhost:8600` แล้วได้สิทธิ์ของ user ที่รัน hub (คุมทั้งฟลีตผ่าน SSH) และเพจใด
  ก็ได้ที่ผู้ใช้เปิดในเบราว์เซอร์ยิง POST มาที่ loopback ได้ (CSRF / DNS rebinding)
  · `--no-auth` เปิดโล่งได้แต่ต้องสั่งเองและพิมพ์คำเตือนสีแดงทุกครั้ง
- **`lmds audit` — ร่องรอยว่าใครสั่งอะไร** · `~/.lmds/audit.log` (0600) เก็บคำสั่งที่เปลี่ยน
  สถานะกับคำขอที่ถูกปฏิเสธ: เวลา · IP · method+path · ผล · ms · เก็บที่ middleware จุดเดียว
  route ใหม่จึงไม่มีทางลืม · ไม่เก็บ body และ **ไม่เก็บ query string** เพราะ token เดินทาง
  มาทาง `?token=` ได้ · `--failed` ดูเฉพาะที่ถูกปฏิเสธ (ไล่เดา token เห็นเป็นชุดจาก IP เดียว)

- **`lmds key` — API key ของ model server มีที่เก็บแล้ว** (`~/.lmds/keys/<slug>` โหมด 0600)
  เดิม key ไม่ได้ถูกเก็บไว้ที่ไหนเลย: หน้าเว็บส่ง `API_KEY=` ไปกับการกด start ครั้งเดียว
  ส่วน systemd unit เรียก `<controller> start` เปล่า ๆ — **ทุก reboot โมเดลจึงกลับมาเปิดโล่ง
  บน 0.0.0.0 เงียบ ๆ ทั้งที่ผู้ใช้ตั้ง key ไว้แล้ว** · ที่เก็บอยู่ข้าง *เครื่อง* ไม่ใช่ข้าง bundle
  เพราะโฟลเดอร์ bundle ถูก zip แจกต่อได้ · controller อ่านเองเมื่อไม่มีใครส่ง `API_KEY` มาให้
  (flag/env ยังชนะเสมอ) · `show` ไม่พิมพ์ค่าเต็มถ้าไม่สั่ง `--reveal` และ `set` รับทาง stdin
  ไม่ใช่ argv เพราะ `ps` อ่าน argv ของทุก process บนเครื่องได้
- **bundle ที่ deploy ใหม่ได้ key ตั้งแต่เกิด** — ค่าเริ่มต้นเดิมคือ bind `0.0.0.0` แบบไม่มี key
  ซึ่งเป็นค่าที่อันตรายที่สุดที่ ship อยู่ · **bundle ที่ติดตั้งไปแล้วไม่ถูกแตะ** โดยตั้งใจ:
  mint ตอน deploy ไม่ใช่ใน `render_bundle()` เพราะ `bundles refresh` ก็เรียกตัวเดียวกัน —
  แจก key ที่นั่น = client ทุกตัวของลูกค้าพังพร้อมกันหลัง update
- **`lmds doctor` ขึ้นข้อ `endpoint`** — ผูก 0.0.0.0 โดยไม่มี key = เตือน (ไม่ใช่ fail เพราะวงแลนแยก
  ที่ตั้งใจเปิดมีจริง) · controller เตือนตอน start อยู่แล้วแต่ข้อความนั้นเลื่อนหายไปกับ log ของการบูต

- **`LMDS_REPO_REF` — ปักหมุดเวอร์ชันบนเครื่องลูกค้าได้แล้ว** · ตั้งเป็น tag บน hub
  (`export LMDS_REPO_REF=v0.8.0`) แล้ว node จะได้ ref นั้นตรง ๆ ไม่ใช่ปลาย branch ปริยาย
  `LMDS_REPO_URL` เดิมเลือกได้แค่ "repo ไหน" ไม่ใช่ "commit ไหน" — ไซต์ที่มีหน้าต่าง
  เปลี่ยนแปลงหรือต้องผ่าน audit จึงใช้ไม่ได้ และเราเองก็ไม่มีทางบอกได้ว่า ณ วันเกิดปัญหา
  เครื่องนั้นรันโค้ดชุดไหน · ปักหมุดแล้ว hub จะไม่ส่ง bundle ของตัวเองไปทับ และ unit ของ
  คอนโซลเว็บถือ env ตัวนี้ไปด้วย (ไม่งั้นปุ่มในหน้าเว็บได้เวอร์ชันผิดเงียบ ๆ ทั้งที่ CLI ถูก)
- **lint gate ใน CI (ruff)** · เลือกเฉพาะกฎความถูกต้อง (F, B) ไม่เอากฎสไตล์ — เหตุผลอยู่ใน
  `pyproject.toml` · รอบแรกจับของจริงได้สองอย่าง: `running_slots` หายจาก `__all__` ของ
  `lmds.fleet` และ helper ที่ปิดทับตัวแปรลูปใน `hardware/profiler.py`

### แก้

- **adopted controller ที่มี env ความลับ `start` ไม่ขึ้นเลย** — หมายเหตุ "ค่าของ … ไม่ได้เก็บ
  ไว้ในไฟล์นี้" ถูกแทรก *กลาง* `docker run … \` · บรรทัดก่อนหน้าจบด้วย `\` ซึ่งต่อเข้า
  บรรทัดคอมเมนต์ แล้วคำสั่งจบตรงนั้น: docker ถูกยิงโดยไม่มี image และไม่มี `--env` สักตัว
  ส่วนบรรทัด `--env …` ที่เหลือกลายเป็นคำสั่งใหม่ (`--env: command not found`) · เงียบด้วย
  เพราะไฟล์ยังผ่าน `bash -n` สบาย ๆ — เทสที่ดูแต่ข้อความจึงไม่เคยจับได้ เจอตอนเขียนเทส
  ที่รันสคริปต์จริง · ย้ายหมายเหตุขึ้นไปเหนือ `docker run`
- **`lmds doctor` เลิกขึ้นเขียวให้ bundle ที่ใช้ key ที่เก็บไว้ไม่ได้** — มีไฟล์ key ไม่ได้แปลว่า
  controller หยิบไปใช้เป็น · controller ที่ render ก่อนรุ่นที่รู้จักที่เก็บ และ bundle ที่ adopt
  มาจาก container ซึ่งไม่มีตัวแปรชื่อ `*API_KEY*` ยังเสิร์ฟแบบเปิดอยู่ทั้งที่ `lmds key show`
  บอกว่ามี key — เขียวตรงนั้นคือคำโกหกที่อันตรายกว่าไม่มีการตรวจ

- **token ของคอนโซลไม่ไปอยู่บน argv อีก** · `lmds web -b` เคยส่ง `--token <ค่า>` ให้ process
  ลูกทาง argv ซึ่ง `ps` อ่านได้ทั้งเครื่อง — ขัดกับที่โปรเจกต์ระวังไว้ให้ key ของโมเดลเอง
  ตอนนี้ไปทาง environment (`/proc/<pid>/environ` อ่านได้เฉพาะเจ้าของกับ root)
- **ไฟล์ที่ถือ token ไม่มีช่วงที่อ่านได้ทั้งเครื่อง** · `web-token`, `web.json` และ unit ของ
  systemd เคยถูก `write_text()` ก่อนแล้ว `chmod(0o600)` ทีหลัง — ระหว่างสองขั้นนั้นไฟล์
  เกิดมาด้วย umask ปกติ · ตอนนี้ open ด้วย 0600 ตั้งแต่แรกแล้ว replace

- **`lmds fleet check --check` — ดูสภาพฟลีต *ตอนนี้*** · เดิม CLI ส่ง snapshot ว่างเข้า
  `fleet_report()` ทุกครั้ง จึงตกไปใช้ตัวนับจากทะเบียนเสมอ (= ของรอบที่ probe ล่าสุด)
  หน้าเว็บไม่เจอปัญหานี้เพราะมีตัว refresh เบื้องหลังคอยอุ่นแคชไว้ · เคสจริงคือ
  `node install` เสร็จแล้วแต่ `fleet check` ยังบอกเวอร์ชันเก่า คนอ่านคิดว่า install ไม่ติด
  · `--check` ต่อเข้าทุกเครื่องพร้อมกันแล้วเขียนผลกลับทะเบียนให้ด้วย เครื่องที่ต่อไม่ติด
  ถอยไปใช้ของเดิมแทนที่จะทำให้รายงานทั้งฟลีตล้ม
- **ตารางบอกอายุของข้อมูลรายแถว** (คอลัมน์ "ข้อมูลเมื่อ") และขึ้นบรรทัดเตือนเมื่อยังไม่ได้
  ต่อเข้าเครื่องจริง — ป้าย `(registry)` ตัวจาง ๆ ท้ายแถวเดิมอ่านง่ายเกินจะพลาด ·
  `last_seen` เพิ่มเข้าไปใน payload ของรายงานด้วย (หน้าเว็บและสคริปต์ใช้ต่อได้)

- **git bundle ที่ hub ส่งไปให้ node บรรจุ `HEAD` แทน `main`** · hub ที่ checkout tag หรือ
  branch อื่นไว้เคยส่ง *ปลาย main* ไปให้ทั้งฟลีต โดย stamp ยังรายงานว่า "ตรง hub" ทั้งที่
  โค้ดคนละชุด · และ hub ที่ clone มาแบบ `--branch v0.8.0` ไม่มี ref `main` ในเครื่องเลย
  ทำให้ pack ล้มแล้วถอยไปดึงจาก GitHub เงียบ ๆ ซึ่งเครื่อง air-gapped ทำไม่ได้
- `except` 50 จุดที่ raise ต่อโดยไม่บอกต้นเหตุ · CLI ใช้ `from None` (พิมพ์ข้อความให้ผู้ใช้
  แล้ว ไม่ต้องพ่วง traceback) · providers/api ใช้ `from exc`
- `zip()` 7 จุดระบุ `strict=` ชัดเจน — 5 จุดที่ความยาวการันตีเท่ากันจะดังขึ้นถ้าสมมติฐานพัง

## 0.8.0 — 2026-09-20

รอบที่ LMDS มีระบบไลเซนส์เป็นของตัวเอง — ไฟล์ลงนามออฟไลน์ล้วน ไม่มี phone-home
ไม่มี activation server ไม่มีอะไรวิ่งออกเน็ต เพราะ `SECURITY.md` สัญญาว่าไม่มี telemetry
และตลาด DGX ในองค์กรคือตลาด air-gapped

### ระบบไลเซนส์

- **เครื่องที่เสิร์ฟได้ 1 เครื่อง ใช้ฟรีทุกวัตถุประสงค์รวมเชิงพาณิชย์ โดยไม่ต้องมีไฟล์ไลเซนส์**
  ตรงกับ `LICENSE §2` ที่ประกาศไปแล้ว · control plane (ไม่มี GPU/llama-server) **ไม่นับ**
  เพิ่มได้ไม่จำกัด · ตั้งแต่ 2 เครื่องที่บริหารร่วมกันขึ้นไปจึงต้องมีใบ
- **นับตาม `LICENSE §1.1` ไม่ใช่นับแถวในทะเบียน** — ใช้ `ServingCapability` ตัวเดียวกับที่
  `doctor` ใช้อยู่แล้ว · เครื่องที่ยังไม่เคย probe **ไม่นับ** และแสดงให้เห็นว่านับไม่ครบ
  (ผิดพลาดไปทางไม่บล็อกเสมอ)
- **จุดบังคับใช้มีที่เดียว** `licensing/enforce.py` — มีเทสบังคับว่าห้ามมี `require()` ที่อื่น
  ลูกค้าองค์กรที่ต้อง audit โค้ดก่อนซื้ออ่านไฟล์เดียวจบ
- **กฎที่เทสคุมไว้** — ห้ามล็อก `doctor`/`repair`/`validate`/quality gates · **หมดอายุ =
  อ่านอย่างเดียว ไม่ใช่ดับเครื่อง** (`ps` `logs` `start` `stop` ยังทำได้ทั้งหมด) ·
  ล็อก "ขนาด" ไม่ล็อก "ความสามารถ"
- `lmds license show` · `seats` · `install` และแผงใน **Hub settings → License**
- ตรวจลายเซ็นด้วย `cryptography` ถ้าเครื่องนั้นมี ไม่มีก็ใช้ตัวในแพ็กเกจ (RFC 8032)
  เพื่อให้เครื่อง air-gapped ที่ลง wheel ที่ต้องคอมไพล์ไม่ได้ยังใช้ได้ · ทั้งสองทางถูกเทส
  ด้วย test vector ของ RFC 8032 ชุดเดียวกัน **และมีเทสเทียบสองทางว่าตอบเหมือนกันทุกอินพุต**

  > บั๊กที่เทสนั้นจับได้: `verify(ศูนย์ 32 ไบต์, "x", ศูนย์ 64 ไบต์)` ให้ **True** บน
  > cryptography/OpenSSL (ตรวจแบบ cofactorless ไม่ปฏิเสธจุด small-order) แต่ **False**
  > บนตัวในแพ็กเกจ — เครื่องสองเครื่องในฟลีตเดียวกันจะตัดสินไฟล์เดียวกันไม่เหมือนกัน
  > ขึ้นกับว่าเครื่องไหนบังเอิญมี cryptography ลงไว้ · ย้ายด่านตรวจรูปแบบ (ความยาว ·
  > จุด small-order · `s` ที่ reduce แล้ว) มาไว้ **ก่อน** แยกทาง ทั้งสองทางจึงเข้มเท่ากัน

### ตราประทับบน bundle

- `MODEL_PROFILE.yaml` ได้ก้อน `origin:` และหัว controller ได้บรรทัด `Origin:` บอกว่า
  bundle นี้ generate บนเครื่องที่ถือไลเซนส์ใบไหน · เพิ่ม gate `origin-stamp`
- **ไม่ใช่การล็อก** — เครื่องโหมดฟรีประทับตรา `community` ได้ตามปกติ และ bundle เก่า
  ที่ไม่มีตราก็ผ่านด่าน · ด่านจับอย่างเดียวคือ *ตราที่ถูกแก้*
- ตราพก **ลายเซ็นของไลเซนส์ใบนั้นทั้งดวง** ไปด้วย ผู้รับ bundle จึงตรวจที่มาได้เอง
  โดยไม่ต้องมีไฟล์ไลเซนส์ของเรา · แก้ `licensed_to` แล้วลายเซ็นไม่ตรงกับ payload ทันที
- ข้อจำกัดที่ต้องรู้: payload ที่ติดไปมี `contact` กับ `note` ด้วย (ต้องครบถึงจะตรวจได้)
  — ออกใบโดยไม่ใส่สองฟิลด์นั้นได้ ดู `docs/LICENSING.md`

### บั๊กที่เจอจากการใช้งานจริง

- **`doctor` ฟ้อง `.download.lock` ว่าเป็น weight เสีย** — เป็น flock ที่ controller สร้าง
  ด้วย `exec 9>` จึงขนาด 0 เสมอโดยธรรมชาติ · กลายเป็นวงวนบนเครื่องลูกค้า: ฟ้องว่าเสีย →
  แนะ `repair` → repair โหลด weight 21 GB ใหม่ **และหยุดโมเดลที่กำลังเสิร์ฟอยู่** →
  จบแล้วทิ้ง lock ไว้อีก → ฟ้องอีก · weight มี `.sha256-ok` ครบตลอดทาง ไม่เคยเสียเลย
- **bundle ที่ตั้งชื่อเอง regenerate controller ออฟไลน์ไม่ได้ตลอดกาล** — ด่านตัดสินจาก
  *รูปแบบของชื่อ* (ต้องเท่ากับหรือขึ้นต้นด้วย slug ของโมเดล) ชื่อสั้นที่ผู้ใช้ตั้งเองจึงถูก
  ปฏิเสธทุกครั้ง เครื่องนั้นขึ้น "controller ค้าง" ค้างถาวรไปถึง "ตรง hub" ไม่ได้อีก ·
  และ `lmds rebuild` ไม่ใช่ทางออกเพราะสร้าง bundle ก้อนที่สอง = โมเดลซ้ำสองตัวบนเครื่องเดียว ·
  ตัวตัดสินจริงคือ `MODEL_PROFILE.yaml` ในโฟลเดอร์นั้น ไม่ใช่ชื่อ

### หน้าเว็บ

- **เมนูซ้ายลากขยายได้** (190–460px) ดับเบิลคลิกกลับค่าเดิม ลูกศรซ้าย/ขวาก็ได้ ·
  จำค่าไว้และใส่ตั้งแต่ก่อนวาดจึงไม่กระพริบ · 238px ตายตัวทำให้ชื่อเครื่องถูกตัดเกือบทุกแถว
  เมื่อฟลีตโตขึ้น
- **แถบเลื่อนของเมนูเลิกเด่นกว่าตัวเมนู** — ของ default บนพื้นมืดกลายเป็นเส้นขาวหนา
- **ตัวเลขท้ายแถวในเมนูอยู่คอลัมน์เดียวกันทุกแถว** — เดิมยืนสองคอลัมน์ห่างกัน 9px
  เพราะแถวที่มีลูกศรพับกับแถวที่ไม่มีเรียงไม่เหมือนกัน

### หมายเหตุสำหรับคนอัปเดต

template เปลี่ยน → `template_hash` เปลี่ยน → controller เดิมทั้งฟลีตกลายเป็น stale และจะถูก
regenerate แบบออฟไลน์ตอน `lmds node install` ซึ่งเป็นกลไกปกติอยู่แล้ว · **contract ไม่ได้
เปลี่ยน** `TEMPLATE_STANDARD` จึงยังเป็น `dgx-spark-controllers-v3.0.0`

---

## 0.7.0 — 2026-09-20

รอบนี้ทุกข้อมาจากการเอาไปใช้จริงบนเครื่องใหม่ (3× RTX 3060 + DGX Spark ที่ไซต์ลูกค้า)
ไม่ใช่การไล่อ่านโค้ดหาของเสีย

### ตัวเลขบนจอที่ไม่ตรงกับความจริง

- **VRAM ของเครื่องหลายการ์ดขึ้นแค่ใบเดียว** — 3× RTX 3060 12 GB โชว์ "12 GB" ขณะที่
  `lmds fit` บนเครื่องเดียวกันคำนวณ 36 GB · 6 จุดในหน้าเว็บอ่าน `gpus[0]` · `vram_used_gb`
  รวมเฉพาะเมื่อทุกใบรายงาน (GB10 ไม่รายงานเลย) · อุณหภูมิ/utilization ใช้ค่าสูงสุดไม่ใช่ผลรวม
- **container ที่ตายไปสองสัปดาห์รายงานว่ากำลังรัน** — `docker ps --filter name=^X$` เป็น
  regexp ของ Go ไม่ใช่การเทียบสตริง และ slug เต็มไปด้วยจุด ชื่อของตัวที่ตายจึงไปแมตช์
  container คนละตัวที่ยังรันอยู่แล้วยืมสถานะมา · เปลี่ยนไปถาม
  `docker container inspect '{{.State.Running}}'`
- **fit ทำนายต่ำไป 4.65 GB บนเครื่อง 3 ใบ** — overhead เป็นค่าต่อการ์ดแต่ถูกหักครั้งเดียว
  (`_budget_gb` คูณ `gpu_count` มาตลอด `plan_kv_pin` ไม่คูณ) และ mmproj ไม่ถูกนับใน weights ·
  ส่วนต่างเคยโผล่เป็นแถว "โปรเซสอื่น 4.6 GB" ที่ไม่มีอยู่จริง · ไม่มีค่าคงที่ตัวไหนเปลี่ยนค่า
  หน่วยของมันผิด — Spark มี 1 GPU/เครื่อง "ต่อโมเดล" กับ "ต่อใบ" จึงแยกไม่ออกที่นั่น

### stacked

- **หา GID index ของ RoCE v2 เองต่อเครื่องต่อ HCA** แทนเลข 3 ที่ฝังไว้ ซึ่งดริฟท์หลังรีบูต
  แล้ว NCCL init ค้างนิ่ง ๆ โดยไม่มีข้อความ · `docs/DGX-SPARK-VLLM-FIELD-NOTES.md:111` สั่งไว้
  ตั้งแต่แรกแต่โค้ดไม่เคยทำ · ไม่เจอแล้วดัง ไม่ตกกลับไปที่ 3
- **hub ตั้งไซต์ของตัวเองได้** — `nodes/cluster.py` จับกลุ่ม stacked ด้วย `site` และแถวของ hub
  hardcode `""` ไว้ hub จึงจับคู่กับ node ในไซต์เดียวกันไม่ได้เลย แม้ฮาร์ดแวร์ตรงกันทุกอย่าง

### healthcheck

- **`--no-healthcheck` ทั้งสี่ template** — image ของ llama.cpp ฝัง `curl localhost:8080` ไว้
  ตายตัว LMDS เลือกพอร์ตเอง container จึงขึ้น `(unhealthy)` ตลอดทั้งที่ `/health` ตอบ 200 ·
  สำหรับ SGLang อันตรายจริงเพราะ `/health` รัน prefill ทุกครั้ง · รวม DRY RUN array และ
  container downloader ที่ไม่มี API เลย

### เอกสารและสูตร

- **ถอนเพดาน "switch รองรับ 4 เครื่อง"** ที่ไม่มีที่มา — ตอนนี้มีคลัสเตอร์ 8 เครื่องเสิร์ฟอยู่จริง
  สองชุด · กฎ "≤3 ต่อสายตรง" ถูกต้อง เก็บไว้พร้อมเหตุผลจริง
- **เพิ่มหัวข้อ GPU clock latch** ที่เอกสารไม่เคยมี — EC ล็อก GPU ไว้ 631-949 MHz โดย
  `nvidia-smi` ไม่แสดงอะไรผิด แก้ได้ทางเดียวคือถอดปลั๊ก 30-60 วินาที
- **สูตร "ห้าม deploy" ตัวแรก** — `nvidia/DeepSeek-V4.1-Flash-NVFP4` 14 boot บน 4 เครื่อง
  ไม่เคยเสิร์ฟได้ · เหตุอยู่ที่ loader ของ vLLM ไม่ใช่การตั้งค่า
- **gpu-util ผูกกับจำนวน rank** — 0.80 ที่ TP4 / 0.75 ที่ TP8
- **อย่าเชื่อเลข "KV pool tokens" ที่ engine พิมพ์** — เป็น `max_concurrency × max_model_len`
- `docs/RELEASE.md` · `docs/HCA-DUAL-TEST.md` · `THIRD-PARTY-LICENSES` ใหม่

### License

- **source-available แทน proprietary** — ข้อความเดิมเขียนว่า "No license is granted to **use**"
  อ่านตามตัวอักษรแล้วไม่มีใครมีสิทธิ์รัน LMDS เลย · ตอนนี้ **1 เครื่อง = ฟรีทุกวัตถุประสงค์
  รวมเชิงพาณิชย์ · ตั้งแต่ 2 เครื่องที่บริหารร่วมกัน = ต้องมี license** · ใช้ย้อนหลังทุกเวอร์ชัน

## 0.6.1 — 2026-09-05

**สรุป 0.6.1** — แก้จากเคสจริงของลูกค้าหลังปักหมุด v0.6.0 (`7262bb3`): stacked start ที่ค้างก่อนโหลด weight ต้องบอกเองว่า
ค้างที่การจับมือข้าม node และเช็คอะไรก่อน

- **start ของ vLLM/SGLang/stacked ไม่ทับพอร์ตของโมเดลอื่นอีก + `set --fit` ไม่ทิ้งค่าที่สั่งมาด้วย** — เคสจริง
  2026-09-09 dgx-spark03 ตอนสลับโมเดล: `set --port 8355 --fit --slots 3` เจอ "ไม่พอ" แล้วไม่เขียนอะไรเลย
  แม้แต่ port · `start` ต่อจึงไปเปิดที่ :8000 ที่ embedding ยึดอยู่ → wait_health ได้ 200 จาก *ตัวนั้น* แล้ว
  รายงาน "started" ใน 17 วินาที ทั้งที่โมเดลไม่ได้ขึ้น · เพิ่ม `check_port_free` (llama.cpp มีมาตั้งแต่ ส.ค.)
  ใน 3 template ที่เหลือ · `set --fit` ที่ถูกปฏิเสธยังเขียน port/bind/ชื่อ/parser ให้ (ไม่แตะ slots/context/KV)
  · เทส `test_controller_runs_not_just_parses.py`, `test_kv_sizing.py`
- **bundle ชื่อยาวที่มีอยู่ก่อนกติกา 64 ตัว ยัง regenerate ได้** — 2026-09-09 หลัง rollout: spark-head/spark-worker
  ขึ้น "controller เก่ากว่า hub" ตลอดเพราะ `bundles refresh` ปฏิเสธ (ชื่อโฟลเดอร์ 91 ตัวไม่ตรง slug ที่ตัดแล้ว) ·
  refresh ใช้ชื่อโฟลเดอร์เดิมเป็น slug เมื่อมันขึ้นต้นด้วย slug ที่คำนวณได้ · `check_slug_name(allow_long=)` ·
  กติกาความยาวมีไว้กันชื่อ *ใหม่* ไม่ให้ push ไม่ได้ ไม่ใช่ทำให้ของเดิมซ่อมไม่ได้ · เทส `test_bundles_refresh.py`
- **clone ปลอดภัยขึ้น + บอกได้ว่าใครถือ lock ของ download** — ตรวจฟีเจอร์ "Copy to another machine" ทั้งเส้น 2026-09-09
  (clone จริง spark-head → spark-worker: 0.6 GB ใน 4.3 วิ บนสายคลัสเตอร์ · verify ผ่าน · ถอนกุญแจชั่วคราวครบ):
  เช็คเนื้อที่ปลายทางก่อนเริ่มลาก (`check_target_space` — เดิม rsync ตายกลางทางแล้วทิ้งไฟล์ครึ่ง ๆ) · ไม่ลาก
  `.download.lock`/`*.incomplete`/`*.part` ไปด้วย · controller บอก pid/คำสั่งของ process ที่ถือ lock อยู่จริง
  (เคสลูกค้า MSI11: ข้อความเดิมบอกให้ไป `ps -ef | grep` เอง) · deploy พิมพ์ path เต็มและเตือนเมื่อ slug ซ้ำหลาย
  bundle root (cwd/bundles vs ~/bundles ทำให้ได้คนละ topology) · เทส `test_clone.py`, `test_cli_deploy.py`
- **container ที่ค้นพบเองไม่ทำให้เครื่องขึ้น "ยังไม่ตรง hub"** — 2026-09-08: `vllm-gemma4` (dgx-spark01) และ
  `vllm-qwen3-122b` (msi-5) ที่คนอื่น start ไว้เอง (external, ไม่มี controller) ถูกนับในมิติ controller เป็น "ตรวจไม่ได้"
  ทั้งที่ bundle ของ LMDS ตรง template หมด · ตอนนี้แยกนับเป็น "container ที่ค้นพบเอง N (ไม่ใช่ bundle)" · เทส `test_fleet_consistency.py`
- **ชื่อ bundle จาก repo ยาว ๆ ไม่ทำให้ push ไม่ได้อีก + `lmds deploy --name`** — 2026-09-08 hub aicontrol: deploy repo
  `…-Fable-Fusion-711-Uncensored-Heretic-…-MTP-GGUF` สำเร็จ แต่กด Push to MSI10 ถูกปฏิเสธ "ชื่อโมเดล (slug) ไม่ถูกต้อง"
  เพราะ slug ยาวเกิน 64 · `slugify` ตัดที่ขอบคำให้พอดีตั้งแต่ตอนตั้งชื่อ · ข้อความ error บอกเหตุจริง (เดิมตัดโชว์ 40 ตัว
  จนดูเหมือนชื่อลงท้ายด้วยขีด) · `--name` ตั้งชื่อเองได้ · เทส `test_generator.py`
- **audit 10 เครื่องลูกค้า 2026-09-08 — 8 บั๊กที่ทำให้ test/ป้าย/ตัวนับโกหก** —
  (1) `test-tools` ล้มบ้างผ่านบ้างบนโมเดลสาย thinking (Qwen3.6 คิด 150–500+ tokens ก่อนเรียก tool · งบ 512 หมดกลางทางแล้วขึ้น
  "parser แปลไม่ออก" ทั้งที่ parser ถูก): ทั้ง 4 template ยิงที่ `temperature 0` · งบ 512 → 2048 เมื่อเห็นว่าโมเดลคิด (ตั้ง `--reasoning-parser`
  ไว้ = เริ่ม 2048 · llama.cpp เริ่ม 2048) · ยัง `finish_reason=length` = ลองปิด thinking (`chat_template_kwargs enable_thinking:false`)
  หนึ่งครั้งก่อนตัดสิน · FAIL พิมพ์ `finish_reason` + หัว `reasoning`/`content` และแยก "หมดงบก่อนเรียก tool" ออกจาก "parser/template แปลไม่ออก" ·
  (2) `test-reasoning` เคย PASS "answer 0 ตัวอักษร" เพราะหา 1591 ใน reasoning — ตอนนี้ 1591 ต้องอยู่ในคำตอบสุดท้าย · งบ 1024 → 4096 ·
  คำตอบว่าง = `WARN: คำตอบว่าง — reasoning กินงบ` exit 2 · (3) bundle embedding บน llama.cpp ที่มี mmproj (qwen3-vl-embedding-8b-gguf)
  เคยได้ `test-vision` (chat ไปหา embedding = FAIL ขยะ) — verb เลือกตาม task: embed → `test-embed` เท่านั้น · test-text/test-vision/test-tools
  ชี้ทาง · (4) ป้ายบนการ์ดผิดกับ vLLM: `image` เดาจาก `config.json` ในแคช HF (`vision_config`/`image_token_id`/`mm_*`) + argv
  `--limit-mm-per-prompt` + `multimodal.projector` ที่ adopt เขียน (gemma-4-31B-it adopt · Qwen3.6-35B-A3B-NVFP4 เคยขึ้น text/MoE) · plan
  ตั้ง modalities ให้ safetensors จาก capabilities (bundle ใหม่ได้ `test-vision`) · adopt เขียน modalities · `MTP` นับจาก argv/`bundle.args`
  (`--speculative-config`/`--spec-type`) · llama.cpp task embed ไม่อ้าง `image` (llama-server ทิ้งภาพบน `/v1/embeddings` — วัดแล้ว vector
  เท่ากัน) → ป้าย `mmproj unused` + tooltip (`feature_note`) · (5) `lmds set --context` เกิน native (1048676 > 1048576) ผ่านเงียบเมื่อ
  profile ไม่มี `native_context` — ถอยไปอ่าน `NATIVE_CONTEXT` ที่หัว controller · llama.cpp ได้ข้อความ RoPE ของตัวเอง (ไม่พูดถึง
  VLLM_ALLOW_LONG_MAX_MODEL_LEN) · `--slots` ≤ 0 ปฏิเสธ · (6) **ตั้งค่าแล้วยังไม่ restart**: inventory เทียบ `bundle.env`/`bundle.args` กับ argv
  ที่รันอยู่ (ชื่อที่เสิร์ฟ · context · slots · port · bind · gpu-util · parser · extra args) → `pending_restart` · การ์ดติดป้าย ⟳ `restart to apply`
  (hover เห็น saved/running) · `lmds ps` ขึ้น `⟳ restart to apply (…)` · `lmds node list` คอลัมน์ bundles `รอ restart N` (ทะเบียนจำ `restart_pending`)
  · summary `restart_pending` · `PUT /settings` คืน `restart_needed`/`running_served_name` · (7) llama.cpp build ปัจจุบันไม่พิมพ์บรรทัด POST ลง
  server.log → controller ส่ง `--metrics` เมื่อ build รู้จัก (`LLAMA_METRICS=0` ปิด) · inventory `usage` อ่าน `/metrics`
  (`llamacpp:prompt_tokens_total`/`tokens_predicted_total` + `launch_slot_` เป็นตัวนับคำขอ) เก็บตัวอย่างใน `usage.samples` คิดส่วนต่าง 24 ชม.
  (ตัวนับถอยหลัง = restart ตัดชุดเก่า) · vLLM/SGLang = `docker logs --since 24h` · ไม่มี `/metrics` = นับ `launch_slot_` ตั้งแต่ start · แคช 5 นาที ·
  ผู้ช่วย `usage` probe คำนวณบน hub จากแคช (unknown = "ตรวจไม่ได้" ไม่ใช่ 0) · (8) `lmds set --model-id` บอกว่าตัวที่รันอยู่ยังเสิร์ฟชื่อเดิม
  จน restart (msi-6) · เทส: `test_review_templates.py` (เซิร์ฟเวอร์ปลอม: tool_calls · คิดจนหมดงบ · หมดงบตลอด · call หลุดเป็นข้อความ ·
  reasoning ว่าง/ผิด/`<think>` ปน · llama.cpp `/v1/embeddings` · `--metrics` ใน serve-args) · `test_inventory.py` (vision จาก config/argv/adopt ·
  VL-embedding · MTP จาก argv · drift · usage 24 ชม./docker) · `test_bundle_settings.py` (RoPE · header fallback · slots · CLI set/ps/registry) ·
  `test_restart_pending_dom.py` (ป้ายบนการ์ด node + local) · `test_assistant_operator.py` (usage insight) · docs/USAGE.md

- **โมเดล reranker เป็น task ของตัวเอง (`rerank`) — ไม่ใช่ embedding อีกต่อไป** — เจ้าของ 2026-09-08: `lmds plan Qwen/Qwen3-Reranker-4B`
  ออกมาเป็น `task: embed` (เสิร์ฟ /v1/embeddings) ทั้งที่ reranker ต้องเสิร์ฟ score/rerank · inspector จับ reranker ก่อน embedding
  (pipeline_tag `text-ranking` · ชื่อ/tag rerank·cross-encoder · `*ForSequenceClassification` label เดียวใน config.json · GGUF `pooling_type` rank —
  Qwen3-Reranker ติด tag sentence-transformers และ bge-reranker เป็น text-classification จึงเคยหลุดไปเป็น embed) · planner: ทางเดิน pooling
  เดียวกับ embed (SGLang→vLLM · stacked ปฏิเสธ · context ≤ 32k · ไม่มี tool/reasoning · KV pin = slots × KV(context) × 1.2) + Qwen3-Reranker
  ของแท้ได้ `--hf-overrides '{"architectures":["Qwen3ForSequenceClassification"],"classifier_from_token":["no","yes"],"is_original_qwen3_reranker":true}'`
  (rule-based ใส่ · harden เติมให้แผนจาก LLM · ซ้ำเก็บตัวแรก · allowlist เพิ่ม `--hf-overrides`, `--reranking`) · vLLM controller:
  `--runner pooling --convert classify` + bundle แนบ `score_template.jinja` (prompt ตาม model card · สำเนาจาก vLLM v0.20.1 = NGC 26.05) mount ให้
  `--chat-template` (`SCORE_TEMPLATE=""` ปิด) · llama.cpp: `--reranking` · verb ใหม่ `test-rerank` (query 1 + เอกสาร 3 ไทย/อังกฤษ — ชิ้นที่เกี่ยวข้อง
  ต้องได้อันดับหนึ่ง พิมพ์คะแนน · exit 2 เรียงผิด) · `test-text` บน reranker บอกให้ใช้ `test-rerank` · `client-config` มี `endpoint`/`score_endpoint`
  · `lmds deploy --task rerank` · MODEL_PROFILE `features.rerank` → ป้าย "rerank (qwen3)" · หน้าเว็บ: การ์ดขึ้น `RERANK`/`EMBED` · ปุ่ม `test-rerank`
  (local + node) · หน้า deploy บอกว่าเป็น reranker/embedding ก่อนกดยืนยัน · ปุ่ม brain ไม่ขึ้นกับ reranker · ผู้ช่วย `run_test` รับ `test-embed`/`test-rerank`
  และ `model_recommend` รู้จักโจทย์ rerank · สูตร `Qwen/Qwen3-Reranker-4B` และ `-8B` (NGC vLLM 26.05 · `max_num_seqs 8` · validated_on pending —
  deploy บน dgx-spark04 2026-09-08) · **แก้พลอย:** `test-embed` ไม่เคยอยู่ใน `KNOWN_COMMANDS` ของ inventory → ปุ่มบนหน้าเว็บไม่ขึ้นให้ bundle
  embedding ทั้งที่ controller มีคำสั่ง · เทส `test_rerank_mode.py` (ตรวจจับ · แผน · harden · pin · controller ทั้งสอง engine + `test-rerank` PASS/FAIL
  กับเซิร์ฟเวอร์ปลอม · profile/inventory/recipe/assistant) · docs/USAGE.md §4.10 (curl `/v1/rerank` `/v1/score` · n8n/LangChain/LlamaIndex/Open WebUI)
- **gpu-util 0.3 พอดีต้องผ่าน validate ของ controller** — พบตอนทำ rerank 2026-09-08: sizing ตั้งพื้น gpu-util เทียบเท่าไว้ที่ 0.3
  (`max(0.3, …)`) ให้โมเดลเล็ก (bge-reranker 2 GB · Qwen3-Embedding-0.6B) แต่ controller vLLM/SGLang/stacked ตรวจ `> 0.3` → start ตาย
  "invalid --gpu-util: 0.3 (ต้องอยู่ระหว่าง 0.3 ถึง 0.98)" ทั้งที่ข้อความบอกว่า 0.3 ใช้ได้ · เปลี่ยนเป็น `>= 0.3` ทั้ง 3 template · เทส `test_rerank_mode.py`
- **ค่าตั้งต้น KV pin ตอน deploy ลด gpu-util ให้เท่าที่ใช้จริงด้วย** — dgx-spark04 2026-09-08: Qwen3-Embedding-8B ได้ pin 22 GiB
  แต่ gpu-util ยัง 0.85 → start ล้ม "Free memory 66/121 GiB is less than desired 103 GiB" ขณะ Qwen3.6 รันอยู่ ทั้งที่ต้องการ
  39 GB · `apply_default_pin` ตั้ง gpu_memory_utilization = need/total + 2% (เหมือน `set --fit`) · เทส `test_kv_sizing.py`
- **ผู้ช่วยเป็น operator ของฟลีต ไม่ใช่แค่กล่องถามตอบ** — เจ้าของ 2026-09-07: "ช่วยเพิ่มความสามารถของ AI assistant ในระบบหน่อย …
  ไม่แน่ใจว่าจะมีแค่ไว้ถามตอบเอง" · แคตตาล็อก (`assistant/catalog.py`) ขยายเป็น 21 probe / 25 action ที่ครอบงานประจำทั้งสาย:
  probe ใหม่ `fleet_consistency` (ตรง hub 3 มิติ — คำนวณบน hub จากแคช, unknown = "ตรวจไม่ได้" ไม่ใช่ผ่าน) · `fit_preview` (lmds fit) ·
  `last_failure` (บรรทัด error จริงจาก server.log/docker logs แบบ explain_crash) · `runtime_info` · `bench_results` · `model_recommend`
  (จัดอันดับโมเดลที่ *มี weight แล้ว* ตามโจทย์ coding/ไทย/vision/tools/uncensored/long-context จาก inventory + recipes บอกว่าอยู่เครื่องไหน
  เหลือที่เท่าไร — `assistant/insight.py`) · `usage` · `weights_on_disk` · action ใหม่ `set_fit` `set_slots` `set_served_name` `stop_to_fit`
  `update_runtime` `regenerate_controller` `bundles_refresh` `node_install` (hub เท่านั้น) `enable/disable_autostart` `remove_model`
  (risk high · ค่าตั้งต้น `--keep-weights`) `run_test` (test-text/tools/vision/reasoning/score) `model_download` `push_bundle` `deploy_plan` และ
  `deploy_model` ที่ policy ขยายเป็น แผน → push → download → start → test-text → test-tools ในตั๋วเดียว (slug ตาม `rulebased.slugify`) ·
  ทุก action ใช้ CLI/controller ตัวเดียวกับปุ่มบนหน้าเว็บ ผ่านตั๋วอนุมัติเดิม · ตั๋วมี `default_mode` (ลบถาวร → ยังไม่ทำ · หลายขั้น → ทีละขั้น)
  และ `destructive` ที่ "แก้เลย" ต้อง `confirm:true` · ขั้นที่ล้มได้ `result.explain` จาก `last_failure` แปะมาให้ · router รับ context
  {node, slug} ของการ์ดที่ผู้ใช้เปิดอยู่ (`POST /api/assistant/chat` body `context`, ตรวจกับทะเบียน/รูป slug ก่อน) และ prompt เรียงงานหลายขั้น ·
  `GET /api/assistant` คืน `capabilities` (ชิปตัวอย่าง 5 กลุ่ม) + `brain.from_fleet` · SSE เพิ่ม `suggest` ("ทำอะไรได้ต่อ" กฎล้วนจาก probe ที่ใช้) ·
  **สมองจากฟลีต**: `POST /api/assistant/brain {node, slug}` + ปุ่ม **🧠 Use as assistant brain** บนการ์ด vLLM/llama.cpp/SGLang ที่รันอยู่
  (local + node) ตั้ง `openai-compat` ชี้ IP:port ของ bundle ด้วย served name ผ่าน `Settings.set_provider` เดิม (`assistant/brain.py`) ·
  `lmds config set-provider openai-compat --from-model <slug> [--node]` · หัวกล่องแชทบอก `🧠 spark-head · nemotron` · หน้าเว็บ: การ์ด
  "What the assistant can do" + ปุ่ม ? · แถบ Quick asks ตามการ์ดที่แตะ · ชิปทุกตัวเติมช่องพิมพ์ไม่ส่งเอง · ปุ่มตั๋วผูก data-* แทน onclick ·
  playbook เพิ่ม §4b (unified memory, KV pin แทน gpu-util, context ÷ slots, ตรง hub 3 มิติ, runtime ต้องรู้ arch, guard dirty-hub/sudo/keyring)
  + §4c อ้าง probe ทุกตัวเลข ห้ามประดิษฐ์ · งบ prompt 32K · เทส `test_assistant_operator.py`, `test_assistant_api.py`, `test_assistant_dom.py`
  · docs/USAGE.md §2 ผู้ช่วย
- **Fit นับ RAM ฝั่ง host ของ llama.cpp native ด้วย** — dgx-veerasiam 2026-09-07: gemma-4-12b ถือ GPU 17.7 GB + VmRSS 11.2 GB
  (mmap weight ค้างใน unified memory) แต่ inventory นับแค่ GPU → Fit เห็นว่ายังเหลือที่ทั้งที่ `free` บอก used 119/124 GB
  และเริ่ม swap · `memory_by_slug` รวม VmRSS ของ process · เทส `test_inventory.py`
- **llama.cpp: การ์ดบอก context "ต่อ request"** — 2026-09-07 dgx-veerasiam: ตั้ง context 131,071 slots 2 แล้ว Score บอก
  ctx max 65,536 เพราะ llama.cpp แบ่ง `--ctx-size` ให้ทุก slot เท่ากัน (`n_ctx_slot`) · inventory ส่ง `slots` +
  `context_per_request` (อ่านจาก argv ที่รันอยู่: `--parallel`/`--max-num-seqs`) · การ์ดขึ้นป้าย `65,536/request` พร้อมวิธีแก้
  (context = ต่อ request × slots หรือ slots 1) · เทส `test_inventory.py`, `test_fleet.py`
- **Fit — ตั้ง slots/context/KV ให้พอดี ไม่ต้องคำนวณเองอีก (CLI · เว็บ · pin ตั้งต้นตอน deploy)** — เจ้าของ 2026-09-07:
  "ค่าที่ทำให้รัน 2 model บน vllm ผ่าน … ct = 262144 แต่ slot, gpu util จะตั้งค่าอย่างไรให้พอดี" · สูตรเดียวที่ `fit/sizing.py`:
  RAM = weights (ที่โหลดจริง) + overhead 3 + KV pin · pin = slots × KV เต็ม context × 1.2 → `--kv-cache-memory` · ใช้ได้ = total − 12 OS ·
  ใส่ได้เมื่อ Σ ทุกโมเดล ≤ ใช้ได้ · โมเดลที่รันอยู่อ่านค่าจริงจาก log ของ vLLM (`Model loading took` / `GPU KV cache size`) จึง
  แก้ตัวเองได้ (Nemotron hybrid: config 8 KiB/token · จริง 5.3) · `lmds fit <slug>` (dry run) · `lmds set <slug> --fit [--slots N]
  [--context C]` เขียน slots/context/gpu-util เทียบเท่า/pin (แทน `--kv-cache-memory` เดิม) · ไม่พอ = ไม่เขียน บอกว่าลด slots เหลือ
  เท่าไรหรือหยุดตัวไหน · `lmds node run <node> set <slug> --fit` · เว็บ: การ์ด vLLM/llama.cpp (ในเครื่อง + node) แสดงตาราง +
  แถบซ้อนทั้งเครื่อง (OS · โมเดลอื่น · ตัวนี้ · ว่าง) แทนบรรทัด gpu-util เดิม + ปุ่ม **Fit** (`POST /api/models/{slug}/fit`,
  `/api/nodes/{name}/models/{slug}/fit` — node สั่ง `lmds fit --json` บนเครื่องนั้น) เสนอ restart · ช่อง gpu-util ปิดเมื่อ pin แล้ว ·
  "Cannot start now" ไม่ขึ้นให้โมเดลที่รันอยู่แล้ว (เคยนับหน่วยความจำของตัวมันเองเป็นไม่ว่าง — inventory รายงาน `memory_gb`
  ต่อโมเดลจาก compute-apps) · deploy บน unified: bundle vLLM ใหม่ได้ pin ตั้งต้นตามสูตรแทน gpu-util 0.85 (cap ตามที่เหลือ ·
  ถือคำขอเต็ม context ไม่ได้ → ลด context) บันทึก `MODEL_PROFILE.yaml → memory.sizing` · recipe ที่ตั้ง pin เอง (GLM) ไม่แตะ ·
  เทส `test_kv_sizing.py` (ตัวเลขจริงจาก spark-head/spark-worker), `test_fit_dom.py`, `test_memory_line.py` · docs/USAGE.md 4.2e
- **regenerate controller ระหว่าง Update ไม่ทำสคริปต์ที่กำลังรันพัง + container โหลด weight ไม่ถูกนับเป็น bundle** —
  2026-09-07 dgx-veerasiam: `bundles refresh` เขียนทับ controller ที่ `download` กำลังรัน → bash อ่านไฟล์ใหม่ต่อจาก
  offset เดิม "syntax error near unexpected token" rc=2 · renderer เขียน temp แล้ว rename (inode ใหม่) · `lmds-dl-*`
  ถูกข้ามใน discover (เคยโผล่เป็น bundle "dl-…" แล้ว fleet consistency บอกตรวจไม่ได้) · เทส `test_generator.py`, `test_fleet.py`
- **Update ทั้งฟลีตหยุดรอ keyring ของเครื่องเดียว** — 2026-09-07 spark-head: `lmds config show` ที่ install.sh เรียกค้าง
  10 นาทีใน D-Bus Secret Service (desktop keyring) → `lmds node install --all` ค้างที่เครื่องแรก · อ่าน keyring มีเวลาจำกัด
  (`LMDS_KEYRING_TIMEOUT` ค่าตั้งต้น 5 วิ) · `LMDS_NO_KEYRING=1` ข้าม keyring · install.sh เรียก config show ด้วย
  ตัวเลือกนี้ + `timeout 30` · เทส `test_secrets.py`
- **log แบบเกือบ realtime (Follow) ทั้งเว็บและ CLI — เห็น error ตอนมันเกิด ไม่ต้องกด logs ซ้ำ ๆ** — เจ้าของ 2026-09-07:
  "ส่วนของ log ทำให้เป็นการแสดง detail แบบเกือบ realtime ได้ไหม user จะได้ดูว่า error อะไรด้วย แทนการกด 1 ครั้งแสดง 1 รอบ" ·
  (1) controller ทั้ง 4 แบบรับ `logs [N] [-f|--follow|follow]` (stacked: `logs worker -f` ตาม worker ทุกตัวผ่าน ssh พร้อมกัน ·
  llama.cpp native ใช้ `tail -F` ตามชื่อไฟล์ รอด restart/หมุน log) · รัน child เบื้องหลัง + trap TERM/INT/HUP/PIPE ให้ docker logs/tail
  ตายพร้อม controller (ใน trap `wait` ของ child ที่โดน TERM คืน 143 ต้อง `|| true` ไม่งั้น set -e ตัดก่อน exit 0) · ไม่มี container/
  ไฟล์ log = บอกบรรทัดเดียวแล้วจบ 0 ไม่วนรอ · (2) hub SSE `GET /api/models/{slug}/logs/stream` และ
  `/api/nodes/{name}/models/{slug}/logs/stream` (`?tail=200&worker=0|1`, token ทาง `?token=` เหมือน `/api/events`) — `lmds.web.logstream`:
  spawn `controller logs N -f` หนึ่ง process ต่อสาย · keepalive ทุก 15 วิ · ตัดบรรทัดที่ 2000 ตัว · **ปิดสาย = ฆ่า child ทั้ง process group**
  · เพดาน 3 สาย/โมเดล 12 สาย/hub → 429 พร้อมเหตุผล · ทาง node ใช้ `ssh.stream(hold_stdin=True)` + `follow_wrap` (ปลายทาง
  `cat >/dev/null; kill $p` เมื่อ stdin ปิด — sshd ไม่ส่ง HUP ให้ session ไม่มี tty) ไม่ใช่ `nodes.run` ที่หมดเวลา 60 วิ ·
  (3) หน้าเว็บ: แผง Logs มีปุ่ม **▶ Follow / ■ Stop** ข้างปุ่ม one-shot · จุดสถานะ live · auto-scroll ที่หยุดเมื่อเลื่อนขึ้นไปอ่าน
  (ชิป ↓ jump to latest) · เก็บ 3000 บรรทัด · ล้างตอนต่อใหม่ (restart = แผงสะอาด) · บรรทัด `ERROR`/`Traceback`/`error loading model`/
  `unknown model architecture`/`CUDA out of memory`/`failed` สีแดง · สายหลุดขณะโมเดลยังรันต่อใหม่ครั้งเดียว · **start/restart เปิดแผง
  Follow ให้เอง** (โหมด boot: ทนสายจบจนคำสั่งจบ เพราะช่วงแรกยังไม่มี container) — ทั้งการ์ดในเครื่องนี้และการ์ด node (ปุ่ม `▶ follow`
  + กล่อง `.nlive` แยกจากผลคำสั่ง · stacked มี checkbox **worker**) · (4) CLI: `lmds logs <slug> -f` ใช้ `logs -f` ของ controller
  เมื่อมี (`fleet.follow_argv`, bundle เก่า fallback docker logs -f / tail -F) · `lmds node ctl <node> <slug> logs -f` ห่อด้วย follow_wrap
  ถือ stdin และ Ctrl-C จบสะอาด (ปิด ssh, exit 0) · smoke จริง 2026-09-07: spark-head vLLM docker (`nvidia-nemotron-3-super-120b`)
  + spark-worker llama.cpp native (`qwen3-8-flash-next-uncensored-gguf`) ตามสด 5 วิ ไม่ทิ้ง child · เทส `test_logs_follow.py`
  (controller harness + uvicorn จริงเพราะ TestClient ตัดสายไม่ได้ + CLI) · `test_logs_follow_dom.py` (แผง Follow ใน DOM ย่อส่วน)
- **hub ที่เป็น control-plane ไม่ถูกนับว่า runtime "ตรวจไม่ได้"** — 2026-09-07 หลัง rollout 3 มิติ ทุก node ตรงครบแต่การ์ด
  Fleet consistency ขึ้น hub เป็น warn เพราะ hub ถือ bundle GGUF ไว้ push โดยไม่มี llama.cpp/GPU · มิติ runtime ของ
  control-plane = n/a · เทส `test_fleet_consistency.py`
- **inventory อ่านเลข build ของ llama-server รุ่นใหม่ได้** — rollout 3 มิติรอบแรก 2026-09-06 ทุกเครื่องขึ้น
  `llama.cpp build ?` เพราะ regex จับได้แต่แบบเก่า `version: 10495 (3dc7285b4)` ขณะที่ b10xxx+ พิมพ์
  `version: 0.1.2-dev (build 10495, commit 3dc7285b4)` · เทส `test_inventory.py`
- **Update path: "ตรง hub" ต้องผ่าน 3 มิติ (code · controller · runtime) · regenerate controller เก่าแบบออฟไลน์ใน Update ·
  prepare-runtime ไม่ downgrade build กลาง** — audit Update path 2026-09-06: spark-worker รายงาน "พร้อมแล้ว — ตรง hub" ครบ 14 เครื่อง
  แล้ว start ตายด้วย `unknown model architecture: 'qwen4exp'` เพราะ "ตรง hub" เทียบแค่ commit ของ lmds · install.sh ไม่แตะ
  `~/bundles` (46/47 ใบบน node เป็น controller 0.3.0–0.6.0) ไม่แตะ `~/src/llama.cpp` (6 commit ต่างกันใน 9 เครื่อง) · หน้าเว็บพิมพ์
  "matches the hub" จาก exit 0 ของ install · hub dirty=8 ส่ง commit ไปแต่ตัวเองรัน working tree · lock ของ msi-3/msi-4/dgx-veerasiam
  เก่ากว่า build จริง → "Run prepare-runtime" = downgrade ทุก bundle บนเครื่อง · แก้:
  (1) **นิยามเดียว** `fleet/consistency.py`: CODE = commit ตรง + ติดตั้งแล้วรันของที่ติดตั้ง + hub ไม่มีไฟล์แก้ค้าง · CONTROLLER = ทุก
  bundle มี `template_hash` (sha256 ของ `generator/templates/*.j2` ที่ renderer ฝังใน MODEL_PROFILE.yaml และ `TEMPLATE_HASH=` หัว controller)
  ตรงกับของ hub — ไม่ใช่เลข version (0.6.0 ↔ 0.6.1 ที่ template ไม่เปลี่ยน = ตัวเดียวกัน · ไม่มี hash = เก่าแน่ · adopt = n/a) · RUNTIME = ทุก
  bundle llama.cpp `runtime_arch.supported == true` (null = "ตรวจไม่ได้" ไม่ใช่ผ่าน) · `lmds node install [--all]` พิมพ์ 4 บรรทัดต่อเครื่อง
  (code / controllers / runtime / สรุป) พิมพ์ "ตรง hub ✓" เฉพาะเมื่อ ok ครบ · สรุปท้าย `อัปเดตครบ N · ตรง hub n · controller ค้าง n (…) ·
  runtime ค้าง n (…) · ตรวจไม่ได้ n` · exit 1 เมื่อมีเครื่องไม่ตรง · ปุ่ม **Update** บนเว็บตัดสินจาก probe ซ้ำ (`inventory?refresh=true`
  + `/api/fleet/consistency`) ไม่ใช่ exit 0 และ job install `on_done` → `STORE.force(name)` (การ์ดไม่โชว์ของเก่าอีก 15 วิ)
  (2) **agent info ส่งหลักฐานทั้ง 3 มิติ**: `host.lmds_installed_commit` · `host.source_dirty` · `host.template_hash` ·
  `host.runtimes.llamacpp[]` = {dir, build, commit, date, lock, lock_state ok|missing|stale|ahead, used_by, stamp} ต่อ LLAMA_CPP_DIR ที่
  bundle อ้าง (`llama-server --version` + `git log -1` — ไม่ fetch ไม่ docker run · แคชตาม mtime) · `host.images[]` = {ref, digest, created}
  เฉพาะ image ที่ bundle อ้าง (`docker image inspect`) · `models[].generated_by/script_version/template_hash/controller{state,reason}/
  runtime{engine,mode,image,image_pin,llamacpp_dir}` · summary `controllers_stale`/`runtime_stale` · ทะเบียน `status_from_probe` เก็บ
  `controllers_stale`, `runtime_stale`, `llamacpp_build` (0 ไม่ถูกตัดทิ้ง · node เก่าไม่ส่ง = ไม่เขียนทับ) → `lmds node list` มีคอลัมน์
  bundles/llama.cpp โดยไม่ SSH
  (3) **hub dirty guard**: `prepare_install`/`POST /api/nodes/{n}/install` ปฏิเสธ (HubDirtyError / 409) เมื่อ hub มีไฟล์แก้ค้าง พร้อม
  รายชื่อไฟล์ — `--force` / `force:true` ยืนยัน · เทสรันบน checkout ที่แก้ค้างได้ (conftest ปิด dirty ให้ เทสที่ตั้งใจเปิดเอง)
  (4) **`lmds bundles refresh [--all] [--if-older] [<slug>]`** regenerate controller จากแผนใน MODEL_PROFILE.yaml + ตารางไฟล์จากหัว
  controller เดิม (MODEL_FILES/EXPECTED_SIZES/SHAS · SHARD_FILES/SIZES · ASSET_*) **ออฟไลน์** ไม่ถึง HF ไม่เรียก LLM (ต่างจาก `lmds rebuild`)
  · เก็บของเดิมเป็น `<name>.replaced-<stamp>` ทุกครั้ง · bundle.env/bundle.args/cluster.env คงเดิม · ผ่าน quality gates ไม่งั้นคืนของเดิม ·
  `generated_by: lmds adopt` ข้าม · profile ≤0.4.0 ขาดคีย์ = "controller-stale (ต้อง lmds rebuild ออนไลน์)" ไม่ล้มทั้งงาน · เติม
  `gguf_architecture` ให้ profile เก่าจาก `architecture` (hub ติดป้าย runtime older ได้ก่อน download) · สคริปต์ install บน node
  (`_INSTALL_FROM_BUNDLE_SCRIPT`) และ self-update ของ hub เรียก `bundles refresh --all --if-older` ต่อจาก install.sh (lmds เก่าไม่มีคำสั่ง
  = บอกแล้วไปต่อ) · เว็บ: ปุ่ม **regenerate controller** ต่อการ์ด (`POST /api/models/{s}/regenerate`, `POST /api/nodes/{n}/models/{s}/regenerate`)
  + chip `controller 0.5.1 → regenerate`
  (5) **runtime ใน Update**: หลัง install ถ้า bundle ไหน `runtime_arch.supported == false` `node install` รัน `LLAMA_CPP_UPDATE=1 prepare-runtime`
  ให้ (บอกว่า 10–15 นาที · `--no-runtimes` ข้าม) แล้ว probe ซ้ำ · ปุ่ม Update ทำเหมือนกันเป็นขั้นที่มองเห็น
  (6) **prepare-runtime ไม่มีวันถอยหลัง** (audit runtime §4.4): lock = ขั้นต่ำที่พิสูจน์แล้ว ไม่ใช่ commit ที่ต้อง build เป๊ะ · build ที่มี
  ใหม่กว่าหรือเท่ากับ lock (`git merge-base --is-ancestor <lock> <build>`) = ใช้ที่มี ไม่ build ซ้ำ lock เลื่อนตาม · build เก่ากว่า lock = เคสเดียวที่
  checkout lock มา build · ไม่มี lock แต่มี build = ใช้ที่มี (msi-5) · lock เก่าใต้ RUN_DIR ย้ายมาเป็นขั้นต่ำโดยไม่ downgrade · พิมพ์
  `build กลาง=X · lock=Y · action=reuse|upgrade|build` · stamp `$LLAMA_CPP_DIR/build/lmds-build.json` {commit, build, date, cuda_arch,
  built_by, at} · เตือนก่อน build ทับขณะ llama-server จากโฟลเดอร์นี้รันอยู่ พร้อมชื่อ bundle ที่ใช้ร่วม · หลัง health ผ่าน `server.meta` ได้
  `runtime_commit=`/`runtime_build=`/`runtime_dir=` และ lock รีเฟรชเป็น commit ที่เสิร์ฟจริง · ปุ่ม "Run prepare-runtime" ของ hub จึงปลอดภัย
  (7) **ฟลีต**: `lmds fleet check [--json]` + `GET /api/fleet/consistency` (ฟังก์ชันเดียวกัน · แคช/ทะเบียน · ไม่ SSH · exit 1 เมื่อมีแดง) ·
  การ์ด **Fleet consistency** บนหน้าภาพรวม (เครื่อง | code | controllers | runtime · แถวแดงคลิกไปการ์ด · ปุ่ม "Regenerate stale
  controllers (n)" / "Update runtimes (n)") · chip ระดับเครื่อง `controllers N stale` / `llama.cpp 10495 · 08-18` (แดงเมื่อไม่รู้จัก arch) ·
  Needs attention: "≠ hub" เป็น warn (เดิม info) + `controller stale` · doctor finding `controller-stale` WARN fix `lmds bundles refresh <slug>`
  (8) เก็บกวาด: `lmds set --image` บน bundle llama.cpp native ปฏิเสธพร้อมทางที่ใช้ได้จริง (เดิม no-op เงียบ) · `inventory.KNOWN_COMMANDS`
  ไม่มี `doctor` (ไม่ใช่คำสั่งของ controller) · เทส `test_fleet_consistency.py`, `test_bundles_refresh.py`, `test_node_version_label.py`,
  `test_install_ship.py`, `test_inventory.py`, `test_doctor.py`, `test_review_templates.py`, `test_console_shell.py` (ปุ่ม Update ใน DOM จริง),
  `test_llamacpp_runtime_arch.py` (never-downgrade / build-when-older / stamp / migrate lock / server.meta)
- **llama.cpp เก่ากว่าโมเดล — ตรวจก่อน start · อธิบาย crash · prepare-runtime อัปเดตเอง · hub ติดป้าย+ปุ่มแก้** — เคสจริง 2026-09-06
  spark-worker: `qwen3-8-flash-next-uncensored-gguf` (arch `qwen4exp` — upstream เพิ่ม 27 ส.ค. 6c84c7d5d #27742) บน build llama.cpp
  10495 ของ 18 ส.ค. ในโฟลเดอร์กลาง `~/src/llama.cpp` → hub เห็นแค่ `failed (exit 1)` + "หยุดก่อน health ผ่าน" ส่วน
  `unknown model architecture: 'qwen4exp'` อยู่ใน server.log · ไม่มีชั้นไหนถามว่า build รู้จัก arch ของไฟล์ไหม และ `runtime.lock`
  เป็นของ bundle ใครของมันทั้งที่ build ใช้ร่วมกัน (node นี้ไม่มี lock เลย) · แก้: controller llama.cpp มี `check_architecture`
  (อ่าน `general.architecture` จากหัว GGUF ด้วย python3 stdlib แล้ว grep -F ตาราง arch ใน libllama/llama-server ของ build ·
  docker mode ถาม image ที่ pin) — `start` ทั้งสองโหมดหยุดพร้อมบอก arch · รุ่น build (`llama-server --version` + วันที่ commit) ·
  คำสั่งแก้ (`LLAMA_CPP_UPDATE=1 <ctl> prepare-runtime` / `lmds set --image`) · `LMDS_SKIP_ARCH_CHECK=1` ข้ามได้ · verb ใหม่
  `check-runtime` · `explain_crash` แบบเดียวกับ vLLM: ดึงบรรทัดจริงจาก server.log (เฉพาะรอบนี้ — ไม่หยิบซากรอบก่อน) พร้อม hint
  สำหรับ unknown architecture / OOM / tensor ไม่ตรง · `prepare-runtime` อ่าน lock จาก `$LLAMA_CPP_DIR/build/runtime.lock`
  (ข้าง build ที่ทุก bundle เห็น · ย้ายจาก lock เก่าใต้ RUN_DIR ให้) และ **build ใหม่เองเมื่อ build ที่ lock ไว้ไม่รู้จัก arch**
  · build แล้วยังไม่รู้จัก = บอกว่า upstream ยังไม่มี ไม่แนะให้วนซ้ำ · `MODEL_PROFILE.yaml` จด `model.gguf_architecture`,
  `runtime.native_build`, `runtime.min_llamacpp` (ตาราง arch→commit เท่าที่เคยชน) · doctor `architecture` ใช้ตัวตรวจร่วม
  (`llamacpp_arch_support`: native สแกน lib · docker ถาม image แล้วจดผลไว้) และแนะคำสั่งของ controller แทน `git pull` ตรง ๆ
  ที่ข้าม lock · `lmds agent info` ส่ง `runtime_arch` ต่อโมเดล (รู้ได้ตั้งแต่ก่อน download จาก profile) → หน้าเว็บติดป้าย
  **runtime older than model** บนการ์ด + เตือนที่ Needs attention + ปุ่ม **update runtime** (`/api/nodes/{n}/models/{s}/ctl/update-runtime`
  และ `/api/models/{s}/run/update-runtime` = prepare-runtime ที่ตั้ง `LLAMA_CPP_UPDATE=1`) · `lmds repair` ต่อด้วย prepare-runtime
  ใหม่เมื่อ build เก่ากว่าโมเดล · เทส `test_llamacpp_runtime_arch.py` (controller ใต้ bash กับ llama-server/docker/git/cmake
  ปลอม · doctor · inventory · routes · profile)
- **GLM-5.3-Flash รอบสอง: pin KV กัน swap + CUDA graph · MTP ใช้กับ checkpoint uncensored ไม่ได้** — 2026-09-06 spark-head+worker:
  สูตรแรก (gpu-util 0.85 + eager) ทำให้เครื่องใช้ RAM 115/121 GiB และ swap 4 GB (unified memory: vLLM คิดว่ามี 103 GiB ให้ใช้)
  · จะเปิด MTP ตามชุมชนแต่ checkpoint orcarouter (และ coolbho3k) **ไม่มีเลเยอร์ MTP** (layers 0–44 ทั้งที่ config บอก
  num_nextn_predict_layers 1) มีเฉพาะ RedHatAI → เลิก · แทนด้วย `--kv-cache-memory 3758096384` (pin KV 3.5 GiB = 469K tokens,
  context ไม่มีผลกับ RAM อีก) และตัด `--enforce-eager` (CUDA graph +0.5 GiB) → decode 10.3 tok/s (เดิม 9.0) stress 8 คน 27.4 tok/s ·
  `--kv-cache-memory` เข้า allowlist vLLM · สูตรทั้ง 3 ตัวอัปเดต · `nodes.run` decode ด้วย errors=replace (output ที่ `cut`
  ตัดกลางอักขระไทยเคยทำให้ระเบิด UnicodeDecodeError) · เทส `test_audit_stacked_plan.py`, `test_nodes.py`
- **GLM-5.3-Flash NVFP4 รันได้แล้วบน 2× DGX Spark — สูตรในระบบ** — ทีมตรวจสอบ/monitor 2026-09-06: vLLM stock/nightly และ
  image `glm53-flash` ของ Red Hat ตายตอน warm-up `pe_dim must be 64 for fp8_ds_mla` เพราะบน SM121 มี sparse-MLA backend ตัวเดียว
  (`FLASHINFER_MLA_SPARSE_SM120`) ที่บังคับ KV layout ของ DeepSeek แต่ GLM ใช้ MLA แบบ NoPE · image ชุมชน
  `ghcr.io/tonyd2wild/vllm-glm53-flash@sha256:d77d375c…` (sm121-v8, patch FP8 NoPE MLA cache สำหรับ GB10) + kv fp8_e4m3 + marlin +
  block 2304 + eager + ctx 262144 (524288 ชน `persistent_topk oversubscribe` 48 SM) + parser glm47/glm45 → /health ผ่าน,
  test-text/tools/reasoning ผ่าน, KV 913K tokens, decode 9 tok/s, stress 8 คน 30.7 tok/s · สูตรครอบ orcarouter/RedHatAI/coolbho3k ·
  `known_broken` ยกเว้นเมื่อแผนใช้ image นี้ (ประเมินหลัง harden เลือก image สุดท้าย) · explain_crash ชี้ image ชุมชน ·
  regression test ว่า serving key นอกฟิลด์ (moe_backend/block_size/enforce_eager/trust_remote_code) กลายเป็นแฟล็กถึง engine ·
  เทส `test_audit_stacked_plan.py`
- **check_architecture ถาม registry ของ vLLM เองก่อน ไม่ใช่แค่ transformers** — เคสจริง 2026-09-05: image เฉพาะของ Red Hat
  `vllm/vllm-openai:glm53-flash-arm64-cu130` (ตัวเดียวที่มี kernel ของ GLM-5.3-Flash) มี transformers 5.15.1 ซึ่ง CONFIG_MAPPING_NAMES
  ไม่มี glm5_next แต่ vLLM รู้จัก Glm5NextForConditionalGeneration ใน ModelRegistry ของตัวเอง → controller หยุด "โมเดลใหม่กว่ารันไทม์"
  ทั้งที่ควรปล่อย · ตอนนี้ส่งทั้ง model_type และ architectures[0] เข้าไป ถาม `ModelRegistry.get_supported_archs()` ก่อน แล้วค่อย
  transformers · ข้อความบอกรุ่นทั้งสอง · ทั้ง stacked และ vLLM เดี่ยว · `test_architecture_check_trusts_vllm_registry_when_transformers_is_too_old`
- **GLM-5.3-Flash (glm5_next) เตือนตั้งแต่วางแผนว่ายังรันไม่ผ่าน** — ทดสอบจริง 2026-09-05 บน spark-head+worker: orcarouter
  190 GB โหลด/sync/verify ผ่านหมด แต่ vLLM ตายตอน warm-up `pe_dim must be 64 for fp8_ds_mla` ทั้ง nightly dev388 และ dev437
  (KV layout ของ DeepSeek V3.2 ถูกเลือกให้โมเดล DSA ทุกตัว kernel รับเฉพาะ rope dim 64) · checkpoint อื่น (coolbho3k ที่ผู้ทำ
  patch vLLM เอง · REAP50 · pruned 62 GB) สถาปัตยกรรมเดียวกัน · `ARCHS_KNOWN_BROKEN` + `known_broken()` → harden ใส่คำเตือน
  บรรทัดแรกของแผน (หน้าเว็บ/CLI เห็นก่อนกด deploy) · ถอดออกเมื่อมี image ที่รันผ่าน
- **GLM-5.3-Flash (glm5_next) บน spark-head+worker: ตายตอน warm-up `pe_dim must be 64 for fp8_ds_mla`** — vLLM nightly 4 ก.ย.
  เลือก KV layout ของ DeepSeek V3.2 ให้โมเดล DSA ทุกตัว แต่ kernel รับเฉพาะ rope dim 64 · explain_crash เดิมจับคำว่า ds_mla แล้ว
  แนะให้ตั้ง KV fp8 (ผิดเคส) → ตอนนี้จับ `pe_dim must be` ก่อน บอกว่า image ยังไม่รองรับ MLA ของโมเดลนี้ ต้องใช้ vLLM ใหม่กว่า ·
  ลูกค้าเจอเพิ่ม: `lmds set --extra-args` ยอมรับ flag ที่ controller เป็นเจ้าของ (`--tensor-parallel-size` ฯลฯ) → ปฏิเสธแล้ว ·
  `fleet/manager.py` ลบไฟล์ของ root บน worker ผ่าน `docker run` ต้อง `--entrypoint rm` (image vLLM entrypoint ไม่ใช่ shell)
- **สถาปัตยกรรมใหม่ (glm5_next / qwen4_exp / nemotron_h) ได้ image nightly ตั้งแต่วางแผน** — เคสจริง 2026-09-05
  spark-head: `orcarouter/GLM-5.3-Flash-Uncensored-NVFP4` (glm5_next) ได้ image NVFP4 ตัวเดิม (vLLM 0.28.0) → check_architecture
  หยุด "โมเดลใหม่กว่ารันไทม์" ทั้งที่ nightly `f5df5cc…` (transformers 5.16.1) รู้จักและรันผ่านแล้วกับ Qwen3.8/Nemotron ·
  `ARCHS_NEEDING_NIGHTLY` + `needs_nightly()` → `default_image(nightly=True)` ทั้ง rule-based และ harden fallback ·
  ข้อความของ check_architecture เคยพิมพ์ `{{ slug }}` ดิบ (อยู่ในบล็อก raw) → `${SLUG}`
- **cluster apply เปิด ufw ให้สายคลัสเตอร์เอง + doctor/inspect เตือนเมื่อไฟร์วอลล์กัน** — เคสจริง 2026-09-05 ลูกค้า
  (cynbangkok): IP สายเร็วครบ ping ถึง แต่ worker log `DistNetworkError: The client socket has timed out … (10.100.184.2, 25000)`
  = ufw บน head กัน TCPStore ของ worker · `sudo ufw allow in on enp1s0f1np1` แล้วขึ้นใน 7 นาที · ตอนนี้ `apply_plan` มีขั้น
  "firewall: allow cluster interfaces" (ufw active = `ufw allow in on <iface>` ต่อ interface · ไม่ active = บอกว่าไม่ต้องทำ) ·
  `diagnose_network` (runner) เพิ่ม finding `firewall`: `sudo -n ufw status` อ่านได้ → เช็ค rule ต่อ interface · อ่านไม่ได้แต่
  `/etc/ufw/ufw.conf` บอก ENABLED=yes → เตือนให้ดูเอง · `/api/cluster/inspect` ส่ง runner แล้ว ขั้น Cabling check ของ wizard
  จึงเห็น · explain_crash จับ "socket has timed out" ฝั่ง worker · RUNBOOK/USAGE §8
- **pip WARNING "~/.cache/pip … not owned or is not writable" ตอนอัปเดต node** — เคสจริง 2026-09-05 spark-head: `~/.cache`
  ทั้งโฟลเดอร์เป็นของ root ตั้งแต่ sudo ครั้งเก่า (ก.ค.) pip จึงสร้าง `~/.cache/pip` ไม่ได้ แคช wheel ปิด ติดตั้งช้าและขึ้น
  WARNING ทุกรอบ (ติดตั้งสำเร็จอยู่ดี) · ฟอร์ม **Fix permissions** บนการ์ดเครื่องคืน `~/.cache` (ตัวโฟลเดอร์) และ
  `~/.cache/pip` ให้ผู้ใช้ด้วย · ขั้น prereq ใต้ sudo ตอน Set up คืน `.cache/pip`/`.cache` หลังติดตั้งเหมือน `.local/share/lmds`
- **stacked start บอกทันทีเมื่อ head ค้างก่อนโหลด weight** — เคสจริง 2026-09-05 ลูกค้า (cynbangkok · Nemotron-3-Super
  stacked บน 10.100.184.x): รอ /health 8 นาที หน่วยความจำ head 7/122 GB (ยังไม่แตะ weight) แล้วอีก 20 นาทีล้มโดยไม่มี
  อะไรบอกว่าค้างที่การจับมือข้าม node · ตอนนี้ `_rendezvous_stuck_hint` หลัง `STUCK_HINT_AFTER` (240 วิ): log head ไม่มี
  บรรทัดโหลด weight → พิมพ์ท้าย log ของ head และ worker ทุกตัว · ping สองทางบน IP สายเร็ว · head เปิด MASTER_PORT หรือยัง
  (`ss -ltn`) · ลำดับที่ต้องเช็ค (ufw/iptables · NCCL_SOCKET_IFNAME · NCCL_IB_DISABLE=1 · NCCL_DEBUG=INFO) — เตือนครั้งเดียว
  และเมื่อครบ STARTUP_TIMEOUT ก็ผ่าน `explain_crash` + hint เดิมก่อน die · โหลด weight อยู่จริง = เงียบ ·
  `explain_crash` รู้จัก `DistStoreError: … waiting for clients. 1/2 clients joined` (worker ไม่เคยต่อเข้า head:MASTER_PORT)
  → บอกให้ `nc -zv` จาก worker, ดู ufw บน head, เทียบ --master-addr กับ serve-args ·
  `tests/test_audit_stacked_controller.py`

**Audit stacked รอบ 2 — ตัววางแผน / fit / recipes / inspector** (2026-09-05 · ทุกข้อมีเทสที่ล้มก่อนแก้)

- **[สูง] fit คิดว่า KV ของ stacked หารจำนวนเครื่องได้เสมอ — โมเดล MLA/GQA เล็กถูกเสนอ context เกินจริง 2 เท่า** — DeepSeek-V4 (kv_heads=1) บน 2×Spark ถูกเสนอ 524,288 แต่ vLLM แบ่ง KV ตาม kv_heads: หัวเดียวแบ่ง 2 rank ไม่ได้ → **ทุกเครื่องถือสำเนาเต็ม** (`num_kv_heads = max(1, kv_heads // tp)`) → ที่ 524,288 ต้องมี 44 GB/เครื่อง แต่งบต่อเครื่องมี 32 GB → "No available memory for the cache blocks" ตอน profiling · Qwen3-Coder-Next (kv_heads=2) บน stacked-4 โดนเหมือนกัน · ตอนนี้ `kv_replication(dims, nodes)` ใน analyzer คูณค่าต่อ token ทั้งคลัสเตอร์ (`kv_bytes_per_token` ที่หน้าเว็บ/profile หารด้วยจำนวนเครื่องจึงได้ค่าต่อเครื่องที่ถูก) + โน้ตบอกว่าเป็นสำเนา · `fit/memory.py` (ladder/advise/max_context ของหน้า settings) คิดสำเนาด้วย — เดิมบอก "รับได้ 2 คน" ทั้งที่ได้คนเดียว · GQA ที่หารลงตัว (kv_heads ≥ N) ค่าเดิมทุกประการ · `test_kv_cache_of_an_mla_model_is_replicated_on_every_tp_rank_not_split`
- **fit เทียบ KV ขั้นต่ำของ vLLM (2 GB) จากยอดรวมคลัสเตอร์ ไม่ใช่ต่อเครื่อง** — งบ KV รวม 3 GB บน 2 เครื่อง = เครื่องละ 1.5 GB ซึ่ง profiling run ไม่พอ แต่ยอดรวมผ่านเกณฑ์ → รายงาน fits-reduced-context แล้ว start ไม่ขึ้น · ตอนนี้เทียบ `kv_budget/nodes` พร้อมบอกตัวเลขต่อเครื่อง · `test_stacked_min_kv_headroom_for_vllm_is_checked_per_node`
- **โมเดลที่ native context สั้นกว่าขั้นล่างสุดของบันได (4,096) ถูกตอบ needs-smaller-quant** — embedding เล็ก (MiniLM native 512, 90 MB) บนเครื่อง 128 GB: หา step ≤ 512 ไม่เจอ → "KV เหลือพอแค่ ~13,213,942 tokens (ต่ำกว่า 4,096)" · ตอนนี้ native < 4,096 และหน่วยความจำพอเต็ม native = fits ที่ native · `test_a_model_whose_native_context_is_below_the_ladder_still_fits`
- **[สูง] env marlin ของ NVFP4 หายเมื่อสูตรมี image แต่ image นั้น *ไม่ได้ถูกใช้*** — สูตร sync จาก controller ที่ลูกค้า `lmds set --image registry.local:5000/vllm:custom` → registry ไม่อยู่ใน allowlist harden ถอยไป image NVFP4 ตัวกลาง แต่ `apply_nvfp4_defaults` เห็น "สูตรมี image" ก็ข้าม env → JIT cutlass FP4 ตายตอน start · สูตรที่ image ผูกกับ RTX (`image_for: [discrete]`) และสูตรของ engine อื่นก็โดน · ตอนนี้เว้นเฉพาะเมื่อ `recipe.image == plan.runtime.image_ref` · `test_nvfp4_env_is_applied_when_the_recipe_image_is_not_the_one_in_the_plan`
- **[สูง] harden ปล่อย image ที่ "อยู่ใน allowlist/tag มีจริง" แต่รู้อยู่แล้วว่าไม่มี kernel ให้โมเดลนี้** — LLM เสนอ `nvcr.io/nvidia/vllm:26.05-py3` ให้ NVFP4 บน Spark (ptxas `cvt .e2m1x2` — env marlin อย่างเดียวไม่พอกับ image นั้น) หรือเสนอ image NVFP4 ตัวเดิม 61fc… ให้ glm5_next/qwen4_exp/nemotron_h (check_architecture หยุดก่อน start) → ผ่านทุกด่าน · ตอนนี้ `_replace_kernel_less_image` เปลี่ยนเป็น image ที่พิสูจน์แล้ว (NVFP4 → 61fc… · nightly arch → f5df5cc…) พร้อมเหตุผล · bf16/fp8 บน nvcr คงเดิม · สูตรที่รันผ่านจริงชนะเสมอ · `test_harden_replaces_a_known_but_kernel_less_image_for_nvfp4_on_a_spark`
- **image_pin ที่ LLM ใส่มาเองถูกเชื่อทั้งดุ้น** — `image_pin: sha256:มโน` → harden เห็นว่ามี pin แล้วไม่ resolve → template เขียน `vllm/vllm-openai@sha256:มโน` → pull "manifest unknown" ทุกครั้ง · และ `apply_recipe` เปลี่ยน image_ref ทับของ LLM แต่ pin ของ image เก่าติดมา (repo ใหม่ + digest เก่า) · ตอนนี้ `_harden_image_pin`: digest ในชื่อ image = คำตอบ · pin ที่ตรงกับที่ registry ตอบ = คงไว้เงียบ ๆ · ยืนยันไม่ได้ = ทิ้งแล้วใช้ค่าของ registry/tag · apply_recipe ล้าง pin เมื่อเปลี่ยน image · `test_an_image_pin_from_the_llm_or_a_stale_plan_is_not_trusted`
- **context เกิน native เมื่อ fit ไม่มีเพดานให้** — Hub ไม่รายงานขนาดไฟล์ → `recommended_context=None` → harden ไม่ clamp → LLM ตั้ง 262,144 ให้ Llama-3.3-70B (native 131,072) → controller ปฏิเสธตอน validate/vLLM ตายที่ ModelConfig ทั้งที่ native อยู่ในรายงาน · ตอนนี้ vLLM/SGLang clamp ที่ native เสมอ (llama.cpp ยกเว้น: --ctx-size เป็น pool ของทุก slot เกิน native ได้) · `test_context_never_exceeds_native_even_when_fit_has_no_ceiling`
- **embedding + stacked หลุดมาทาง LLM** — rule-based ปฏิเสธคู่นี้ตั้งแต่ 0.6.0 แต่แผนจาก LLM harden แค่ตั้ง task=embed + topology=stacked → render ด้วย template stacked ที่ไม่มีโหมด pooling = chat server ให้โมเดล embedding เงียบ ๆ · ตอนนี้ harden ยก PlanError ข้อความเดียวกับ rule-based (web แปลงเป็น 422 อยู่แล้ว) · `test_embedding_plus_stacked_is_refused_on_the_llm_path_too`
- **`find_recipe` เทียบ prefix โดยไม่หยุดที่ขอบชื่อ** — `match: zai-org/GLM-4.7-Flash` ตั้งใจครอบ `…-Flash-NVFP4` แต่ครอบ `…-Flashlight`/`…-FlashX` ที่เป็นคนละโมเดลด้วย → ได้ image/env/parser ของโมเดลอื่นเงียบ ๆ · ตอนนี้ prefix ต้องจบที่ `- _ . /` หรือท้ายชื่อ · `test_recipe_prefix_matches_only_at_a_name_boundary`
- **[สูง] NVFP4 ที่ตั้งชื่อแบบ NVIDIA (`…-FP4`) หรือ config บอกแค่ `quant_method: modelopt` ไม่ถูกนับเป็น NVFP4** — `nvidia/Llama-3.3-70B-Instruct-FP4` / `nvidia/DeepSeek-R1-FP4`: config.json ของ ModelOpt บอก `quant_method: modelopt` (quant_algo อยู่ใน hf_quant_config.json ซึ่งเดิมอ่านเฉพาะเมื่อ config ไม่มี quantization เลย) และ llm-compressor บอก `compressed-tensors` + `format: nvfp4-pack-quantized` → inspector รายงาน "modelopt"/"compressed-tensors" · `is_nvfp4` จับแค่คำว่า nvfp4 → บน Spark ได้ nvcr ไม่มี FP4 kernel + ไม่มี env marlin → ptxas ตายตอน start · ตอนนี้ inspector เอา `quant_algo` > `format` ที่บอก fp4 > `quant_method` และเติมจาก hf_quant_config เมื่อค่ายังเป็นแค่ "modelopt" · `families.looks_nvfp4` (ที่เดียว ใช้ทั้ง planner และ fleet.suggest) จับ token `fp4`/`nvfp4` ในชื่อ + quantization · MXFP4 (gpt-oss) ไม่นับ (kernel คนละชุด) · `test_nvidia_fp4_naming_and_modelopt_config_are_recognised_as_nvfp4`
- **served_model_name ยังชนกันข้ามเจ้าของ แม้โฟลเดอร์แยกแล้ว (0.6.1)** — `ucbye/X` (single) + `nvidia/X` (stacked) ได้ slug `x` / `x-nvidia` แต่ทั้งคู่เสิร์ฟชื่อ `x` → gateway (LiteGate/bifrost) ที่รวมโมเดลทั้งฟลีตด้วยชื่อเห็นสองตัวชื่อเดียวกัน route มั่ว · ตัดสินใจ: ชื่อที่เสิร์ฟ *ค่าตั้งต้น* ของ bundle ที่ต้องเลี่ยงชื่อโฟลเดอร์ ให้ตามโฟลเดอร์ (`x-nvidia`) พร้อมคำเตือน + วิธีคืนชื่อเดิม (`lmds set <slug> --model-id x`) · bundle แรก/ชื่อที่ผู้ใช้ตั้งเองไม่แตะ · `test_a_second_owner_of_the_same_model_name_gets_its_own_served_name`


**Audit stacked รอบ 2 — controller stacked** (2026-09-05 · ทุกข้อมีเทสที่ล้มก่อนแก้)

- **`doctor` ของ stacked ไม่เคยรันสคริปต์ตรวจ torch/vllm/GPU ในคอนเทนเนอร์** — บนเครื่องจริงพิมพ์แค่ Image/ID แล้วจบ 0
  ทั้งที่ควรมี torch/cuda/gpu/vllm ตามมา · heredoc ถูกส่งให้ `docker run … --entrypoint python3 IMAGE -` โดยไม่มี `-i`
  docker จึงไม่ต่อ stdin ให้คอนเทนเนอร์ python3 ได้สคริปต์ว่างแล้วออก 0 เงียบ ๆ (บั๊กเดียวกับ verify-worker ที่แก้ใน 0.6.0
  แต่ doctor ตกหล่น) · เติม `-i` · `test_doctor_actually_runs_its_probe_inside_the_image`
- **`restart --tool-parser <ชื่อ>` บน stacked ไม่ทำอะไร** — test-tools แนะข้อความเดียวกับ single ("ลองใหม่: restart
  --tool-parser <ชื่อข้างบน>") แต่ parse_options ของ stacked ไม่รู้จัก `--tool-parser`/`--reasoning-parser` → flag ตกไป
  REMAINING_ARGS แล้วถูกเมิน restart ด้วย parser เดิม ผู้ใช้วนอยู่ที่เดิม · เพิ่มทั้งสอง flag (รูป `=` ด้วย) + บรรทัดใน usage ·
  `test_tool_and_reasoning_parser_flags_work_like_on_the_single_controller`
- **คำสั่งที่ไม่รู้จักคืน exit 0** — `<ctl> repair` / พิมพ์ผิด → พิมพ์ usage แล้วจบ 0 · hub อ่าน exit code แล้วรายงาน job
  ว่าสำเร็จทั้งที่ไม่ได้ทำอะไร · `_reject_unknown_verb`: usage แล้ว die "ไม่รู้จักคำสั่ง" (help/--help/-h/ไม่ใส่ ยังคืน 0) ·
  `test_an_unknown_verb_fails_instead_of_printing_usage_with_exit_0`
- **start ซ้ำขณะโมเดลรันอยู่ → "port 8000 ถูกใช้อยู่ — stop ตัวที่ชนก่อน"** ทั้งที่ตัวที่ชนคือ head ของ bundle นี้เอง ผู้ใช้
  ไปไล่หาตัวที่ชนไม่เจอ · ตรวจ `docker ps --filter name=^<head>$` ก่อนด่านพอร์ต → "bundle นี้รันอยู่แล้ว — status / restart" ·
  `test_start_on_a_running_bundle_says_restart_not_port_conflict`
- **สอง stacked bundle บน head คู่เดียวกัน: MASTER_PORT 25000 และพอร์ต 18000 ของ worker ชนกันโดยไม่มีใครเช็ค** — `--network
  host` ทำให้ตั้ง `--port` คนละพอร์ตได้แต่ MASTER_PORT (TCPStore) และพอร์ตภายในของ vLLM headless เป็นค่าคงที่ · ตัวที่สอง
  ผ่านด่านพอร์ต API แล้วไปตาย "address already in use" หลังปล่อย worker ไปแล้ว · `_assert_ports_free` เช็คสามจุด: API_PORT
  บน head · MASTER_PORT บน head · `WORKER_API_PORT` (ใหม่ · ค่าเดิม 18000 · แก้ได้ทาง env/bundle.env) บน worker ทุกตัวผ่าน
  ssh `ss -tln` · ข้อความบอกว่าชนกับใครและเปลี่ยนพอร์ตอย่างไร · `test_start_refuses_when_the_master_port_or_the_worker_port_is_taken`
- **ssh สะดุดครั้งเดียวระหว่างรอ health = ฆ่า head ที่โหลดมาชั่วโมง** — ระหว่างรอ /health controller ถาม worker ทุก
  WORKER_CHECK_INTERVAL ผ่าน ssh · ssh ที่ timeout/ต่อไม่ติดชั่วคราว (สาย management กะพริบ · sshd ยุ่ง) คืนค่าว่างซึ่งถูกอ่านว่า
  "worker ตาย" → `docker rm -f head` ทิ้งทั้งที่ทั้งสองฝั่งโหลด weight อยู่ดี ๆ · ตอนนี้แยก exit 255 ของ ssh (ตัว ssh เองล้ม)
  ออกจาก "container ไม่รัน": 255 = ไม่รู้สถานะ → WARN แล้วลองรอบถัดไป ไม่แตะ head · ใช้ทั้งด่านหลัง WORKER_INIT_WAIT และ
  ในลูป health · `test_a_flaky_management_ssh_during_health_wait_does_not_kill_the_head`
- **เขียน worker.sh บน worker ไม่ได้ → ออกเงียบด้วยข้อความดิบของ bash ฝั่งโน้น** — `/tmp/lmds-<slug>` ถูกไฟล์/user อื่นยึด
  `mkdir -p && cat >` ล้ม แล้ว set -e ทิ้งสคริปต์โดยไม่มีชื่อเครื่องไม่มีทางแก้ · รวม chmod เข้าไปในคำสั่งเดียวและ die บอก worker,
  path และคำสั่งล้าง (`sudo rm -rf /tmp/lmds-<slug>`) ก่อน container ตัวไหนจะถูกเปิด ·
  `test_a_worker_script_that_cannot_be_written_is_explained_before_any_container_starts`
- **`docker run` ของ head ล้ม → worker headless ทุกตัวถูกทิ้งให้ค้างรอ head ที่ไม่มีวันมา** (nvidia runtime หาย · daemon
  สะอึก) · เดิม set -e ออกด้วยข้อความของ docker เปล่า ๆ worker ยึด GPU ไว้จน start รอบหน้า · ตอนนี้ `_stop_workers` แล้ว die
  บอกวิธีเช็ค GPU runtime (`docker run --rm --gpus all <image> nvidia-smi`) · `stop` ใช้ helper เดียวกัน ·
  `test_a_head_that_fails_to_launch_stops_the_workers_it_already_started`
- **`props` ไม่ส่ง API key** — เปิด API_KEY แล้ว `/v1/models` ตอบ 401 → curl -f ล้ม → pipefail → exit 1 เงียบ ทั้งที่
  status/test-* ส่ง key · `test_props_sends_the_api_key_like_status_does`
- **repo gated: download ดึง image 20-30 GB ให้เสร็จก่อนค่อยบอกว่าไม่มี HF_TOKEN** — ย้ายด่าน token ขึ้นก่อน ensure_image ·
  `test_download_checks_the_gated_token_before_pulling_a_30gb_image`
- **`remove -y` ลบไฟล์ของ root บน worker ไม่เคยสำเร็จ** — ทางสำรอง `docker run <image แรกที่เจอ> rm -rf …` ใช้ entrypoint
  ของ image ซึ่งบน worker มีแต่ image vLLM (entrypoint = `vllm serve`/python) → `rm -rf` กลายเป็น argument ของ vllm → ล้ม →
  "ยังเหลือบน worker … ลบเอง" ทุกครั้ง · ตอนนี้ `--entrypoint rm` และใช้ `VLLM_IMAGE` ของ bundle ก่อน (มีบน worker แน่จาก
  prepare-runtime) ถอยไป image อื่นเมื่อไม่มี · `test_remove_deletes_root_owned_leftovers_with_a_real_rm_entrypoint`
  · **หมายเหตุถึง lead**: ฝั่ง head ใน `fleet/manager.py` (~บรรทัด 1361 · ขั้นลบบน worker ของ `lmds remove`) ใช้ท่าเดียวกัน
  โดยเลือก alpine/busybox/ubuntu/debian ก่อน — เครื่องที่มีแต่ image vLLM จะล้มแบบเดียวกัน ควรใส่ `--entrypoint rm` ด้วย
- **stop/status/logs ยัง ssh ไป 10.100.152.2 (เครื่องตัวอย่าง) เมื่อยังไม่มี cluster.env** — ด่านของ dispatcher ปล่อยสามคำสั่งนี้
  ผ่าน (hub เรียกบ่อย) แต่ข้างในยังวน ssh ไป worker ตัวอย่าง: ค้าง ConnectTimeout 10 วิ × 2 ต่อ worker และถ้ามีเครื่อง
  10.100.152.2 อยู่จริงในไซต์ก็ไปสั่ง `docker rm -f` บนเครื่องคนอื่น · start ไม่มีทางผ่านโดยไม่ตั้งค่า จึงไม่มี container ของ bundle นี้
  ให้หยุดที่นั่นอยู่แล้ว · stop ข้าม worker พร้อมบอก · status พิมพ์ "(ยังไม่ตั้งค่าคลัสเตอร์)" แทนการถาม · `logs worker` die
  พร้อม `lmds node cluster --write` · `test_stop_status_and_logs_do_not_ssh_to_the_example_worker`
- **`--bind <IP เฉพาะ>` แล้ว start ไม่เคย health** — ทุกจุด (รอ /health · status · info · props · test-text · ชุด python
  test-tools/test-reasoning/test-vision/bench/stress) ยิง 127.0.0.1 ตายตัว · vLLM ที่ผูก `--host 10.2.1.195` (เฉพาะสาย
  management) ไม่ฟัง loopback → รอจนครบ STARTUP_TIMEOUT (ชั่วโมงกว่า) แล้วรายงาน "ไม่ health" ทั้งที่เซิร์ฟเวอร์ขึ้นแล้ว ·
  `LOCAL_API_HOST` คำนวณหลัง parse_options (0.0.0.0/127.0.0.1/localhost → 127.0.0.1 · IP เฉพาะ → IP นั้น) export ให้สคริปต์
  python อ่านจาก env · usage บอกว่าชุดทดสอบคุยตาม `--bind` · `test_a_specific_bind_address_is_used_for_health_status_and_the_test_suite`
- เล็กน้อยที่แก้ไปพร้อมกัน (ไม่มีเทสแยก): `start` ตรวจ `_require_non_root` ก่อน `ensure_image` (เดิม sudo start ดึง image
  20 GB เสร็จก่อนค่อยปฏิเสธ)


- `rsync --append-verify` กับ shard ที่เปลี่ยนบน Hub: blob ใน HF cache ตั้งชื่อตาม sha256 ของเนื้อหา → shard ใหม่ = ไฟล์ใหม่
  ไม่มีทางถูก append ต่อของเก่า · `.incomplete` ถูก exclude · snapshot เป็น symlink ที่ rsync `-a` คัดลอกเป็น symlink
- `set -Eeuo pipefail`: ไม่พบ `local x=$(cmd)` ที่กลืน exit code (ทุกที่แยก `local` กับ assignment) · `(( ))` เปล่าที่คืน 1
  เมื่อค่าเป็น 0 มีเฉพาะใน `_same_subnet` ซึ่งเป็น return value โดยตั้งใจ · ตัวแปรจาก cluster.env v2 ทุกตัวอ้างผ่าน `${X:-}`
- Go template (`{{.State.Running}}` ฯลฯ) ทุกตัวอยู่ใน `{% raw %}` · `WORKER_API_PORT` ที่เพิ่มอยู่นอก raw แต่ไม่มี `{{`
- `bundle.env`/`bundle.args`/flag: ลำดับ flag > env > ไฟล์ ยังถูกต้องหลังเพิ่ม `--tool-parser` (parse_options ทับหลัง source)


- `src/lmds/fleet/manager.py` ~1361: ขั้นลบไฟล์ของ root บน worker ของ `lmds remove` ใช้ `docker run "$img" rm -rf` โดยไม่ใส่
  `--entrypoint rm` — เครื่องที่มีแต่ image vLLM ล้มเงียบเหมือนที่ controller เคยเป็น
- `single-vllm-controller.sh.j2`: `*) usage ;;` คืน 0 กับคำสั่งที่ไม่รู้จักเหมือนกัน (ไม่ใช่ helper ที่ต้องเหมือนกัน จึงไม่แตะ) ·
  และ `wait_health`/status ยิง 127.0.0.1 ตายตัวเหมือน stacked ก่อนแก้ — ถ้าจะให้ `--bind <IP>` ใช้ได้กับ single ต้องทำแบบ
  `LOCAL_API_HOST` เดียวกัน
- rsync ไป worker: path ปลายทางที่มีช่องว่าง (`WORKER_HF_HOME="/data/my hf"`) จะถูก shell ฝั่ง worker แตกคำ — ต้องใช้
  `--protect-args`/`-s` ถ้าจะรองรับ (DGX ไม่มีเคสจริง จึงไม่แตะ)


**Audit stacked รอบ 2 — hub orchestration + คอนโซล** (2026-09-05 · ทุกข้อมีเทสที่ล้มก่อนแก้)

- **wizard ตั้งค่าเครือข่ายมองไม่เห็นความคืบหน้าระหว่าง apply + ขั้น firewall (0.6.1) ไม่มีติ๊ก** — ลูกค้ากด Apply แล้ว
  ติ๊กต่อเครื่องเป็น "·" กับ log "Started…" อยู่หลายนาทีทั้งที่ hub กำลังเขียน netplan/ping/pair · wizard อ่าน `steps` จาก
  `GET /api/cluster/apply/{id}` แต่ route นั้นส่งแค่ `{id, running, job, result}` (result มาตอนจบ) → เทสหน้าเว็บผ่านเพราะ
  fetch ปลอมส่ง `steps` ให้ · ตอนนี้ hub สะสม step แบบโครงสร้างจาก progress ของ `apply_plan` แล้วส่ง `steps` ตั้งแต่งานเดิน ·
  ขั้น "firewall: allow cluster interfaces" เคยตกสาขา else ของ `_net_step_lines` → log ขึ้น `[a] pair SSH — firewall: … : paired`
  (อ่านผิดเรื่อง) → `[a] firewall: ok — ufw active — allowed in on enp1s0f1np1` และ `CNW_JOB_STEPS` มีหมวด firewall ของตัวเอง
  (ติ๊กระหว่าง verify addresses กับ ping) · เทส `test_apply_status_streams_structured_steps_and_names_the_firewall_step` +
  `test_wizard_ticks_the_firewall_step_live_while_apply_runs`
- **deploy stacked-4 จากหน้าเว็บจบด้วย 400 ทุกครั้ง** — wizard เลือก worker ได้ตัวเดียว · analyze บอกว่า "ที่เหลือเติมตอนเขียน
  cluster.env" แต่ `select_members` ถือว่า worker ที่ระบุต้องครบพอดี → `built for 4 machines … 1 worker was chosen` แล้วโน้ตของ
  analyze ยังบอกให้ไปแก้ `WORKER_IPS` เอง · ตอนนี้ worker ที่ระบุได้ rank ก่อน (ตามลำดับที่ระบุ) แล้วเติมที่เหลือจากกลุ่มตาม rank
  (`lmds cluster write --worker` ระบุไม่ครบก็เติม · ระบุเกินยังปฏิเสธ) · `/api/cluster/write` คืน `workers` แล้ว wizard pair ssh
  กับ **ทุกตัว** ที่ลง cluster.env ไม่ใช่แค่ตัวที่เลือกในช่อง (`pairClusterSsh` รับลิสต์ · body `workers`) · โน้ต analyze บอกว่า
  ระบบเติมให้ · เทส `test_a_wizard_that_picks_one_worker_for_a_four_node_bundle_gets_the_rest_from_the_group` +
  `test_the_wizard_pairs_every_worker_that_cluster_env_names` + `test_analyze_note_for_a_four_node_target_says_the_wizard_fills_the_rest`
- **ทะเบียนค้าง IP เก่าไม่หยุด push — cluster.env ชี้ IP ที่ไม่มีใครถือ แล้ว start ค้างที่ NCCL init** — `check_cluster_ip` ตอบ
  `mismatch` (interface ไม่มี IP นั้นแล้ว: เปลี่ยน IP หลัง apply/แก้มือ/พิมพ์ผิด) แต่กลุ่มยัง `ready` เพราะ blocker มีแค่
  missing/duplicate/split · doctor เห็นแต่ push/wizard ไม่เคยถาม doctor · ตอนนี้ `cluster_groups` ใส่ blocker `stale-ip`
  (mismatch/link-local) และ `slow-link` (IP บนสาย <25G) → กลุ่ม not ready หัวรั้วบอกเครื่องพร้อม IP ที่การ์ดถือจริง ·
  `select_members`/`/api/cluster/write`/`node push` ปฏิเสธด้วย `stale-ip: <ชื่อ>` · เทส `test_a_stale_cluster_ip_blocks_the_group_and_the_cluster_env_write`
- **`lmds cluster show` ตายด้วย KeyError กับกลุ่มที่ตั้งชื่อเองแต่ไม่มีวงร่วม** — CLI เรียบเรียง blocker ด้วย `dict[kind]` ตรง ๆ
  รู้จักแค่ 3 รหัส · `no-shared-fabric` (มีมาตั้งแต่ 0.5) ทำให้คำสั่งล้มทั้งตาราง (และ `stale-ip` ใหม่ก็จะล้มเหมือนกัน) · `.get`
  พร้อมข้อความไทยของทุกรหัส · หน้าเว็บมีประโยคของ `no-shared-fabric`/`stale-ip`/`slow-link` ด้วย · เทส
  `test_cli_cluster_show_survives_blocker_kinds_it_did_not_map`
- **ปุ่ม sync-worker / verify-worker / logs-worker จากหน้าเว็บสั่ง controller เดี่ยว** — เคสจริง spark-head
  (`nvidia-nemotron-3-super-120b-a12b-nvfp4`): deploy single ก่อนแล้ว deploy stacked ทับก่อน renderer จะรู้จัก `.replaced-*` →
  โฟลเดอร์มีทั้ง `-single.sh` กับ `-stacked.sh` · hub เลือกด้วย `ls ./*-single.sh ./*-stacked.sh | head -1` = single เสมอ →
  "unknown command" · ตอนนี้เลือกตาม `topology:` ใน MODEL_PROFILE.yaml (เหมือน `fleet._pick_controller`) · `.replaced-*` ไม่ถูกหยิบ ·
  เทสรันสคริปต์ที่ hub ส่งจริงใต้ bash ทั้งสามกรณี `test_controller_buttons_pick_the_controller_the_profile_names`
- **download บนการ์ด head หลัง push ไม่ต่อ sync-worker เมื่อแคชยังไม่เห็น bundle** — hub ต่อ `sync-worker && verify-worker`
  ให้เฉพาะเมื่อแคชของ refresher บอกว่า bundle stacked · หลัง push แคชเพิ่งถูก `force` ยังไม่ทันสำรวจ (การ์ดยังไม่มี bundle นี้)
  → ได้ `lmds repair` เปล่า ๆ แล้ว start ตายที่ worker "snapshot missing" · ตอนนี้ตัดสินบน node จาก MODEL_PROFILE
  (`if grep topology: stacked … then sync-worker && verify-worker`) — bundle เดี่ยวไม่แตะ worker · แคชใช้แค่ตั้งชื่องาน ·
  เทสรันคำสั่งจริงใต้ bash กับ `lmds` ปลอม `test_download_on_a_stacked_head_syncs_the_worker_even_when_the_cache_has_not_seen_the_bundle`
- **`/api/cluster/write` ไม่ส่ง `on` = เขียน cluster.env ลงสำเนา bundle บน hub ที่ไม่มีวันถูกรัน** — สคริปต์/ผู้ช่วยที่เรียก API
  ตรงได้ไฟล์ผิดเครื่อง · ไม่ระบุ = head (bundle ที่รันจริงอยู่ที่นั่นเสมอ) · ส่ง `""` = hub ตามเดิม · เทส
  `test_cluster_write_defaults_to_the_head_when_on_is_omitted`
- **worker ที่ login คนละ user ได้ SSH_USER ของตัวแรกเงียบ ๆ / head กับ worker คนละ user ไม่มีใครเตือน** — controller มี
  `SSH_USER` ค่าเดียว · `build_cluster_env` หยิบ user ของ worker แรก → rank 2 ตายด้วย Permission denied ที่ sync-worker ·
  ตอนนี้ `ClusterEnvError` บอกทั้งสอง user · doctor เพิ่ม `ssh-user` (เตือน): head login เป็น A worker เป็น B → controller
  rsync ไป `/home/A/.cache/huggingface` บน worker (WORKER_HF_HOME default = HF_HOME ของ head) ซึ่ง B อาจไม่มี พร้อมคำสั่งตั้ง
  `WORKER_HF_HOME` · `cluster-env-match` เทียบ `SSH_USER` ในไฟล์กับทะเบียนด้วย (ไฟล์เก่าที่ไม่มีคีย์ปล่อยผ่าน) · เทส
  `test_cluster_env_refuses_workers_that_log_in_as_different_users` + `test_doctor_warns_when_head_and_worker_log_in_as_different_users`
- **stanza ssh ของ head ครอบแค่ cluster_ip — ring 3 เครื่อง ssh ไป worker rank 2 ทาง IP อีกสายไม่หยิบกุญแจ** — cluster.env v2
  ให้ head ถึง rank 2 ด้วย `HEAD_TO_WORKER_IP_2` (คนละสาย/คนละ IP กับ cluster_ip ในทะเบียน) แต่ `Host` ใน ~/.ssh/config มีแค่
  cluster_ip + host บริหาร → Permission denied ทั้งที่ pair รายงานผ่าน · ตอนนี้ครอบ IP ของทุกสายใน `cluster_links` · เทส
  `test_ssh_config_stanza_covers_every_link_ip_of_the_worker`
- การ์ดโมเดลบน hub: หัวข้อ "Stacked (2 nodes)" เขียนตายตัว → ใช้ `cluster.nnodes` ของ bundle · เทส
  `test_the_local_model_card_says_how_many_nodes_the_stacked_bundle_spans`
- เอกสาร: USAGE §3.3b (4 เครื่องจากหน้าเว็บ · stale-ip/slow-link · download ต่อ sync เสมอ · bundle สอง controller) ·
  FLEET §5 (blocker ใหม่ · เติม worker · user เดียวกัน · doctor `ssh-user` · cluster-env-match เทียบ SSH_USER) ·
  RUNBOOK §2 (`lmds cluster write`) และ §6 (stale-ip · ufw · SSH_USER เก่า)

- `src/lmds/web/state.py::decorate_stacked` เทียบ `worker_ips` ของ head กับ `cluster_ip` ในทะเบียนเท่านั้น — ring 3 เครื่อง
  (cluster.env v2) worker rank 2 ถูกอ้างด้วย IP อีกสาย (`HEAD_TO_WORKER_IP_2` ≠ cluster_ip) → เงา "stacked worker of head"
  ไม่ขึ้นบนการ์ดเครื่องนั้น และป้ายบน head โชว์ IP ดิบแทนชื่อ · ควรทำ map จาก `cluster_links[].ip` ทุกสายด้วย
- `src/lmds/inventory.py::read_cluster_env` (node side) อ่านแค่ `WORKER_IPS` — พอเพราะ v2 ยังเขียน WORKER_IPS เหมือนกัน
  แต่ถ้าวันหน้าเลิกเขียนคีย์เก่าจะพัง (แค่บันทึกไว้)
- controller template: `WORKER_HF_HOME` default = `$HF_HOME` ของ head — ถ้า SSH_USER ≠ user ของ head path บน worker ผิด
  (doctor เตือนแล้ว) · ถ้าจะให้ controller derive จาก `~$SSH_USER` บน worker เอง ต้องแก้ใน `stacked-vllm-controller.sh.j2`


## 0.6.0 — 2026-09-04

**สรุป 0.6.0** — รอบตรวจทั้งระบบในวันเดียว: (1) **คอนโซล 0.6** — app shell เมนูซ้าย/รายละเอียดตรงกลาง
router แบบ hash หน้าภาพรวมพร้อม "Needs attention" หน้าเครื่อง/ไซต์/โมเดลทั้งฟลีต เมนูเป็นอังกฤษทั้งหมด
ฟอนต์ Geist อยู่ในแพ็กเกจ ฟอร์มตั้งค่าเหลือช่องหลักและพับ Advanced (ค่าขั้นสูงส่งเฉพาะตอนเปิด ไม่จำข้ามครั้ง)
กล่อง Update ทำ hub → node ครบ · (2) **review/audit ทั้งระบบ** — backend · web · CLI/controller · stacked
(plan · controller · orchestration) ทุกข้อมีเทสที่ล้มก่อนแก้ใน `tests/test_review_*.py` / `tests/test_audit_*.py` ·
(3) **โหมด embedding** — `task: embed` ตรวจจับจาก repo, `lmds deploy --task`, `test-embed` ·
(4) **stacked แข็งขึ้น** — `lmds cluster pair|doctor|write|show`, กุญแจ head→worker เกิดบน head, cluster.env
ตัดตามจำนวนเครื่องของ bundle, ตรวจสถาปัตยกรรมก่อนปล่อย worker, image ครบทุก node, `verify-worker` ตรวจจริง,
transport IP ของ worker, env/flags/image ถึง worker, fit ต่อเครื่อง + NCCL buffer, 422 สำหรับคู่ที่เป็นไปไม่ได้,
ชุด `test-tools`/`test-reasoning`/`test-vision`/`bench`/`stress`/`parsers` บน stacked และ vLLM เดี่ยว ·
(5) **ติดตั้ง/อัปเดต** — `./install.sh -y`, ย้าย venv เดิมไป `venv.old` แล้วคืนถ้า pip ล้ม, `PIP_RETRIES`/`PIP_TIMEOUT`,
hub ส่งโค้ดไป node เป็น git bundle (node ไม่ต้องเข้า GitHub), `git clone -b main`, โฟลเดอร์ที่ไม่ใช่ git/checkout
ที่แยกสาย, เทียบ commit แบบ prefix · (6) **ดาวน์โหลด** — `fetch_parallel` 8 ส่วน (`FETCH_PARTS`) สู้ Xet ของ HF,
ตรวจดิสก์ 2 เท่า, กัน download ซ้อน, `lmds deploy --gguf` · (7) **ความปลอดภัย** — API key ไม่อยู่บน argv
(`--api-key-file` สำหรับ llama.cpp · env สำหรับ vLLM/stacked), HF token ทาง stdin, ตรวจ slug ทุก route,
กันอักขระเชลล์ใน bundle.env, ลบไฟล์ที่ root เป็นเจ้าของผ่าน docker ภายใต้รั้ว · (8) **เบ็ดเตล็ด** — `start`
build llama.cpp ให้เอง, image ตรึง digest ไม่ถูกลดรุ่น, รวมสูตร sync ทีละคีย์, เสนอพอร์ตว่างจากเครื่องปลายทาง,
restart hub ไม่ต้อง SIGKILL, refresher เขียน `last_seen`, systemd timeout ตาม STARTUP_TIMEOUT

**คอนโซลจัดหน้าใหม่: เมนูซ้าย รายละเอียดตรงกลาง — ไซต์และเครื่องเป็นต้นไม้ในแถบซ้าย**

หน้าเดิมวางทุกอย่างเรียงลงมาในคอลัมน์เดียว (ภาพรวม → เครื่องนี้ → ทุกเครื่องกางหมด → คะแนน → weights → สูตร)
ฟลีต 15 เครื่อง / 47 bundle ต้องเลื่อนหลายจอกว่าจะเจอเครื่องที่ต้องการ · ผู้ใช้ 2026-09-04 ขอแบบแดชบอร์ด:
"เมนูอยู่ซ้าย กดรายการแล้วรายละเอียดออกตรงกลาง site/node อยู่ซ้าย กดแล้วรายละเอียดแต่ละ node แสดงตรงกลาง"
— ออกแบบเป็น mockup คลิกได้ด้วยข้อมูลจริงก่อน ผ่านแล้วค่อยทำ

- **App shell**: แถบซ้าย 238px = ภาพรวม · เครื่องนี้ (hub) · ทุกเครื่อง · ต้นไม้ **ไซต์ → เครื่อง** (จุดสถานะ +
  แถบ % หน่วยความจำ มองปุ๊บรู้ว่าใครแน่น) · คลัง (โมเดลทั้งฟลีต · คะแนน · สูตร · weights · ตั้งค่า) ·
  ด้านบน = breadcrumb · ค้นเครื่อง/โมเดล (Enter แล้วกระโดดไป) · Deploy model
- **Router แบบ hash** (`#/overview` `#/node/<ชื่อ>` `#/site/<ไซต์>` `#/models` …) — ลิงก์ตรงถึงเครื่องได้ ·
  กด back/forward ได้ · reload แล้วอยู่หน้าเดิม
- **ไม่รื้อ logic**: การ์ดเครื่องยังอยู่ใน `#nodes` เหมือนเดิม (nodeRows / handler / SSE / drag-จัดลำดับ /
  รั้ว cluster ไม่รู้ด้วยซ้ำว่ามี shell) · router แค่เลือก view และในหน้าเครื่อง**ซ่อน**การ์ดของเครื่องอื่นด้วย
  `hidden` — เทสหน้าเว็บ 500+ ข้อผ่านโดยไม่แก้ · id ทุกตัวเดิมครบ
- **หน้าภาพรวม** (คำนวณจากแคชเดียวกับการ์ด ไม่ยิงเพิ่ม): KPI เดิม + แถบหน่วยความจำ GPU ต่อเครื่องเรียงจาก
  แน่นสุด (คลิกชื่อ → หน้าเครื่อง) · โดนัท llama.cpp/vLLM ที่รันอยู่ · **"ต้องดู"** จากข้อมูลจริง —
  เครื่องต่อไม่ได้ · เครื่องเกิน 90% · พอร์ตซ้อนกันบนเครื่องเดียว · commit ไม่ตรง hub · ตารางไซต์
- **หน้าโมเดลทั้งฟลีต**: ตารางเดียวทุก bundle ทุกเครื่อง คลิกแถว → หน้าเครื่อง + เปิดแผงของโมเดลนั้น
- **หน้าเครื่อง**: การ์ดเดิมของเครื่องนั้นกางเต็ม (เกจ · GPU · โมเดล · แผง settings + บรรทัดคำนวณแรม) ·
  หัวข้อ/breadcrumb เป็นชื่อเครื่อง · ปุ่มเดิมทุกปุ่มทำงานเหมือนเดิม
- ยังอยู่บนกฎ air-gapped: ไม่โหลดฟอนต์/สคริปต์จากเน็ต (เทส test_page_is_self_contained คุมอยู่)

**Controller templates ผ่าน review รอบใหญ่ — 12 จุดที่ผู้ใช้เจอเป็น "เงียบ ๆ ไม่ทำงาน" มากกว่า error**

ผู้ review render bundle แล้วรัน controller ที่ได้จริงใต้ bash (ไม่ใช่อ่าน template) — ทุกข้อมีเทสรันแบบเดียวกัน
คุมไว้ใน `tests/test_review_templates.py`

- **llama.cpp**: `bundle.args` / `--extra-args` และ `--jinja` ไม่ผูกกับผลตรวจ chat template ของ inspector อีก —
  inspector ตอบ None ให้ GGUF หลายตัว แล้ว renderer แปลงเป็น False ทำให้แฟล็กที่ `lmds set` บอกว่าบันทึกแล้วหายทั้งชุด
- **vLLM / SGLang / stacked**: `explain_crash` ใต้ `set -e` + pipefail เคยฆ่าสคริปต์ทันทีเมื่อ log ไม่มีบรรทัด Error
  (OOM-kill) — container ตายก่อน health จึงถูกรายงานเป็น exit 1 เปล่า ๆ ไม่มีข้อความ · ใส่ `|| true` ท้าย pipeline
- **stacked**: IP ที่พิมพ์ตอบ prompt ไม่เคยไปถึง `TRANSPORT_IP_*` / `WORKER_IPS` (derive จาก placeholder ตอนโหลดไฟล์
  แล้ว `:-` ไม่ทับ) — แยกค่าที่ผู้ใช้ตั้งเองออกจากค่าที่ derive แล้วคำนวณใหม่หลัง prompt · คลัสเตอร์ >2 เครื่องถาม
  รายการ worker ทั้งหมดด้วย
- **SGLang** ได้ของที่ vLLM มีอยู่แล้ว: `bundle.args` / `--extra-args`, `DRY_RUN=1`, และ watchdog ของ download
  (`DOWNLOAD_STALL_SECONDS` + เริ่มใหม่ต่อจากเดิมโดยปิด Xet)
- **renderer**: `_quote_flag` แยก `=` เฉพาะใน token ชื่อ flag — เดิม `-ot exps=CPU` กลายเป็น `-ot 'exps CPU'`
- **llama.cpp**: `LLAMA_CPP_UPDATE=1 ./controller prepare-runtime` ข้าม `runtime.lock` ไป build `LLAMA_CPP_REF` ล่าสุด —
  เดิม test-tools แนะให้อัปเดตด้วย prepare-runtime ซึ่งวนกลับมา build commit เดิมเป๊ะ
- **stacked**: ระหว่างรอ head health แวะดู worker ทุก `WORKER_CHECK_INTERVAL` (60s) — worker ตายแล้ว head ค้างรอ NCCL
  จนครบ timeout โดยไม่มีใครบอก · ตอนนี้พิมพ์ log worker 100 บรรทัด หยุด head แล้ว die ระบุ IP · RoCE HCA ของ worker
  ถามที่ worker เอง ไม่ push ชื่อ `mlx5_N` ของ head ไปให้
- **llama.cpp**: `HF_TOKEN` ไม่อยู่บน argv ของ curl/aria2c อีก (`ps` อ่านได้ทั้งเครื่อง) — curl รับ header ทาง stdin
  (`-K -`) · aria2c ผ่านไฟล์ conf ชั่วคราว mode 600 ที่ลบทันทีที่จบ
- **ทุก template**: image ที่ตรึง digest ใช้ `image_repo` จาก renderer — registry ที่มีพอร์ต
  (`registry.local:5000/vllm:tag`) เคยถูกตัดที่ `:` ตัวแรกเหลือ `registry.local@sha256:…`
- **llama.cpp**: `start` ตรวจขนาด + GGUF magic แล้วเชื่อ stamp `<file>.sha256-ok` (size+mtime) ที่เขียนหลัง hash ผ่าน —
  เดิม sha256sum ไฟล์ 60–100 GB ทุก start กินหลายนาที · `verify-files` ยัง hash เต็มเสมอ
- **stacked**: เช็ค port บน head เทียบทั้ง token — เดิม `*":8000 "*` จับ `*:18000` ว่าเป็น 8000 แล้วปฏิเสธ start ทั้งที่ port ว่าง
- **SGLang**: แปลชื่อ kv-cache dtype จากภาษา vLLM ของ planner — `fp8` → `fp8_e4m3` · ชื่อที่ SGLang ไม่มี (`nvfp4_ds_mla`
  ของสูตร DeepSeek-V4) → `auto` พร้อม WARN บอกว่าทิ้งอะไรไป · เดิมส่งตรง ๆ แล้วตายตั้งแต่ parse argument

**เมนูเป็นภาษาอังกฤษ** — หน้าเว็บพูดอังกฤษมาตลอด (CLI พูดไทย) แต่ rail/ภาพรวมที่เพิ่มใน 0.6 เผลอเป็นไทย ·
ผู้ใช้ 2026-09-04: "อย่าลืมเมนู eng" → เมนูซ้าย breadcrumb ช่องค้นหา tooltip หน้าภาพรวม/โมเดลทั้งฟลีต/ตั้งค่า
เป็นอังกฤษทั้งหมด (comment ในโค้ดยังไทยตามกติกา)

**รีวิวโค้ดทั้งระบบ (ชุด backend: fleet / nodes / brain / fit)** — ผู้ใช้ขอให้ 0.6 เป็นรอบตรวจทั้งระบบ
"ส่วนไหนผิด ไม่ว่าจะ single หรือ stack แก้ได้เลย" · ทุกข้อยืนยันด้วยเทสก่อนแก้ (`tests/test_review_backend.py`)

- **[สูง] bundle.env รันคำสั่งได้จากช่องกรอกบนหน้าเว็บ** — `served_name`/`image` กันแค่ขึ้นบรรทัดใหม่ แล้วถูก
  เขียนเป็น `NAME="${NAME:-ค่า}"` ที่ controller `source` ทุกครั้งที่ start/autostart → `x$(id)y` ถูกรันจริง
  (`shlex.quote` แล้ว strip quote ทิ้ง ไม่ได้กันอะไร) · ตอนนี้ปฏิเสธ `" ' \` $ \ { }` ทั้งสองช่อง และ `{}`
  ใน engine_env ด้วย (ปิด `${…}` ก่อนเวลา)
- **[สูง] ทะเบียนเครื่อง (`nodes.yaml`) แข่งกันเขียนจนค่าหาย** — `add/remove/update` ต่างคนต่าง load สำเนา
  มาแก้แล้ว save · refresher 8 thread เขียน last_seen ทุก 15 วิ ระหว่างที่ผู้ใช้ PATCH cluster_ip → API ตอบ
  200 แต่ไฟล์ไม่มีค่าใหม่ · กด forget แล้วเครื่องโผล่กลับ · ใส่ RLock + flock (`~/.config/lmds/.nodes.lock`)
  ครอบทั้งช่วง load→save · เทสยิงสองเธรดแข่งกัน
- **`--concurrency N` กับ llama.cpp ให้ผลกลับด้าน** — analyzer หาร context ด้วย N (ค่าต่อ 1 sequence) แต่แผน
  ยังตั้ง slot = 1 และเอาค่าที่หารแล้วไปเป็น `--ctx-size` ทั้งก้อน = slot เดียวที่ได้ context หารสี่ ·
  ตอนนี้ slot = N และ pool = N × ค่าต่อ slot (harden ใช้เพดานเดียวกัน ไม่บีบกลับ) · vLLM/SGLang เหมือนเดิม
- **harden จัด output ก่อน clamp context** — max_output_tokens ถูกจัดให้พอดี slot จาก context ที่ยังไม่ถูกลด
  → แผนสัญญา output ที่โตกว่า slot จริง · สลับลำดับ
- **ขั้น prereq ใต้ sudo `cd ~/AutoDeployDGXProject` ไป /root** — `~` ใน `bash -c` ใต้ sudo คือ home ของ root
  จึง "no such directory" ทุกครั้ง · ส่ง `HOME` ของผู้ใช้เข้าไป และ chown สิ่งที่ installer สร้างกลับเป็นของผู้ใช้
- **`lmds remove` อ่าน `MODEL_DIR` จาก environ ของ hub** — ค่านั้นเป็นของ bundle ที่กำลัง start อยู่ ไม่ใช่ของ
  โมเดลที่กำลังลบ → ได้โฟลเดอร์ผิดไปลบ · ใช้ `~/models/<slug>` เสมอ
- **adopt รับ slug อะไรก็ได้** — `--slug ../../x` เขียน controller นอก `bundles/` · ตรวจรูปแบบก่อนแตะ docker/proc
  และชื่อที่เดาจาก container/โมเดลถูกบีบเข้ารูป slug (org/Model_X → org-model-x)
- **dual-GPU ในเครื่องเดียวถูกนับเป็น 2 node** — `from_hardware_report` ไม่ใส่ `gpus_per_node` → แผน stacked
  ทั้งที่มีเครื่องเดียว
- adopt ทิ้ง `HostIp` ของ port → container ที่เคย bind แค่ 127.0.0.1 กลายเป็นเปิดทุก interface หลัง adopt ·
  `alt_hosts:`/`labels:` ว่างในไฟล์ที่แก้มือ = None → TypeError ทั้งทะเบียน (ตกกลับ default) · cluster IP
  169.254.x (link-local) ถูกปฏิเสธ · ssh ใส่ `ServerAliveInterval` — สายที่ตายเงียบไม่ทำให้ job ค้างล็อก slug ตลอด

**ชั้นเว็บผ่าน review รอบเดียวกัน — 12 จุด ส่วนใหญ่คือ "ทำงานผิดเงียบ ๆ" ไม่ใช่ error** (เทส `tests/test_review_web.py`)

- **slug จาก URL กลายเป็นคำสั่ง shell บนเครื่องอื่น** — `echo 'ไม่พบ bundle {slug}'` ใส่ slug ดิบใน single quote
  (api / memory / scriptedit / clone) → `x';id;'` รันได้จริง · ตรวจรูปแบบ slug ที่ปากทางทุก route ที่ไปถึง node
  หรือชื่อไฟล์ (400) และทุก echo ใช้ตัวที่ `shlex.quote` แล้ว
- **start/stop โมเดลในเครื่องนี้ส่ง option ผ่าน `os.environ` ของทั้ง process** — สอง start ซ้อนกันคืนค่าของกันและกัน
  → `API_PORT` ค้างถาวร และ subprocess ระหว่างนั้นได้ `API_KEY` ของอีกโมเดล · ล็อกให้ทำทีละตัว (subprocess อื่น
  ยังเห็น env ช่วงสั้น ๆ ที่ถือล็อกอยู่ — แก้ให้หมดต้องส่ง env ตรงเข้า fleet.manager)
- **งานที่ ssh ค้างยกเลิกไม่ได้ และล็อก (เครื่อง, โมเดล) ตลอดกาล** — เพิ่ม `POST /api/jobs/{id}/cancel` + ปุ่ม
  Cancel ในแผงผลงาน (ทั้งโมเดลในเครื่องนี้และบนเครื่องอื่น) · terminate แล้วท่อปิด exit_code ถูกตั้ง ล็อกหลุด
- **probe ที่ล้มด้วยอย่างอื่นที่ไม่ใช่ NodeError (เช่น motd ไม่ใช่ UTF-8) ไม่เคยลงแคช** — `due()` เป็นจริงทุกวิ
  → SSH เครื่องนั้นวินาทีละครั้ง และการ์ด "ไม่มีข้อมูล" ตลอดกาล · จับทุก exception ลงแคชพร้อมชื่อ error
- **`inventory?refresh=true` ตอบสดแต่ไม่เขียนแคช** — SSE ส่ง snapshot เก่าทับการ์ดใน 3 วิ และ `refreshing`
  ค้าง · เขียน `STORE.set_node` ทั้งสำเร็จและล้ม
- **restart/update นอก systemd ล้มเงียบ** — เดิมถอยไปชื่อ unit default แล้วสั่ง systemctl ทั้งที่รันในเทอร์มินัล
  → 409 "ไม่ได้รันใต้ systemd — restart เอง: lmds web --restart" · update ส่งชื่อ unit ที่รันอยู่จริงเข้า script
  (เครื่องที่ติดตั้งชื่ออื่นเคย restart ผิดตัว) · หน้าเว็บรอให้ลายเซ็น process เปลี่ยน (`waitForHub`) ไม่ใช่ ping
  1 วิแล้ว reload ไปเจอ process เดิม
- **คำสั่งสั้นข้ามเครื่องได้ timeout 1800 วิ** — เครื่องที่ ssh ค้างยึด thread ของเว็บครึ่งชั่วโมง · `stop` ย้ายไปเป็น
  job (ยกเลิกได้) ที่เหลือ 120 วิ · `/api/scan?all_nodes=true` ถามทุกเครื่องพร้อมกัน (8 worker, 60 วิ/เครื่อง)
  แทนเรียงคิว 300 วิ · แผง weights มี try/catch — เดิมพังแล้วค้างที่ "Scanning…" ตลอดกาล
- **เลือกไฟล์ GGUF ผ่านหน้าเว็บ = ข้าม LLM เงียบ ๆ** — ตัวแปร `chosen` (Engine) ถูกทับด้วย GgufVariant แล้วส่งเป็น
  `engine=` ให้ build_plan ซึ่งตีความว่า "ผู้ใช้เลือก engine เอง" · แยกชื่อตัวแปร
- ผู้ช่วยอ่าน `m["repo"]` แต่ inventory ส่ง `model_id` → ไม่เคยรู้ว่าโมเดลไหนคือ repo อะไร
- หน้าเว็บ: detail แบบสตริง (400/401/429/500) ของ analyze/generate ไม่เคยโชว์ (เหลือแค่ "Analysis failed") ·
  เลิกตาม job เงียบ ๆ เมื่อ hub ตอบ 404/5xx → ตอนนี้บอก "Lost track of job" · แผง doctor แตะ `d.findings`
  ก่อนเช็ค `r.ok` → 404/500 ทำให้แผงว่างค้าง
- ป้าย "มีอัปเดต" ของ hub มอง `.git` จากตำแหน่งโมดูล — บน hub ที่ติดตั้งจริง (site-packages) จึงไม่เคยขึ้น ·
  ใช้ `selfupdate.source_root()` ตัวเดียวกับปุ่มอัปเดต
- option ของโมเดลในเครื่องนี้ (`/start`, `/run/<cmd>`) ส่ง body ดิบเข้า `controller_env` → `port: "abc"` = 500
  และ image ข้าม allowlist ไปถึง `docker run` · ผ่าน `clean_options` ชุดเดียวกับ node (400)

**ติดตั้งง่ายขึ้น: ติดตั้งที่ hub เครื่องเดียว ที่เหลือ hub ส่งโค้ดไปเอง** — ผู้ใช้ 2026-09-04:
"ต้องติดตั้งง่าย ไม่ยุ่งยาก" · ตรวจเส้นทางตั้งแต่เครื่องเปล่าแล้วพบว่าขั้นที่ยากที่สุดคือ *เครื่องที่สอง*:
repo เป็น private ทุกเครื่องที่เพิ่มเข้าฟลีตต้องมี deploy key ของตัวเองก่อน ไม่งั้น `could not read Username`
(เคยต้องส่ง git bundle ด้วยมือเมื่อ 13 ส.ค.)

- **`lmds node install` / ปุ่ม install-update บนหน้าเว็บ ส่งโค้ดของ hub ไปให้เครื่องนั้น** (git bundle ~2 MB
  ผ่าน scp แล้ว `git clone`/`pull` จากไฟล์นั้น · origin ชี้กลับ GitHub เผื่อวันหน้ามี key) — เครื่องปลายทาง
  ไม่ต้องเข้าถึง GitHub · แคช bundle ต่อ commit (15 เครื่องกด update พร้อมกัน pack ครั้งเดียว) · hub ที่ไม่ได้
  ติดตั้งจาก checkout หรือ scp ล้ม → ถอยไป clone จาก GitHub ตามเดิม ไม่ใช่ล้ม (`tests/test_install_ship.py`)
- `./install.sh -y` = `LMDS_ASSUME_YES=1` · `--help` · สรุปท้ายสคริปต์บอกขั้นเปิดคอนโซล
  (`lmds web --enable --bind 0.0.0.0`) และว่าเครื่องอื่นเพิ่มจากหน้าเว็บได้ — เดิมจบที่ `lmds deploy` ทั้งที่
  ผู้ใช้ส่วนใหญ่ทำงานผ่านหน้าเว็บ
- เอกสาร: README (ไทย/อังกฤษ) เริ่มใน 3 คำสั่งเป็น clone → install → `lmds web --enable` + "เครื่องอื่นเพิ่มจาก
  หน้าเว็บ" · INSTALL.md เพิ่ม §2.1 เปิดคอนโซล / §2.2 เพิ่มเครื่องจากหน้าเว็บ · USAGE §5 มี `--enable/--disable` ·
  badge เวอร์ชัน/จำนวนเทสตรงของจริง · ตัวอย่าง `lmds version` ไม่ใช่ 0.3.6 แล้ว

**พบระหว่าง rollout 0.6.0 บนฟลีตจริง**

- **restart hub ทุกครั้งจบด้วย SIGKILL** — journal: `State 'stop-sigterm' timed out. Killing.` เพราะ uvicorn รอให้
  connection ปิดหมดก่อนจบ แต่ SSE `/api/events` ของเบราว์เซอร์ที่เปิดค้างไม่มีวันปิด · ตั้ง
  `timeout_graceful_shutdown=3` และออกทันทีหลัง uvicorn จบ (ThreadPool ของ refresher ถูก atexit join รอ ssh
  ที่ค้างได้ถึง 30 วิ) → restart ใช้ 3 วิแทน 10 วิ+kill
- refresher เขียน `last_seen` ลงทะเบียนด้วย — เดิมมีแต่ CLI ที่เขียน `lmds node list` จึงโชว์ "เห็นล่าสุด" ค้างเป็นวัน
  ทั้งที่ hub คุยกับทุกเครื่องทุก 15 วิ · ข้อความ `lmds node install` บอกว่าโค้ดมาจาก hub ไม่ใช่ GitHub
- อัปเดตฟลีต 14/15 เครื่องเป็น 4a3ec0a ผ่านทางส่งโค้ดจาก hub (เครื่องละ ~1.5 นาที ไม่แตะ GitHub) · AiTop100 ต่อไม่ติด
  (Tailscale timeout — ยัง 0.2.0 ต้องอัปเดตเมื่อกลับมาออนไลน์)

**ฟอนต์ของคอนโซลอยู่ในแพ็กเกจ** — ผู้ใช้ 2026-09-04: "โหลดฟอนต์มาเพิ่มได้เพื่อให้ธีมสมบูรณ์ที่สุด" โดยกฎ
air-gapped ยังอยู่ · Geist + Geist Mono (OFL, woff2 ชุด latin/latin-ext/box-drawing รวม ~90 KB) อยู่ที่
`lmds/web/static/fonts/` · hub เสิร์ฟเองที่ `GET /fonts/<ชื่อ>` (ไม่ต้องใช้ token — หน้า login ก็ใช้ · รับเฉพาะชื่อ
ในรายการ · แคช 1 ปี immutable) · `--sans`/`--mono` ขึ้นต้นด้วย Geist แล้วตกไปฟอนต์ระบบสำหรับภาษาไทย ·
เทส `test_the_console_typefaces_are_served_by_the_hub_not_the_internet` + `test_page_is_self_contained` คุม

**ปุ่ม Update: hub ผ่านแต่ node "ไม่ผ่าน"** — รายงานจากลูกค้า 2026-09-04 · ไล่เส้นทางจริงแล้วเจอ 3 จุด
(`tests/test_install_ship.py` รันสคริปต์ติดตั้งกับ git จริง · `test_commit_badges_tolerate_short_hashes_of_different_length`)

- **clone จาก bundle บนเครื่องที่ยังไม่มี checkout ได้โฟลเดอร์เปล่า** — bundle มีแต่ ref `main` ไม่มี HEAD →
  `git clone` เตือน "remote HEAD refers to nonexistent ref" แล้ว *ไม่ checkout ไฟล์* → `./install.sh: No such
  file` exit 127 · ฟลีตนี้ไม่เจอเพราะทุกเครื่องมี checkout อยู่แล้ว (เดินทาง pull) · แก้: `git clone -b main`
- **hash ย่อยาวไม่เท่ากัน = ป้าย "ยังไม่ตรง hub" หลังอัปเดตสำเร็จ** — git เลือกความยาวเองตามจำนวน object
  (spark-head ได้ `0ad1a59e`, hub ได้ `0ad1a59`) หน้าเว็บเทียบเท่ากันเป๊ะ 3 จุด (ป้ายบนการ์ด · Needs attention ·
  ป้าย hub ต้อง restart) จึงรายงานว่าเครื่องที่เพิ่งอัปเดตยังตามหลัง · เทียบแบบ prefix (`sameCommit`) และ
  `install.sh` ประทับ `--short=7` คงที่
- **โฟลเดอร์ที่ไม่ใช่ git (ติดตั้งแบบ copy) / checkout ที่แก้ไว้หรือแยกสาย** ทำให้ clone ชน หรือ ff-only ล้ม exit 128 ·
  สคริปต์บน node ย้ายโฟลเดอร์เดิมไป `.bak-<เวลา>` · checkout ที่แยกสายเก็บไว้ที่ branch `local-<เวลา>` + stash
  แล้วตามโค้ดของ hub — node เป็นของ hub ไม่ใช่ที่พัฒนาโค้ด

**โหมด embedding** — ผู้ใช้ 2026-09-04: "ทำโหมด embedding ใน LMDS ให้ด้วยเลย" (เคสจริง: VesNFF/Qwen3-VL-Embedding-8B-GGUF
→ dgx-spark03) · เดิมระบบวางแผนได้แต่โมเดล chat · `tests/test_embed_mode.py`

- **ตรวจจับเอง**: `report.task` = embed จาก pipeline_tag (`feature-extraction` / `sentence-similarity`) → tags
  (`sentence-transformers` …) → ชื่อ repo มีคำว่า embed (GGUF ที่คนแปลงเองมักไม่มี tag) · เดาผิดแก้ด้วย
  `lmds deploy --task embed|generate` · แผนจาก LLM ตั้ง task เองไม่ได้ (harden บังคับจาก repo)
- **แผน**: GGUF → llama.cpp `--embedding --pooling <ตามตระกูล> --batch-size/--ubatch-size` (Qwen = last ·
  BERT/XLM-R/bge/e5/gte = cls · อื่น mean · ubatch ≥ token ของอินพุตทั้งก้อน) · safetensors → vLLM
  `--runner pooling --convert embed` (SGLang ที่ขอมาถอยเป็น vLLM) · ไม่มี tool/reasoning parser · stacked ปฏิเสธ
  (โมเดล embed ลงเครื่องเดียวเสมอ) · `POOLING=` / `EMBED_UBATCH=` แก้ได้ตอน restart
- **controller**: คำสั่ง `test-embed` ยิง `/v1/embeddings` จริง 3 ประโยค (ไทย · อังกฤษความหมายเดียวกัน · ไทยคนละเรื่อง)
  แล้วเช็คว่าคู่ความหมายเดียวกันข้ามภาษาได้ cosine สูงกว่า — vector ที่ออกมาได้แต่ pooling ผิดจะดูปกติทุกอย่าง
  ยกเว้นข้อนี้ · `test-text`/`test-tools` บอกให้ไปใช้ `test-embed` แทน · `client-config` มี `"task"` ·
  MODEL_PROFILE มี `task` + `features.embedding.pooling` → หน้าเว็บ/CLI ติดป้าย "embedding (last)"

**โหลด GGUF ใหญ่เร็วขึ้น 30–50 เท่าเมื่อไม่มี aria2c** — เคสจริงตอน deploy Qwen3-VL-Embedding f16 (14 GB) ไป dgx-spark03:
HF ย้ายไฟล์ใหญ่ไป Xet bridge ซึ่งสตรีมเดี่ยวจากไทยได้ 0.3–1.4 MB/s (= 11 ชั่วโมง) ทั้งที่ API ตอบใน 0.3 วิ แต่ยิง
range 8 ส่วนพร้อมกันได้รวม ~50 MB/s · node ไม่มี aria2c (ติดตั้งต้อง sudo) · controller llama.cpp จึงมี
`fetch_parallel`: ไฟล์ ≥256 MB ที่รู้ขนาด → curl `-r` 8 ส่วนพร้อมกัน (`FETCH_PARTS=` ปรับได้ · 1 = ปิด) ลงไฟล์ส่วนใน
`<ไฟล์>.parts/` resume รายส่วน รายงานความคืบหน้าทุก 30 วิ ครบแล้วต่อกัน · ล้ม → ถอยไป curl เดี่ยวตามเดิม ·
verify-files ยังเป็นด่านสุดท้าย (`tests/test_parallel_fetch.py` รันกับ curl ปลอมที่รองรับ range)

### หน้าเว็บ: กด site/node ที่เมนูซ้ายแล้วตรงกลางว่าง (ลูกค้า 2026-09-04)

- ทำซ้ำได้: ยุบไซต์ไว้ในหน้า All machines (หัวไซต์ "+") แล้วกดเครื่องในไซต์นั้นที่ rail →
  หน้าเครื่องว่างเปล่า ต้องกลับไป All machines กางไซต์ก่อน · เพราะการยุบใช้ `style.display`
  บนการ์ด ส่วนตัวกรองตาม route ปลดแค่ `hidden` — สองกลไกไม่รู้จักกัน
- route ชนะการยุบเสมอ: `applyRouteFilter()` กางไซต์ที่หน้านั้นต้องโชว์ให้เอง (ลบออกจาก
  `collapsedSites` + ล้าง display ของการ์ดในนั้น) · หน้าไซต์ซ่อนหัวไซต์ (`#nodes.route-site`)
  เพราะมี section เดียวและปุ่มยุบบนหัวนั้นคือทางที่ทำให้หน้าว่างทั้งหน้า
- `layoutClusterGroups()` จบด้วย `applyRouteFilter()` ในตัว — เดิมมีแค่ `loadCluster` ที่กรองต่อ
  ส่วนกดหัวไซต์ / ลากการ์ด / `revealNode` สร้าง `.sitesec`/`.gwrap` ใหม่โดยไม่มี `hidden` ติดมา
  ไซต์อื่นจึงทะลักกลับมาบนหน้า `#/site/…`
- ชี้ไปเครื่อง/ไซต์ที่ไม่มีแล้ว (bookmark เก่า · ถูก Forget/เปลี่ยนชื่อ) ขึ้นบอกตรง ๆ พร้อมลิงก์
  กลับ All machines — หน้าว่างเฉย ๆ แยกไม่ออกจากบั๊กข้างบน
- `/api/nodes` ล้มชั่วคราว (SQLite ล็อก) เดิมล้าง `#nodes` ทั้งกล่องแต่ `nodeRows` ยังชี้การ์ดเดิม
  รอบถัดไป layout ดึงการ์ดกลับมาต่อท้ายข้อความ error ที่ค้างจนกว่าจะ reload → เป็นแถบเหนือ
  การ์ดแทน ถอดเองเมื่อรอบถัดไปสำเร็จ · ข้อความเป็นอังกฤษ
- กด Forget แล้ว hub ลืมเครื่อง แต่ `lastNodeRegistry` ฝั่งเบราว์เซอร์ไม่เคยถูกตัด — ภาพรวมยังขึ้น
  "unreachable" และตารางไซต์ยังนับเครื่องนั้นจน reload → `refreshNodes` ตัดทะเบียนตามที่ hub ส่งมา
- SSE หลุดแล้วถอยไป poll เดิมดึงแค่ `/api/host` + `/api/models` การ์ดเครื่องอื่น/rail/ภาพรวม
  แช่แข็งเงียบ ๆ → `pollNodesFallback()` อ่านแคช `/api/nodes/<n>/inventory` (ไม่ SSH) ทุก 5 วิ
  แล้วป้อนเข้า `applySnapshot` รูปเดียวกับ frame ของ SSE
- rail ถูกวาดใหม่ทุก frame ของ SSE แม้เนื้อหาเหมือนเดิม — hover/focus หลุด และคลิกที่
  mousedown ค้างบน element เก่าหายไปเฉย ๆ → เทียบสตริงก่อน ไม่เปลี่ยนไม่แตะ DOM
- ป้ายหัวไซต์ในหน้า All machines เป็นอังกฤษ ("Unassigned site" · "2 machines") ตรงกับ rail
- เทสใหม่ `tests/test_console_shell.py` บูตสคริปต์จริงของหน้าเว็บใน node ด้วย DOM ย่อส่วน
  (`tests/console_shell_dom.js` — parser/selector/event bubbling ที่หน้านี้ใช้จริง) แล้วถามว่า
  การ์ดไหน "มองเห็น" จริง · ไม่มี node บนเครื่อง = ข้ามพร้อมเหตุผล (hub ตอนนี้ยังไม่มี node)
- ข้อความที่ผู้ใช้เห็นบนหน้าเว็บที่ยังเป็นไทยแปลเป็นอังกฤษ (หน้าเว็บประกาศตัวเป็นอังกฤษ): กล่อง
  Update LMDS ทุกขั้น · แผงผลคำสั่ง/งาน ("Close this message" · "running…" · "failed (exit N)" ·
  "Run <command>") · สถานะ/ป้ายบนการ์ดเครื่อง ("stopped · self-managed weights" · "differs from hub" ·
  "port clash with …" · "custom") · ฟอร์มตั้งค่าและ tooltip ทั้งหมด · บรรทัดคำนวณหน่วยความจำ ·
  บล็อก "Copy to another machine" · ปุ่ม Tests/Score · แถบ cluster และหัวกลุ่ม · ปุ่ม Adopt / Send to a
  serving machine · เทสที่เคยยึดสตริงไทยเหล่านั้นชี้ไปสตริงใหม่ · คอมเมนต์ยังเป็นไทยตามเดิม

**Audit รอบสอง 2026-09-04 (ชุด backend: web / fleet / nodes)** — เริ่มจากเคสที่ผู้ใช้ชนวันนี้ แล้วไล่ทุก
เส้นทางต่อ · ทุกข้อมีเทสที่ล้มก่อนแก้ใน `tests/test_audit_backend.py`

- **`lmds remove` / ปุ่ม Remove กับ weight ที่ container เขียนเป็น root** — เดิมจบที่ "ต้องใช้ sudo rm -rf"
  ซึ่งคนสั่งผ่านหน้าเว็บ/ssh ไม่มี tty กรอกรหัส แต่เขาอยู่ในกลุ่ม docker อยู่แล้ว → เมื่อ rm ล้มด้วย
  EACCES ให้ root *ในคอนเทนเนอร์* ลบแทน (`docker run --rm -v <parent>:/x <image ในเครื่อง> rm -rf /x/<ชื่อ>`)
  · รั้ว: เฉพาะใต้ home / HF cache เท่านั้น ไม่ pull image ใหม่ (เทสด้วย docker ปลอมบน PATH)
- **bundle ใหม่ได้พอร์ต 8000 ซ้ำกับตัวที่มีอยู่บนเครื่องเดียวกัน** — หน้าภาพรวมขึ้น "port shared" ทันทีหลัง
  deploy และ autostart หลัง reboot ชนกัน · `analyze` เลือกพอร์ตว่างตัวแรกจาก inventory ของเครื่องปลายทาง
  (ทุก bundle + container นอกระบบ ไม่ใช่แค่ที่รันอยู่) ส่งใน `plan.port` + โน้ตว่าทำไม · `generate` เขียนลง
  `bundle.env` (ทางเดียวกับ `lmds set --port` → start/autostart/ปุ่ม test-* บนเครื่องนั้นได้พอร์ตเดียวกัน)
  แก้เองได้ด้วย `port` ใน body · `register_bundle` อ่านพอร์ตจาก bundle.env ด้วย — เดิมทะเบียนของ bundle ที่ยัง
  ไม่เคย start เขียน 8000 เสมอ การ์ดจึงโชว์พอร์ตผิดจนกว่าจะ start ครั้งแรก
- **เลือกเครื่องในฟลีตแต่ไม่เลือก preset = วิเคราะห์ด้วยฮาร์ดแวร์ของ hub** — hub เป็น VM ไม่มี GPU ตกไป
  dgx-spark-single 128 GB ทั้งที่ปลายทางคือ RTX 5090 32 GB → เสนอ context ที่การ์ดรับไม่ไหว · เดา preset
  จาก GPU/memory_model ที่ refresher เห็นของเครื่องนั้น (ตัวเดียวกับ `suggested_target` ของการ์ด) ·
  เดาไม่ได้ = บอกในโน้ตให้เลือกเอง
- **analyze repo ที่ไฟล์อยู่บน Xet ล้มเป็น "ต่อ Hugging Face ไม่ได้"** — byte แรกจาก Xet bridge มาช้าได้ 20–60 วิ
  แต่ read timeout ของ `HfClient` คือ 30 วิ · แยก read=120 / connect=30 (ไม่มีเน็ตยังรู้เร็ว) · ยืนยันว่า
  `HfError` ถึงเบราว์เซอร์เป็น 422 `{kind:"hub", message}` ไม่ใช่ 500
- **ปุ่ม push บนหน้าเว็บส่ง zip ที่แพ็กตอน generate** — CLI `node push` แพ็กใหม่ตั้งแต่ 2026-09-03 แต่ทางเว็บ
  ยังส่งของเก่า → bundle.env/bundle.args ที่ตั้งจากหน้าเว็บไม่ถึง node แล้ว start "สำเร็จ" ด้วยค่า default ·
  แพ็กจากโฟลเดอร์ทุกครั้งก่อนส่ง
- **token ที่ยืมให้ node โผล่ในผลงานสด ๆ** — `_scrub_secrets` กรอง *หลัง* ท่อปิด แต่หน้าเว็บ poll ทุกวิระหว่าง
  download 20 นาที จึงได้บรรทัดที่มี token เต็ม ๆ (curl -v / echo env) ไปแสดงและเก็บในแท็บ · กรองตั้งแต่
  ตอนรับแต่ละบรรทัดใน `_pump`
- **probe ที่ออกตัวก่อน job บน node จบ เขียนภาพเก่าทับแล้วนอน 15 วิ** — โมเดลที่ job บอกว่า start แล้วยังขึ้น
  "หยุด" · `set_local` มี epoch กันเรื่องนี้มาตั้งแต่ 0.5 แต่ `set_node` ไม่เคยมี → `force()` ขยับ epoch ต่อเครื่อง
  ผล probe ที่เลขไม่ตรงยังเขียน (ดีกว่าการ์ดว่าง) แต่ครบกำหนดทันที
- **SSE ส่ง snapshot ทั้งฟลีตให้ทุกเบราว์เซอร์วินาทีละครั้งแม้ไม่มีอะไรเปลี่ยน** — `drop_missing()` ในลูป
  refresher ขยับ version ทุกรอบแม้ไม่ได้ลบใคร `wait_for_change` จึงไม่เคยได้รอ · ขยับเฉพาะเมื่อลบจริง
- **สาย ssh ขาดกลาง job (exit 255) รายงานว่า "ล้ม" เฉย ๆ** — คำสั่งปลายทางไม่ได้ SIGHUP จึงมักรันต่อ ผู้ใช้
  สั่งซ้ำแล้วชน "กำลังรัน" หรือ download ซ้อน · บอกว่าอาจยังรันอยู่และให้ดู `lmds node run <n> logs` ก่อน
- `generate` กับ `context`/`port` ที่ไม่ใช่เลข และ `POST /api/nodes` กับ `port` ที่ไม่ใช่เลข/นอกช่วง เคย 500
  เปล่า ๆ → 422 `{kind:"input"}` / 400 พร้อมข้อความ
- ยืนยันว่าถูกอยู่แล้ว (เทสคุมไว้): สอง tab สั่ง start เครื่อง/โมเดลเดียวกันพร้อมกันได้ job เดียว (409 อีกตัว) ·
  `HfError` → 422 พร้อมเหตุผล · ทะเบียน nodes.yaml ใต้ RLock+flock (เทสของ 0.6.0)

**รีวิวโค้ดทั้งระบบ (ชุด CLI / controller templates / adopt)** — เคสจริงวันนี้ + ไล่อ่าน template ทั้งสี่ตัวแบบลูกค้ารัน
(download → verify → start → status → stop) · ทุกข้อรัน controller ที่ render จริงใต้ bash หรือ CLI จริง
(`tests/test_audit_cli_controllers.py`)

- **`start` บนเครื่องที่ยังไม่เคยรัน llama.cpp build ให้เอง** — เดิมตายด้วย "ยังไม่มี llama-server — รัน prepare-runtime"
  ทั้งที่ prepare-runtime ไม่ต้องถามอะไรเมื่อ build deps ครบ · ขาด deps + sudo ขอรหัส = die พร้อมคำสั่ง
  `sudo apt-get update -y && sudo apt-get install -y <ที่ขาด>` (เทสรัน start ทั้งสคริปต์กับ git/cmake/nvcc ปลอม)
- **`lmds deploy --gguf <ไฟล์|quant>`** (`generate` ด้วย) — repo หลาย variant แบบ non-interactive เคย exit 1 "ต้องระบุไฟล์"
  ทั้งที่หน้าเว็บให้เลือกไว้แล้ว · รับชื่อไฟล์เต็ม / ชื่อ quant (`Q8_K_XL` ไม่สนตัวพิมพ์) / ส่วนของชื่อที่ตรงไฟล์เดียว ·
  ตรงหลายไฟล์ = ปฏิเสธพร้อมรายการ ไม่เดา · ข้อความ non-interactive ชี้ไปที่ `--gguf`
- **โหลดขนาน (`fetch_parallel`) ตรวจดิสก์ก่อน** — ส่วนย่อยใน `.parts/` + ไฟล์รวมตอนต่อกัน = 2 เท่าของไฟล์ · ดิสก์ไม่ถึง
  = บอกแล้วถอยไปสตรีมเดี่ยว (ใช้ 1 เท่า) · ไม่พอแม้ไฟล์เดียว = die ตั้งแต่ต้นพร้อมทาง `MODEL_DIR=/data/models` ·
  ลูปคืบหน้าเช็คทุกวินาที (เดิม `sleep 30` ก่อนดูครั้งแรก — ไฟล์ที่เสร็จใน 2 วิ นั่งรออีก 28 วิ ทุกรอบ resume)
- **`download` ซ้อนกันบน bundle เดียวถูกปฏิเสธ** (`flock` บน `MODEL_DIR/.download.lock`) — เคสจริง `node push --download`
  จบ exit 1 ขณะ curl ยังโหลดต่อ: สอง download เขียน `.parts/` ชุดเดียวกัน ส่วนถูก append ซ้ำ → ลบ → อีกตัวเห็น
  "ไม่คืบหน้า" แล้ว die · ล็อกผูกกับ fd ที่ curl ลูกสืบไป — ตัวแม่ตายแต่ curl ยังเขียนอยู่ ล็อกยังถือ ซึ่งตรงกับความจริง
- **API key ไม่อยู่บน argv อีก** — llama.cpp เคยส่ง `--api-key <ค่า>` ให้ llama-server (`ps` อ่านได้ทั้งเครื่อง) →
  ใช้ env `LLAMA_ARG_API_KEY` (native export · docker `-e` ไม่มีค่า) · vLLM/stacked เคย `-e VLLM_API_KEY=<ค่า>`
  บน argv ของ docker run → export แล้ว `-e VLLM_API_KEY` เฉย ๆ เหมือน HF_TOKEN · `serve-args` ไม่พิมพ์ key ·
  SGLang ยังต้อง `--api-key` (ไม่มี env คู่)
- **embedding**: renderer ปฏิเสธแผน embed บน SGLang (เดิม render controller แบบ chat ให้เงียบ ๆ) · README ของ bundle
  embed แนะ `test-embed` ไม่ใช่ `test-text` และบอกว่าไม่มี output token · `client-config` ของ llama.cpp embed ให้
  `max_input_tokens` = context ต่อ slot ทั้งก้อน + `pooling` + `endpoint` (สูตร chat เคยติดลบกับ context 512 แล้ว die) ·
  ยืนยันกับ image จริง (nvcr vLLM 0.20.1): `--runner pooling --convert embed` มีอยู่ (`ConvertType = none|embed|classify`)
  และ `HF_HUB_ENABLE_HF_TRANSFER` เลิกใช้แล้วใน huggingface_hub 1.x (hf-xet 1.5 ทำ chunk ขนานเอง) — ทาง vLLM/SGLang/stacked
  จึงไม่ต้อง port curl -r
- **adopt จดที่เก็บ weight** (`MODEL_PROFILE["weights"]`: path/kind/binds จาก bind mount ที่ container ใช้จริง · native = ไฟล์
  บน `-m`) — เดิม remove บอกแค่ "ต้องใช้ sudo rm -rf" โดยไม่มี path · controller ที่ adopt มีคำสั่ง `remove-plan` และ
  `status`/`info` พิมพ์ weight ที่ `lmds remove` จะลบ
- **commit ย่อ 7 vs 8 ตัวใน CLI** — `_same_commit` เทียบแบบ prefix (กติกาเดียวกับ `sameCommit` บนหน้าเว็บ) ·
  `node list` ป้าย `≠ hub` เฉพาะเครื่องที่ต่างจริง · สรุปหลัง `node install` บอก "ตรง hub" / "ยังไม่ตรง hub (hub: …)"
  แทนที่จะให้คนเทียบ hash เอง
- `_run_detached`: ssh สะดุดหนึ่งรอบเคยรีเซ็ต `shown` แล้วพิมพ์ log ทั้งก้อนซ้ำ · stacked `status`/`stop` พูดถึง worker
  ทุกตัว (`WORKER_IPS`) ไม่ใช่แค่ตัวแรก · docstring ของ `generate` บอกว่ายังไม่ validate/zip ทั้งที่ทำแล้ว
- ยืนยันว่าถูกอยู่แล้ว (เทสคุมไว้): ทุกคำสั่งในบล็อก COMMANDS ของ usage ถูก dispatch จริงในทั้ง 6 รูปแบบ controller ·
  resume รายส่วนของ fetch_parallel · `--jinja`/`bundle.args` ถึง argv · เอกสาร USAGE §2/§3.5/§4.9/§8 + INSTALL §4.3

- **[สูง] แก้ทับงาน audit: llama.cpp API key ต้องเป็น `--api-key-file` ไม่ใช่ env `LLAMA_ARG_API_KEY`** — ทดสอบกับ
  llama-server จริง (b10799, dgx-spark03): env ตัวนั้น**ไม่มี** → ตั้ง API_KEY แล้วเซิร์ฟเวอร์รันแบบไม่มี auth เงียบ ๆ
  (ไม่ใส่ key ก็ 200) · `--api-key-file` (ไฟล์ 0600 ใน RUN_DIR, mount ro ใน docker) ให้ 401/401/200 ถูกต้องและ key
  ไม่อยู่บน argv · เทสตรวจไฟล์+สิทธิ์แทนการเชื่อ env · บทเรียน: การเปลี่ยนเรื่อง auth ต้องรันกับ binary จริงก่อนเสมอ

- **[สูง] install.sh ทำให้ node ไม่มี lmds เมื่อ pip ล้ม** — เดิม `venv --clear` ทับของเดิมทันทีแล้วค่อย pip install
  → PyPI จากไซต์ Neronain ตอบช้า 10 วิ/คำขอ build wheel ล้ม → spark-head เหลือแต่ checkout ไม่มี `lmds` (เจอตอน
  ไล่อัปเดตฟลีต 2026-09-04) · ตอนนี้ย้าย venv เดิมไป `venv.old` แล้วติดตั้งใหม่ที่ path จริง (สร้างที่ `venv.new` แล้ว mv ไม่ได้ —
  shebang ฝัง path) pip ล้ม = ย้าย `venv.old` กลับ ของเดิมยังใช้ได้และบอกชัด · `PIP_RETRIES=8 PIP_TIMEOUT=60` เป็นค่าเริ่มต้น

**Audit stacked (vLLM TP ข้าม 2–4 Spark) ฝั่ง hub: web / nodes / cli** — ลูกค้า: "download ไม่ผ่าน · analyze ไม่ผ่าน ·
runtime ไม่ผ่าน · multi-node ไม่เคยติด" · ไล่จากหน้าเว็บ/CLI ถึง controller บน head แล้วพบว่าข้อต่อระหว่าง hub กับ
controller ขาดหลายจุด · ทุกข้อล้มก่อนแก้ใน `tests/test_audit_stacked_orchestration.py` (SSH ปลอมทั้งหมด) · รันหมอ
อ่านอย่างเดียวกับคู่จริง spark-head ⇄ spark-worker ผ่านทุกข้อ (ssh head→worker เคยตั้งมือไว้แล้ว · cluster.env ของ
llama-3-3-70b-instruct ตรงทะเบียน)

- **[สูง] head ไม่เคยมีกุญแจไป worker** — `lmds node setup`/หน้าเว็บติดตั้งแต่กุญแจของ *hub* ลงทุกเครื่อง แต่ controller
  stacked รันบน head แล้ว `ssh ${SSH_USER}@${WORKER_IP}` ด้วยกุญแจของ head เอง → sync-worker/start ตายด้วย
  "Permission denied (publickey)" ทุกครั้งที่ไม่ได้ตั้งมือ · ใหม่ `lmds cluster pair <head> <worker…>` +
  `POST /api/cluster/pair` + ปุ่ม Pair SSH บนหัวกลุ่ม (`nodes/cluster_ssh.py`): กุญแจ**เกิดบน head** (ไม่ผ่าน hub) ·
  public key ลง authorized_keys ของ worker · stanza ใน `~/.ssh/config` ของ head (IdentityFile + `StrictHostKeyChecking
  accept-new` — BatchMode ตอบคำถาม host key ครั้งแรกไม่ได้) ทำซ้ำได้ ไม่แตะบรรทัดของผู้ใช้ · ยืนยันด้วย ssh เปล่า ๆ แบบ
  เดียวกับ controller · หน้าเว็บทำให้เองหลังเขียน cluster.env ตอน push จาก wizard
- **[สูง] cluster.env ไม่เคยดูว่า bundle ถูก render มากี่เครื่อง** — กลุ่ม 4 เครื่องกับ bundle 2 เครื่องได้ `NNODES=4/TP=4`
  ทับแผน (ไฟล์ถูก source ก่อน default ของสคริปต์จึงชนะ) · bundle 4 เครื่องที่เลือก worker ตัวเดียวจากหน้าเว็บได้ TP=2 ที่
  โมเดลไม่ fit · ตอนนี้ `/api/cluster/write` และ `lmds cluster write` อ่าน `NNODES` จาก controller ใน bundle บน hub
  (`nodes/stacked.py`) แล้วตัดกลุ่มให้เหลือ head + worker ตามจำนวนนั้น (ระบุ `workers` เรียง rank ได้) · ไม่พอ/เกิน =
  ปฏิเสธพร้อมบอกว่าต้อง target ไหน
- **wizard ตรวจคู่ก่อน analyze** — เดิม target stacked รับ machine/worker อะไรก็ได้ (ไม่มี worker · worker = head ·
  คนละไซต์/ไม่มีวงร่วม) แล้วไปตายที่ push/cluster.env ทีหลังโดยไม่มีเหตุผล → 422 `{kind:"cluster"}` ด้วยกติกาเดียวกับ
  หน้า Cluster ก่อนแตะ Hugging Face · worker ถูกส่งเฉพาะ target stacked — เลือก stacked แล้วเปลี่ยนใจเป็น single เคยหัก
  หน่วยความจำของ worker ที่ไม่เกี่ยวออกจาก budget ทั้งฝั่ง JS และ server
- **download บน head ไม่ทำให้ worker มี weight** — ปุ่ม download (repair) บนการ์ด head ของโมเดล stacked ต่อ
  `sync-worker && verify-worker` ให้เป็นงานเดียว (ขั้นถัดไปรันเมื่อขั้นก่อนสำเร็จ) · `lmds node push <head> <slug>
  --download --start` กับ bundle stacked เขียน cluster.env ตามกลุ่มจริง + จับคู่กุญแจ + ต่อ sync/verify ก่อน start —
  เดิมจบ "สำเร็จ" ที่ head แล้ว start ถาม IP ที่ไม่มีใครตอบ/ตายที่ worker
- **โมเดล stacked ขึ้นทั้งสองการ์ด** — bundle อยู่ที่ head เท่านั้น การ์ด worker จึงว่างทั้งที่เครื่องถูกใช้อยู่ · `lmds agent
  info` อ่าน cluster.env ข้าง controller (`inventory.read_cluster_env` → `model.cluster`) · hub เทียบ IP กับ
  cluster_ip ในทะเบียนแล้วเติมเงาลง snapshot (`state.decorate_stacked` — บนสำเนา ไม่สะสมในแคช): head ได้ป้าย
  "stacked head · worker <ชื่อ>" · worker ได้แถว "stacked worker of <head>" พอร์ตเดียวกัน ไม่มีปุ่ม · ทั้งทาง SSE และ
  `/api/nodes/<n>/inventory`
- **`lmds cluster doctor <head> <worker> [--slug]` + `GET /api/cluster/doctor` + ปุ่ม Doctor บนหัวกลุ่ม**
  (`nodes/doctor.py`) — เดิมเห็นแค่ "not ready" · ตรวจทีละข้อพร้อมคำสั่งแก้: ทะเบียน · ต่อถึง · GPU · opt-out · ไซต์ ·
  ฮาร์ดแวร์ · cluster IP (unset/mismatch/slow/link-local + IP ที่เสนอ) · วงเดียวกัน · สายขึ้น · negotiate ต่ำ (เตือน) ·
  ดิสก์ < 150 GB (เตือน) · **ssh head→worker จริง** (+ ping เมื่อล้ม) · bundle/cluster.env บน head ตรงทะเบียนไหม ·
  รหัส + ประโยคสองภาษา (CLI ไทย · เว็บอังกฤษ) · อ่านอย่างเดียว
- `lmds cluster` เป็นกลุ่มคำสั่งของตัวเอง (`show` · `write` · `pair` · `doctor`) — `node cluster` ยังใช้ได้ · ปุ่ม
  `logs-worker` บนการ์ด head (log ของ container บน worker — ปุ่ม logs เดิมเห็นแต่ head) · ยกเลิก start ของ stacked
  บอกว่า container บน worker อาจยังรันอยู่ต้อง stop ก่อน · hub ที่ไม่มี GPU (VM ควบคุม) ขึ้นเป็น "control plane —
  not a stacked candidate" แทน "not ready · 10G too slow" พร้อมปุ่ม Include/Exclude ที่ไม่มีความหมาย ·
  `suggested_ip` = IP ที่ตั้งไว้เมื่อผ่านการตรวจแล้ว (spark-head เคยถูกเสนอ 10.100.153.1 ทั้งที่ 10.100.152.1 ถูกอยู่แล้ว)

**Audit stacked รอบวางแผน 2026-09-04 (ชุด planner: inspector / fit / brain / recipes / web deploy.analyze)** — ลูกค้า:
"analyze ล้ม" · "deploy หลายเครื่องไม่เคยขึ้น" · "DeepSeek-V4-Flash-NVFP4 ไม่ผ่าน" · ไล่จาก spark-head + spark-worker
บน hub จริง (HF จริง, ทะเบียนจริง) · ทุกข้อมีเทสที่ล้มก่อนแก้ใน `tests/test_audit_stacked_plan.py`

- **[สูง] image ที่ตรึง digest ถูกตัดสินว่า "ไม่มีอยู่จริง" แล้วลดรุ่นเงียบ ๆ เป็น nvcr ที่ไม่มี FP4 kernel** — สูตรที่ sync
  มาของ ucbye/Qwen3-Coder-Next-NVFP4-GB10 ใช้ `avarok/dgx-vllm-nvfp4-kernel@sha256:3654…` (ตัวที่รันอยู่จริงบน
  spark-head) · `split_ref` ตัดที่ `:` ตัวสุดท้าย → repo `…kernel@sha256` + "tag" = เลข digest → registry 404 → แผน
  เปลี่ยนเป็น nvcr 26.05 → stacked start ตายด้วย `cvt .e2m1x2 not supported on sm_121` ทุกครั้ง · ตอนนี้ digest ถูกตรวจ
  เป็น digest (`manifests/sha256:…`) และ `resolve_digest` ไม่ถาม registry ซ้ำ · image ของ**สูตร**ที่ registry ตอบไม่พบ
  ถูกคงไว้พร้อมเตือน (สูตรคือหลักฐานว่ารันจริง) · NVFP4 บน GB10 ที่ต้องถอย image ถอยไป
  `vllm/vllm-openai@sha256:61fc…` (ตัวที่ spark04/veerasiam รันอยู่) + env marlin 4 ตัว — ไม่ใช่ nvcr อีกต่อไป
- **[สูง] สูตรที่ sync มาทับของ catalog ทั้งก้อน — env/flag ของ DeepSeek-V4 หายหมดทั้ง single และ stacked** — entry ที่
  sync จาก header ของ controller รู้แค่ `serving: {gpu_util, max_num_seqs}` แล้วทับ dict ทั้งก้อน → kv_cache_dtype
  nvfp4_ds_mla · --block-size 256 · compilation_config PIECEWISE · env ปิด CUDA-graph profiler หายหมด แผนบน hub ออกมา
  `extra_flags: []` (vLLM ตาย "Expected 7 but got 8 arguments") · และคีย์ที่ publish เขียนไว้ระดับบนสุด (`engine_env` ·
  `tool_parser` · `reasoning_parser` · `extra_args`) ไม่ใช่ฟิลด์ของ Recipe จึงถูกทิ้งตอนโหลด — env marlin ของ ucbye
  ไม่เคยถึงแผน · ตอนนี้รวมทีละคีย์ (ที่ sync พูดถึงชนะ ที่เงียบไว้คงของ catalog · `image_for` คงเมื่อ image เดียวกัน)
  และแปลงคีย์เหล่านั้นให้ · แผนที่หน้าเว็บได้ (`_plan_payload`) แสดง `kv_cache_dtype` / `extra_env` / `node_count` /
  `tensor_parallel` ด้วย — เดิมไม่มีจึงดูเหมือน "สูตรไม่ทำงาน" ทั้งที่ค่าอยู่ใน bundle
- **flag ที่ controller เป็นเจ้าของหลุดมาจาก LLM** — `--tensor-parallel-size 1` / `--nnodes` / `--node-rank` /
  `--distributed-executor-backend` อยู่ใน allowlist · vLLM ให้ตัวหลังชนะ → TP=1 บน 2 เครื่อง head รอ worker ที่ไม่มีวันมา ·
  harden ตัดทิ้งพร้อมเตือน และ prompt บอก LLM ตั้งแต่ต้นว่า target กี่เครื่อง/ใครตั้ง TP (เดิมเห็นแค่ชื่อ target)
- **fit ของ stacked ไม่มีตัวเลขต่อเครื่องและไม่เคยหัก NCCL buffer จริง** — budget รวม 227 GB มีแต่โน้ต "ต้องเผื่อ" ·
  ตอนนี้หัก 3 GB/เครื่อง (221 GB) และ FitReport/payload มี `per_node` (capacity · OS · engine · comm buffer · budget ·
  weights/N · KV/N · reserved ของเครื่องที่แน่นสุด) · vLLM ที่เหลือ KV < 2 GB = start ไม่ขึ้น ("No available memory for
  the cache blocks") ไม่ใช่ "fits ที่ context 4096" — Qwen3-235B-A22B FP8 (220 GiB) บน 2×Spark เคยตอบ
  fits-reduced-context · ทางเลือกชี้ preset ที่พอจริง (`dgx-spark-stacked-4`) แทน "ใช้ stacked" ทั้งที่กำลัง stacked อยู่
- **deploy.analyze กับคู่เครื่องที่จับกันไม่ได้ตอบ 200 ด้วยแผนที่ไม่รู้ว่าเครื่องที่สองคือใคร** — ไม่เลือก worker · worker = head ·
  ไม่มี cluster IP · `stack: false` · คนละไซต์ · เลือก worker แต่ target single (เดิมได้แผน single เงียบ ๆ push ไป head
  เครื่องเดียว) · GGUF/SGLang กับ stacked (เดิมผ่าน analyze แล้วตาย ValueError ตอน generate / render ด้วย template ของ
  vLLM) · embedding+stacked เคย 500 (PlanError จาก rule-based ไม่ถูกจับเมื่อไม่มี LLM) → ทั้งหมดเป็น 422 `{kind, message}`
  พร้อมทางออก · มี worker แต่ไม่ส่ง target = ตั้งใจ stacked จึงเลือก `dgx-spark-stacked` ให้ · gated บอกวิธีใส่ token
  ตรง ๆ (ช่อง HF token บนหน้าเว็บ / `lmds config set-key hf`) · พอร์ตของ stacked เลือกที่ว่างบนทั้ง head และ worker
- ยืนยันว่าถูกอยู่แล้ว (จาก hub จริง): DeepSeek-V4-Flash-NVFP4 ไม่ gated/ไม่ private (analyze ผ่านโดยไม่มี token · 46 shard ·
  ctx 1M) · payload `fit` ของ stacked มีครบ (reserved = เครื่องที่แน่นสุด × N) · MLA: config ของ V4 ไม่มี kv_lora_rank
  จึงคิดแบบ 1 kv-head × head_dim 512 (88 KB/token bf16) · `from_hardware_report` นับ dual-GPU เป็นเครื่องเดียว

**Audit stacked controller ทั้ง lifecycle (ชุด generator / fleet) — "download fails · prepare-runtime fails · multi-node
never comes up · DeepSeek-V4 does not pass"** — ไล่ทุกคำสั่งอย่างที่ลูกค้ารันจาก head แบบไม่มี tty (hub สั่ง) ด้วย
docker/ssh/rsync/ip/df ปลอมที่บันทึก argv ต่อ node · เทียบกับ bundle จริงที่ generate จาก hub (DeepSeek-V4-Flash-NVFP4 ·
Qwen3-235B FP8) และคำสั่งอ่านอย่างเดียวบน spark-head/spark-worker · ทุกข้อมีเทสล้มก่อนแก้ใน
`tests/test_audit_stacked_controller.py`

- **[สูง] `verify-worker` ไม่เคยตรวจอะไรเลย** — บนเครื่องจริงพิมพ์ PASS ใน 1 วิ โดยไม่มีบรรทัด "worker shards:" ·
  สองสาเหตุซ้อนกัน: (1) `docker run` ไม่มี `-i` → stdin ไม่ถึงคอนเทนเนอร์ python3 ได้สคริปต์ว่างแล้วจบ 0 (2) heredoc ของ
  Python อยู่**ใน double quote** ของ argument ที่ส่งให้ ssh → bash ถอด `"` ทุกตัวในโค้ด (`os.environ[MODEL_SLUG]`) ถ้า
  stdin ถึงจริงจะ SyntaxError ทุกครั้ง · ตอนนี้ส่งสคริปต์เป็น base64 ทาง stdin + `-i` และตรวจ**ขนาดทุก shard** เทียบ Hub
  (rsync `--partial` ทิ้งไฟล์ครึ่งเดียวชื่อเดิมไว้ นับจำนวนผ่านแล้ว start ไปตายที่ safetensors header บน worker)
- **[สูง] worker คุย NCCL ด้วย management IP ไม่ใช่ transport IP** — `worker.sh` ตั้ง `VLLM_HOST_IP=<IP ใน WORKER_IPS>`
  และหา interface จาก IP นั้น ขณะที่ head ผูกกับ `TRANSPORT_IP_MASTER` → คลัสเตอร์ที่แยกสาย 200G จาก management ได้
  head บนสายเร็ว/worker บนสายช้า หรือต่อกันไม่ได้เลย (`TRANSPORT_IP_WORKER` ที่ผู้ใช้ตั้งไม่เคยถูกใช้นอกจาก network-info) ·
  เพิ่ม `TRANSPORT_IPS_WORKER` สำหรับ 3-4 เครื่อง · worker ที่ไม่มี IP นั้น = die ทันทีพร้อมบอกให้ตั้งตัวไหน
- **[สูง] ตรวจ image ก่อน start ถามแค่ worker ตัวแรก** — 4 เครื่องที่ตัวท้ายไม่มี image ผ่านด่านไปตายตอน `docker run`
  บนเครื่องนั้นระหว่างตัวอื่นเปิดไปแล้ว · ตอนนี้วนทุก worker และทุก die บอกชื่อเครื่อง + คำสั่ง `ssh <user>@<ip> docker pull
  '<image>'` · `prepare-runtime` ไม่ตาย raw ใต้ set -e อีก: pull ล้มที่ node ไหนบอก node นั้นพร้อมสาเหตุที่พบบ่อยของ
  registry นั้น (ghcr rate-limit → `docker login ghcr.io` · nvcr → NGC key · proxy ของ docker daemon · เครื่องไม่มีเน็ต →
  `docker save | ssh docker load`) · สั่งซ้ำผ่านทันที (idempotent)
- **คำสั่งที่แตะ worker จาก hub (ไม่มี tty) ssh ไปเครื่องตัวอย่าง 10.100.152.2 เงียบ ๆ** — prompt ถามเฉพาะ start/restart
  และเฉพาะเมื่อมี tty · prepare-runtime/sync-worker/verify-worker ไม่มี cluster.env จึงตายหลัง 10 วิด้วย "เช็ค SSH" ที่พาไป
  ผิดทาง · ตอนนี้ทุกคำสั่งที่แตะ worker ต้องรู้คลัสเตอร์ก่อน: มี tty ถาม · ไม่มี = die บอก `lmds node cluster --write <slug>
  --head <เครื่อง>` หรือ env · `status`/`network-info` ติดป้าย "ยังไม่ตั้งค่า" · กด Enter ยืนยันค่าเดิม = นับเป็นค่าจริง
- **SSH head→worker ล้มได้แค่ "Permission denied (publickey)" ดิบ ๆ** — key ที่ hub ใช้เข้า head ไม่ใช่ key ของ head ·
  ทุกคำสั่งที่แตะ worker ทดสอบ `ssh -o BatchMode=yes` ก่อนงานยาว แล้วบอกทีละขั้นว่าทำอะไรบนเครื่องไหน (`ssh-keygen` ·
  `ssh-copy-id <user>@<worker>` · SSH_USER ต่าง · timeout = IP ผิดสาย) · rsync ของ sync-worker ใช้ ssh ตัวเดียวกัน
  (`-e "ssh -o BatchMode=yes -o ConnectTimeout=10"`) — เดิมเรียก ssh เปล่าที่ถามรหัส/host key แล้วค้างเงียบเมื่อไม่มี tty
- **download**: ตรวจดิสก์ก่อนเริ่ม (โมเดล 150-220 GB · บอก `HF_HOME=/data/hf`) · ส่ง `HTTP(S)_PROXY`/`NO_PROXY`/`HF_ENDPOINT`
  เข้าคอนเทนเนอร์ด้วยชื่อ (proxy URL มักมีรหัสผ่าน ไม่ขึ้น argv) — `--network host` แชร์แค่ network ไม่ใช่ env ไซต์หลัง proxy จึง
  "download ล้มเหลว" ทั้งที่ curl จาก host ได้ · ล้มแล้วอ่าน log ของตัวโหลดมาบอกชนิดสาเหตุ (401 gated → HF_TOKEN · 403 · 404
  revision · No space left · DNS/proxy → HTTPS_PROXY/HF_ENDPOINT · Xet) และ**ไม่ลองซ้ำโดยปิด Xet** กับพวกที่ปิด Xet ไม่ช่วย ·
  เขียนลง `$HF_HOME/hub/` (เลย์เอาต์มาตรฐานเดียวกับ worker/single/clone/hf CLI) แทนแบบแบน — ของเก่าที่ค้างแบบแบนโหลดต่อที่เดิม
- **sync-worker**: verify ฝั่ง head ก่อนลาก 150 GB · เช็คว่า worker มี rsync (เดิมจบด้วย exit 127 ไม่บอกเครื่อง) · ซ่อม dir
  ปลายทางที่ container เขียนเป็น root ด้วยกลไกเดียวกับ start · เช็คดิสก์ worker · ไม่ลาก `*.incomplete` · rsync ล้ม = แปล exit
  code (11 ดิสก์เต็ม · 12/255 สายหลุด · 23 สิทธิ์) + บอกว่าสั่งซ้ำได้ resume — เดิมตาย raw ใต้ set -e
- **start**: env ของสูตร (`extra_env`) และ `ENGINE_ENV` ถึง worker ผ่าน `export %q` (ค่าที่มีช่องว่าง/JSON เคยแตกเป็นหลาย
  token) · ยืนยันด้วยเทสที่รัน start ทั้งสคริปต์ว่า head `docker run` และ `worker.sh` ทุกตัวได้ env marlin 4 ตัว · image
  digest จาก bundle.env · `TOOL_CALL_PARSER` จาก bundle.env · `--block-size 256` / `--compilation-config {…}` /
  bundle.args ถึง argv ทั้งสองฝั่ง · worker ตายได้คำอธิบายเดียวกับ head (`explain_crash` อ่าน log ผ่าน ssh) · ตัวจำแนกรู้จัก
  `DistBackendError`/`ncclSystemError`/`DistStoreError` (บอกลำดับเช็ค interface · MASTER_PORT · `NCCL_IB_DISABLE=1`) ·
  `fp8_ds_mla layout only supports fp8 kv-cache` → `KV_CACHE_DTYPE=fp8` · ptxas e2m1 → คำสั่ง `lmds set --engine-env` ครบ 4 ตัว
- **`serve-args` สำหรับ stacked** (เดิมมีแต่ single/llama.cpp) — argv ของ head/worker + engine env โดยไม่แตะ docker/ssh ·
  ยืนยันกับ bundle จริงจาก hub: `--kv-cache-dtype`/parser/`--nnodes`/`--master-addr` ถึง argv (extra_flags/extra_env ของ
  DeepSeek ยังว่างที่ฝั่ง planner — แก้ในชุด brain/recipes) · usage เคยพิมพ์ `{{ slug }}` ดิบ (heredoc อยู่ใน raw) ·
  usage/README ชี้ `lmds node cluster --write` + key ของ head แทน "แก้ CONFIG ในสคริปต์"
- **`status` บอก "API: healthy" ทั้งที่ container ของ bundle นี้ไม่มีสักตัว** (เคสจริง spark-head: 8000 เป็นของ
  qwen3-coder-next แบบ single) → เทียบ id จาก `/v1/models` กับ served name แล้วเตือนพร้อม `--port` · `network-info` หา
  HCA แบบเดียวกับ start (เดิมพิมพ์ "จะ fallback TCP" บนเครื่องที่ start เจอ rocep1s0f1)
- **systemd unit ฆ่า `start` ที่ 1800 วิ ระหว่าง stacked ยังโหลด** — controller เองรอ /health ถึง 5001 (DeepSeek 157 GB) /
  6906 วิ (Qwen3-235B) · `render_unit` ใช้ `TimeoutStartSec` ≥ STARTUP_TIMEOUT ของ bundle (+300 · bundle.env ชนะ)
- **`lmds clone` กับ head ของ stacked** — มองแค่ `$HF_HOME/hub/` จึงตอบ "ยังไม่มีไฟล์โมเดล" กับ cache แบบแบนที่ download
  เดิมสร้าง · และ `cluster.env` ของคู่เก่าไม่ติดไปคู่ใหม่ (`--exclude=cluster.env` — controller ใหม่บอกให้ hub เขียนให้)
- ยืนยันว่าถูกอยู่แล้ว (จากเครื่องจริง/เทส): head มี key ไป worker (`ssh -o BatchMode=yes` ผ่าน) · rsync ทั้งสองเครื่อง ·
  HCA ชื่อ `rocep1s0f1` (ไม่ใช่ mlx5_N — sysfs walk รองรับ) · `NCCL_SOCKET_IFNAME` ใน cluster.env ตรง interface จริง ·
  API key ผ่าน env ไม่ขึ้น argv · worker ตัดสินเลย์เอาต์ HF cache เองตอนรัน · ทั้ง head และ worker ไม่มี image ของ DeepSeek
  (`ghcr.io/anemll/dspark-vllm-gx10`) และ worker ไม่มี `vllm/vllm-openai:cu130-nightly` ของ Qwen3-Coder-Next → ต้อง
  `prepare-runtime` ก่อน start (ตอนนี้บอกชัดว่าเครื่องไหนขาด) · ยังไม่ได้ตรวจ: hf_xet/Xet ในสอง image ที่ตรึงไว้ (ไม่ได้ pull)
- **stacked ไม่มีชุดทดสอบ tool/reasoning/bench** — `./<slug>-stacked.sh test-tools` และ `bench` พิมพ์ usage เฉย ๆ ทั้งที่ปุ่มบน
  หน้าเว็บกับ allowlist ของ hub มีชื่อพวกนี้อยู่แล้ว (เจอจริง 2026-09-04) · ย้าย `test-reasoning` / `test-tools [both|auto|required]` /
  `parsers` มาจาก controller เดี่ยว และเพิ่ม `test-vision` (เฉพาะ plan multimodal — vLLM ฝัง projector ใน weight ไม่มีไฟล์แยก) /
  `bench [RUNS] [TOKENS]` (ttft + tok/s ผ่าน stream) / `stress [REQUESTS] [CONC]` (p50/p95 + จำนวนที่ล้ม) ให้ทั้ง stacked และ single
  vLLM — `bench`/`stress` เคยมีแต่ชื่อใน allowlist ไม่มีตัวจริงใน template ไหนเลย · ชุดนี้คุยกับ head ที่ 127.0.0.1 เท่านั้น จึงไม่ต้องมี
  cluster.env (`_require_cluster_config` ยังกันเฉพาะคำสั่งที่แตะ worker) · `parsers` อ่าน registry จาก `vllm.tool_parsers` ก่อน (0.28 ย้าย
  ออกจาก `vllm.entrypoints.openai.tool_parsers`) แล้วถ้าอ่านจาก module ไม่ได้เลยก็ grep choices จาก `vllm serve --help` แทนการตอบว่า
  "อ่านไม่ได้" · เทส `tests/test_stacked_test_commands.py` รัน controller จริงกับเซิร์ฟเวอร์ HTTP ปลอม และยืนยันว่า usage กับ dispatch
  table ตรงกันทั้งสอง template (usage ของ single เคยลืม `info`)
- **Wizard ตั้งค่าเครือข่าย cluster บนหน้าเว็บ** (เทียบเท่า Cluster Assistant ของ NVIDIA Sync — ต่อสาย ConnectX-7 QSFP ของ DGX Spark
  จากคอนโซล ไม่ต้องไปพิมพ์ netplan เอง) · ปุ่ม "Set up cluster network" ที่หัวหน้า Other machines และที่หัวกลุ่ม cluster (สมาชิกถูกเลือกไว้ให้) ·
  5 ขั้น: **Devices** (เลือก Spark 2–4 เครื่อง — เครื่องที่ต่อไม่ติด/ไม่มี GPU/ไม่ใช่ GB10 ถูกปิดพร้อมบอกเหตุผล) → **Cabling check**
  (กล่อง QSFP port 1/2 ต่อเครื่อง: มีสาย/ความเร็ว/IP/netplan-managed · topology ที่ตรวจพบ + กติกา NVIDIA: 2 เครื่อง = 1 สาย · 3 = วงแหวน
  ใช้ทั้งสอง port · 4 = สวิตช์ ตั้ง port เป็น 200G เอง · ปุ่ม Re-check · สายขาดที่เครื่อง/port ไหน = ไปต่อไม่ได้และบอกชื่อ) → **Plan**
  (base subnet แก้ได้ + Re-plan · ตารางลิงก์ node/iface/IP สองฝั่ง · netplan YAML ต่อเครื่องกดกาง/พับ · warnings) → **Apply**
  (รหัส sudo ต่อเครื่องหรือรหัสเดียวทุกเครื่อง · ส่งไปกับ body ครั้งเดียว ล้างช่องทันที ไม่ลง localStorage — กติกาเดียวกับฟอร์ม setup ·
  ตามงานที่ `GET /api/cluster/apply/{id}` แล้วแปลง steps เป็นติ๊กต่อเครื่อง sudo → write netplan → verify addresses → ping → pair SSH → registry
  · ล้ม = rollback และค้างที่ขั้นนี้ · applied แต่ ping/SSH ไม่ผ่าน = ไปขั้น Verify ให้เห็นว่าอะไรล้ม) →
  **Verify** (ตาราง ping · ความเร็วลิงก์ — 50G ขึ้นเตือนให้ไปดู port สวิตช์ · ผล pair SSH · สรุป cluster doctor + ปุ่ม Run doctor again ·
  "Done — cluster IPs saved to the registry") · ปุ่ม **Ports** บนแถบ cluster ของการ์ดเปิดแผงดู QSFP ของเครื่องนั้นสด ๆ · **Remove cluster
  network** ต่อเครื่อง ต้อง confirm แล้วขอรหัส sudo ในฟอร์ม · API ที่ใช้: `POST /api/cluster/inspect|plan|apply|remove-net` +
  `GET /api/cluster/apply/{id}` + `GET /api/cluster/doctor` (แผง Ports อ่าน `fabric.qsfp_ports` จาก inventory เพราะ inspect ต้องการ ≥2 เครื่อง)
  · ตัวอ่าน payload รับทั้งรูปจริงของ backend (`ports[]` / `nodes{}` / `links[].ends`) และรูปตามสัญญาแรก (`fabric.ports` / `per_node` / `a,b`)
  · เทส `tests/test_cluster_wizard_ui.py` รัน JS จริงกับ fetch ปลอมรูปเดียวกับ inspect_nodes/build_plan/apply_plan/remove_net
  (gating สายขาด + กติกา ring 3 เครื่อง · ตารางแผนจาก payload + plan ok:false · YAML toggle · รหัสผ่านเฉพาะเครื่องที่เลือกและไม่ค้างใน
  DOM/localStorage · ติ๊กต่อเครื่องจาก steps · บรรทัดผ่าน/ล้ม/เตือนในขั้นตรวจ · apply ล้ม = rollback ค้างที่ Apply · confirm ก่อนถอดเครือข่าย ·
  หัวกลุ่มเปิด wizard พร้อมสมาชิก · สัญญารูปแรกยังอ่านได้)
- **หน้าเว็บเป็นอังกฤษทั้งหน้า** — ลูกค้าส่งภาพหัวกลุ่ม cluster ที่ปนสองภาษา ("Deploy ลงกลุ่มนี้" · "เปิด wizard โดยตั้ง target…" ·
  "เทียบเท่าคำสั่ง:") · กวาดทั้งไฟล์: ข้อความที่ผู้ใช้เห็น 207 จุด (หัวกลุ่ม/แถบ cluster · ฟอร์ม setup/แก้สิทธิ์/ไซต์ · ปุ่มวัดคะแนน ·
  wizard deploy · ฟอร์ม provider · command palette · ผู้ช่วย/แชต · ป้ายรุ่น/ชิปใน rail · หน้า login · alert/confirm ทุกตัว) แปลเป็นอังกฤษ —
  comment ยังไทย · ข้อความจาก backend (detail/error) ไม่แตะ · regex ที่จับ error ไทยจาก node รุ่นเก่า (`ยังไม่ได้ติดตั้ง LMDS|เก่าเกินไป`) คงไว้
  · เทสที่ปักสตริงไทยของหน้า (`test_web` setup form + wizard push note · `test_suggest_api_ui` ปุ่ม Save) ตามไปเป็นอังกฤษ

- **Backend ของ wizard ตั้งค่าเครือข่าย cluster** (เทียบเท่า Cluster Assistant + cluster network inspection ของ NVIDIA Sync แต่สั่ง
  จาก hub ผ่าน SSH) — เดิม LMDS แค่*จด* `cluster_ip` ลงทะเบียน ไม่เคยตั้ง interface ให้ใคร ลูกค้าที่ได้ Spark ใหม่จึงต้องไปเขียน netplan
  เองทีละเครื่อง · `tests/test_cluster_network_setup.py` (SSH/sudo/netplan ปลอมทั้งหมด · อ่านอย่างเดียวกับคู่จริงแล้วเห็นทั้งสองพอร์ต
  มีสาย 152.x/153.x และไฟล์ `99-nvidia-sync-cluster.yaml` ของ NVIDIA Sync อยู่ทั้งสองเครื่อง)
  - `detect_fabric` รายงานต่อ interface: `qsfp_port` (1/2 จาก PCI domain 0000/0002) · `function` (f0/f1) · `carrier` (LOWER_UP จาก
    /sys — สายเสียบและอีกฝั่งขึ้น) · `rdma_device` · `netplan_managed` (อ่านไฟล์ netplan ได้ = True/False · 0600 ของ root = None ไม่เดา) ·
    สรุปรายพอร์ต `qsfp_ports` (interface สองตัวต่อช่อง · ช่องไหนมีสาย · ตัวไหนถือ IP) · `netplan_files`/`nvidia_sync_netplan` · คีย์เดิมครบ
    (`group_qsfp_ports` จัดพอร์ตให้ node รุ่นเก่าที่ส่งแต่ชื่อได้ด้วย) · ถึง hub ทาง `lmds agent info` → `host.fabric` ตามเดิม
  - `nodes/netplan.py`: เดาผังจาก carrier (`direct-2` สาย 1–2 เส้น · `ring-3` ทั้งสองช่องทุกเครื่องเรียง A.p1→B.p2 · `switch-N` สายละเครื่อง ·
    ไม่ตรง = `unknown` พร้อมเหตุผลว่าสายขาดที่เครื่อง/ช่องไหนหรือปนกัน · `--topology` บังคับได้เมื่อตีความได้สองทาง) → เลือก interface
    ต่อช่อง (ตัวที่มี IP อยู่แล้วชนะ ไม่งั้น f1 ตามฟลีต) → แจก IP แบบ deterministic (direct/ring ลิงก์ละ /24 จาก `10.100.152.0/24` ปลาย
    .1/.2 · switch วงเดียว .1…N · IP เดิมที่เข้ากันเก็บไว้ · สายบริหารไม่แตะ) → YAML `/etc/netplan/99-lmds-cluster.yaml` (networkd ·
    dhcp4 no · optional · ไม่มี route) → `apply_plan`: ตรวจรหัส sudo *ทุกเครื่อง*ก่อนแตะเครื่องแรก → stage ทาง stdin → `sudo -S` (รหัส
    ทาง stdin เท่านั้น กรองออกจาก log) สำรองไฟล์เดิม + ย้ายไฟล์อื่นที่อ้าง interface เดียวกัน (NVIDIA Sync ชื่อเรียงหลังจะชนะเงียบ ๆ)
    ไป `/root/netplan-disabled/<ไฟล์>.<stamp>` → generate/apply → ยืนยัน IP + LOWER_UP ลองซ้ำ 6 รอบ → ล้ม = rollback ทันทีและหยุด →
    ping ทุกลิงก์ทั้งสองปลาย (ไม่ถึง = เสียบไขว้) → `cluster_ssh.pair_workers` บน IP ใหม่ → iperf3 5 วิ ถ้ามี (เตือน <90 เพดาน PCIe x4) →
    ทะเบียน `cluster_ip`/`cluster_iface` + ฟิลด์ใหม่ `cluster_links` (ทุกลิงก์ — วงแหวนมีสองวงต่อเครื่อง) · `remove_net` ย้ายไฟล์แบบ NVIDIA
  - `nodes/doctor.py::diagnose_network` — พอร์ต ConnectX ครบไหม · ช่องไหนมีสาย · ผังตรงไหม · function ซ้อน · negotiate ต่ำ · ไฟล์
    NVIDIA Sync ค้าง · ping ต่อลิงก์ (สองภาษาเหมือนหมอคู่)
  - API: `POST /api/cluster/inspect|plan|apply|remove-net` + `GET /api/cluster/apply/{id}` · apply เป็น job ตามได้ทาง `GET /api/jobs/{id}`
    (output `[เครื่อง] write netplan / netplan apply / verify addresses / ping X (ip) / pair SSH / registry: ok|failed` · exit 0 = ครบ) ·
    CLI `lmds cluster inspect|plan [--json]|apply [--yes]|remove-net` (getpass ต่อเครื่อง) · เอกสาร RUNBOOK §Cluster network setup +
    NETWORK.md ตารางพอร์ต/IP

- **หลายสายต่อเครื่อง — 3 เครื่องวงแหวน / 4 เครื่อง switch (cluster.env schema v2)** — controller stacked กับ `cluster.env` เคยรู้จัก IP
  เดียว/interface เดียวต่อเครื่อง · วงแหวน 3 Spark (A.ช่อง1→B.ช่อง2 · B.ช่อง1→C.ช่อง2 · C.ช่อง1→A.ช่อง2) ทำให้ head ถึง worker แต่ละตัว
  คนละสาย คนละวง → NCCL ได้ interface เดียวแล้วหาทางไป rank ที่อยู่อีกสายไม่เจอ · `fleet/cluster_env.py` render จาก topology
  (`topology_from_members` อ่าน `cluster_links` ของทะเบียน · `render_cluster_env` — คีย์เดิมครบ + `CLUSTER_TOPOLOGY=direct-2|ring-3|switch-N`
  · `LINKS_<rank>="iface:ip/prefix:peer_rank:peer_ip …"` · `NCCL_SOCKET_IFNAMES_<rank>` · `NCCL_IB_HCAS_<rank>` · `HEAD_TO_WORKER_IP_<rank>` ·
  `WORKER_HEAD_IP_<rank>` · `NCCL_CROSS_NIC=1` เฉพาะ ring · direct-2 จากทะเบียนเก่า = ไฟล์ 0.6.0 ทุกตัวอักษร) · controller: head ประกาศ
  ทุกสาย/HCA เป็น comma list · worker แต่ละ rank ได้ `worker.sh` ของตัวเอง (`VLLM_HOST_IP`=IP ที่ head ถึง · `--master-addr`=IP ของ head
  บนสายของตัว · ifnames จากไฟล์ · HCA เดิน sysfs ทีละ interface) · `check_running_on_master` ตรวจทุก IP ใน `LINKS_0` · `network-info`/
  `status`/`doctor` ตารางสายทุก rank + `ping -I <iface>` คู่ปลายสาย (doctor ล้มเมื่อสายตาย) · `sync-worker` ทางสายที่เร็วสุดที่ถึง ·
  `serve-args` + ใหม่ `start --dry-run` แสดง argv/env ทุก rank ไม่แตะ docker/ssh · renderer รับ target `dgx-spark-stacked-N` ที่ไม่มี preset
  (TP=N) · ไม่มีคีย์ v2 = พฤติกรรมเดิม (เทสเดิมทุกตัวเขียว) · RUNBOOK §8 (route /32 ที่วงแหวนต้องมี) · `tests/test_multilink_cluster.py`
  รัน controller จริงกับ ssh/ip/ping/sysfs ปลอมต่อเครื่อง · **ยังไม่ได้รัน NCCL จริงข้าม 3 เครื่อง** (ฟลีตมีคู่เดียว)
- **`lmds remove` ของ stacked เก็บกวาด worker ด้วย** — ผู้ใช้: "ลบโมเดล stacked แล้วลบที่ worker ไหม" · เดิมไม่: weight ที่ `sync-worker`
  คัดลอกไปทุก worker (75–173 GB) · container `lmds-<slug>-worker` · `/tmp/lmds-<slug>` · FlashInfer cache ของ image ที่ล็อก เหลือทั้งหมด
  โดยไม่มีใครบอก · `removal_plan` ตรวจ bundle stacked (`*-stacked.sh`/topology) อ่าน `cluster.env` ข้าง controller (คีย์ v2 ก่อน ·
  `WORKER_IPS`/`SSH_USER`/`WORKER_HF_HOME`) แล้วถามขนาดทุกรายการต่อ worker ด้วย ssh เดียว (`du -sb`) → รายการ "… บน worker <ip>"
  โผล่ทั้ง `lmds remove --dry-run` และกล่องยืนยันบนหน้าเว็บ · `remove_server`: หยุด → autostart → head → worker ทีละเครื่อง (ssh เดียว:
  `docker rm -f` → `rm -rf` → ของ root ผ่าน `docker run --rm -v … rm -rf` → `test -e` ยืนยัน) รายงานต่อรายการ · เครื่องที่ติดต่อไม่ได้ =
  "ยังเหลือบน <ip>: <paths> — ลบเอง: ssh …" และนับเป็นล้ม ไม่ข้ามเงียบ · `--keep-weights` เก็บ weight+lock บน worker ด้วย · FlashInfer
  cache ลบเฉพาะเมื่อไม่มี bundle อื่นล็อก image เดียวกัน (vLLM cache ใช้ร่วมกันทั้งเครื่อง ไม่แตะ) · controller ใหม่ `remove [-y]
  [--keep-weights]` พิมพ์แผน/ลบฝั่ง worker ได้เองโดยไม่ต้องมี lmds · `tests/test_stacked_remove.py` (ssh/docker ปลอม · 2 และ 4 เครื่อง ·
  ลำดับ · ติดต่อไม่ได้ · ไฟล์ของ root · keep-weights · CLI dry-run)
- **สูตร `nvidia/NVIDIA-Nemotron-3-Super-120B-A12B-NVFP4` อัปเดตจากของจริง** — ผู้ใช้ขอ "ลองตัวนี้แบบ full feature … แบบ stack" ·
  สูตรเก่า pin `vllm/vllm-openai:v0.20.0` ซึ่งไม่รู้จัก `nemotron_h` (hybrid Mamba MoE) · ตอนนี้ pin digest nightly
  `f5df5cc3…` (vLLM 0.28.1rc1 ตัวเดียวกับ Qwen3.8-Flash-Next stacked) + `extra_flags: --trust-remote-code
  --mamba-ssm-cache-dtype float16` ตาม README ของ NVIDIA · tool parser `qwen3_coder` (chat template เขียน `<tool_call><function=…>`
  แบบ Qwen) · reasoning parser `nemotron_v3` · `parsers` บน image นี้ยืนยันว่ามีทั้งสองชื่อ · รันจริง stacked TP=2 บน
  spark-head+spark-worker (10.2.1.195:8006): test-text / test-reasoning / test-tools / bench (decode 11.3 tok/s) / stress
  (รวม 37.8 tok/s) ผ่านทั้งหมด · เครื่องเดียวก็ยังลง (75 GB) แต่ stacked ได้ KV เพิ่มสำหรับ context ยาว/หลายคน
- **wizard เครือข่าย cluster ไม่บังคับกรอกรหัสของเครื่องที่ sudo ไม่ถามรหัส** — เคสจริง 2026-09-05 msi-4/msi-5:
  msi-5 ตั้ง NOPASSWD ไว้ แต่ wizard/`POST /api/cluster/apply` ตอบ 400 "ต้องใส่รหัส sudo" ทุกเครื่อง · ตอนนี้
  `inspect` ถาม `sudo -n true` ทุกเครื่องพร้อมกันแล้วส่ง `sudo_needed` จริง (เดิม hardcode true) · หน้าเว็บซ่อนช่องรหัส
  ของเครื่องนั้นและบอก "passwordless sudo — no password needed" · `apply_plan`/`remove_net` ไม่ได้รหัส = ตรวจ
  `sudo -n` (ผ่าน = step "sudo password not needed (passwordless sudo)" · ไม่ผ่าน = ล้มก่อนแตะอะไรพร้อมบอกว่าเครื่องไหน) ·
  CLI `lmds cluster apply|remove-net` เว้นว่างตอนถามรหัสได้ · เทส backend/API/UI (`test_cluster_network_setup.py` ·
  `test_cluster_wizard_ui.py`)
- **ปุ่ม deploy สองแบบชื่อชัดขึ้น** — ผู้ใช้ถาม "บนคือ single ล่างคือ stack ใช่ไหม" · ปุ่มบนขวา "Deploy model" →
  **Deploy to one machine** (tooltip อธิบายว่าเครื่องเดียว และชี้ไปปุ่ม stacked) · ปุ่มหัวกลุ่ม cluster "Deploy to this
  group" → **Deploy stacked to this group** พร้อมคำอธิบายว่า stacked = โมเดลเดียวแบ่งลง head + worker (TP=N) ได้ KV/
  context/คนพร้อมกันมากกว่า และถ้าจะลงเครื่องเดียวให้ใช้ปุ่มบน · command palette มีทั้งสองรายการ · USAGE §5 ตาม
- **ตั้ง context เกินเพดานโมเดลไม่ได้แล้ว (บอกตั้งแต่ตอนกรอก ไม่ใช่ตายตอน start)** — เคสจริง 2026-09-05
  หลังตั้งเครือข่าย msi-4/msi-5 ด้วย wizard สำเร็จ ลูกค้าเทส stacked `llama-3-3-70b-instruct` แล้ว "เพิ่ม ct" เป็น
  262144 → vLLM ปฏิเสธที่ ModelConfig (`max_position_embeddings=131072`) worker ตายก่อน head จะเริ่ม ข้อความยาว
  อ่านยาก · ตอนนี้กัน 3 ชั้น: (1) ช่อง context บนการ์ด/ฟอร์มมี `max` และป้าย "max 131,072" จาก
  `native_context` ที่ inventory ส่งมา (2) `bundle_settings.write` (หน้าเว็บ hub · `lmds set` บน node · CLI) ปฏิเสธ
  ค่าที่เกิน `model.native_context` ใน MODEL_PROFILE.yaml พร้อมบอกเพดาน (3) controller vLLM เดี่ยว/stacked มี
  `NATIVE_CONTEXT` และ `validate_numbers` ปฏิเสธก่อนแตะ docker/ssh · llama.cpp เตือนอย่างเดียว (ยืด RoPE ได้แต่
  คุณภาพตก) · ตั้งใจเกินจริง ๆ = ใส่ engine env `VLLM_ALLOW_LONG_MAX_MODEL_LEN=1` ใน Advanced แล้วทุกชั้นปล่อย ·
  bundle เก่าที่ไม่มี `NATIVE_CONTEXT` ยังกันได้ที่ชั้น 2 · เทส `test_bundle_settings.py` + `test_review_templates.py`
- **docker pull ของ controller vLLM บอกสาเหตุจริงและลองซ้ำเมื่อสายหลุด** — เคสจริง 2026-09-05 ลูกค้า (cynbangkok)
  deploy DeepSeek-V4-Flash stacked แล้วเจอ "ดึง image ghcr.io/anemll/dspark-vllm-gx10@sha256:a839… ไม่สำเร็จ" ทั้งที่
  digest ยังอยู่บน ghcr.io (ตรวจแล้ว 200 · tag 0.1.1 ชี้ตัวเดียวกัน · 9.8 GB 44 layers) — บรรทัดเหตุผลจริงของ docker อยู่
  *เหนือ* คำแนะนำของเราแล้วเลื่อนหาย ผู้ใช้เห็นแต่ท้าย · ตอนนี้ `_docker_pull` (เดี่ยว + stacked · worker ได้ helper
  เดียวกันผ่าน ssh): ตรวจดิสก์ของ docker (<20 GB เตือน) และทางไป registry (`curl https://<registry>/v2/` ไม่ถึง =
  บอกว่า DNS/ไฟร์วอลล์/proxy ไม่ใช่ image หาย) → pull ซ้ำได้ 3 รอบ (`DOCKER_PULL_ATTEMPTS`/`DOCKER_PULL_RETRY_WAIT` ·
  layer ที่ครบแล้วไม่โหลดซ้ำ · rate limit/ไม่มีสิทธิ์/tag หาย/ดิสก์เต็ม = ไม่ซ้ำ) → ล้มจริงพิมพ์ "docker บอกว่า: …"
  3 บรรทัดท้าย + "→ สาเหตุ: …" ที่แปลจากข้อความนั้น · `tests/test_audit_stacked_controller.py` (หลุด 2 ครั้งแล้วผ่าน ·
  หลุดทุกรอบ · no such host · manifest unknown · ดิสก์ใกล้เต็ม + registry ไม่ถึง)
- **user ของ hub ไม่อยู่ในกลุ่ม docker — บอกสาเหตุและแก้จากหน้าเว็บได้** — เคสจริง 2026-09-05 ลูกค้า (cynbangkok)
  ติดตั้งผ่านปุ่ม Update แล้วเจอ "มี Docker แต่ user ปัจจุบันเรียกไม่ได้" การ์ด Docker + GPU บอกแค่ "not ready" และเครื่อง
  อื่นมีฟอร์ม Set up (รหัส sudo ผ่าน ssh) แต่ hub เองไม่มีทางแก้ · `profiler.docker_access` แยกสาเหตุ (ไม่ได้ติดตั้ง /
  ไม่อยู่ในกลุ่ม / อยู่ในกลุ่มแต่ session เก่า / daemon ไม่รัน) + คำสั่งแก้ → host payload `docker_access` → การ์ดโชว์เหตุผล
  และปุ่ม **Fix docker access** (ฟอร์มรหัส sudo → `POST /api/hub/fix-docker`: `usermod -aG docker` ทาง `sudo -S` stdin แล้ว
  ถ้า lmds-web เป็น unit ที่ enable ไว้ `systemd-run --on-active=5 systemctl restart user@<uid>` ให้กลุ่มมีผลกับ service
  ที่รันอยู่ — คอนโซลหาย ~10 วิ) · Needs attention ขึ้นรายการ "hub: Docker not usable" · install.sh: ไม่มี tty แต่ sudo
  ไม่ถามรหัส = เพิ่มกลุ่มให้เลย และบอกเรื่องรีสตาร์ต session · INSTALL §1.3 / USAGE §8 · เทส `test_review_backend.py`
- **โมเดลชื่อเดียวกันคนละเจ้าของไม่ทับโฟลเดอร์กันแล้ว** — เคสจริง 2026-09-05 ลูกค้า (cynbangkok): deploy
  `ucbye/NVIDIA-Nemotron-3-Super-120B-A12B-NVFP4` แล้วตามด้วย `nvidia/NVIDIA-Nemotron-…` แบบ stacked → slug ตัดชื่อเจ้าของ
  ทิ้ง ได้โฟลเดอร์เดียวกัน มี `*-single.sh` (ucbye) + `*-stacked.sh` (nvidia) · fleet หยิบ single ก่อน → download/verify
  ผ่านที่ ucbye แต่ start หา snapshot ของ nvidia ไม่เจอ ("verify-files: OK … ERROR: ยังไม่ได้ download") · ตอนนี้
  `resolve_slug` ดู model.id ใน MODEL_PROFILE.yaml ของโฟลเดอร์เป้าหมาย — คนละ repo = ต่อท้าย `-<owner>` พร้อมเตือน ·
  เปลี่ยน topology ของโมเดลเดิม = controller เก่าย้ายเป็น `.replaced-<stamp>` เหลือตัวเดียว · `discover` ที่เจอสองตัว
  (bundle เก่า) เลือกตาม `topology` ใน profile · stacked controller บอก MODEL_ID ของตัวเองเมื่อหา snapshot ไม่เจอ ·
  `tests/test_slug_collision.py` · USAGE §8
## 0.5.2 — 2026-09-04

**หน้าเว็บหักหน่วยความจำที่เครื่องปลายทางใช้อยู่แล้ว ก่อนบอกว่าโมเดล fit — และวาดให้เห็นว่า budget มาจากอะไร**

รายงานจากฟลีต 2026-09-04: เริ่มมีคนใช้จริงหลายคนบนเครื่องเดียว (vLLM หนึ่ง · llama.cpp สอง) แล้ว
"ทำงานได้ไม่เต็มที่" · ต้นเหตุคือเคสเดียวกับ msi-5 เมื่อ 2026-08-28 — analyzer รับ `reserved_gb` ไปหักจาก
budget ได้ตั้งแต่วันนั้น แต่**หน้าเว็บไม่เคยส่ง** (โค้ดใน `_budget_gb` เขียนสารภาพไว้เองว่า "ตัวเลขนี้มีให้อ่าน
อยู่แล้ว แค่ไม่เคยถูกส่งเข้ามาถึงตรงนี้") · CLI ส่งเฉพาะตอน target คือเครื่องตัวเอง · ทุก deploy จากหน้าเว็บ
จึงถูกวางแผนจาก "เครื่องว่าง" เสมอ ไม่ว่าจะมีอะไรรันอยู่บนเครื่องนั้น

- `POST /api/deploy/analyze` รับ `machine`/`worker` (หน้าเว็บส่งให้เองจากช่อง Run on) → อ่านหน่วยความจำที่
  ใช้อยู่จาก**แคช inventory** ของเครื่องนั้น (ไม่ยิง SSH เพิ่ม — refresher สำรวจอยู่แล้วทุก 15 วิ) แล้วส่งเข้า
  `analyze(reserved_gb=…)`
  · stacked หักตามเครื่องที่แน่นสุด × จำนวนเครื่อง เพราะ tensor parallel แบ่งเท่ากัน เครื่องที่เหลือน้อยสุดเป็นตัวจำกัด
  · ไม่เลือกเครื่อง + ไม่มี target = เครื่องนี้เอง (เท่า CLI) · preset ล้วน = เครื่องสมมติ ไม่หัก
  · ยังไม่มีข้อมูลของเครื่องนั้น (เพิ่งแอด/ต่อไม่ได้) → คิดจากความจุเต็มพร้อมบอกตรง ๆ ว่าตัวเลขอาจสูงเกินจริง
    — แยกจาก "สำรวจแล้วว่าง" ซึ่งไม่เตือน
- `FitReport` มี `capacity_gb` / `reserved_gb` / `reserved_source` / `kv_budget_gb` และ payload มี
  `kv_at_context_gb` → หน้า plan วาดแถบ **capacity · OS+engine overhead · already in use · weights · KV ที่
  context ที่เลือก · spare** และวาดใหม่ทันทีที่พิมพ์ context หรือสลับ fp8 (ใช้ `kv_bytes_per_token` ที่
  `/context` ตอบอยู่แล้ว ไม่ยิงเพิ่ม)
- **ความแน่นชั่วคราวไม่บล็อกการสร้าง bundle** — ผู้ใช้ทักทันทีที่ลองบนฟลีต: "จริงต้องทำได้ เพราะลูกค้า
  อาจจะยังไม่ได้รัน เพียงแต่ต้องการรู้ค่าและ deploy ลงไปก่อน" · deploy = วาง bundle ไว้ที่เครื่อง ของอื่น
  หยุดทีหลังได้ · จึงคิดสองชั้น: **เครื่องเปล่า** ตัดสินว่าสร้างได้ไหม (ใส่ไม่ได้จริงถึงบล็อก) ·
  **ตอนนี้** (หักของที่รันอยู่) แค่ติดป้าย "deploy ได้ แต่ start ตอนนี้ไม่ได้ — ขาด X GB · ลด context เหลือ N
  แล้ว start ได้เลย หรือหยุด <ชื่อโมเดล@เครื่อง> ก่อน" · payload มี `now_verdict / now_budget_gb /
  now_max_safe_context / now_short_gb / running_now`
- หน้า plan วาด `fit.notes` ใต้แถบแล้ว (เดิมทิ้งเงียบ ๆ) — ผู้ใช้จึงเห็น "ยังไม่มีข้อมูลของเครื่องนี้ คิดจาก
  ความจุเต็ม" / "stacked หักตามเครื่องที่แน่นสุด" / "target ยังไม่เคยทดสอบ" ที่พ่วงอยู่กับตัวเลขบนแถบ
- `profiler.memory_held_gb()` เป็นตัวเดียวที่ทั้ง CLI และเว็บใช้ (เดิม CLI มีสำเนาของตัวเองใน main.py)
- เทส 9 ข้อใน `tests/test_web_reserved_memory.py` + 1 ข้อใน `test_fit_and_checksums.py` — ทุกข้อล้มกับโค้ดเดิม

ยังไม่ทำในรอบนี้ (คนละเรื่อง ต้องตกลงสมมติฐานก่อน): แปลง concurrency เป็น "จำนวนคน" ด้วยความยาวคำขอปกติ ·
โมเดลคำนวณของ llama.cpp `--parallel` ที่จอง KV ทั้งก้อนล่วงหน้า (ตารางตอนนี้คิดแบบ paged ของ vLLM ให้ทั้งคู่)

**ฟอร์ม settings บอกว่า context / slots / gpu-util ที่กรอกต้องใช้แรมเท่าไร — ก่อนกด start**

ผู้ใช้ 2026-09-04: "หลังกรอกแล้ว จะมีให้ดูว่าต้องการแรมเท่าไร เพราะถ้าใส่ gpu-util น้อยกว่าที่ต้องการ ระบบจะ
ทำงานไม่ดีไหม" · ใช่ และแย่กว่านั้น: vLLM จอง gpu-util × แรมทั้งเครื่อง เอา weights ออก ที่เหลือคือ KV ·
เหลือไม่พอ 1 คำขอที่ context ที่ตั้ง = **ไม่ start เลย** · จองมากกว่าที่ว่างอยู่ (เครื่องที่รันตัวอื่น) = ไม่ start
เหมือนกัน · เดิมรู้ตอนกด start แล้วพังเท่านั้น (เคสในภาพผู้ใช้: context 131077 · slots 3 · gpu-util 0.85
บน veerasiam ที่ว่าง 27 GB)

- บรรทัดใต้แถว port/context/slots/gpu-util คำนวณสดทุกครั้งที่พิมพ์: `จอง X GB → weights → เหลือให้ KV Z GB ·
  KV/คำขอที่ context นี้ · รับได้ N คำขอเต็ม context (slots ที่ตั้ง S)` แล้วฟันธง ✅/⚠️/❌ พร้อมทางแก้เป็นตัวเลข
  ("ตั้ง gpu-util ≥ 0.31 หรือลด context เหลือ ≤ 131,072" / "ตั้ง gpu-util ≤ 0.20 หรือหยุดโมเดลอื่นก่อน")
- llama.cpp คิดคนละแบบ: จอง KV ทั้งก้อนตาม --ctx-size ล่วงหน้า และแบ่ง context ให้ทุก slot — บรรทัดบอกทั้งสองอย่าง
- `GET /api/nodes/{name}/models/{slug}/memory` (+ `/api/models/{slug}/memory`) ส่งแค่ข้อเท็จจริง: weights,
  KV/token, ความจุ, **ว่างตอนนี้** (unified = แรมว่างของทั้งระบบ ไม่ใช่ความจุ − ของที่โมเดลถือ), overhead ·
  เลขคณิตอยู่ในเบราว์เซอร์จึงขยับตามทุกตัวอักษรโดยไม่ยิง request
- MODEL_PROFILE.yaml ของ bundle ใหม่มี `kv_bytes_per_token` · bundle เก่า hub ถาม Hugging Face ครั้งเดียวแล้วจำ ·
  ถามไม่ได้ก็ยังบอก weights และเหตุผลที่ KV หาย
- จัดแถวฟอร์มใหม่: port · context · slots · gpu-util อยู่แถวเดียวกว้างคงที่ (เดิม gpu-util ตกไปแถวล่างเดี่ยว ๆ) ·
  bind แยกแถว · เตือน context ที่ไม่ใช่ขั้นมาตรฐาน (เช่น 131077)

**ระบบเติม parser / image / env ให้ตามโมเดล — ไม่ต้องรู้ชื่อเอง**

ผู้ใช้ 2026-09-04 ดูฟอร์ม settings แล้วถาม "ช่องเริ่มเยอะ … tool/reasoning parser ถ้าไม่ทราบ จะทำอย่างไร
กลัวใส่ผิด แล้วไม่มีให้ใช้งาน" · ความจริงคือระบบ*รู้*อยู่แล้ว — `arch_notes()` เขียนคำเตือนว่า Qwen3 ต้องใช้
`qwen3_xml` + `qwen3`, Gemma 4 ต้องใช้ `gemma4` และ NVFP4 บน GB10 ต้องใช้ image+env ชุด marlin —
แต่เก็บเป็น**ข้อความ** แล้วปล่อย `parser = null` ให้ผู้ใช้ไปพิมพ์เอง ซึ่งคนไม่รู้ก็ไม่กด และคนที่เดาไป
hermes ก็ได้ tool call เป็นข้อความ (msi-2 2026-09-02)

สองชั้น:
- **bundle ใหม่เกิดมาถูก** — `brain/families.py` เก็บความรู้นั้นเป็น*ค่า* · planner ใส่ `tool_calling.parser`
  / `reasoning.parser` ให้ตระกูลที่รู้แน่ (Qwen3/3.5/3.6 · Qwen3-Coder · Gemma 4) ตาม engine
  (vLLM/SGLang ใช้คนละชุดชื่อ · llama.cpp ไม่มีแฟล็กนี้) = เปิด tool calling ให้เลย พร้อมคำเตือนใน plan
  ว่าเปิดให้แล้วและปิดยังไง · สูตรที่รันผ่านจริงยังชนะเสมอ · ตระกูลที่ไม่รู้ **ไม่เดา**
- **bundle ที่มีอยู่แล้ว** — ปุ่ม **เติมให้ตามโมเดล** ในฟอร์ม settings ของทุกเครื่อง (+ `lmds set <slug> --auto`)
  → `fleet/suggest.py` เสนอค่าจาก recipe > กฎตระกูล > กฎฮาร์ดแวร์ (NVFP4/SM121) พร้อม**ที่มาทีละค่า** ·
  แค่เติมให้ดู ยังไม่บันทึกจนกด บันทึกค่า · `GET /api/models/{slug}/settings/suggest` และ
  `/api/nodes/{name}/models/{slug}/settings/suggest` (อ่านจากแคช inventory ไม่ยิง SSH)
- ฟอร์ม node มีช่อง **engine env** แล้ว (เดิมตั้งได้แค่ CLI) และ `image min tokens` ถูกส่งต่อถึง `lmds set`
  บน node แล้ว (เดิมกรอกแล้วหายกลางทาง)
- bundle llama.cpp ที่มี projector ได้ `image min tokens` เสนอให้ด้วย: Qwen-VL → 1024 · ตระกูลอื่น → auto
  (เคส Gemma-4 ข้างล่าง) — ทั้งปุ่มและ `--auto` อ่านว่ามี projector จาก inventory/MODEL_PROFILE
- ค่า NVFP4/SM121 ในกฎอ่านจาก bundle.env ของ spark-head ที่รันอยู่จริง (`avarok/dgx-vllm-nvfp4-kernel` +
  `VLLM_NVFP4_GEMM_BACKEND=marlin VLLM_TEST_FORCE_FP8_MARLIN=1 VLLM_USE_FLASHINFER_MOE_FP4=0
  VLLM_MARLIN_USE_ATOMIC_ADD=1`) ไม่ใช่จากข้อความเตือน
- เทส: `test_suggest_settings.py` (กฎตระกูล · ทุกชื่อผ่าน `_harden_parsers` · recipe ชนะกฎ · ไม่รู้ = ไม่เดา)
  · `test_suggest_api_ui.py` · `test_brain` ปรับให้ Qwen3 บน vLLM ได้ parser ตั้งแต่ plan

**`--image-min-tokens 1024` บังคับเฉพาะ Qwen-VL — Gemma-4 และตระกูลอื่นกลับไปใช้ค่าของ projector**

0.5.1 (17ed363) ใส่ `IMAGE_MIN_TOKENS=1024` ให้ทุก controller ที่มี projector เพื่อแก้ความแม่นของ Qwen-VL
แต่คำเตือนนั้นเป็นของ Qwen-VL เท่านั้น · projector ตระกูลอื่นมีเพดานของตัวเอง — Gemma-4 รับได้ 280 tokens
(645,120 px) · บังคับ 1024 (2,359,296 px) → llama.cpp `clip_init: image_max_pixels is less than
image_min_pixels` → server ตายก่อน health · เคสจริง 2026-09-04 dgx-veerasiam/gemma-4-12b start ไม่ขึ้น
"ทั้งที่เมื่อวานยังรัน" · สแกนฟลีตพบ 5 bundle ที่จะพังเหมือนกันทันทีที่ถูก restart (รวม muse-glimmer บน msi-4
ที่กำลังรันอยู่)

- renderer ส่ง `image_min_tokens_default` = 1024 เมื่อ architecture/model_id เป็นตระกูล Qwen · อื่น ๆ ว่าง
  (ค่าจากไฟล์ = พฤติกรรมก่อน 0.5.1 ที่ผ่านการใช้งานจริง) · เทสเดิมใช้ fixture Gemma แต่ assert 1024 —
  คือบั๊กในเทสเอง แก้เป็น fixture Qwen3-VL และเพิ่มเคส Gemma ต้องว่าง
- `lmds set --image-min-tokens N|auto` และหน้าเว็บ settings — `auto` เขียนลง bundle.env เป็นค่าว่างแบบ
  "set แต่ว่าง" (`IMAGE_MIN_TOKENS="${IMAGE_MIN_TOKENS:-}"`) ไม่ใช่ลบทิ้ง เพราะ controller ที่สร้างก่อนหน้านี้
  มี 1024 ฝังอยู่ · read() คืน `auto` กลับมาให้ round-trip ผ่าน `lmds set` ครั้งถัดไปได้
- bundle ที่ deploy ไปแล้ว 5 ตัวถูกตั้ง `auto` ให้ตรง ๆ บน node แล้ว (ไม่ต้องอัปเดต node ก่อน)

**ไฟล์ mmproj ที่ชื่อขึ้นต้นด้วยชื่อโมเดล ถูกจำได้แล้ว — vision ไม่หายเงียบ ๆ**

เจอตอนลองฟีเจอร์ข้างบนกับ `llmfan46/gemma-4-31B-it-uncensored-heretic-NVFP4-GGUF`: หน้าเลือกไฟล์เสนอ
`gemma-4-31B-it-uncensored-heretic-mmproj-BF16.gguf` (1.1 GB) เป็นตัวเลือก weights · เพราะตรวจแค่
`startswith("mmproj")` · ผลที่แย่กว่าคือ `has_mmproj=False` → capabilities บอก "โหลดภาพไม่ได้" และ controller
ไม่ได้ `--mmproj` ทั้งที่ Gemma-4 เป็นโมเดลภาพ

- จับ `mmproj` เป็น token ที่คั่นด้วย `-` `_` `.` หรือหัว/ท้ายชื่อ (ไม่จับกลางคำ) · **mtp ยังตรวจเฉพาะขึ้นต้น**
  เพราะชื่ออย่าง `…-Native-MTP-Preserved-APEX-…` คือ weights ที่เก็บหัว MTP ไว้ ไม่ใช่ไฟล์ mtp แยก
- เทส 4 ข้อ `tests/test_gguf_variant_roles.py` ด้วยชื่อไฟล์จาก repo จริง

## 0.5.1 — 2026-09-03

วันเดียวบนฟลีตจริง 14 เครื่อง: deploy 4 โมเดลใหม่ (spark-02 ×2, spark-head, spark-worker, spark04)
แล้วเก็บทุกอย่างที่พังกลับมาเป็นโค้ด · ทุกข้อมีเทสที่ล้มกับโค้ดเดิม

**install.sh สร้าง venv ได้บนเครื่องที่ไม่มี python3-venv โดยไม่ต้อง sudo**

เพิ่ม node RTX4000 (Ubuntu 24.04, Python 3.12) จากหน้าเว็บ 2026-09-03: `python3 -m venv --help` ผ่าน
แต่สร้าง venv จริงล้มด้วย "ensurepip is not available" (Ubuntu แยก ensurepip ไปไว้ใน python3-venv)
· install.sh ตายพร้อมคำแนะนำ "ลบ venv ทิ้งแล้วลองใหม่" ซึ่งไม่เกี่ยวกับสาเหตุ · หน้าเว็บรันแบบไม่มี sudo
จึงลง apt ไม่ได้อยู่แล้ว

- `make_venv()` ตรวจ `import ensurepip` ตรง ๆ · ไม่มี → ถ้าสั่ง sudo ได้และไม่ได้ skip prereq ก็ลง
  python3-venv ให้ · ไม่งั้น `venv --without-pip` แล้วดึง pip จาก bootstrap.pypa.io (ขั้น pip install
  ถัดไปต้องถึงเน็ตอยู่แล้ว) · ล้มจริงค่อยบอกว่า "sudo apt install python3-venv"
- เทสต์ด้วย python3 ปลอมที่ไม่มี ensurepip: ต้องได้ pip กลับมาโดยไม่แตะ sudo

**`lmds hardware` บน Docker รุ่นใหม่: toolkit ที่ลงแล้วไม่ถูกรายงานว่าหาย และบอกชื่อ target ที่ใช้ได้จริง**

node เดียวกัน (Docker 29 + nvidia-container-toolkit 1.20): `docker run --gpus all … nvidia-smi -L` เห็น GPU
ครบสองใบ แต่ตารางบอก "NVIDIA Container Toolkit ❌ — ติดตั้งก่อน" เพราะตรวจแค่ว่า docker info มี runtime
ชื่อ nvidia ซึ่ง Docker ≥25 ไม่ต้องมี (ส่ง GPU ผ่าน CDI) · และ "Profile: rtx-multi-gpu" ถูกเอาไปใส่
`--target` แล้วโดนปฏิเสธ ทั้งที่ preset `rtx-pro-4000-dual` มีอยู่

- toolkit นับว่ามีเมื่อมี runtime nvidia **หรือ** มี `nvidia-ctk`/`nvidia-container-cli` **หรือ** มี CDI spec ·
  โน้ตแยกกรณี "มี toolkit แต่ runtime ยังไม่ลงทะเบียน" พร้อมคำสั่งที่ใช้เมื่อ container ไม่เห็น GPU จริง ๆ
- แถว "Target สำหรับ deploy" ในตาราง hardware — `suggest_target()` แปลงชื่อการ์ด (+จำนวน) เป็นชื่อ preset
  ที่ `lmds deploy --target` รับ (RTX PRO 4000 ×2 → `rtx-pro-4000-dual`, GB10 → `dgx-spark-single`)

**`lmds node clone` ใช้กับโมเดล vLLM/SGLang ได้ · `lmds node run` ส่ง argument ที่มีช่องว่างถึงปลายทางครบ**

RTX4000 2026-09-03: clone Qwen3.6-35B NVFP4 จาก spark04 ตอบ "ยังไม่มีไฟล์โมเดลบน spark-04 ()" ทั้งที่ 22 GB
อยู่ครบ — controller ของ vLLM ไม่มี `MODEL_DIR` (weight อยู่ใน `HF_HOME/hub/models--org--name`) · และ
`lmds node run RTX4000 set … --extra-args "--a 1 --b 2"` ถึงปลายทางเป็น 4 argument แยกกัน typer จึงตอบ
"No such option: --b"

- `inspect_source` หาโฟลเดอร์ HF cache จาก `MODEL_ID`/`HF_HOME` เมื่อไม่มี `MODEL_DIR` นับไฟล์จริงใน blobs
  (snapshots เป็น symlink) และบอกตำแหน่งที่หาเมื่อไม่เจอ · เทสต์รันสคริปต์ฝั่งต้นทางด้วย bash จริง
- `node run` quote ทุก argument เหมือนที่ `node ctl` ทำอยู่แล้ว

**publish พับค่าที่ `lmds set` ไว้ลง header — คลังได้สูตรที่รันได้จริง ไม่ใช่ค่าเดาของ plan**

spark04 / spark-worker 2026-09-03: ทั้งคู่รันได้เพราะ `lmds set --image <digest v0.28.0>
--tool-parser qwen3_xml --reasoning-parser qwen3 --extra-args "…MTP…"` แต่ค่าพวกนี้อยู่ใน
`bundle.env`/`bundle.args` · header ของ controller ยังเป็น image จาก plan ที่ start ไม่ขึ้น
และไม่มี parser → `lmds recipes --publish` ส่งค่าที่ล้มขึ้นคลัง เครื่องที่ sync มาก็เจอปัญหาเดิมซ้ำ

- `publish` พับ **ค่าของโมเดล** จาก bundle.env (`VLLM_IMAGE`/`LLAMACPP_IMAGE`, `TOOL_CALL_PARSER`,
  `REASONING_PARSER`, `ENGINE_ENV`, `CHAT_TEMPLATE`, `MMPROJ_FILE`, `IMAGE_MIN_TOKENS`) ลงเป็นค่าตั้งต้น
  ใน header · ค่าของเครื่อง (port, context, gpu-util, slots, bind, ชื่อที่เสิร์ฟ) ไม่พับโดยเจตนา
- แฟล็กเพิ่มจาก `bundle.args` ลงที่ `EXTRA_SERVE_ARGS_DEFAULT='…'` (single quote — JSON มี `}` ที่จะตัด
  `${VAR:-…}` ขาด) · template ทั้งสามอ่านค่านี้เมื่อไม่มี env และไม่มี bundle.args
- `PROFILE.yaml` มี `overrides:` ให้คน review เห็นว่าค่าไหนต่างจาก plan · CLI บอกว่าพับอะไรไป
  และเตือนเมื่อ controller รุ่นเก่าไม่มีบรรทัดรองรับ (ต้อง `lmds rebuild` ก่อน)
- ฝั่ง sync อ่าน single quote ได้แล้ว · สูตรพก `tool_parser` / `reasoning_parser` / `engine_env` /
  `extra_args` ไปด้วย
- publish ตั้ง git identity ให้ repo ที่ clone มา (local config ของ repo นั้น) เมื่อเครื่องไม่เคยตั้ง —
  hub จริงล้มทั้ง 23 ตัวด้วย "unable to auto-detect email address" · และไม่รายงาน image ของอีก
  engine (`lmds set --image` เขียนทั้ง VLLM_IMAGE/LLAMACPP_IMAGE) ว่าพับไม่ได้

**controller บอกสาเหตุจริงเมื่อ container ตายก่อน health**

dgx-spark04 2026-09-03: bundle ตั้ง gpu-util 0.4 กับ context 262144 → vLLM โยน
`ValueError: No available memory for the cache blocks` แต่บรรทัดสุดท้ายของ log คือ
`RuntimeError: Engine core initialization failed. See root cause above` · hub เห็นแค่นั้น
กับข้อความ "container หยุดก่อน health ผ่าน — ดู logs" คนจึงต้อง ssh ไป grep เอง

- `explain_crash()` ใน single-vllm / single-sglang / stacked (head) หยิบ exception บรรทัดแรก
  ที่ไม่ใช่ wrapper ออกมาแสดง พร้อมคำแนะนำที่ผูกกับค่าที่ตั้งอยู่จริง (KV cache ไม่พอ →
  `lmds set --gpu-util` / ลด `--context` · ptxas e2m1 → ENGINE_ENV marlin)
- log ที่ไม่มี exception (เช่นโดน OOM-kill) ยังคงเงียบ ไม่พ่นบรรทัดว่าง

**adopt เตือนเมื่อคำสั่ง start ไป `hf download` ก่อนเสิร์ฟ**

dgx-spark03 2026-09-03: สร้าง container Nemotron ใหม่จากคำสั่งเดิมเป๊ะ
(`hf download nvidia/… && trtllm-serve nvidia/…`) แล้ววนล้ม 15 รอบ — repo gated + HF_TOKEN
หมดอายุ → ดึง revision ใหม่ได้ครึ่งเดียว (401, 6 ไฟล์ ไม่มี safetensors) แล้ว serve ชี้ไปที่นั่น
ทั้งที่ snapshot ที่ครบ (44 ไฟล์) อยู่บนดิสก์มาตั้งแต่ มิ.ย. · ตัวเดิมรอดมาได้เพราะไม่เคย restart

- สคริปต์ที่ adopt สร้างมีคำเตือนติดไว้ตรงคำสั่ง พร้อมทางแก้: ชี้ path ของ snapshot ที่ครบตรง ๆ
  และตั้ง `HF_HUB_OFFLINE=1`

**`lmds adopt` คัดลอก HF_TOKEN ลงสคริปต์บนดิสก์**

`lmds adopt trtllm-nemotron` บน dgx-spark03 เขียน `--env HF_TOKEN=hf_…` ลง
`bundles/…-adopted.sh` (0755) — ทุก user บนเครื่องอ่านได้ และไฟล์นี้ถูก zip/push ข้ามเครื่องได้ ·
ขัดกับหลักของ LMDS ที่ความลับเดินทางทาง env/stdin เท่านั้น

- env ที่ชื่อเข้าข่าย TOKEN/SECRET/PASSWORD/API_KEY/CREDENTIAL เหลือแค่ชื่อ (`--env HF_TOKEN`)
  docker หยิบค่าจากเชลล์ที่สั่ง start · สคริปต์บอกไว้ว่าต้อง export ก่อน

**bundle ของเราเองถูกนับเป็น "นอกระบบ"**

dgx-veerasiam ขึ้น "นอกระบบอีก 3" ทั้งที่ทั้ง 3 คือ llama-server ที่ bundle ของ LMDS start เอง ·
ทุกเครื่องที่รัน vLLM ขึ้นซ้ำสองรายการ (container + `VLLM::EngineCore`) · `foreign_workloads`
คัดเฉพาะ container ตามชื่อ แต่ process จาก nvidia-smi ไม่เคยถูกเทียบกับอะไรเลย

- process ที่ pid (หรือบรรพบุรุษ) อยู่ใน `server.pid` ของ bundle = ของเรา
- process ใน container ที่ `server.meta` ลงทะเบียนไว้ (รวม adopt ที่ชื่อไม่ขึ้นต้น lmds-) = ของเรา
  อ่านจาก `/proc/<pid>/cgroup` → `docker ps --no-trunc`

**`node push --download` หลุด session แล้วทิ้ง container โหลดไว้โดยไม่มีใครเฝ้า**

download บน node รันผ่าน SSH session ของ hub ตรง ๆ · session หลุด (เน็ตสะดุด / ปิดเทอร์มินัล /
timeout) → controller บน node ตาย แต่ container `lmds-dl-*` ที่มันสั่งไว้ยังอยู่ **โดยไม่มี
watchdog** (ตัวกัน Xet ค้างอยู่ใน controller จึงตายไปด้วย) · เคสจริง spark-worker 2026-09-03:
container โหลด scottgl ค้างที่ "Fetching 33 files 0%" rx 0 MB/s อยู่ 90 นาที ส่วน hub ก็ค้างที่
"โหลด weight บน spark-worker…"

- push --download/--start รันคำสั่งบน node ด้วย setsid+nohup เขียน log + `__RC=` ตอนจบ แล้ว hub
  อ่าน log เป็นช่วง ๆ · session หลุดกลางทางงานยังเดินต่อ สั่งซ้ำได้จากไฟล์เดียวกัน
- `node ctl … download` ยังสตรีมผ่าน session (ต้องส่ง HF_TOKEN ทาง stdin) — ข้อจำกัดที่รู้อยู่

**`lmds node push` ส่ง zip เก่า — ค่าจาก `lmds set` ไม่เคยไปถึงเครื่องปลายทาง**

zip ถูกสร้างตอน `deploy` แล้ว push หยิบไฟล์นั้นส่งตรง ๆ · ทุกอย่างที่ `lmds set` เขียนทีหลัง
(`bundle.env`, `bundle.args`) จึงตกหล่น · เคสจริง 2026-09-03: ตั้ง `--engine-env` marlin ให้
Coder-Next แล้ว push ไป spark-head — container ขึ้นมาโดย**ไม่มี env สักตัว** (`docker inspect`
ว่างเปล่า) · bundle.args ของ Sehyo/Qwen3.5-122B ไม่ถึง spark-worker · ทั้งสองเคส hub รายงาน
"บันทึกแล้ว" และ push รายงาน "ติดตั้งแล้ว" — เงียบทั้งสาย

- push แพ็ก zip ใหม่จากโฟลเดอร์ทุกครั้งก่อนส่ง (`make_zip`) · เทสยืนยันว่าไฟล์ที่เขียนหลัง
  generate อยู่ใน zip และไม่ยัด zip ซ้อน zip

**แฟล็กเพิ่มของ engine ตั้งผ่าน `lmds set` ได้แล้ว — MTP ของ vLLM ไม่ต้องแก้สคริปต์มือ**

จะเปิด MTP ให้ Qwen3.5-122B บน spark-worker ต้องส่ง
`--speculative-config '{"method":"mtp","num_speculative_tokens":2}'` ซึ่ง `lmds set` ตั้งไม่ได้
(`docs/USAGE.md` ยอมรับไว้เองว่า "ยังตั้งผ่าน LMDS ไม่ได้") ทั้งที่คำเตือนในแผนของ LMDS
แนะให้เปิด · tool/reasoning parser ก็ตั้งได้แค่ตอน `start` จึงหายตอน autostart

ใส่ลง `bundle.env` ไม่ได้: รูป `${VAR:-value}` ของ bash หยุดที่ `}` ตัวแรก —
`X="${X:---speculative-config {"method":"mtp"} --foo}"` ได้ `{"method":"mtp"` กับ `--foo}`
(ทดสอบแล้ว) จึงเก็บใน `bundle.args` แยกต่างหาก controller อ่านทั้งบรรทัดแล้วแตกด้วยช่องว่าง

- `lmds set --extra-args / --tool-parser / --reasoning-parser` + ช่องบนหน้าเว็บ · ลำดับเดิมยังจริง:
  flag > env > ไฟล์ > bundle
- `DRY_RUN=1 ./xxx-single.sh start` (vLLM) พิมพ์ image + argv ที่จะรันจริงโดยไม่แตะ docker/GPU ·
  `./xxx-single.sh serve-args` (llama.cpp) — ใช้พิสูจน์ว่าค่าถึง argv ก่อนรอโหลดโมเดลหลายนาที
- template stacked ครอบด้วย (เดิม stacked ไม่ source `bundle.env` เลย `lmds set` จึงไม่มีผล)

**`lmds set --image` ให้ bundle vLLM ถูกเมินเงียบ ๆ — บั๊กเดียวกับ llama.cpp เมื่อเช้า**

ตั้ง image เป็น digest v0.28.0 ที่พิสูจน์แล้วให้ bundle ของ Sehyo/Qwen3.5-122B แต่ controller
ยังจะใช้ `nvcr.io/nvidia/vllm:26.05` ของ plan · `VLLM_IMAGE` กับ `SERVED_MODEL_NAME` ประกาศ
อยู่เหนือจุด source `bundle.env` ใน template vLLM (บรรทัด 17/28 เทียบกับ 38) · ย้ายบล็อกขึ้นบนสุด
ทั้ง single-vllm และ stacked-vllm พร้อมเทส `DRY_RUN` ที่อ่าน image จริงจาก argv

**คำเตือน "MoE + NVFP4 บน sm_121 = ทางตัน" ผิด — มีสูตรที่รันได้แล้ว**

spark-head 2026-09-03: `ucbye/Qwen3-Coder-Next-NVFP4-GB10` (MoE 512 expert, NVFP4) บน
`vllm/vllm-openai:cu130-nightly@3dbe092e` + env marlin ครบชุด
(`VLLM_NVFP4_GEMM_BACKEND=marlin VLLM_TEST_FORCE_FP8_MARLIN=1 VLLM_USE_FLASHINFER_MOE_FP4=0
VLLM_MARLIN_USE_ATOMIC_ADD=1`) ได้ **61 tok/s** เดี่ยว / 103 tok/s รวม 3 สาย test-tools ผ่าน ·
ที่ msi-6 ล้มเพราะขาด `VLLM_USE_FLASHINFER_MOE_FP4=0` — vLLM import cutlass fused-MoE (JIT
ทันที) ก่อนดู env marlin · คำเตือนบอกทั้งสูตรที่ผ่านและอาการที่ล้มแทนที่จะบอกให้เลิก

**รายชื่อเครื่องบอก commit แล้ว ไม่ใช่แค่เลข version**

`lmds node list` โชว์ `0.5.0` ทั้ง 13 เครื่องเท่ากันหมด ทั้งที่ทุกเครื่องอยู่ `af01a1e` ส่วน hub อยู่
`f9181ab` (6 คอมมิตที่แก้ restart/bundle.env) — ต้องไล่ `lmds node run <n> version` ทีละเครื่อง ·
`host_payload` ส่ง `lmds_commit` มานานแล้ว แค่ `status_from_probe` ทิ้งไป · ตอนนี้แสดง
`0.5.0 (f9181ab)` ทั้ง CLI, `node install` และหน้าเว็บ

**checkpoint NVFP4 ถูกรายงานพารามิเตอร์แค่ครึ่งเดียว (122B โชว์เป็น 26.8B)**

`lmds inspect scottgl/Qwen3.5-122B-A10B-NVFP4-GB10` บอก **Parameters 26.8B** และ
`Sehyo/Qwen3.5-122B-A10B-NVFP4` บอก 71.2B ทั้งที่ชื่อบอกอยู่ว่า 122B · เอา `safetensors.total`
ของ Hub มาใช้ตรง ๆ ซึ่งนับ *element* ไม่ใช่พารามิเตอร์: U8 ที่อัด NVFP4 สองตัวต่อไบต์ถูกนับ
เป็นหนึ่ง และ scale F8_E4M3 (หนึ่งตัวต่อ 16 พารามิเตอร์ — 117B/16 = 7.3B ตรงเป๊ะกับที่ Hub
รายงาน) ถูกนับรวมเข้าไปด้วย

ไม่กระทบ fit (ใช้ขนาดไฟล์) แต่โผล่ในหน้า inspect และ `MODEL_PROFILE.yaml` ให้คนเข้าใจผิดว่า
โมเดล "เล็ก" แล้วตัดสินใจเรื่องเครื่องผิด

- เมื่อ repo ติดแท็ก 4-bit (nvfp4/mxfp4/awq/gptq/…) และมี U8: นับ U8 ×2 + ชั้นที่ไม่ได้
  quantize (BF16/F16/F32) และไม่นับ F8_E4M3 ที่เป็น scale
- checkpoint BF16 ล้วน หรือ U8 ที่ไม่มีแท็กบอกว่าอัด 4-bit → ใช้ค่าของ Hub ตามเดิม

**bundle llama.cpp ไม่มี `test-tools` ทั้งที่เอกสารและหน้าเว็บบอกว่ามี**

เจอบน spark-02: `./xxx-single.sh test-tools` บน bundle GGUF พิมพ์ help ออกมาแทน ·
`docs/USAGE.md` เขียนว่า "ใช้ได้ทุก bundle" และหน้าเว็บมีปุ่มให้กด แต่ controller ของ
llama.cpp ไม่เคยมีคำสั่งนี้ — มีแต่ฝั่ง vLLM ตั้งแต่เคส Nemotron (2026-08-14)

ต้องยิง `/v1/chat/completions` พร้อม `tools` เองถึงจะรู้ว่า tool calling ใช้ได้ ซึ่งคือ
สิ่งที่คำสั่งนี้มีไว้กันไม่ให้ต้องทำ

llama.cpp ต่างจาก vLLM ตรงที่ **ไม่มี `--tool-parser`** — chat template ที่โหลดผ่าน
`--jinja` เป็นทั้งคนสอนโมเดลให้เขียนรูปแบบและคนแปลกลับ · คำใบ้แบบ vLLM ("ลอง parser
ตัวอื่น") จึงใช้ไม่ได้ ต้องวินิจฉัยคนละทาง:

- ถาม `/props` ก่อน — `chat_template_caps.supports_tools` บอกตรง ๆ ว่า template ที่โหลด
  อยู่รองรับ tools ไหม ถ้าไม่ ทางแก้คือ `--chat-template-file` ไม่ใช่เปลี่ยน parser
- call ดิบหลุดมาใน content = โมเดลเรียกแล้วแต่ template แปลไม่ออก → มักเป็น llama.cpp
  เก่ากว่าโมเดล แนะ `prepare-runtime`
- คิดจนหมด 2048 tokens ก่อนเรียก tool (reasoning model) → บอกว่ายังสรุปไม่ได้ ไม่ตัดสินว่าพัง
- ค่าเริ่มต้นวัดโหมด `auto` ที่ agent ใช้จริง และ auto ไม่ผ่าน = FAIL exit 1 เหมือน vLLM

**`lmds set --model-id` เขียนไฟล์สำเร็จ แต่ชื่อที่ API เสิร์ฟไม่เปลี่ยน**

เจอบน spark-02 ตอนตั้งชื่อโมเดลตัวที่สอง · `lmds set … --model-id qwen3-6-35b-uncensored`
บอกว่าบันทึกแล้ว `bundle.env` ก็มีบรรทัดนั้นจริง แต่ `/v1/models` ยังคืนชื่อ slug เดิม

ทุกบรรทัดใน `bundle.env` เป็นรูป `${VAR:-value}` ซึ่ง **ไม่ทำอะไรเลยถ้าตัวแปรถูกตั้งไปแล้ว**
· บล็อกที่ source ไฟล์นี้อยู่กลาง controller ค่าที่ประกาศ *เหนือ* มันจึงถูกเมินทั้งหมด:

| ตัวแปร | อยู่เหนือ/ใต้บล็อก | `lmds set` มีผลไหม |
|---|---|---|
| `CTX_SIZE`, `API_PORT`, `API_HOST` | ใต้ | ✅ |
| `SERVED_MODEL_NAME` (`--model-id`) | เหนือ | ❌ |
| `LLAMACPP_IMAGE` (`--image`) | เหนือ | ❌ |
| `RUNTIME_MODE`, `CUDA_ARCHITECTURES` | เหนือ | ❌ |

ที่หลอกคือ `CTX_SIZE` ทำงานปกติ — ตั้ง context แล้วเห็นผลทันที จึงเชื่อว่าไฟล์ถูกอ่านแล้ว
และไปหาสาเหตุที่อื่นแทน

- ย้ายบล็อก `bundle.env` ขึ้นเหนือ default ทุกตัว ตามที่คอมเมนต์ของมันเองบอกไว้อยู่แล้ว
- เทสรัน controller จริงกับ `bundle.env` ที่ตั้งชื่อไว้ แล้วเช็คว่า `status` รายงานชื่อนั้น
  (ยืนยันแล้วว่าเทสล้มกับโค้ดเดิม) · อีกตัวคุมว่าลำดับ flag > env > ไฟล์ ยังจริง

**`restart` บอกว่าหยุดแล้ว ทั้งที่ตัวเก่ายังถือโมเดลทั้งก้อนอยู่**

เจอบน spark-02 ตอน restart โมเดล Q8 39 GB · `lmds ps` เขียว `/health` 200 ทุกอย่าง
ดูปกติ แต่ `ps` มี **llama-server สองตัว** และ RAM เหลือ 25 GB จาก 121 GB

```
3239579 llama-server ... --port 8080   (ตัวเก่า Sl RSS 2.6 GB)
3244209 llama-server ... --port 8080   (ตัวใหม่ ถือพอร์ตอยู่)
```

`stop()` ใช้:

```bash
if [[ -f "$PID_FILE" ]] && kill "$(cat "$PID_FILE")" 2>/dev/null; then
```

`kill` คืนค่าทันทีที่ **ส่งสัญญาณ** สำเร็จ ไม่ได้แปลว่า process จบ · controller ลบ
PID_FILE แล้วพิมพ์ `stopped` ต่อทันที จากนั้น `restart` ก็ start ตัวใหม่ทับ ·
llama-server ตั้ง `SO_REUSEADDR` ตัวใหม่จึง bind ได้ตามปกติ **ไม่มี error ให้เห็น**
และ `lmds ps` ก็เขียวเพราะอ่าน PID file ของตัวใหม่ · restart อีกครั้งเดียวคือ OOM

เป็นอาการเดียวกับที่คอมเมนต์เหนือฟังก์ชันนั้นบอกว่าเคยแก้ไปแล้วรอบหนึ่ง
("บอกว่าหยุดแล้วทั้งที่ยังรันอยู่") แค่ลึกลงไปอีกชั้น

- `stop()` รอจน process จบจริง (`STOP_TIMEOUT` เริ่มต้น 30s) แล้วค่อยรายงาน
- ไม่จบใน timeout → SIGKILL แล้วรอต่อ · ยังไม่จบอีก → `die` ไม่ยอมให้ start ทับ
- zombie ไม่นับว่ายังอยู่ — `kill -0` สำเร็จกับ zombie ด้วย แต่ตัวนั้นคืนหน่วยความจำ
  ไปหมดแล้ว (เทสจับจุดนี้ได้ ตอนแรกเขียนพลาดเป็น die ใส่ zombie)
- เทสรัน controller จริงกับ process ที่ `trap '' TERM` เพื่อยืนยันว่ารอจริงและฆ่าจริง

**vision ของ Qwen-VL แม่นไม่เต็มที่ เพราะไม่เคยส่ง `--image-min-tokens`**

เจอตอน deploy `unsloth/Qwen3.6-35B-A3B-MTP-GGUF` บน spark-02 · llama-server
เตือนตั้งแต่ตอนโหลดแล้วเดินต่อเงียบ ๆ:

```
load_hparams: Qwen-VL models require at minimum 1024 image tokens
              to function correctly on grounding tasks
              if you encounter problems with accuracy, try adding --image-min-tokens 1024
```

controller ไม่เคยส่งค่านี้ จึงใช้ค่าที่ฝังมากับไฟล์ซึ่งต่ำกว่า · อาการคือถาม "ในภาพมีอะไร"
ตอบถูก แต่ถาม "อยู่ตรงไหน / กล่องไหน" เริ่มเพี้ยน — **ความแม่นยำที่หายไปโดยไม่มี error**
เป็นอาการเดียวกับตอนลืม `--mmproj` แต่จับยากกว่ามาก เพราะโมเดลยัง "เห็น" ภาพอยู่

- controller ที่มี projector ตั้ง `IMAGE_MIN_TOKENS=1024` เป็นค่าเริ่มต้น
- ปรับได้ด้วย `--image-min-tokens N` หรือ env · ตั้งว่าง = ใช้ค่าที่ฝังมากับโมเดล
- โมเดลข้อความล้วนไม่มีแฟล็กนี้โผล่มาให้งง (มีเทสคุมทั้งสองทาง)

**ทุกหน้าจอบอกได้แล้วว่าเครื่องนั้นอยู่ IP ไหน**

ทะเบียนเก็บแค่ **ที่อยู่ที่ใช้ SSH** ซึ่งตอบคำถาม "เครื่องนี้อยู่ IP ไหนในวง" ไม่ได้:

- ที่อยู่ SSH เป็น **ชื่อ** ได้ — `orb`, `spark1.local`, ชื่อบนเครือข่าย Tailscale ·
  เจอตรง ๆ ตอนเทสด้วย OrbStack บน Mac: การ์ดเขียนว่า `ops@orb:22` ซึ่งไม่มีตัวเลข
  ให้เอาไปยิง API หรือกรอกเป็น cluster IP ได้เลยสักตัว
- เครื่องหลัง NAT (คอนเทนเนอร์ · VM) มองจาก hub เป็นคนละที่อยู่กับที่เครื่องข้าง ๆ มัน
  ในวงเดียวกันใช้เรียกกันเอง
- เครื่องหนึ่งมีหลายเส้นพร้อมกัน — สายบริหารจัดการ, ConnectX ของคลัสเตอร์, Tailscale ·
  `primary_ip()` ตอบได้ทีละเส้น (เส้นที่ default route ออก) ซึ่งบ่อยครั้งไม่ใช่เส้นที่คนอื่น
  ใช้เข้ามา

สิ่งที่เพิ่ม:

- `lmds agent info` ส่ง **ทุกเส้น** มาด้วย (`ips`: ip · prefix · ชื่อการ์ด · link-local ·
  เส้นที่ออกเน็ต) ไม่ใช่แค่ `ip` ตัวเดียวเหมือนเดิม · เส้นเสมือนของ docker/k8s ถูกตัดทิ้ง
  เพราะยิงจากเครื่องอื่นไม่ถึง — โชว์ปนไว้คือชวนให้ก๊อปผิดเส้น
- คอนโซล: ป้าย IP บน **บรรทัดชื่อ** ของทุกการ์ด (บรรทัดเดียวที่เหลือตอนย่อ — "เครื่องนี้
  คือ IP ไหน" เป็นคำถามตอนกวาดตาดูทั้งฟลีต ไม่ใช่ตอนกางดูทีละเครื่อง) และการ์ด
  **System** แจกแจงทุกเส้นพร้อมชื่อการ์ด
- CLI: `lmds node list` และ `lmds ps --all` มีคอลัมน์ **IP ของเครื่อง** ·
  `lmds info` แจกแจงทุกเส้นแทนที่จะตอบเส้นเดียว · `lmds ps` เพิ่มบรรทัด IP เฉพาะเมื่อ
  เครื่องมีมากกว่าหนึ่งเส้น
- ทะเบียนจำ `local_ip` ล่าสุดไว้ — **เครื่องที่ต่อไม่ได้ยังบอกได้ว่าครั้งสุดท้ายเห็นมันอยู่ IP
  ไหน** ซึ่งเป็นตอนที่ต้องใช้พอดี · ค่าที่ node ไม่ได้ส่งมาแปลว่า "ไม่รู้" ไม่ใช่ "ไม่มี" จึงไม่
  เขียนทับของที่เคยรู้จริงด้วยค่าว่าง
- อ่าน IP ผ่าน `ifconfig` ได้เมื่อไม่มี iproute2 — เครื่องที่ไม่มีคำสั่ง `ip` (macOS ที่ใช้
  ทดสอบ, image ที่ตัดมาแล้ว) เดิมรายงานว่า "ตรวจไม่ได้" ทั้งที่มี IP อยู่ครบ ·
  รับทั้งสำเนียงใหม่ (`netmask 0xffffff00`) และของ net-tools รุ่นเก่า (`inet addr:` / `Mask:`)
- รวมโค้ดที่แปลง `agent info` → ฟิลด์ในทะเบียนไว้ที่ `status_from_probe()` จุดเดียว ·
  ของเดิมกระจายอยู่หกจุด (CLI สามที่ · หน้าเว็บสองที่ · refresher อีกหนึ่ง) เพิ่มฟิลด์ใหม่
  ทีหนึ่งต้องไล่แก้ให้ครบ และจุดที่ลืมจะ **เงียบ ไม่ใช่พัง** — เครื่องเดียวกันจึงแสดงค่าบ้าง
  ไม่แสดงบ้างแล้วแต่ว่ารอบล่าสุดใครเป็นคนอัปเดต
**รายการ GGUF ในโหมด non-interactive ตัดเหลือ 8 ตัวเล็กสุด — คนหา Q8 ไม่เจอ**

เคสจริงบน spark-02: `lmds deploy unsloth/Qwen3.6-35B-A3B-MTP-GGUF --no-llm -y`
บอกว่า repo มี **22 variant** แล้วพิมพ์รายการออกมา **8 บรรทัด** จบที่ `UD-Q3_K_XL`
โดยไม่บอกว่ายังมีต่อ · รายการเรียงจากเล็กไปใหญ่ `variants[:8]` จึงตัด Q4 ขึ้นไปทิ้ง
ทั้งหมด อ่านแล้วเข้าใจว่า repo นี้ไม่มี Q8 ขาย ทั้งที่มี

ตัวอย่างลิงก์ที่แนบมาให้ก็ใช้ `variants[0]` = ตัวเล็กสุดของ repo (IQ1_M) ซึ่งเป็น
ควอนต์คุณภาพต่ำสุดที่มี — คนที่ copy ไปใช้ตรง ๆ จะได้ของที่แย่ที่สุดโดยไม่รู้ตัว

- แสดง variant ครบทุกตัว ไม่ตัด
- ตัวอย่างลิงก์ยกตัวขนาดกลางแทนตัวเล็กสุด

**คำเตือน MTP ยกแฟล็กของ vLLM มาให้ดู แม้ plan จะเป็น GGUF/llama.cpp**

`lmds deploy` ของไฟล์ GGUF สร้าง plan ที่รันด้วย llama.cpp แต่โน้ตบอกให้ใช้
`--speculative-config` ซึ่งเป็นแฟล็กของ vLLM · llama.cpp ใช้ `--spec-type draft-mtp`
คนละชุดกันสิ้นเชิง อ่านแล้วเอาไปใส่ไม่ได้

- โน้ต MTP บอกแฟล็กของทั้งสองรันไทม์ และย้ำว่าห้ามลอกข้ามกัน
- Qwen3.6 เข้าเงื่อนไข DeltaNet ได้จาก**ชื่อ** ไม่ต้องรอ `hybrid_attention` จากการ
  อ่านไฟล์อย่างเดียว — repo ที่ inspect ไม่ครบจะได้คำเตือนเหมือนกัน
- โน้ต tool calling บอกเพิ่มว่า `qwen3_xml` กับ `qwen3_coder` **map ไป
  `Qwen3EngineToolParser` ตัวเดียวกัน** ใน vLLM รุ่นใหม่ (ตรวจจาก
  `vllm/tool_parsers/__init__.py`) จะได้ไม่มีใครไล่แก้ของที่ไม่ได้พัง — และเติม
  `--reasoning-parser qwen3` ซึ่งขาดไปจริง ๆ ถ้าไม่ใส่ ส่วน thinking จะไม่ถูกแยก
  ออกจากคำตอบ

> ระหว่างตรวจเรื่องนี้เคยสรุปผิดสองครั้ง แล้วยืนยันกับ source จริงจึงถอยกลับ:
> model card ของ Qwen เขียน `qwen3_next_mtp` แต่ `vllm/config/speculative.py`
> deprecate ชื่อนั้นและแปลงกลับเป็น `mtp` เอง — ของเดิมที่ LMDS แนะไว้ถูกอยู่แล้ว ·
> และ `qwen3_coder` ไม่ได้ "ถูกกว่า" `qwen3_xml` เพราะเป็น alias กัน


**Gemma 4 ได้คำแนะนำ parser ของตัวเอง — เดิมเงียบจนกลายเป็นโมเดลที่ "ใช้ tool ไม่เป็น"**

เคสจริงบน msi-2: `google/gemma-4-31B-it` ถูก deploy ด้วย `--tool-call-parser hermes`
มาเป็นสัปดาห์ vLLM ขึ้นปกติ `/health` เขียว ตอบ 200 ทุก request แต่คืน
`finish_reason: stop` กับ `tool_calls: null` แล้วยัด call ดิบไว้ใน `content`:

```
<|tool_call>call:hr_query{sql_query:<|"|>SELECT count(*) FROM employees;<|"|>}<tool_call|>
```

`hermes` อ่าน JSON ส่วน Gemma 4 ไม่ได้พ่น JSON — parser จึงแกะไม่ออกและปล่อยผ่าน
เป็นข้อความ **โดยไม่ error สักบรรทัด** กว่าจะรู้ก็ตอนเอาไปต่อ agent จริงแล้วเห็น
ข้อความประหลาดโผล่ไปถึงผู้ใช้ปลายทาง

ต้นเหตุฝั่ง LMDS คือ `arch_notes` มีคำแนะนำ parser ให้ **แค่ตระกูล Qwen** ตัวอื่น
ไม่มีอะไรเลย คนที่ deploy Gemma จึงหยิบ `hermes` ซึ่งเป็นค่าที่คุ้นมือที่สุด — และ
`gemma4` มีอยู่ในรายชื่อ parser ที่ LMDS ยอมรับมาตลอด แค่ไม่เคยถูกแนะนำ

- `arch_notes` เตือน Gemma 4 ตั้งแต่ตอนวางแผน โดยบอกทั้งตัวที่ถูก (`gemma4`)
  และตัวที่คนมักใส่ผิด (`hermes`) — คำเตือนที่บอกแต่ตัวที่ถูก คนอ่านแล้วไม่รู้ว่า
  ที่ตัวเองตั้งไว้อยู่คือตัวผิด
- คำเตือนบอกด้วยว่าอาการคือ **พังเงียบ** ไม่ใช่ error เพราะคำเตือนที่ไม่บอกตรงนี้
  จะถูกข้าม — deploy แล้วดูเหมือนสำเร็จทุกอย่าง
- `docs/USAGE.md` เพิ่มตารางเทียบ "syntax ที่โผล่ใน `content` → parser ที่ถูก"
  ครบ 5 ตระกูล วินิจฉัยได้จากคำตอบที่ได้จริงโดยไม่ต้องเดาจากชื่อโมเดล


**`nvcr.io/nvidia/vllm:latest` ไม่หลุดไปถึงเครื่องลูกค้าอีก**

ลูกค้าเทส deploy stacked แล้วเจอ:

```
docker: Error response from daemon: manifest for nvcr.io/nvidia/vllm:latest
        not found: manifest unknown
ERROR: download ล้มเหลวแม้ปิด Xet แล้ว — ดูข้อความด้านบน
```

สองปัญหาซ้อนกัน:

- **tag ผีผ่านทุกด่าน** — NGC ไม่เคยมี `:latest` สำหรับ repo นี้ (ใช้ tag ตามเดือน เช่น
  `26.05-py3`) · allowlist ตรวจแค่ **ชื่อ repo ไม่ตรวจ tag** ส่วนตัวตรวจ tag มีอยู่แล้ว
  แต่ `_ANON_TOKEN` มีแค่ Docker Hub กับ ghcr.io — nvcr.io จึงคืน `None` = "ตรวจไม่ได้"
  แล้วปล่อยผ่าน · เพิ่ม NGC เข้าไปแล้วผ่าน `/proxy_auth` (ไม่ใช่ `/token` ซึ่งตอบ 401) ·
  ยืนยันกับ registry จริง: `26.05-py3` → 200 · `latest` → **404**
- **error โกหก** — `download()` ไม่ได้ยืนยันว่ามี image ก่อน พอ `docker run` ล้ม มันสรุป
  เองว่าเป็นปัญหา Xet → ลองใหม่โดยปิด Xet → ล้มอีก → พิมพ์ "download ล้มเหลวแม้ปิด
  Xet แล้ว" ซึ่งพาคนไปดูเรื่องดาวน์โหลดทั้งที่ปัญหาคือ image ไม่มีอยู่จริง ·
  ตอนนี้ `ensure_image` ทำงานก่อนแตะน้ำหนักโมเดล ทั้ง single และ stacked

**HF token ไม่โผล่ใน `ps` อีก และดาวน์โหลดที่ค้างตายถูกปลุกเอง**

สองเคสจริงจาก spark-head ระหว่างโหลด NVFP4 170.9 GB:

- **token รั่วผ่าน argv** — `docker run … -e HF_TOKEN=hf_xxxx …` เอาค่าจริงไปแปะไว้ใน
  บรรทัดคำสั่ง user ทุกคนบนเครื่องอ่านได้ด้วย `ps` เฉย ๆ · LMDS มีหลักเรื่องนี้อยู่แล้วใน
  เส้นทาง SSH (ความลับเดินทางทาง stdin เท่านั้น) แต่เส้นทาง docker หลุดหลักนั้นไป ·
  แก้เป็น `-e HF_TOKEN` เฉย ๆ ให้ docker หยิบค่าจาก env ของเชลล์เอง — แก้ทั้ง
  vLLM (single + stacked) และ SGLang ทั้งตอน download และตอน start
- **ค้างตายเงียบ ๆ** — โหลดไปได้ 36 GB จาก 170.9 GB แล้วหยุดนิ่ง **1 ชั่วโมง 32 นาที**
  ไม่มี error ไม่มี log · connection ไปหา CDN ยังเปิดค้าง process นอนหลับใน `recv()`
  รอข้อมูลที่ไม่มีวันมา · ฝั่ง llama.cpp กันไว้แล้วด้วย `--speed-limit/--speed-time`
  แต่ `huggingface_hub` ในคอนเทนเนอร์ไม่มีตัวกันแบบนั้นเลย
- ตอนนี้เฝ้าว่า **ไบต์เพิ่มขึ้นจริงไหม** ไม่ใช่แค่ "process ยังไม่ตาย" · เงียบเกิน
  `DOWNLOAD_STALL_SECONDS` (600) = หยุดแล้วเริ่มใหม่ต่อจากของเดิม สูงสุด
  `DOWNLOAD_MAX_ATTEMPTS` (10) รอบ · ตั้ง `HF_HUB_DOWNLOAD_TIMEOUT=30` ให้ด้วย
- **หยุดตัวที่ค้างก่อนเริ่มใหม่เสมอ** — คนที่เห็นว่ามันค้างมักสั่งใหม่ทับ แล้วตัวใหม่ไปติด
  lock ของตัวเดิม กลายเป็นกองซ้อนกันสามตัวที่ไม่มีตัวไหนทำงานเลย (เจอจริงบน spark-head)
- ระหว่างแก้เจอกับดักของตัวเอง: `{{.State.Running}}` ของ docker ชนกับไวยากรณ์ jinja
  แต่โค้ดตรงนั้นอยู่ใน `{% raw %}` อยู่แล้ว — escape เพิ่มทำให้ไฟล์ที่เจนออกมาพัง
  มีเทสคุมไว้แล้ว

**สถานะคลัสเตอร์อยู่บนหน้าจอตลอด ไม่ต้องกดปุ่มทุกครั้ง**

- ผู้ใช้ขอ: "ให้เห็นสถานะ cluster ตลอดการใช้งาน ไม่ต้องค่อยกด check ตลอดถึงจะเห็น"
- ของเดิม `/api/cluster` ไปต่อทุกเครื่องสด ๆ ทุกครั้ง จึงช้าเกินกว่าจะเรียกถี่ ๆ ได้ —
  หน้าเว็บเลยเรียกเฉพาะตอนกดปุ่ม · แต่ refresher probe ทุกเครื่องรอบละ 15 วิเพื่อทำ
  การ์ดสถานะอยู่แล้ว **ข้อมูลที่ `cluster_groups` ต้องใช้อยู่ในแคชครบ** ไม่ต้องถามซ้ำ
- อ่านจากแคชเป็นค่าเริ่มต้น (ตอบทันที) · `?refresh=true` = ต่อเครื่องจริง สงวนไว้ให้ปุ่ม
  **Check cluster** อย่างเดียว
- `refreshNodes()` ดึงสถานะคลัสเตอร์ใหม่ทุกรอบ — รั้วกลุ่มและป้าย "stacked ได้ /
  ยังไม่พร้อม" เดินตามความจริงตลอด และขึ้นตั้งแต่เปิดหน้าโดยไม่ต้องกดอะไร
- อ่านจากแคชล้มหนึ่งรอบ = คงของเดิมบนจอไว้ ไม่ล้างทิ้ง · เรียกทุกรอบแล้วถ้าล้างทุกครั้ง
  ที่เน็ตสะดุด รั้วกลุ่มจะกะพริบหาย
- เครื่องที่ refresher ยังไม่เคยสำรวจสำเร็จรายงานว่า "ยังไม่มีข้อมูล — รอ refresher
  รอบถัดไป" แทนที่จะไปต่อสดแล้วทำให้ทั้งหน้าค้าง

## 0.5.0 — 2026-08-31

รอบนี้เกิดจากการใช้งานจริงในวันโชว์เคส: deploy แบบ stacked กดจากหน้าเว็บไม่ได้เลย ·
คู่ที่ตั้ง cluster IP ครบแล้วถูกระบบเขี่ยทิ้ง · ทำสำเนาโมเดลข้ามเครื่องไม่ได้ต้องโหลดใหม่
ทุกครั้ง · และดาวน์โหลดที่ถูกตัดกลางคันถูกนับว่าสำเร็จ

**หัวข้อใหญ่**

- `lmds node clone` — สำเนาโมเดลข้ามเครื่อง **412 MB/s** แทนโหลดใหม่ 40.7 MB/s
- deploy แบบ stacked กดได้จากหน้าเว็บ พร้อมเขียน `cluster.env` ให้เอง
- จับกลุ่ม stacked เฉพาะในไซต์เดียวกัน และ **แยกหลายคลัสเตอร์ในไซต์เดียวได้**
- ดาวน์โหลดวน resume เองจนขนาดตรง — ไม่เชื่อ exit code อีกต่อไป
- `verify-files` ตรวจ SHA-256 ได้จริงเป็นครั้งแรก (เดิม `EXPECTED_SHAS` ว่างเสมอ)
- fit รู้แล้วว่าเครื่องเป้าหมายไม่ว่าง — ไม่วางแผนทับหน่วยความจำที่โมเดลอื่นถืออยู่
- กราฟของเครื่องนี้ไม่ถูกถ่วงด้วยการ SSH ไปหาเครื่องอื่น


**deploy แบบ stacked กดได้จากหน้าเว็บแล้ว — ไม่ใช่คำสั่งให้ไปก็อป**

- ผู้ใช้รายงานวันโชว์เคส: "Deploy Stack ไม่เจอ" · ของเดิมหน้า Cluster ตรวจเจอคู่ที่
  stacked ได้ รู้ด้วยว่าใครควรเป็น head แล้ว **พิมพ์ออกมาเป็นข้อความ** ให้ไปรัน
  `lmds deploy --target dgx-spark-stacked` กับ `lmds node cluster --write` เองที่
  เทอร์มินัล — เส้นทาง deploy แบบ stacked จึงไม่มีอยู่จริงในหน้าเว็บ ทั้งที่ข้อมูล
  ที่ต้องใช้อยู่ในมือ server ครบแล้ว
- กลุ่มที่ "stacked ได้" มีปุ่ม **Deploy ลงกลุ่มนี้** แล้ว · กดแล้วเปิด wizard พร้อมตั้ง
  target เป็น `dgx-spark-stacked` และเลือก head/worker ให้ตามสมาชิกของกลุ่ม
- **เลือกเครื่องแล้วไม่ทับ target ที่ปักไว้เองอีก** — เดิมช่อง Run on เซ็ต target ตาม
  ฮาร์ดแวร์ของเครื่องนั้นเสมอ พอกด Deploy จากหน้า Cluster (ได้ stacked มา) แล้วชื่อ
  เครื่องถูกเซ็ตตาม → onchange ยิง → กลายเป็น `dgx-spark-single` เงียบ ๆ
- เพิ่มช่อง **Worker** ในฟอร์ม โผล่เฉพาะตอน target เป็น multi-node
- **เขียน `cluster.env` ให้เองหลัง push** (MASTER_IP/WORKER_IP/SSH_USER/NCCL iface) ·
  ขั้นนี้เคยหายไปทั้งขั้นสำหรับคนที่ใช้หน้าเว็บล้วน ๆ — bundle ที่ไม่มีไฟล์นี้จะไปค้าง
  ที่ NCCL init โดยไม่มีอะไรบอกสาเหตุ
- endpoint ใหม่ `POST /api/cluster/write` · ตรรกะย้ายจาก `cli/main.py` ไปที่
  `lmds/fleet/cluster_env.py` เพราะของเดิมเรียก `typer.Exit`/`err_console` ตรง ๆ
  ซึ่งเรียกจาก FastAPI ไม่ได้ · CLI เหลือแค่แปลง error เป็นข้อความบนเทอร์มินัล

**`lmds node clone` — ทำสำเนาโมเดลจากเครื่องที่รันผ่านแล้ว ไม่ต้องโหลดจาก HF ใหม่**

```bash
lmds node clone <slug> --from msi-1 --to msi-2 [--start]
```

- ของเดิมทางเดียวที่จะมีโมเดลบนเครื่องที่สองคือ `download` ซึ่งดึงจาก Hugging Face
  ใหม่ทั้งก้อน · IQ4_XS ของ Qwen3.8-Flash-Next = 90.8 GB ที่ 40 MB/s คือ 38 นาที
  ทั้งที่เครื่องข้าง ๆ ในแร็คเดียวกันถือไฟล์ชุดเดียวกันอยู่แล้ว · ยิ่งอยากทำ failover
  หรือกระจายโหลดหลายเครื่อง ยิ่งเสียเวลาเป็นทวีคูณ
- ไฟล์วิ่ง **ตรงจากต้นทางไปปลายทาง ไม่ผ่าน hub** — hub มักเป็นเครื่องเล็ก (VM บน
  โน้ตบุ๊ก) ที่จะกลายเป็นคอขวดทันทีถ้าให้ 90 GB ไหลผ่าน
- เลือก **สายเร็วที่สุดที่ทั้งคู่มี** เอง: ใช้ `cluster_ip` (ConnectX 200G ที่ตั้งไว้ให้
  stacked อยู่แล้ว) ถ้ามีทั้งสองฝั่ง ไม่งั้นถอยไปเส้นปกติ
- คัดลอกทั้ง weight และ bundle แล้ว **ตรวจ SHA-256 ที่ปลายทาง** ให้อัตโนมัติ
  (`--no-verify` ถ้าไม่ต้องการ) · `--start` สั่งเปิดต่อได้เลย · `--dry-run` ดูก่อนได้
- ข้ามไซต์ทำได้แต่เตือน — คนสั่งควรรู้ตัวว่ากำลังลาก 90 GB ข้ามเน็ตนอก

**หนึ่งไซต์มีได้หลายคลัสเตอร์ — ตั้งชื่อเอง**

- ผู้ใช้ถาม: "ถ้าใน site นั้น ผมจะทำ cluster มากกว่า 1 cluster ต้องทำอย่างไร"
- ระบบแบ่งเองได้เฉพาะตอนที่แต่ละคู่อยู่**คนละวง** · เครื่องรุ่นเดียวกันสี่เครื่องบนวงเดียวกัน
  จะถูกมองเป็นก้อนเดียว TP=4 ซึ่งบางทีไม่ใช่สิ่งที่ต้องการ (อยากได้สองคู่แยกกันเพื่อรัน
  คนละโมเดล หรือให้คู่หนึ่งเป็นตัวสำรอง)
- ฟิลด์ใหม่ `cluster_name` · `lmds node set <ชื่อ> --cluster-name <ชื่อคลัสเตอร์>` ·
  ว่าง = พฤติกรรมเดิมทุกประการ (ระบบแบ่งเองตาม subnet)
- **หน้าเว็บ:** ช่อง "คลัสเตอร์" ต่อจากช่อง cluster IP ในแถวของแต่ละเครื่อง พร้อมปุ่ม Save ·
  หัวกลุ่มขึ้นป้ายไซต์และชื่อคลัสเตอร์ หรือ "แบ่งอัตโนมัติ" ถ้าไม่ได้ตั้ง
- ตั้งชื่อรวมกันแต่ไม่มีวงร่วมกันเลย = ขึ้น blocker `no-shared-fabric` · ชื่อบังคับการจัดกลุ่ม
  แต่ไม่ได้เสกสายให้ ต้องบอกตั้งแต่ตอนนี้ ไม่ใช่ปล่อยไปค้างที่ NCCL init ตอน start
- `site` ไม่เคยถูกส่งเข้าฟังก์ชันจัดกลุ่มเลย (`row()` กับ payload ของ `/api/cluster`
  ไม่มีฟิลด์นี้) — การแยกไซต์รอบก่อนจึงยังไม่มีผลจริงจนกระทั่งรอบนี้

**ตั้ง cluster IP แล้วกด Save เห็นกลุ่มที่พร้อม deploy จริง**

- ผู้ใช้รายงาน 2026-08-31: "พอกดตั้ง ip ที่เครื่อง A และ B พอกด save แล้วไม่มีคำสั่ง
  deploy cluster"
- ที่เกิดขึ้นจริงบนฟลีต: `spark-head` + `spark-worker` ตั้ง cluster IP ครบแล้ว
  (10.100.152.1/.2 · 200G ทั้งคู่ · ขึ้นว่า "stacked ได้" ทั้งคู่) แต่กลุ่มที่ระบบเสนอ
  กลับเป็น `msi-1` + `msi-2` ที่ **ยังไม่ได้ตั้ง IP เลย** ส่วนคู่ที่ตั้งแล้วถูกเขี่ยออกไปเป็น
  "ฮาร์ดแวร์ตรงกัน แต่ไม่มี subnet ร่วมกับกลุ่มนี้"
- ต้นเหตุ: ทั้งสี่เครื่องเป็น GB10 เหมือนกันจึงอยู่ถังเดียวกัน แล้ว `connected_subset()`
  คืน **กลุ่มเดียวที่ใหญ่ที่สุด** โยนที่เหลือทิ้งทั้งหมด · สองคู่มีสมาชิกเท่ากัน ตัวตัดสิน
  จึงไปตกที่ *เลขวง* ซึ่งไม่เกี่ยวอะไรเลยกับว่าใครตั้ง IP ไว้แล้ว
- `connected_subsets()` คืน **ทุก** กลุ่มที่มีขาอยู่ในวงเดียวกัน — ฟลีตที่มีเครื่องรุ่นเดียวกัน
  หลายคู่บนคนละวงจึงเห็นครบทุกคู่ ไม่ใช่ทีละคู่

**stacked จับคู่ข้ามไซต์ไม่ได้อีกแล้ว**

- `site` เคยเป็นแค่ป้ายแสดงผล ไม่ถูกใช้ตอนจับกลุ่มเลย · ตอนนี้เป็นส่วนหนึ่งของถัง
- stacked ข้ามไซต์ทำไม่ได้จริงอยู่แล้ว (NCCL ต้องวิ่งบนสายในแร็ค ไม่ใช่ผ่าน WAN/VPN)
  และการเอามารวมถังเดียวกันทำให้คู่ที่อยู่คนละที่มาแย่งกันเป็น "กลุ่มที่ถูกเลือก"
  ทั้งที่ไม่มีวันได้ทำงานร่วมกัน — ซึ่งเป็นกลไกที่ทำให้บั๊กข้างบนเกิด
- เลขวงซ้ำกันระหว่างไซต์ (10.55.0.x ซ้ำกันได้สบายในเน็ตส่วนตัว) ไม่ทำให้ถูกจับคู่อีก
- แต่ละกลุ่มบอก `site` ของตัวเองมาด้วย

**clone กดได้จากหน้าเว็บด้วย ไม่ใช่มีแต่ CLI**

- ผู้ใช้รายงานทันทีหลังรอบแรก: "หน้า gui ยังหาเมนูไม่เจอ" — เพราะรอบแรกทำแต่ CLI ·
  คนส่วนใหญ่ในทีมทำงานผ่านหน้าเว็บ ฟีเจอร์ที่มีแต่ใน CLI จึงเท่ากับไม่มี
- ใน `⋯` ของแต่ละโมเดลบนการ์ดเครื่อง มีหมวด **ทำสำเนาไปเครื่องอื่น** พร้อมช่องเลือก
  ปลายทางและปุ่ม Clone
- รายชื่อปลายทางเรียงให้แล้ว: **ไซต์เดียวกันและสายเร็วกว่าขึ้นก่อน** และบอกในตัวเลือก
  เลยว่าจะวิ่ง "สายคลัสเตอร์" หรือ "เส้นปกติ" — ต่างกันสิบเท่าและคนสั่งควรเห็นก่อนกด
- ทำเป็น job เบื้องหลังเหมือน download/start ความคืบหน้าไหลมากับการ์ดของเครื่องต้นทาง
- `jobs.start_remote()` รับ `stdin_text` และ `on_done` แล้ว — `on_done` ทำให้การถอน
  กุญแจชั่วคราวเกิดขึ้น **เสมอ** แม้งานจะล้มกลางคัน

**กุญแจ: hub ไม่เคยส่ง key ของตัวเองให้ node**

- node แต่ละเครื่องไม่มี key ของกันและกันโดยตั้งใจ (node หนึ่งถูกยึดไม่ควรแปลว่า
  ทั้งฟลีตถูกยึด) แต่การ copy ต้องวิ่งตรงระหว่างสองเครื่อง
- สร้าง **กุญแจชั่วคราวสำหรับงานนี้ครั้งเดียว**: hub ฝาก public key ที่ปลายทางพร้อม
  marker ที่สุ่มต่อครั้ง → ต้นทางรับ private key ทาง stdin เข้า `ssh-agent`
  **ในหน่วยความจำ ไม่แตะดิสก์** → rsync → hub ถอนกุญแจออก **เสมอ** แม้ copy จะล้ม
- กุญแจชั่วคราวติด `restrict` (ปิด port-forward/agent-forward/pty) · ถอนด้วย
  `grep -v -F <marker>` ไม่ใช่ pattern กว้าง ๆ เพราะไฟล์นั้นมีกุญแจของ hub และของ
  ผู้ใช้อยู่ด้วย — ลบพลาดคือล็อกตัวเองออกจากเครื่อง
- `stream()` รับ `stdin_text` ได้แล้ว (ของเดิมส่งได้แต่ค่าบรรทัดเดียวผ่าน `read -r`
  ซึ่งใช้กับ private key หลายบรรทัดไม่ได้)

**`lmds node ctl` ให้ node ยืม HF token ได้แล้ว และเห็นความคืบหน้าระหว่างทำงาน**

- เคสจริง 2026-08-31: `lmds node ctl spark-head <slug> download` ตกทันทีด้วย
  "เป็น gated repo — ต้องมี HF_TOKEN ก่อน download" ทั้งที่ hub ถือ token ที่ใช้ได้อยู่ ·
  กลไกให้ยืมมีมาตั้งแต่รอบก่อนแล้ว (`lmds.web.jobs`) แต่ต่อไว้เฉพาะเส้นทางหน้าเว็บ —
  คนที่ทำงานผ่าน CLI จึง deploy โมเดล gated ข้ามเครื่องไม่ได้เลย
- ความลับเดินทางทาง **stdin ของ ssh** เท่านั้น ไม่ผ่าน argv ที่ `ps` ของทุก user บน hub
  มองเห็น และไม่เขียนลงไฟล์บนเครื่องปลายทาง (กลไกเดิมของ `stream()`)
- token ถูกกรองออกจากผลที่พิมพ์ออกหน้าจอด้วย — ปลายทาง "ไม่ควร" พิมพ์ token อยู่แล้ว
  แต่ไม่ควรกับไม่เคยเป็นคนละเรื่อง
- เปลี่ยนจาก `run()` เป็น `stream()` — download 90 GB ใช้เวลาเป็นสิบนาที ของเดิมเงียบ
  สนิทจนจบแล้วค่อยพ่นผลออกมาทีเดียว ระหว่างนั้นแยกไม่ออกว่าทำงานอยู่หรือค้างไปแล้ว

**เทสที่รั่วสถานะข้ามไฟล์**

- `create_app()` เรียก `serving._detect` ซึ่งเป็น `lru_cache(maxsize=1)` ที่อ่าน
  `LMDS_ROLE` ตอนถูกเรียก *ครั้งแรกของ process* — คำตอบ "เครื่องนี้เป็น hub" จึงถูก
  ตรึงไว้ทั้งรัน แล้วเทสที่ `setenv` ทีหลังก็ไม่มีผล · เทสไฟล์ใหม่ที่ชื่อขึ้นต้นด้วย d
  ทำให้ 11 เทสใน `test_fleet`/`test_web` ล้มทันที (ของเดิมรอดเพราะ `test_web`
  อยู่ท้ายสุดพอดี) · ตอนนี้เทสที่สร้าง app คืนสถานะให้ครบก่อนจบ

**ดาวน์โหลดที่หลุดกลางคันไม่ถูกนับว่า "เสร็จ" อีก**

- เคสจริง 2026-08-28 บน msi-5 · ไฟล์ Q5_K_M 20.3GB หลุดที่ 3,967MB ด้วย
  `curl: (92) HTTP/2 stream 1 was not closed cleanly: CANCEL (err 8)` — CDN ของ HF
  ตัดสตรีมกลางคันเมื่อโหลดยาว ๆ · `--retry` ของ curl **ไม่ยิงซ้ำให้** เพราะ curl นับ
  transient error แค่ timeout / 408 / 429 / 5xx เท่านั้น error 92 ไม่อยู่ในชุดนั้น
  curl จึงจบทันทีโดยเหลือไฟล์ที่ถูกตัดครึ่งไว้เฉย ๆ
- `fetch_one` วนต่อเองจนขนาดตรงแล้ว (resume ต่อจากของเดิมด้วย `-C -` ไม่เริ่มใหม่)
  · เพิ่ม `--retry-all-errors` โดยถาม `curl --help` ก่อนใช้ เพราะ curl < 7.71
  (Ubuntu 20.04) ไม่รู้จัก flag นี้แล้วจะตายทันทีแทนที่จะโหลดได้
- **ขนาดไฟล์คือเงื่อนไขจบ ไม่ใช่ exit code** — proxy ที่ส่ง body สั้นแต่ปิดสตรีม
  เรียบร้อยได้ exit 0 พร้อมไฟล์ไม่ครบ · ตอนนี้เทียบขนาดหลังดึงทุกครั้ง
- resume แล้วไม่ได้ไบต์เพิ่มเลย = ตายพร้อมบอกเหตุ ไม่วนไม่รู้จบ · ของเดิมไม่ถูกลบทิ้ง
  รอบหน้ายัง resume ต่อได้
- aria2c ที่ล้มยังถอยไป curl ต่อในรอบเดียวกันเหมือนเดิม (ก่อนหน้านี้รอบแก้แรกทำหาย)
- `stat` ถามทั้งแบบ GNU และ BSD แล้ว (`file_size`) — เดิม `stat -c` อย่างเดียว

**กราฟของเครื่องนี้ไม่ถูกถ่วงด้วยการ SSH ไปหาเครื่องอื่นอีก**

- ผู้ใช้รายงาน: "การแสดงผลจะช้ากว่าเครื่องหลายวิเลย กว่าจะเห็นกราฟขึ้น"
- ต้นเหตุไม่ใช่ `NODE_INTERVAL=15` แต่เป็นการที่ refresher ไล่ probe **ทีละเครื่อง
  แบบเรียงคิว** และ `_refresh_local()` อยู่หัวลูปเดียวกัน · บน Tailscale relay การ
  probe หนึ่งเครื่องกินเวลาระดับวินาที 14 เครื่องจึงเป็นรอบละหลายสิบวินาที — กว่าลูป
  จะวนกลับมาถึงบรรทัดแรก กราฟของเครื่องนี้ก็ตามหลังของจริงไปแล้ว และ
  `LOCAL_INTERVAL=3` ไม่เคยเป็นจริงเลย
- probe ลง thread pool 8 ตัวแล้ว · วัดด้วยเทสที่จำลอง node ช้า 8 เครื่อง: ของเดิม
  เครื่องนี้รีเฟรชได้ **1 ครั้งใน 3.5 วินาที** ตอนนี้ได้ตามจังหวะลูป (ทุก 1 วินาที)
- เครื่องที่ยัง probe ค้างอยู่จะไม่ถูกสั่งซ้ำ — `due()` เป็นจริงจนกว่าผลจะเขียนกลับ
  ถ้าไม่กัน เครื่องช้าเครื่องเดียวจะยึดคิวทั้งหมดไว้เอง

**verify-files ไม่เคยตรวจ SHA-256 เลยสักครั้ง**

- `_sibling_files()` อ่านคีย์ `oid` จาก `lfs` แต่ `/api/models/<id>?blobs=true` ซึ่งเป็น
  endpoint ที่ LMDS ใช้จริง ส่งคีย์ชื่อ **`sha256`** · ค่าจึงเป็น `None` เสมอ แล้ว
  `EXPECTED_SHAS` ในทุก controller ก็ว่างเปล่า
- ตัวเทมเพลตเขียนโค้ดตรวจ SHA-256 ไว้ครบตั้งแต่แรก มันแค่ไม่เคยมีค่าให้เทียบ —
  `verify-files` จึงลดเหลือ "ขนาดตรงไหม" อย่างเดียวมาตลอด
- ขนาดตรงแต่เนื้อในเสียเกิดได้จริง (สายหลุดกลางทางแล้ว resume ทับ, ดิสก์คืนบล็อกเสีย)
  และ GGUF ที่เสียบางไบต์จะ **โหลดขึ้นแต่ตอบเพี้ยน** ซึ่งไล่หาสาเหตุยากกว่าไฟล์ที่โหลดไม่ขึ้น
- รับทั้ง `sha256` และ `oid` เพราะสอง endpoint ของ Hub ใช้ชื่อคีย์ต่างกัน

**fit วางแผนเหมือนเครื่องเป้าหมายว่างเสมอ**

- `_budget_gb()` คิดจากความจุเต็มของ target · เคสจริงบน msi-5: deploy Gemma-4-31B ลง
  เครื่องที่มี Qwen3.8-27B (Q8_0, ctx 256K) รันอยู่ก่อน · fit ได้ budget **114.5 GB**
  แล้วตอบ `fits` กับ Q8_0 (32.6 GB) พร้อม context สูงสุด **262,144**
- ผลจริง: เครื่องขึ้นไป 107/121 GB และ **ทั้งสองโมเดลเหลือ 5-7 tok/s**
- ตัวเลขที่ต้องใช้มีอยู่แล้ว — `compute_apps()` ที่ `inventory` ใช้รายงาน foreign
  workload · คอมเมนต์ใน `foreign_workloads()` ก็เขียนเตือนไว้เองว่า *"เครื่องจึงดูว่าง
  ทั้งที่หน่วยความจำเกือบหมด แล้ว fit ก็วางแผน deploy ทับลงไปบนที่ที่ไม่มีจริง"* —
  แค่ไม่เคยถูกส่งเข้า `analyze()`
- `analyze()` รับ `reserved_gb` แล้ว · CLI ส่งค่าที่วัดได้ให้เฉพาะสเปกที่ **ตรวจจาก
  เครื่องนี้จริง** ไม่ใช่กับ preset ที่เป็นเครื่องสมมติ · ไม่ส่ง = พฤติกรรมเดิมเป๊ะ
- ผลหลังแก้บนเครื่องเดียวกัน: budget **37.4 GB** · verdict `fits-reduced-context` ·
  เลือก context 131,072 ให้เองโดยไม่ต้องสั่ง

**สูตรของโมเดล GGUF ไม่รู้ว่า quant ไหนที่รันผ่าน**

- `recipes/controllers.py` อ่าน header ได้เฉพาะบรรทัด `KEY="ค่า"` และทิ้งค่าที่มี `$`
  ทั้งหมด · controller ของ llama.cpp เก็บรายชื่อ shard ไว้ในอาร์เรย์
  `MODEL_FILES=( "…gguf" … )` แล้วตั้ง `MODEL_FILE="${MODEL_FILES[0]}"` ต่อ — ค่าที่อ่าน
  ได้จึงเป็นสตริง `${MODEL_FILES[0]}` ซึ่งถูกทิ้ง
- ผลคือสูตรของ GGUF **ทุกตัว** ไม่มี `gguf_file` เลย · ตรวจกับ script-update จริง:
  15/15 สูตรไม่มีฟิลด์นี้ ทั้งที่ชื่อไฟล์เขียนไว้ชัดเจนอยู่บรรทัดบนของ controller
- เรื่องนี้สำคัญเพราะรีโป GGUF หนึ่งตัวมี Q3/Q4/Q6/Q8 ปนกันสิบกว่าไฟล์ และตัวที่ทดสอบ
  มาแล้วมีตัวเดียว — สูตรที่ไม่บอกว่าไฟล์ไหน ก็ไม่ได้ช่วยให้เครื่องถัดไปรันผ่าน
- ตอนนี้อ่านชิ้นแรกของอาร์เรย์ระดับบนสุดได้ · อาร์เรย์ที่อยู่ในฟังก์ชันยังถูกข้ามตามกติกาเดิม
  และค่าที่ไม่ได้ลงท้าย `.gguf` ไม่ถูกรายงานเป็นไฟล์โมเดล

**กด Update ตอนที่ไม่มีอะไรใหม่ ไม่ขึ้นว่าล้มเหลวอีก**

- กด Update ตอน hub อยู่ที่ commit ล่าสุดอยู่แล้ว (`git pull` บอก `Already up to date`)
  แล้วหน้าเว็บขึ้น "เซิร์ฟเวอร์ยังไม่กลับมา — ลองรีเฟรชหน้านี้" ทั้งที่บริการกลับมาตั้งแต่
  วินาทีแรก · `waitForHub` รอจนกว่า **commit จะเปลี่ยน** ซึ่งไม่มีวันเกิดเมื่อไม่มีอะไรให้ดึง
  มันจึงรอครบ 120 วินาทีแล้วสรุปว่าล้ม
- ที่แย่กว่าข้อความผิด: มัน `return` ตรงนั้น — **หยุดก่อนไล่อัปเดต node ที่เหลือ** ซึ่งคือ
  เหตุผลทั้งหมดที่กดปุ่มนี้ · node ตามหลัง hub ได้แม้ hub ไม่มีอะไรให้อัปเดตแล้ว
- `/api/version` ส่ง `boot` = ลายเซ็นของ process (สุ่มใหม่ทุกครั้งที่บริการเริ่ม) หน้าเว็บ
  รอให้ค่านี้เปลี่ยนแทน — ตอบ "restart เสร็จหรือยัง" ได้ตรง ๆ โดยไม่ผูกกับว่ามีโค้ดใหม่ไหม
- เซิร์ฟเวอร์รุ่นเก่าที่ยังไม่ส่ง `boot` ถอยไปใช้เกณฑ์เดิม ไม่ค้างรอค่าที่ไม่มีวันมา
- "ดึงมาแล้วเป็นของเดิม" แสดงเป็น "อยู่ที่ &lt;commit&gt; อยู่แล้ว" แล้วไปต่อที่ node ตามปกติ
- ตรวจกับของจริง: restart แล้ว commit เท่าเดิม (`48e9606`) แต่ `boot` เปลี่ยน —
  เดิมรอ 120 วิแล้วล้ม ตอนนี้คืนผลใน 37 วิ พร้อมข้อความ "อยู่ที่ 48e9606 อยู่แล้ว"

**ผู้ช่วยลงไปดูเครื่องจริงได้ และเสนอวิธีแก้ให้กดอนุมัติ**

- เดิม system prompt บอกมันตรง ๆ ว่า "คุณไม่มีเครื่องมือให้เรียกใช้เลย" แล้วให้ตอบจาก
  สรุปสถานะที่แคชไว้ (ต่อติดไหม, ดิสก์เหลือเท่าไร, โมเดลไหน running) · คำถามที่คนถาม
  บ่อยที่สุดคือ "ทำไมตัวนี้ไม่ขึ้น" ซึ่งตอบจากข้อมูลชุดนั้นไม่ได้เลย เพราะคำตอบอยู่ใน log
- ตอนนี้ก่อนตอบทุกครั้ง ระบบจะเลือก probe จากแคตตาล็อก (`lmds/assistant/catalog.py`)
  แล้วรันบนเครื่องที่เกี่ยวข้องผ่านทางเดิมของ `lmds node` — log ของ controller, GPU,
  ดิสก์, RAM, พอร์ตที่เปิด, docker, เน็ตเวิร์ก/fabric, `lmds doctor` · หน้าเว็บขึ้นบรรทัด
  "ดูมาแล้ว: …" ให้เห็นว่าคำตอบนี้มาจากการไปดูจริง ไม่ใช่จากแคช
- **LLM ไม่เขียน Bash** เหมือนขั้นวางแผน deploy — มันเลือกได้แค่ชื่อรายการกับพารามิเตอร์
  ที่ผ่าน `Param.clean` (slug ที่มี `;` หรือ `$( )` ตายตั้งแต่ประตู) คำสั่งจริงประกอบด้วยโค้ด
- งานที่เปลี่ยนสภาพเครื่อง (restart, เปลี่ยน context/port/bind/gpu-util, ล้างแคช
  FlashInfer) ถูกเสนอเป็น**ตั๋ว** พร้อมคำสั่งเต็มและผลกระทบ แล้วถามกลับเป็นเมนู
  **แก้เลย / ทีละขั้น / ยังไม่ทำ** · ตั๋วออกโดยเซิร์ฟเวอร์และเดินได้ต่อเมื่อเบราว์เซอร์
  ส่งกลับมาพร้อมโหมด — โมเดลออกตั๋วให้ตัวเองไม่ได้ แม้โดน prompt injection จากข้อความ
  error ของเครื่องปลายทาง
- โหมด "ทีละขั้น" มีไว้เพราะการเปลี่ยนสามค่าพร้อมกันแล้วดีขึ้น แปลว่าไม่มีใครรู้ว่าอะไรได้ผล
  · ขั้นที่ล้มหยุดขั้นที่เหลือทันที ขั้นถัดไปตั้งอยู่บนสมมติฐานว่าขั้นก่อนหน้าสำเร็จ
- ผลจากเครื่องถูก redact ก่อนส่งออกไปหา provider — log ของจริงมี token/endpoint ปนมาได้

**ผู้ช่วยได้ "วิธีคิดแบบ LMDS" ติดตัว ไม่ใช่แค่สถานะ**

- `lmds/assistant/playbook.md` ติดไปกับแพ็กเกจ: หลักที่ยึด (หลักฐานชนะความจำ, knob
  มาก่อนแก้ไฟล์, ไม่รู้ให้บอกว่าไม่รู้), สายความคิด artifact → engine → งบหน่วยความจำ →
  bundle → node, ตารางว่าอาการแบบไหนควรเริ่ม probe ตัวไหน และวิธีเสนอให้แก้
- ตารางอาการ→สาเหตุ→วิธีแก้ **ไม่ถูกคัดลอกเข้า prompt** โดยตั้งใจ — ผู้ช่วยค้นจาก
  `docs/` ตัวจริงตอนใช้งาน (USAGE, RUNBOOK, PREFLIGHT, FIELD-NOTES, NETWORK …)
  สำเนาใน prompt จะล้าสมัยเงียบ ๆ วันที่ทีมแก้เอกสาร แล้วมันจะตอบสูตรเก่าอย่างมั่นใจ
- งบ system prompt ขยับ 13,500 → 26,000 ตัวอักษรเพื่อรับวิธีคิดกับผลตรวจ · สถานะยัง
  ได้ที่ *ที่เหลือ* เหมือนเดิม จึงยังเบียดคำถามของผู้ใช้ไม่ได้
- ใช้ `complete_json` ซึ่งทุก provider มีเหมือนกัน ไม่ใช่ function calling ของ OpenAI —
  ไม่งั้นฟีเจอร์นี้ใช้ได้เฉพาะบางเจ้า และใช้กับ vLLM/Ollama ในบ้านไม่ได้

**probe สำรวจไม่รายงานว่า "ล้ม" เพราะเครื่องมือย่อยตัวเดียวหาย**

- `disk` เคยขึ้นว่าล้ม (exit 1) เพราะ `du` เจอ `~/.cache/huggingface` ที่ยังไม่มี ทั้งที่ผล
  `df` ที่ต้องการอยู่ครบแล้ว — ผู้ช่วยเห็นธง "ล้ม" แล้วทิ้งข้อมูลที่ใช้ได้ · เครื่องที่ไม่มี
  nvidia-smi/docker ก็เจอแบบเดียวกัน


**เครื่องที่มี AI รันอยู่แต่ไม่ได้มาจาก LMDS ไม่ถูกนับเป็นศูนย์อีก**

- `lmds node list --check` แสดง "นอกระบบอีก N" ต่อท้ายจำนวนโมเดล · ข้อมูลเดินทางมาถึง
  hub อยู่แล้วใต้ `host.foreign` แค่ไม่มีใครอ่าน · เจอจริง: spark-03 เสิร์ฟ Nemotron-3
  ผ่าน trtllm-serve อยู่ แต่หน้าจอบอก "โมเดล 0 ตัว" ซึ่งชวนให้วางแผน deploy ทับ
- node รุ่นเก่าที่ไม่ส่งคีย์นี้มายังเงียบเหมือนเดิม — ไม่มีข้อมูล ไม่ใช่ไม่มีงาน

**`lmds adopt <container>` ไม่ล้มตอนพิมพ์สรุปอีก**

- สาขา container อ้าง `info.default_model` ที่คลาส `Adopted` ไม่เคยมี — adopt เขียน
  bundle เสร็จแล้วค่อย crash ผู้ใช้จึงไม่รู้ว่าสำเร็จหรือไม่ · ตัดออกเพราะ container
  ไม่ได้จดชื่อที่เสิร์ฟไว้ที่ไหนให้เทียบ (สาขา process มี จึงยังอยู่)
- ชื่อโมเดลอ่านจาก argv ได้แล้วเมื่อไม่มีใน env — `trtllm-serve <org/name> --port …`
  วางชื่อเป็น positional · เดิมสรุปว่า "(ไม่ระบุใน env)" ทั้งที่ชื่ออยู่ใน docker inspect
- แก้คำสะกด `sคริปต์` → `สคริปต์`
- port ของ container ที่ adopt มาอ่านจาก `--port` บน argv ก่อน · container ที่เปิด
  หลายรู (metrics/API/notebook) เคยถูกคว้ารูแรกมาใช้ แล้ว health check เคาะผิดที่
  สถานะจึงค้าง "loading" ตลอด ทั้งที่โมเดลเสิร์ฟอยู่ปกติ (spark-03: 6006 แทน 8355)

**หัว MTP ที่ไม่ใช่โมเดล ไม่ถูกส่งเข้า --spec-draft-model อีก**

- repo ที่แถม "หัว MTP ล้วน ๆ" (เช่น `mtp-RVN.gguf` — 65 บล็อกแต่มี 16 tensor
  ไม่มี `token_embd.weight`) เคยถูกต่อเป็น draft model แยก ผลคือ llama-server ล้มที่
  `check_tensor_dims` แล้วปิดตัวก่อน health check — **โมเดลไม่ขึ้นเลย** ไม่ใช่แค่ไม่มี
  speculative decoding · เจอจริงกับ 0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF
- แยกไม่ได้ด้วยชื่อไฟล์: `mtp-gemma-4-26B-A4B-it.gguf` ก็ชื่อขึ้นต้น `mtp-` เหมือนกัน
  แต่เป็นโมเดล draft ย่อจริง (4 บล็อก 49 tensor) ที่ต่อเป็น draft ได้ถูกต้อง
- `GgufInfo.is_standalone_model` ตัดสินจาก header: จำนวน tensor ต้องสมเหตุผลกับจำนวน
  บล็อกที่ metadata ประกาศ · inspect อ่าน header ของไฟล์ฝั่ง speculative ทุกตัวแล้ว
  บันทึกไว้ที่ `GgufVariant.is_standalone_draft`
- ไฟล์ที่อ่าน header ไม่สำเร็จ (None) ยังผ่านเหมือนเดิม — เน็ตสะดุดตอน inspect ไม่ควร
  ปิดฟีเจอร์เงียบ ๆ · ปฏิเสธเฉพาะตัวที่รู้แน่ว่าเป็นหัวล้วน
- ไฟล์ที่เลือกฝัง head มาแล้วชนะเสมอ: ไม่ส่ง `--spec-draft-model` ควบกับ `--spec-type`
- คำเตือนบอกชื่อไฟล์ที่ควรเลือกแทนตรง ๆ (`เลือก RVN-Q6_K-multilingual-mtp.gguf แทน`)
  ไม่ใช่แค่ "เลือกตัวที่ลงท้าย -mtp" ซึ่งเดาไม่ถูกเมื่อ repo มีเป็นร้อย variant


## 0.4.1

**คะแนนโมเดล: หน้ารายละเอียดสำหรับนำเสนอ + ลบผลได้ + พับหมวดได้**

- ปุ่ม **Details** เปิดหน้าที่แสดงทุกงานเป็นแท่งเทียบกัน (decode / prefill / TTFT)
  พร้อมแถบสรุปด้านบนและการ์ดต่อหนึ่งงาน — ลูกค้าขอมาเพื่อใช้นำเสนอ · ตารางสรุป
  บรรทัดเดียวบอกไม่ได้ว่าความเร็วตกตรงไหน
- `lmds agent bench --slug` ส่งผลเต็มของโมเดลเดียว · `GET /api/nodes/{name}/bench/{slug}`
  ให้ hub อ่านรายละเอียดของเครื่องอื่นได้ (ไฟล์อยู่ที่เครื่องที่วัด)
- ลบผลวัดได้: ปุ่ม **Delete** ต่อแถว · `lmds bench remove <slug> [--keep-last N]`
  · `DELETE /api/bench/{slug}` · `POST /api/nodes/{name}/bench/{slug}/remove`
  วัดซ้ำเป็นเรื่องปกติแล้วไม่มีใครกลับไปลบเอง — เก็บได้อย่างเดียวคือออกแบบให้พังตามเวลา
- พับหมวด **Model scores** / **Models on this machine** ได้ และจำสถานะไว้
- quantization บนการ์ดนำเสนออ่านจากชื่อไฟล์ GGUF เมื่อ profile ไม่ได้จดไว้ ·
  เครื่อง unified memory แสดงขนาดหน่วยความจำแทนช่อง VRAM ที่ว่าง

**ภาษา**

- ป้าย UI ในหมวดคะแนนกลับไปเป็นอังกฤษให้ตรงกับทั้งหน้า (Model scores, longest context,
  median of all workloads, instructions/Thai/vision/recall) · ไทยเหลือไว้ที่คำอธิบาย
  ตามกติกาเดิม · มีเทสต์กันหลุดกลับ

**คอนโซล**

- ผลคำสั่ง/ผลเทสของเครื่องย้ายไปอยู่กล่องของตัวเองใต้การ์ด แทนที่จะเขียนทับเนื้อการ์ด
  ทั้งอัน · ลบทิ้งได้ · สูงสุด 40vh แล้วเลื่อนในกล่อง · งานที่สำเร็จผลไม่ถูกล้าง
- หมวด Model scores ย้ายลงมาอยู่หลังรายชื่อเครื่อง ก่อน Weights already on disk


## 0.4.0

**ให้คะแนนโมเดลที่รันอยู่จริง — `lmds bench` + หมวด "คะแนนโมเดล" บนคอนโซล**

แรงบันดาลใจจาก [Local-Bench](https://github.com/companionintelligence/Local-Bench) แต่ทำ
คนละทาง: Local-Bench ผูกกับ Ollama และแปะคะแนน IQ จาก Artificial Analysis ซึ่งเป็นดัชนีของ
**โมเดลต้นทาง** ไม่ใช่ของ quant ที่รันอยู่จริงบนเครื่องจริง · ที่นี่ทุกตัวเลขมาจากการยิงเซิร์ฟเวอร์
ที่รันอยู่ผ่าน OpenAI API จึงเทียบข้าม engine ได้ และไม่มี "คะแนนความฉลาด" ที่เราไม่ได้วัดเอง

- ชุดงานตายตัว 6 แบบ ไล่ context 512 → 8K · วัด TTFT / decode tok/s / prefill tok/s แยกกัน
  · median ไม่ใช่ mean · ทำลาย prompt cache ทุกรอบและเตือนถ้ายังมี cache เหลือเกิน 10%
- ความสามารถ 7 ข้อวัดจากพฤติกรรมจริงที่ปลายทาง ไม่ใช่จากที่ `MODEL_PROFILE.yaml` จดไว้
  · tool calling ต้องออกในฟิลด์ `tool_calls` จริง ไม่รับการพิมพ์ JSON ลง content
  · ข้อที่ข้ามไม่ถูกนับในตัวหาร · คะแนนรวมมาพร้อมรายชื่อข้อที่ตกเสมอ
- โมเดลที่คิดนานจนงบ token หมดก่อนตอบ ได้ลองซ้ำด้วยงบสามเท่าก่อนถูกตัดสิน
- ผลเก็บเป็น JSON หนึ่งไฟล์ต่อรอบ พร้อมสเปกเครื่อง + engine build + quant + context
- `lmds bench run|list|show` · `GET /api/bench` · `POST /api/bench/{slug}/run`
- เอกสารเต็ม: [docs/BENCH.md](docs/BENCH.md)

**node ที่ rc พ่นขยะออก stdout**

`dgx-70` มี rc ที่พ่น `declare -x …` ทุกตัวแปรออก stdout ทุกครั้งที่ login shell เริ่ม · JSON ของ
`lmds agent info` อยู่ครบและถูกต้อง แต่เริ่มที่ไบต์ที่ 858 — hub บอกว่า "เวอร์ชัน LMDS อาจ
ไม่ตรงกัน" แล้วผู้ใช้ก็ไปไล่หาเวอร์ชันที่ไม่ได้ผิดอะไรเลย · banner, motd และ rc แปลก ๆ เป็น
เรื่องปกติบนเครื่องลูกค้า การยืนกรานว่า stdout ต้องเป็น JSON ล้วนคือข้อสมมติที่ภาคสนาม
ไม่เคยจริง


## 0.3.7

**เครื่องรู้ว่าตัวเองมีไว้ทำอะไร — control plane กับเครื่องรันโมเดล**

เคสจริง 2026-08-19: `lmds repair` บน hub VM (OrbStack, 192.168.139.92) เริ่มดูด weight
**15.6 GB** ลงเครื่องที่ไม่มี GPU ไม่มี docker ไม่มี llama.cpp และ RAM 12 GB — ไฟล์ที่ต่อให้
โหลดจบก็ไม่มีอะไรรันมันได้ ส่วนเครื่องเดียวกันคำสั่งนี้บน 10.2.3.100 (คุม RTX บนตัวเอง) ถูกต้อง
ทุกประการ · แนวคิด "เครื่องนี้ไม่ใช่เครื่องที่จะรันโมเดล" มีอยู่ใน docstring ของ `lmds node push`
มาตั้งแต่ต้น แต่ไม่เคยมีอยู่ในพฤติกรรมของโค้ดเลย

- โมดูลใหม่ `lmds.hardware.serving` ตรวจจาก**ของที่มีจริง** ไม่ใช่ชื่อเครื่องหรือ config:
  `llama-server` ที่รันได้ → engine `llamacpp` · docker **คู่กับ GPU** → `vllm`/`sglang`/`trtllm`
  · ไม่มีสักอย่าง = control plane
- `download` · `repair` · `start` · `restart` · `prepare-runtime` ถูกปฏิเสธบน control plane
  พร้อมบอกทางออก (`lmds node push <เครื่อง> <slug> --download`) — ครอบทั้ง CLI และปุ่มบนคอนโซล
  เพราะเช็คที่ `jobs.start()` ซึ่งเป็นทางเดียวที่หน้าเว็บสั่ง controller
- คำสั่งที่แค่ *อ่าน* ของที่มีอยู่ (`verify-files` · `status` · `doctor` · `logs` · `stop`)
  ปล่อยผ่านตามเดิม — คนที่นั่งอยู่บน hub ต้องใช้มันได้
- ทางออกเมื่อการตรวจเดาผิด: `--force` หรือ `LMDS_ROLE=serving` (และ `LMDS_ROLE=hub`
  สำหรับเครื่องที่มี GPU แต่ตั้งใจให้เป็น hub)

**คอนโซล**

- การ์ดเครื่องมีการ์ด **บทบาท** บอกตรง ๆ ว่า control plane หรือเครื่องรันโมเดล พร้อมหลักฐาน
  ที่ใช้สรุป — เดิมเห็นแค่ "GPU not found" แล้วก็ยังกด Download อยู่ดี
- บน control plane ปุ่ม **Download/Start** เปลี่ยนเป็น **ส่งไปเครื่องที่รันได้** ซึ่งเปิดแผงที่มี
  ตัวเลือกเครื่องปลายทางอยู่แล้ว · แผง Repair บอกเหตุผลแทนที่จะยื่นปุ่มที่กดแล้วโดนปฏิเสธ

**`lmds doctor`**

- ขึ้นข้อ **บทบาท** เป็นข้อแรก เพราะมันเปลี่ยนความหมายของทุกข้อที่ตามมา
- บน control plane ข้อที่แปลว่า "รันไม่ได้" (`docker` · `image` · `architecture` · `grammar`
  · `weights` · `server`) ไม่นับเป็นตัวบล็อกอีกต่อไป — เดิมสรุปว่า "พบ 1 ข้อที่ต้องแก้ก่อนถึงจะรันได้"
  แล้วชวนให้ไปติดตั้ง docker บนเครื่องที่ไม่มี GPU ให้มันใช้อยู่ดี
- คำแนะนำของ `weights`/`server` เปลี่ยนจาก `lmds repair` / `lmds start` (คำสั่งที่เครื่องนี้
  ปฏิเสธอยู่แล้ว) เป็นคำสั่ง push


## 0.3.6

**รับโมเดลที่รันอยู่ก่อน LMDS เข้าระบบได้ทุกแบบ — `lmds adopt`**

- เดิมรับได้เฉพาะ **Docker container** ส่วนเคสที่เจอบ่อยพอ ๆ กันคือ `llama-server` ที่รัน
  ตรง ๆ ใต้ systemd unit ที่ลูกค้าเขียนเอง · `lmds ps` เห็นมันอยู่แล้ว (`_orphan_native`
  อ่าน cmdline) แต่ตันตรงเดียวกันคือไม่มี controller
- `lmds adopt --port N` / `--pid N` อ่าน argv/exe/cwd จาก `/proc` แล้วเขียน controller
  ที่รันคำสั่งเดิมซ้ำได้เป๊ะ — ของที่รันอยู่ไม่ถูกแตะต้อง
- **จงใจไม่อ่าน `/proc/<pid>/environ`** — API key ของ backend อยู่ในนั้น การเขียนลง bundle
  คือทำให้ทุกคนที่อ่านไฟล์ได้เห็น secret
- บันทึก systemd unit เจ้าของไว้ เพราะ unit ที่ตั้ง `Restart=always` จะแย่ง port กลับทุกครั้ง
  ที่ LMDS stop · `start` ปฏิเสธพร้อมบอกคำสั่งที่ต้องใช้ · `status` เตือนว่าตัวที่ตอบอาจไม่ใช่
  ของ LMDS · `--take-over` สั่ง disable ให้เมื่อผู้ใช้ยืนยัน ไม่ทำเอง

**คอนโซล**

- การ์ดที่ยังไม่มี controller เคยยื่น **ปุ่ม Start ที่กดไม่ได้** ให้ดูเฉย ๆ ทั้งที่สิ่งที่ต้องทำจริง
  คือรับเข้าระบบก่อน — ซึ่งไม่มีทางรู้ถ้าไม่เคยอ่าน CLI · เปลี่ยนเป็นปุ่ม **รับเข้าระบบ**
  (`POST /api/models/{slug}/adopt`)
- ป้ายเปลี่ยนจาก `not deployed by lmds` (บอกว่าไม่ใช่ของเรา) เป็น **`ยังไม่ได้รับเข้าระบบ`**
  (บอกว่าต้องทำอะไร) · ถ้ามี unit เจ้าของ เตือนพร้อมคำสั่ง `disable` ให้ copy ไปใช้

**`lmds doctor` ตรวจ weight ของ bundle ที่รับเข้าระบบตรง path ที่ใช้จริง**

- doctor หาไฟล์ที่ `~/models/<slug>` ตามธรรมเนียมของ bundle ที่ LMDS deploy เอง ส่วน
  bundle ที่ adopt มาชี้ไป path เดิมของเจ้าของ → ขึ้น `✗ ยังไม่มีไฟล์โมเดล` ตลอดกาลทั้งที่
  เซิร์ฟเวอร์กำลังเสิร์ฟไฟล์นั้นอยู่ และ `server ● running` อยู่บรรทัดถัดไป
- แย่กว่านั้นคือคำแนะนำ `lmds repair` ซึ่ง controller ของ adopt **ไม่มีคำสั่งนั้นโดยตั้งใจ**
  — ทำตามแล้วล้มแน่นอน · `self_managed_weights()` รู้เรื่องนี้อยู่แล้วแต่ doctor ไม่ได้เรียก

## 0.3.5

**MoE กับ MTP เป็นข้อเท็จจริงจากไฟล์ ไม่ใช่สิ่งที่ LLM เดา**

- อ่านจำนวน expert ทั้งหมด/ที่เปิดต่อ token จาก `config.json` หรือ GGUF metadata แล้วแสดง
  ตั้งแต่ตอน `deploy` ยันคอนโซล (`image, MoE 128e/8a, MTP`) — *total บอกว่าต้องมีหน่วยความจำ
  เท่าไร active บอกว่าจะได้ความเร็วเท่าไร* บนเครื่องที่คอขวดคือ bandwidth สองค่านี้ต่างกันหลายเท่า
- repo ที่แถมไฟล์ MTP draft head ถูกโหลด + ต่อสาย `--spec-draft-model` กับ
  `--spec-type draft-mtp` ให้อัตโนมัติ · **วัดจริงบน DGX Spark: gemma4-26B-A4B ได้ 1.78x
  โดย output เท่าเดิม** (repo เคลม 1.35x — Spark คอขวดที่ bandwidth จึงคุ้มกว่า)
- repo ตระกูล *Native-MTP-Preserved* ที่คง MTP head ไว้ในไฟล์เป้าหมายเอง
  (`nextn_predict_layers`) ก็เปิดให้ด้วย `--spec-type draft-mtp` เฉย ๆ ไม่มี draft แยก
- กัน `mtp-*.gguf` หลุดไปเป็นตัวเลือก weight ให้ผู้ใช้เลือกรันเป็นตัวโมเดล

**เปลี่ยนชื่อโมเดลได้เหมือนย้าย port**

- `--name NAME` ตั้งชื่อที่ client ใส่ในฟิลด์ `model` · ชื่อที่ generate ตั้งไว้ถูกตรึงเป็น
  `DEFAULT_SERVED_MODEL_NAME` ที่ override ไม่ได้ แล้วโชว์คู่กันเมื่อไม่ตรง — เปลี่ยนแล้วยังรู้
  ว่าเดิมคืออะไร
- `--mmproj/--no-mmproj` และ `--mtp/--no-mtp` เปิด/ปิดฟีเจอร์โดยไม่ต้อง deploy ใหม่
- หน้า help แบ่งเป็น Identity / Network / Memory & limits / Model features

**คำสั่งรายงานสิ่งที่เกิดขึ้นจริง**

- `status`/`logs`/`network-info`/`stop` อ่าน `server.meta` — เดิม `start --port 8020`
  แล้ว `status` ตอบ `API: not responding` เพราะไปถาม port default
- `doctor` กับตัวสแกน bundle อ่าน `bundle.env` — เดิมฟ้อง port ชนที่ไม่ได้ชนจริง
  แล้วแนะ port ที่ไม่ว่างอีกตัว
- `lmds version` บอก commit ด้วย — เลขเวอร์ชันอย่างเดียวตอบไม่ได้ว่าฟลีตเท่ากันหรือยัง
- ตั้งค่าว่างเพื่อปิด `MMPROJ_FILE` / `MTP_FILE` ได้จริง (เดิมใช้ `:-` ซึ่งกลืนค่าว่าง)

**ดาวน์โหลดไม่ค้างตาย**

- `curl` ได้ `--speed-limit`/`--speed-time` — สลับเน็ตแล้ว TCP ค้างใน `recv()` ไม่มี error
  `--retry` จึงไม่เคยทำงาน process ค้างถาวรจน `stop` ไม่ได้

**`rebuild` อ่าน GGUF header ของไฟล์ที่ profile เลือกไว้**

- repo หลาย quant ไม่เลือกไฟล์ให้เองตอน inspect · เดิมตั้ง `selected_gguf` หลัง inspect
  จบไปแล้ว ทำให้ architecture / context / kv_dims / MoE หายหมด

**คอนโซล**

- ป้าย MoE/MTP พร้อม icon และโทนสีแยกจาก ok/warn/bad
- บรรทัด `model ID` พร้อม `↳ เดิม: …` เมื่อถูกตั้งชื่อใหม่
- หมวด Model features — ติ๊กเปิด/ปิด vision กับ MTP

## 0.3.1–0.3.5 — รายการที่ค้างอยู่ใต้หัวข้อ `[Unreleased]`

> **หมายเหตุบรรณาธิการ (2026-09-20)** — หัวข้อนี้เคยเป็น `## [Unreleased]` ค้างอยู่ตรงนี้ตั้งแต่ยุค 0.3.x
> ทุกข้อในนี้ **ปล่อยออกไปแล้ว** ก่อน 0.3.6 (เช็คได้: `lmds node set --site` และ
> `lmds recipes --publish` อยู่ใน CLI และในคู่มือปัจจุบัน) · มันไม่ใช่งานค้าง และตำแหน่งของมัน
> ในไฟล์ก็ถูกแล้วตามลำดับเวลา (อยู่ระหว่าง 0.3.5 กับ 0.3.0) · เปลี่ยนหัวข้อให้ตรงความจริง
> เพราะ "Unreleased" กลางไฟล์ประวัติทำให้คนอ่านคิดว่ามีของค้าง
>
> **งานที่ยังไม่ปล่อยอยู่ที่หัวข้อบนสุดของไฟล์เสมอ** ไม่ใช่ตรงนี้ ·
> แผนรอบถัดไปอยู่ที่ `docs/UPGRADE-2026-09.md`
>
> หัวข้อยุคนี้ใช้สไตล์ `## [x.y.z] — วันที่` ส่วนตั้งแต่ 0.3.5 ขึ้นไปใช้ `## x.y.z — วันที่` (ไม่มีวงเล็บเหลี่ยม)

### Added

- **แยก fleet ตามไซต์** — `Node.site` + `lmds node set --site <ไซต์>` · `lmds node list` แยก
  ตารางต่อไซต์ (เครื่องที่ยังไม่จัดกลุ่มอยู่ท้ายสุด) · หน้าเว็บมี badge บอกไซต์บนการ์ด ·
  เครื่องออกไปหลายไซต์แต่ยังอยู่ในทะเบียนเดียว หน้าจอเลยยาวจนหาไม่เจอว่าเครื่องไหนของที่ไหน
  · เป็นแค่การจัดกลุ่มเพื่อแสดงผล **ไม่แตะ cluster เลย** (stack/cluster_ip/NCCL คงเดิม) ·
  site ว่าง = ทุกเครื่องอยู่กลุ่มเดียวเหมือนก่อนมีฟิลด์นี้

- **`lmds recipes --publish <slug>`** — ทางกลับของ `--sync` · เมื่อ deploy โมเดลจนได้ค่าที่
  รันผ่าน + ทดสอบแล้ว ส่ง controller ตัวนั้นขึ้นคลังเพื่อให้เครื่องอื่น `--sync` ไปใช้ได้เลย
  ไม่ต้องเดา parser/image/mmproj ใหม่ทุกครั้ง · ส่ง **เฉพาะค่าของโมเดล** — bundle.env
  (port/context/slots ของเครื่อง) เป็นคนละไฟล์ ไม่ตามขึ้นไป และฝั่ง parse ตัด context ทิ้ง
  อยู่แล้ว โมเดลจึงไป fit ใหม่ตามเครื่องปลายทางได้ · ปลายทาง (`recipes.publish_repo` ใน
  config) ว่าง = local store ในเครื่อง (ลูกค้าใช้แบบนี้ ไม่แตะรีโปเรา) · ทีมตั้งเป็นรีโป
  candidates แล้ว push ขึ้นไป review ก่อน promote เข้า canonical · stamp measured
  capabilities ลง MODEL_FEATURES และเขียน PROFILE.yaml เก็บ provenance (validated_on,
  host, revision) ไว้ให้ตรวจย้อนได้

### Fixed

- **`rebuild` regenerate แล้วเหมือนไม่มีอะไรเปลี่ยน** สองสาเหตุ · (1) default `--output`
  เป็น `./bundles` (relative CWD) → bundle ที่อยู่คนละที่ถูกสร้างเป็นสำเนาใหม่ ส่วนตัวจริง
  ที่ start/publish อ่าน (จาก server.meta) ยังเก่า — ตอนนี้ default เขียนทับ **ที่เดิม** ·
  (2) bundle รุ่นเก่าเก็บ target ที่เลิกใช้แล้ว (`this-machine`) ทำให้ `_compute_fits` โยน error
  แล้ว rebuild ตายทั้งใบ — ตอนนี้ถอยไป auto-detect ตามฮาร์ดแวร์แทน · สองอย่างนี้คือเหตุที่
  controller บางตัว rebuild แล้วไม่ได้ตัวโหลดแบบ aria2c

- **`enable` — port ชนตอนบูต และ start ที่คืน 0 แต่ unit ล้ม** · หลายโมเดล default port
  8000 เท่ากัน · enable หลายตัวแล้ว reboot = ทุกตัวแย่ง 8000 พร้อมกัน ตัวหลังล้ม · ตอนนี้
  enable อ่าน effective port ของแต่ละ bundle แล้วปฏิเสธถ้าชนกับ unit ที่ enable ไว้แล้ว ·
  และ `--now` เช็ก `is-active` ต่อ (is-enabled = "จะถูกเรียกตอนบูต" ไม่ใช่ "เรียกแล้วขึ้น")
  ถ้า start คืน 0 แต่ unit failed → ล้มพร้อม log แทนที่จะรายงานสำเร็จ

- **download โดน CDN throttle ต่อ connection** · single curl stream โดนบีบเหลือ ~150KB/s
  ทั้งที่เครื่องมีแบนด์วิดท์เหลือ · controller ใช้ aria2c -x16 (16 connection ขนาน) ถ้ามี
  ไม่งั้นถอยไป curl · ทั้งคู่ resume ได้ และ verify-files เช็ก size ต่อทุกครั้งอยู่แล้ว

### Fixed

- **`enable` สร้าง unit ที่บูตไม่ขึ้น — และไม่มีอะไรบอกจนกว่าจะรีบูต** · user unit ถูก
  render ด้วยเทมเพลตของ **system** unit แล้วแก้แค่บรรทัด `WantedBy` ทิ้ง `User=` ค้างไว้ ·
  user manager รันเป็น user นั้นอยู่แล้วจึงไม่มีสิทธิ์สลับ user ให้ตัวเอง systemd ตายตั้งแต่
  ก่อนเรียก controller ด้วย `Failed to determine supplementary groups` → `status=216/GROUP`
  · ที่ร้ายคือมันเงียบสนิท: `is-enabled` ตอบ `enabled`, หน้าเว็บขึ้นแบดจ์ autostart,
  `loginctl` บอก `Linger=yes` — ครบทุกสัญญาณว่าใช้ได้ แล้วเครื่องบูตขึ้นมาไม่มีโมเดล ·
  เจอพร้อมกันสามเครื่อง (msi-4, spark-worker, dgx-veerasiam) 2026-08-15
  → `render_unit(..., scope=)` ประกอบ unit ตามสโคปของตัวเองตั้งแต่ต้น ไม่ใช่ render
  แบบหนึ่งแล้วไปแก้ทีหลัง · ครอบคลุม adopted container unit ด้วย

- **ประเมิน KV cache เกินจริงหลายเท่าบน arch แบบ hybrid** · `_kv_dims_from_gguf` คูณ
  KV ด้วยจำนวน layer ทั้งหมด · qwen3.5 / qwen3-next วาง full attention สลับกับ layer SSM
  ที่ state คงที่ไม่โตตาม context แล้วประกาศจังหวะไว้ที่ `full_attention_interval` แทนที่จะ
  ไล่เป็นลิสต์ต่อ layer อย่าง gemma-4 · ทางที่รองรับลิสต์อยู่แล้วจึงจับพวกนี้ไม่ได้เลย
  · เคสจริง `Qwen3.8-27B` (65 layer, interval 4) ถูกคิดเป็น 260 KiB/token → 95 GiB ที่
  context 262,144 ทั้งที่ของจริง 64 KiB/token → 49 GiB (เครื่องวัดได้ 54 GB) ผลคือ `fit`
  ปฏิเสธการรันคู่กับโมเดลอื่นที่จริง ๆ แล้วรันได้สบาย เสียเครื่องไปทั้งเครื่องโดยไม่มีใครรู้

- **`prepare-runtime` บังคับ sudo ทั้งที่ไม่จำเป็น** · `ninja` อยู่ในลิสต์ dependency ที่ต้องมี
  ทั้งที่ cmake ถอยไปใช้ Unix Makefiles ได้เอง · เครื่องที่มีของครบทุกอย่างแล้วจึงยังถูกส่งไป
  `sudo apt-get` เพื่อลง generator ที่ไม่ได้ใช้ แล้วตายทันทีบนเครื่องที่ sudo ขอรหัส
  (ค่าปกติของ Ubuntu และเป็นกรณีเดียวกับที่ hub เรียกผ่าน SSH ที่ไม่มี tty)
  → ตัด ninja ออกจากลิสต์ · เช็ค `sudo -n` ก่อน แล้วบอกคำสั่งที่ต้องรันเองแทนที่จะปล่อยให้
  sudo ตายพร้อม `a terminal is required` ที่ไม่ได้บอกว่าต้องทำอะไรต่อ

- **หา CUDA toolkit ไม่เจอทั้งที่ลงไว้ครบ** · DGX OS วาง CUDA ไว้ที่ `/usr/local/cuda`
  แต่ไม่ได้ใส่ใน PATH ของ shell ที่ไม่ใช่ login (เช่นที่ hub เรียกผ่าน SSH) · `command -v nvcc`
  จึงไม่เจอ เราเตือนว่า "ไม่พบ CUDA" แล้วปล่อยไป build ล้มอีกทีตอน cmake
  → `find_cuda_toolkit` มองหาใน `/usr/local/cuda*/bin` แล้วเติมเข้า PATH ให้เอง

- **`test-tools` ผ่านทั้งที่ tool calling ใช้งานจริงไม่ได้** · เทสยิงด้วย
  `tool_choice: "required"` ซึ่ง engine บังคับรูปแบบผลลัพธ์ด้วย guided decoding ผลจึงเป็น JSON
  ที่ parser อ่านออกเสมอ **ไม่ว่า `--tool-parser` จะตรงกับโมเดลหรือไม่** · แต่ Claude Code,
  Hermes, OpenClaw และ agent ทุกตัวส่ง `auto` ซึ่งโมเดลจะเขียนตามรูปแบบของมันเอง
  · เคสจริง `Nemotron-3-Super-120B-A12B-NVFP4` เขียน `<function=…>` แบบ Qwen ใส่ parser
  `hermes` ที่รอ JSON → ไม่มี `tool_calls` เลย หลุดมาเป็นข้อความธรรมดา ขณะที่ `test-tools`
  ขึ้น PASS · เทสที่ผ่านทั้งที่ของจริงพัง แย่กว่าไม่มีเทส เพราะมันคือเหตุผลให้เลิกสงสัย
  → ค่าตั้งต้นเป็น `both` (auto ก่อน), **auto ไม่ผ่าน = คำสั่งไม่ผ่าน**, และพิมพ์สิ่งที่โมเดล
  เขียนออกมาจริงพร้อมเดา parser ที่ตรงกับรูปแบบนั้นให้

- **`test-reasoning` เตือนผิดบน vLLM รุ่นใหม่** · อ่านแค่ `reasoning_content` ทั้งที่บางรุ่น
  ใช้ชื่อ `reasoning` → ขึ้น WARN ทั้งที่ parser ทำงานอยู่ แล้วส่งคนไปแก้ของที่ถูกแล้ว ·
  ตอนนี้อ่านทั้งสองชื่อ และแยก WARN สองแบบออกจากกัน: "โมเดลพ่น `<think>` ออกมาดิบ ๆ"
  (parser ผิดจริง) กับ "ไม่มีร่องรอยความคิดเลย" (โมเดลไม่ได้คิดในรอบนั้น ซึ่งมักไม่ใช่ปัญหา)

### Added

- **`parsers`** — ถามชื่อ `--tool-parser` / `--reasoning-parser` ที่ engine รองรับจริงจาก
  registry ของมันเอง · เดิมเอกสารแนะให้ `ls` โฟลเดอร์ `vllm/tool_parsers/` แล้วอ่านชื่อไฟล์
  ซึ่งผิดสองชั้น: **ชื่อไฟล์ไม่ตรงกับชื่อที่ลงทะเบียน** (`qwen3xml.py` → `qwen3_xml`) และชื่อจริง
  อยู่ใน lazy registry ที่ยังไม่ถูก import จนกว่าจะมีคนเรียก · เสียเวลาไปหนึ่งรอบโหลด weight
  เพราะเดาชื่อจากไฟล์

- **`docs/USAGE.md` §8.5 — บันทึกจากของจริงของ Nemotron-3-Super-120B-A12B-NVFP4**
  flag ที่ใช้แล้วผ่าน, KV cache 1,297,920 tokens, concurrency 25.41x ที่ 262k, และสามจุดที่
  การ์ดของ NVIDIA เขียนต่างจากที่ image รุ่นใหม่ต้องใช้ (`super_v3` เป็นของ vllm 0.20.0 เท่านั้น,
  `qwen3_coder` กับ `qwen3_xml` เป็นคลาสเดียวกัน, ไม่ต้อง `--trust-remote-code`)


- **บันไดของ context ตันที่ 262,144 จนกลายเป็นเพดานเสียเอง** · `CONTEXT_STEPS` มีขั้นสูงสุดที่
  262,144 ทั้งที่ตัวคำนวณบอกว่าหน่วยความจำรับได้มากกว่านั้น · เคสจริง Kimi-K3 (native 1,048,576)
  บน 2 เครื่อง มีที่พอถึง **735,631 tokens** แต่ถูกเสนอที่ 262,144 — เสียไป 2.8 เท่า ·
  และตารางในหน้าเว็บก็จบที่ขั้นนั้น ทั้งที่ผู้ใช้กรอก 524,288 แล้วระบบตอบว่าใส่ได้ อ่านแล้วขัดกันเอง
  · เป็นความผิดพลาดแบบเดียวกับ `DEFAULT_CONTEXT_CAP` ที่เคยถอดออกไปแล้ว แค่ไม่มีชื่อว่า cap

- **KV cache ของ hybrid Mamba ถูกประเมินเกินจริงสิบเอ็ดเท่า** · NemotronH (และ Jamba/Zamba
  ที่ใช้ท่าเดียวกัน) มี layer ส่วนใหญ่เป็น Mamba ซึ่ง state คงที่ ไม่โตตาม context ·
  เคสจริง `NVIDIA-Nemotron-3-Super-120B-A12B` มี 88 layers แต่ `hybrid_override_pattern`
  บอกว่าเป็น attention แค่ **8 ตัว** — คิด 88 KiB/token ทั้งที่ของจริง 8 KiB/token
  · ผลคือรายงานว่ารับได้ 1.8 คนที่ context 262,144 ทั้งที่ของจริง **19.4 คน**
  · pattern ที่อ่านไม่ออก (ไม่มี `*`) ตกไปทางเดิม — ประเมินเกินยังดีกว่าประเมินเป็นศูนย์แล้ว OOM

- **KV cache ของโมเดล MLA ถูกประเมินเกินจริงหลายสิบเท่า** · DeepSeek-V2/V3 และ Kimi K2/K3
  บีบ K กับ V ให้เหลือ latent ก้อนเดียวต่อ layer (`kv_lora_rank + qk_rope_head_dim`)
  แต่ตัวอ่าน config ใช้สูตร GQA ปกติ (`2 × kv_heads × head_dim`) กับทุกตระกูล ·
  เคสจริง `Kimi-K3-active-slice-32experts` ถูกคิดเป็น **2,581 KiB/token** ทั้งที่ของจริง
  **105 KiB/token** — เกินจริง 24.7 เท่า แล้วไปตัด context เหลือ 16,384 ทั้งที่รับได้ 262,144
  · รูปทรงของ KV ตอนนี้ตัดสินที่ `KvDims.elements_per_token` ที่เดียว

### Added

- **SGLang เป็นรันไทม์ทางเลือก (เครื่องเดียว)** · `lmds deploy <repo> --engine sglang`
  · safetensors เสิร์ฟได้ทั้ง vLLM และ SGLang การเดาจากชนิดไฟล์จึงเป็นค่าตั้งต้น ไม่ใช่คำตัดสิน
  · จำเป็นเพราะ checkpoint NVFP4 บางตระกูล calibrate ด้วย w1/w3 scale ซึ่งรันถูกต้องเฉพาะ
  บน SGLang — ไม่มีก็ต้องยกทั้งตระกูลออกจากระบบ
  · ธงทุกตัวยืนยันจาก `sglang serve --help` ใน `scitrera/dgx-spark-sglang-mm:v0` ที่รัน
  บนเครื่องจริง ไม่ได้อ่านจากเอกสาร
  · **ชื่อ knob ไม่เปลี่ยน** (`MAX_MODEL_LEN` / `GPU_MEMORY_UTILIZATION` / `MAX_NUM_SEQS`)
  แม้ SGLang จะเรียกธงคนละชื่อ — การแปลงเกิดที่จุดเดียวตอนประกอบคำสั่ง เพราะชื่อพวกนี้คือ
  สัญญาที่ `lmds set`, `bundle.env` และหน้าเว็บใช้ร่วมกันทุก engine
  · GGUF ยังบังคับ llama.cpp เสมอ ต่อให้สั่ง `--engine sglang`

- **`lmds inspect --context <ค่า>` — ถามได้ว่าค่าที่จะตั้งนั้นควรไหม** · เดิมระบบตอบได้แค่
  "context สูงสุดเท่าไร" ซึ่งตามนิยามคือค่าที่คนเดียวกิน KV pool หมดพอดี อ่านแล้วเข้าใจว่า
  ใช้งานได้ตามปกติ · ตอนนี้มีตาราง context × จำนวนคนพร้อมกัน และคำแนะนำเป็นรหัส
  (`single-user`, `thin-margin`, `fp8-would-help`, `over-native`, …) ที่ CLI หน้าเว็บ
  และผู้ช่วย LLM เรียบเรียงเป็นภาษาของตัวเอง · `--kv-dtype fp8` คิดทั้งตารางที่ fp8
- **ผู้ช่วยในหน้าเว็บรู้กติกาเรื่อง context/KV/concurrency** พร้อมคำอธิบายรหัสที่ดึงมาจาก
  ต้นทางเดียวกับตัวคำนวณ (`ADVICE_LEGEND`) — และถูกสั่งห้ามคิดเลขเอง ให้ชี้มาที่
  `lmds inspect --context` แทน เพราะเลขที่ LLM คูณเองผิดแบบดูน่าเชื่อ

- **เตือนเมื่อลิงก์ระหว่างเครื่องขึ้นต่ำกว่าที่การ์ดทำได้** · `/sys/class/net/*/speed` รายงาน
  ความเร็วที่ negotiate ได้ ไม่ใช่ความสามารถของการ์ด พอร์ต 200G ที่ต่อผ่าน switch แล้ว
  auto-negotiate ลงมาเหลือ 50G จึงผ่านเกณฑ์ 25G ไปเงียบ ๆ · NVIDIA ตรวจรับลิงก์ระหว่าง
  DGX Spark ที่ ≥184 Gbit/s `lmds node cluster` และหน้าเว็บจะบอกเมื่อต่ำกว่านั้น —
  เตือนอย่างเดียว ไม่ตัดเครื่องออกจากกลุ่มเพราะยังใช้ได้จริง
- **ปุ่มปรับขนาดตัวอักษรบนหน้าเว็บ (S / M / L / XL)** · ค่าตั้งต้นใหญ่กว่าเดิมหนึ่งขั้น
  เบราว์เซอร์จำระดับที่เลือกไว้ · หน้างานหลายที่รายงานตรงกันว่าของเดิมเล็กไป และ
  "เล็กไป" ของแต่ละที่ไม่เท่ากัน
- **`docs/NVIDIA-CLUSTER-SOURCES.md`** — เอกสารคลัสเตอร์ของ NVIDIA อะไรยืนยันของเรา
  อะไรเติมของใหม่ รวมรุ่น switch/สายที่รับรอง และเพดานจำนวนเครื่อง (ต่อตรง ≤3 · ผ่าน switch ≤4)

### Changed

- **ไอคอนทั้งหน้าเว็บเป็น SVG ในไฟล์เดียวกัน** แทนตัวอักษรสัญลักษณ์ (`▦ ⌂ ◱ ✓ ⚙ ⇄`)
  ซึ่งได้หน้าตาตามฟอนต์ของเครื่องที่เปิด บางเครื่องเห็นกล่องว่าง · หัวข้อหลักได้ไอคอนในกรอบสี
  ปุ่มที่ซ้ำทุกแถว (Download / Tests / Manage / Doctor / Logs) ได้ไอคอนกำกับ

### Fixed

- **ปุ่มของหัวข้อ "Other machines" เคยขึ้นก่อนชื่อหัวข้อ** · `.sec button { order: 3 }` มีผล
  เฉพาะตอนปุ่มเป็นลูกโดยตรงของหัวข้อ แต่หัวข้อนั้นห่อปุ่มไว้ใน `<span>` ปุ่มจึงไม่ได้ order
  อะไรเลย · ตอนนี้ทุกหัวข้อใช้ `.sec-act` เหมือนกัน ไม่ต้องเดาจากรูปทรงของ DOM

## [0.3.0] — 2026-08-13

รุ่นนี้มาจากการไล่รันของจริงบนฟลีตทั้งชุด แล้วพบว่าบั๊กที่เจ็บที่สุดเป็นรูปแบบเดียวกันหมด:
**ระบบมีค่าที่ถูกต้องอยู่แล้ว แต่ค่านั้นไม่เดินทางไปถึงปลายทาง และไม่มีอะไรตรวจผลลัพธ์** จึงพัง
เงียบโดยไม่มี error ให้เห็น — tool parser, chat template, context, สถาปัตยกรรม, ตัวตนของ image
เป็นเรื่องเดียวกันคนละจุด สรุปทั้งหมดพร้อมวิธีตรวจอยู่ที่ [docs/PREFLIGHT.md](docs/PREFLIGHT.md)


### Added

- **`docs/PREFLIGHT.md` — สิ่งที่ระบบตรวจให้ก่อน deploy และทำไม** · ทุกหัวข้อมาจากของที่พังจริง
  บนเครื่องจริง เขียนเป็น อาการ → ต้นเหตุ → สิ่งที่จับมันได้ตอนนี้ · รวมคลาสเดียวที่ preflight
  จับไม่ได้ (container ไม่มี uid ที่ `--user` ส่งไป) ซึ่งบอกไว้ตรง ๆ ไม่ปล่อยให้ดูเหมือนมองข้าม

- **ตรวจสถาปัตยกรรมก่อน deploy สำหรับ llama.cpp** — เช็คเดิมขึ้นต้นด้วย
  `if server.mode == "native": return []` ซึ่ง llama.cpp บน DGX Spark รัน native เป็นปกติ
  เช็คที่มีไว้จับ "โมเดลใหม่กว่ารันไทม์" จึงไม่เคยทำงานกับ engine ที่ต้องการมันที่สุด
  · อ่าน `general.architecture` จากหัวไฟล์ GGUF ในเครื่อง (ผ่าน parser ตัวเดียวกับ inspector
  แบบ stream เพราะ metadata มี vocab อยู่ด้วย) แล้วหาชื่อนั้นใน `libllama.so` ของ build ที่
  โมเดลตัวนั้น pin ไว้
  · เคสจริง: Muse-Glimmer-30B ใช้ `muse-glimmer` ซึ่ง llama.cpp บน spark-head (ตามหลัง
  upstream 296 commit) ไม่รู้จัก — ถ้าไม่ตรวจ อาการแรกคือ start ไม่ขึ้นหลังโหลดไปแล้ว 30 GB

- **รันไทม์ผูกกับโมเดล ไม่ใช่ผูกกับเครื่อง (`RuntimeChoice.native_dir`)** — bundle ฝั่ง vLLM pin
  image ด้วย digest มานานแล้ว แต่ llama.cpp native ชี้ `~/src/llama.cpp` ร่วมกันหมด โมเดลที่
  ต้องการ llama.cpp ใหม่กว่าจึงต้องอัปเกรดตัวที่โมเดลอื่นทั้งเครื่องพึ่งพาอยู่
  · ไม่ pin = ใช้ของกลางตามเดิม (รุ่นเดียวกันใช้ร่วมกันได้ ไม่ต้อง build ซ้ำ)

- **เทสที่ *รัน* controller จริง ไม่ใช่แค่ `bash -n`** — สคริปต์ที่ generate ออกมามี `$4` ที่ไม่ได้
  quote (ตั้งใจให้เป็น field ของ awk แต่ escape หลุด) bash มองเป็น positional parameter แล้ว
  `set -u` ก็ตายตอนผู้ใช้กด start · **syntax ถูกต้องทุกประการ `bash -n` จึงผ่านฉลุย**
  · ตอนนี้ดึงฟังก์ชันออกมารันจริงใต้ `set -euo pipefail` ทั้ง port ว่างและ port ที่มีคนถืออยู่


- **ปุ่ม "อัปเดต" บนแถบหัว — อัปเดต hub แล้วไล่ทุก node ให้จบในกดเดียว** · เดิมหน้าเว็บ
  อัปเดตได้เฉพาะ node ส่วนตัว hub ขึ้นได้แค่ป้าย "มีอัปเดต" พร้อมคำสั่งให้ไปเปิด terminal เอง
  ผลคือลำดับกลับหัว: **hub ค้างที่ commit เก่า → node ทุกเครื่องจึง "ตรงกับ hub" และไม่มีปุ่ม
  update ขึ้น → พอกด update ให้ node สักเครื่อง มันดึงของล่าสุดจาก GitHub แล้วล้ำหน้า hub**
  ทั้งฟลีตจึงไม่เคยอยู่ที่ commit เดียวกัน และคำสั่งที่กดไปทำงานคนละรุ่นกับที่ตั้งใจ
  · `POST /api/update` — `git pull --ff-only` + `install.sh` + restart บริการ (สตรีม log
  เหมือนงานอื่น) แล้วหน้าเว็บรอเซิร์ฟเวอร์กลับมาเองและอัปเดต node ต่อทีละเครื่องพร้อมสถานะ
  · **ไม่ merge ไม่ reset**: เครื่องที่มีไฟล์แก้ค้างจะถูกปฏิเสธพร้อมรายชื่อไฟล์ ไม่กลืนงานที่ยัง
  ไม่ได้ commit ของใครเงียบ ๆ · ดึงจาก remote ที่ repo ตั้งไว้เท่านั้น ไม่รับ URL จาก request
  · restart ถูกยิงแบบหลุดจาก process ของเว็บ (`setsid`) ไม่งั้น systemd ฆ่าตัวที่สั่ง restart
  ไปพร้อมกับตัวเองก่อนคำสั่งได้ทำงาน
  · ปุ่ม `update` ของแต่ละ node ขึ้น**เสมอ**แล้ว ไม่ใช่เฉพาะตอนที่เทียบ commit ได้ว่าตามหลัง
  (hub ที่ไม่ใช่ git checkout หรือ node ที่ยังตอบ commit ไม่ได้ ก็ต้องกดอัปเดตได้อยู่ดี)


- **ตั้งชื่อ model ID เองได้ (`SERVED_MODEL_NAME`)** — ชื่อที่ API เสิร์ฟออกไปคือชื่อที่ client
  ใส่ในฟิลด์ `model` ของ request · ลูกค้าที่ย้ายมาจากระบบเดิมต้องใช้ชื่อเดิมเป๊ะ (เช่น
  `vllm-msi-03/aeon-ultimate`) ไม่งั้น client ทุกตัวต้องแก้ตาม — เดิมชื่อถูก hardcode ไว้ใน
  สคริปต์ เปลี่ยนไม่ได้เลยนอกจาก deploy ใหม่
  · ช่อง **model ID** ในเมนู ⋯ ของเครื่องอื่น และในแท็บจัดการของเครื่องนี้ (ว่าง = ใช้ชื่อที่
  bundle กำหนด) · ทั้งสาม template รับค่าผ่าน env เหมือน knob อื่น ๆ
  · ตรวจแค่ที่จำเป็น: ไม่ว่าง ไม่เกิน 200 ตัว ไม่มีช่องว่าง/ตัวควบคุม — ยอมให้มี `/` ข้างใน
  เพราะชื่อจริงบน gateway เป็นแบบนั้น บังคับรูปแบบแคบกว่านี้จะใช้กับของจริงไม่ได้

- **ชิปเตือน "สิทธิ์แคช ต้องแก้" บนการ์ดเครื่อง** — ปุ่ม "แก้สิทธิ์" มีมาก่อนแล้ว แต่ไม่มีอะไร
  บอกว่าเมื่อไหร่ต้องกด · `lmds agent info` ตรวจเจ้าของแคชโมเดล (ถึงชั้นลูกของ `models--X`
  เพราะเคสที่เจอบ่อยคือ `refs/` `.no_exist/` `.locks/` ข้างในเป็นของ root ทั้งที่โฟลเดอร์
  ข้างนอกไม่ใช่) แล้วส่งขึ้นมาเป็น `host.cache`

- **บอกได้แล้วว่าเครื่องไหนรันโค้ดเก่า + กด update ได้จากหน้าเว็บ** — เลข version ไม่ขยับ
  ทุกคอมมิต (0.2.0 มาหลายสิบคอมมิต) จึงไม่มีทางรู้เลยว่า node ไหนตามหลัง · **สำคัญมาก
  เพราะสถานะทุกอย่างของโมเดล (downloaded, commands, features) คำนวณด้วยโค้ดของ node
  เอง ไม่ใช่ของ hub** — แก้บั๊กที่ hub แล้วเข้าใจว่าทั้งฟลีตได้ของใหม่คือเข้าใจผิด (เจอจริง:
  แก้เคส adopted บน hub แล้ว msi-6 ยังขึ้น "not downloaded" เหมือนเดิมเพราะยังรัน
  โค้ดของเดือนก่อน)
  · `lmds agent info` รายงาน `lmds_commit` ของซอร์สที่ import อยู่จริง
  · การ์ดของ node ขึ้น commit และป้าย **"โค้ดเก่า"** พร้อมปุ่ม **update** เมื่อไม่ตรงกับ hub
  (ใช้ทางติดตั้งเดิมที่สตรีม log อยู่แล้ว ไม่แตะโมเดลที่รันอยู่)
  · `GET /api/version` คืน commit ด้วย · `?check_repo=true` ถาม GitHub (`git ls-remote`)
  ว่ามีของใหม่กว่าที่ hub ถืออยู่ไหม แล้วขึ้นป้าย **"มีอัปเดต"** ข้างเวอร์ชันบนแถบหัว

- **ช่องกรอก HF token ในกล่อง Deploy (ไม่บังคับ)** — ลูกค้าที่มี token ของตัวเองกรอกได้
  ตั้งแต่แรก ไม่ต้องรอให้รุ่น gated ตอบ 401 ก่อนถึงจะมีช่องให้กรอก · ติ๊ก "เก็บไว้ที่ hub"
  เพื่อบันทึกลง keyring (ไม่มีก็ไฟล์สิทธิ์ 0600) แล้วใช้กับรุ่น gated ครั้งต่อไปเอง ·
  ไม่ติ๊ก = ใช้เฉพาะรอบนั้น ไม่ถูกเก็บที่ไหน · `POST /api/secrets/hf` ไม่เคยตอบค่า token
  กลับออกไปและไม่เขียนลง bundle
  > แหล่งโมเดลที่รองรับตอนนี้มีแค่ Hugging Face (Ollama/NGC อยู่ roadmap เฟส 2) token
  > จึงมีช่องเดียว — เพิ่มแหล่งอื่นเมื่อไหร่ค่อยเพิ่มช่องของแหล่งนั้น

- **ปุ่ม "แก้สิทธิ์" ต่อเครื่อง** — คืนเจ้าของแคชโมเดล (`~/.cache/huggingface`,
  `~/.cache/flashinfer`) ให้เป็นของ user ด้วย `chown -R` ผ่านทางเดียวกับปุ่ม `setup`
  (ถามรหัส sudo ครั้งเดียว ส่งทาง stdin ไม่เก็บ ไม่อยู่ใน argv) · `POST
  /api/nodes/{name}/fix-permissions` · แตะเฉพาะแคชใน home ของ user เท่านั้น


- **ดึงสูตรจากรีโป controller ของทีมได้ (`lmds recipes --sync`)** — ต้นทางเดียวคือรีโป
  (ค่าเริ่มต้น `neronain/dgx-spark-all-controllers`) แก้ที่นั่นแล้ว push จากนั้น sync ที่ hub
  · อ่าน **ส่วนหัวของสคริปต์** (`MODEL_ID`/`HF_REPO`, `VLLM_IMAGE`, `MODEL_FEATURES`,
  `MAX_NUM_SEQS`, `KV_CACHE_DTYPE` …) — **ไม่รัน controller** บน hub
  · สูตรจากรีโปชนะสูตรที่ฝังมากับ LMDS เมื่อเป็นรุ่นเดียวกัน · ไฟล์ที่อ่านไม่ได้ถูกรายงานพร้อม
  เหตุผล ไม่หายเงียบ · รุ่นที่มีทั้ง single/stacked ใช้ตัว single (LMDS เลือก topology เอง)
  · หน้าเว็บ: ปุ่ม **ดึงจาก GitHub** ในแผง Proven recipes + บรรทัดบอก repo/commit/เวลาที่ดึง
  · endpoint ใหม่ `POST /api/recipes/sync` · ครั้งแรกดึงมาได้ 19 สูตรจาก 21 controller
- **เลือกสูตรได้ตั้งแต่ในกล่อง Deploy** — เดิมมีแค่ช่องพิมพ์ลิงก์ HF เปล่า ๆ ทั้งที่คนไม่มี LLM
  คือกลุ่มที่ต้องพึ่งสูตรมากที่สุด และสูตรถูกซ่อนอยู่ในแผงล่างสุดที่ต้องกด Show ก่อน
  · ชิปเลือกรุ่น กดแล้วเติมชื่อโมเดล + ติ๊ก *Skip the LLM* + บอก engine/image/ทดสอบบนอะไร
  · **ยังไม่ได้ตั้ง LLM = กางรายการให้เอง** ไม่ต้องกดหา
  · แผนที่ได้ขึ้นแถบเขียว "ใช้สูตรที่รันผ่านจริง: …" แทนที่จะเติมค่าเงียบ ๆ (`recipe` ใน
  payload ของ `/api/deploy/analyze`)
  · `lmds recipes` แสดงคำสั่งพร้อมใช้ต่อ (`lmds deploy <รุ่น> --no-llm`) และที่มาของชุดสูตร

- **เลือกธีมเองได้ (สว่าง / มืด / ตามเครื่อง)** — ปุ่มบนแถบหัว วนสามโหมด จำไว้ในเบราว์เซอร์
  (`localStorage`) · เดิมหน้าเว็บดูค่า `prefers-color-scheme` อย่างเดียว เครื่องที่ตั้ง OS เป็น
  โหมดมืดจึงถูกบังคับให้ใช้หน้าจอมืดตลอด เลือกสว่างไม่ได้เลย
  · **ค่าเริ่มต้นคือธีมสว่าง** — โทนเดียวกับที่ออกแบบไว้แต่แรก (พื้นเทาอ่อน การ์ดขาว เน้นสีน้ำเงิน)
  · ชุดสีมืดย้ายมาอยู่ที่ `:root[data-theme="dark"]` ที่เดียว (เดิมอยู่ใน media query) —
  สคริปต์เล็ก ๆ ใน `<head>` ตัดสินธีมก่อนวาดหน้า จึงไม่เห็นหน้าขาววาบก่อนเปลี่ยนเป็นมืด
  · โหมด "ตามเครื่อง" ยังเปลี่ยนตาม OS ทันทีแม้เปิดหน้าค้างไว้

- **ลากจัดลำดับการ์ดเครื่องเองได้** — จับที่ `⠿` บนหัวการ์ดแล้วลากขึ้นลง (ที่จับแยกต่างหาก
  เพราะในหัวการ์ดมีปุ่มและช่องกรอก cluster IP อยู่) · ใช้ pointer events จึงลากด้วยนิ้วบน
  แท็บเล็ตได้ ไม่ใช่ HTML5 drag-and-drop ที่จอสัมผัสใช้ไม่ได้
  · ลำดับเก็บที่ **hub** (`config.yaml` → `ui.node_order`) ไม่ใช่ในเบราว์เซอร์ — เปิดจากเครื่องไหน
  ก็เห็นลำดับเดียวกัน และ `lmds node list` / `lmds node cluster` เรียงตามลำดับเดียวกัน
  · endpoint ใหม่ `PUT /api/nodes/order` (เก็บเฉพาะชื่อที่มีในทะเบียนจริง เครื่องใหม่ต่อท้ายเอง)
  · **การจัดกลุ่ม stacked ยังทำงานเหมือนเดิม** — กลุ่มไปรวมกันที่ตำแหน่งของสมาชิกตัวแรก
  ตามลำดับที่ลาก และลากสลับลำดับภายในกลุ่มได้ ซึ่งมีผลถึงเครื่องที่ถูกเสนอเป็น **head**
  ตอน `lmds node cluster --write`
  · รีเฟรชอัตโนมัติทุก 5 วิ ไม่จัดลำดับทับระหว่างลาก

- **สั่ง "ไม่เอาเครื่องนี้เข้ากลุ่ม stacked" ได้** — กลุ่มเป็นสิ่งที่ระบบ *เสนอ* จากฮาร์ดแวร์ที่ตรงกัน
  ไม่ใช่สิ่งที่ประกาศไว้ เครื่องที่ตั้งใจให้รันงานของตัวเองจึงเคยถูกดูดเข้าคลัสเตอร์เองโดยไม่มีทางห้าม
  · node: `lmds node set <ชื่อ> --no-stack` (เก็บใน `Node.stack` ของทะเบียน)
  · hub เอง: `lmds node cluster --no-self-stack` (เก็บใน `config.yaml` → `cluster.stack_self`
  เพราะ hub ไม่มีแถวในทะเบียน)
  · หน้าเว็บ: ปุ่ม **ไม่เอาเข้ากลุ่ม / เอาเข้ากลุ่ม** ในแถบ cluster ของแต่ละเครื่อง + แถวของ hub
  เองเหนือลิสต์เครื่อง (ต้องอยู่นอกกลุ่ม ไม่งั้นพอปิดแล้วกลุ่มหาย = กดเปิดคืนไม่ได้)
  · `PATCH /api/nodes/{name}` รับฟิลด์ `stack` · เพิ่ม `PATCH /api/cluster/self`
  · ไม่มีค่า = เข้ากลุ่มได้ตามเดิม (ทะเบียนเก่าและ `stack: null` ไม่กลายเป็นปิดทั้งฟลีต)

### Changed

- **แนะนำ context เท่าที่เครื่องรับไหวจริง ไม่ตัดด้วยเลขที่ตั้งเอาเอง** — `DEFAULT_CONTEXT_CAP`
  = 65,536 คร่อมทุก recommendation ไม่ว่าหน่วยความจำจะเหลือแค่ไหน · โค้ดเดิมถึงกับเขียน note
  เตือนตัวเองว่า "รองรับได้ถึง 262,144" แล้วก็ยังส่ง 65,536 ให้อยู่ดี ซึ่งเป็นสัญญาณว่าค่า
  default ผิด ไม่ใช่ว่า note ยังไม่ดีพอ
  · ค่าที่แนะนำคือ `safe` ตรง ๆ = `min(หน่วยความจำที่เหลือ, native context)` ที่หารด้วย
  concurrency มาแล้ว จึงเป็นค่าที่ทั้งเครื่องและโมเดลรับไหวโดยนิยาม

- **llama.cpp เสิร์ฟ 1 slot เป็นค่าเริ่มต้น** — `--ctx-size` เป็น *pool* ที่ถูกหารเท่า ๆ กันให้ทุก
  slot ส่วน fit คำนวณที่ `concurrency=1` ค่าที่ได้จึงเป็นของ slot เดียวอยู่แล้ว พอ `max_num_seqs`
  default เป็น 4 ก็ถูกหารซ้ำอีกรอบ
  · เคสจริง: Muse-Glimmer แผน/README/banner บอก 131,072 แต่ `/props` รายงาน **32,768**
  · vLLM ไม่แตะ เพราะแชร์ KV แบบ dynamic จึงไม่เคยมีปัญหานี้
  · ตั้ง `PARALLEL_SEQS` เองได้ แล้วแผนจะเตือนว่าแต่ละ request จะเหลือเท่าไร

- **อ่าน KV dims ของโมเดล sliding-window ได้แล้ว** — gemma-4 เขียน `head_count_kv` เป็นลิสต์
  ต่อ layer · parser เช็ค `isinstance(int)` แล้วคืน `None` → analyser เข้าสาขา "ไม่รู้มิติ KV" ที่ตั้ง
  context ไว้แค่ 16,384 · ตอนนี้นับเฉพาะ layer full-attention (ที่ KV โตตาม context จริง) ได้
  81,920 B/token ตรงกับ 18.9 GiB ที่เครื่องจองเพิ่มจริงตอนขึ้นจาก 16,384 → 262,144

- **เลือก mmproj ตามตระกูลของ weight ไม่ใช่ตามขนาด** — กติกา "เล็กสุด" ถูกเมื่อ repo มี projector
  ตัวเดียวหลายระดับ quant แต่บาง repo ใส่ projector ของ *โมเดลคนละตัว* ไว้ด้วยกัน
  · เคสจริง: `mmproj-kquant.gguf` เล็กที่สุดแต่คู่กับ `dflash-kquant` ไม่ใช่ weight ที่เลือกไว้ —
  มันจะโหลดขึ้นได้และ vision จะผิดแบบเงียบ ๆ

- **ไม่ start ทับ port ที่คนอื่นถืออยู่** — `wait_health` ยิง `/health` ที่ port ของตัวเอง แล้วโมเดล
  ที่ยึด port อยู่ตอบ 200 ให้ → รายงานว่า start สำเร็จทั้งที่ตัวเองไม่ได้ bind เลย
  · ระบบ **ไม่เลือก port ให้** (เครื่องเดียวรัน llama.cpp หลายตัวได้ ผู้ใช้เป็นคนกำหนด) แต่ปฏิเสธ
  การ start ทับ พร้อมบอกว่าใครถืออยู่

### Fixed

- **นับ reasoning ที่ vLLM แยกออกมาได้ทั้งสองชื่อ** — build ใหม่คืน `reasoning` build เก่าคืน
  `reasoning_content` · ดูแค่ชื่อเดียวแปลว่า `--reasoning-parser` ที่ทำงานอยู่ถูกรายงานว่าไม่มี


- **container ที่รันเป็น root ทำให้แคชของ user พังทีละนิด** — `start` เดิม mount แคชเข้า
  container ที่เป็น root ทุกไฟล์ที่มันเขียน (tokenizer, `.locks`, ไฟล์ที่ขาดแล้วดึงเพิ่ม) จึง
  กลายเป็นของ root ในแคชของ user · **บน msi-5 ลามจนทั้ง `~/.cache/huggingface/hub`
  (73 GB) เป็นของ root และ user เขียนไม่ได้** — โมเดลตัวถัดไป download ไม่ลง, `remove`
  ลบไม่ออก, `sync-worker` ตายด้วย rsync exit 23 · ตอนนี้ `start` รันในฐานะ user เดียวกับ
  ที่สั่ง (ทางเดิน `download` ทำแบบนี้อยู่ก่อนแล้ว) · image ที่ต้องการ root จริง ๆ ข้ามได้ด้วย
  `LMDS_RUN_AS_ROOT=1`

- **weight ที่ผู้ใช้โหลดเองถูกมองว่า "ยังไม่ได้ download"** — HF cache มีสองเลย์เอาต์
  (`$HF_HOME/hub/models--X` ปัจจุบัน กับ `$HF_HOME/models--X` เก่า) ซึ่งเลย์เอาต์เก่าคือที่ที่
  weight ที่โหลดเองมักไปอยู่ · single-vllm รู้จักแค่แบบแรก จึงขึ้นว่ายังไม่ได้โหลดทั้งที่ไฟล์ครบ
  แล้ว `download`/`repair` ก็โหลดซ้ำลง `hub/` อีกหลายสิบ GB (แบบ stacked รองรับสอง
  เลย์เอาต์อยู่ก่อนแล้ว) · แก้ทั้ง `snapshot_dir()`, `HF_HUB_CACHE` ฝั่ง container และ
  `weights_path()` ที่ `remove` ใช้หา weight

- **กด repair บน bundle ที่ผู้ใช้ดูแล weight เองแล้วไม่มีอะไรเกิดขึ้น** — `repair` คือ
  `download` + `verify-files` ซึ่ง bundle จาก `lmds adopt` ไม่มีทั้งคู่ · เดิมสั่งไปแล้วได้ usage
  ของ bash กลับมา อ่านไม่รู้เรื่องและทำให้เข้าใจว่า repair พัง · ตอนนี้บอกตรง ๆ ว่าทำไมถึงไม่ใช่
  เรื่องของ bundle แบบนี้ พร้อมทางที่ใช้ได้จริง (`lmds start` เพื่อดูสาเหตุ หรือ `lmds deploy`
  ถ้าอยากให้ LMDS ดูแล weight ให้)
  · และตัดปุ่ม `download`/`repair` ออกจากหน้าเว็บสำหรับ bundle แบบนี้ — ตัวสคริปต์เองคือ
  ความจริงสุดท้าย ไม่ใช่การเดาจาก model id (bundle ที่ adopt มาแล้ว id บังเอิญเป็นรูป
  `org/name` เคยหลุดตัวกรองเดิม)

- **bundle ที่มาจาก `lmds adopt` ขึ้น "not downloaded" ตลอดกาล** — adopt บันทึก `model.id`
  เป็น path *ในคอนเทนเนอร์* (เช่น `/models/qwen3-coder-next`) ซึ่งบนโฮสต์ไม่มีอยู่จริง
  ตัวตรวจ weight เอาไปคิดเป็น repo id ของ HF จึงหาไม่เจอตลอด แล้วยื่นปุ่ม `download`
  ที่กดไปก็ล้มแน่นอน (เจอกับ qwen3-coder-next-nvfp4-gb10 บน msi-6) — ขัดกับหลักของ adopt
  เองที่เขียนไว้ว่า "ไม่แกล้งทำเป็นมี download"
  · bundle แบบนี้ขึ้นสถานะ **"stopped · weight จัดการเอง"** แทน · ซ่อนปุ่ม `download`/
  `repair`/`verify-files` ที่ทำอะไรไม่ได้จริง และบอกตรง ๆ ว่าทำไม
- **`sync-worker` ตายด้วย rsync exit 23 เพราะไฟล์เป็นของ root** — container ที่รันเป็น
  root โหลด weight ลงแคช พอคัดลอกไป worker ในฐานะ user จึงอ่านไฟล์โหมด 600 ของ root ไม่ได้
  (เจอจริงกับ DeepSeek-V4-Flash บน spark-head: 164 รายการเป็นของ root, 1 ไฟล์อ่านไม่ได้)
  - `doctor` เดิมเช็กแค่ "เขียนโฟลเดอร์ได้ไหม" — โฟลเดอร์ปกติแต่มีไฟล์ root ปนอยู่จะขึ้น ✅
    ทั้งที่ sync-worker พังแน่ · ตอนนี้หา**ไฟล์ที่อ่านไม่ได้**ด้วย (หยุดที่ไฟล์แรก มีเพดาน
    การไล่ไม่ให้ช้าบนแคชใหญ่)
  - งานที่จบด้วย Permission denied ของ rsync ขึ้นบรรทัดบอกวิธีแก้ต่อท้าย log แทนที่จะให้
    ไปนั่งอ่าน error ของ rsync เอง

- **กดปุ่มของ controller แล้ว "เงียบ"** (เจอกับ `sync-worker` บนหน้าเว็บ) — คำสั่งอย่าง
  `sync-worker` คัดลอก weight ทั้งก้อนข้ามเครื่อง กินเวลาเป็นสิบนาที แต่ endpoint
  `/ctl/{command}` รอให้จบใน HTTP request เดียว (timeout 3600 วิ) ปุ่มจึงค้างเป็น
  `sync-worker…` และมักถูกตัดสายก่อนงานจบ
  - คำสั่งยาว (`prepare-runtime`, `sync-worker`, `verify-worker`, `verify-files`,
    `clear-fi-cache`, `bench`, `stress`) รันเป็น **job แล้วสตรีมผล** เหมือน start/repair
    · คำสั่งสั้นที่เหลือ timeout ลดจาก 1 ชั่วโมงเหลือ 10 นาที (เดิมยึด thread ของเว็บได้นานมาก)
  - **ไม่มีปุ่มไหนค้างได้อีก**: เพิ่ม `withButton()` ที่คืนสถานะปุ่มใน `finally` เสมอและแสดง
    เหตุผลเมื่อพลาด · เดิม 14 จุดที่ปิดปุ่มแล้วยิง API ไม่มี try/catch เลย สายหลุดเมื่อไหร่
    ปุ่มตายเงียบทันที
  - ตาข่ายรับท้าย `unhandledrejection`: ปุ่มที่ค้างอยู่ในสถานะ "…" ถูกปลดคืนและมีข้อความบอก
    แม้จุดนั้นจะยังไม่ได้ย้ายมาใช้ `withButton`


- **เครื่องที่คุยกับกลุ่มไม่ได้ ถูกนับเข้าคลัสเตอร์จนแผน parallel เพี้ยน** — เจอหน้างาน: เครื่องที่สาม
  โผล่ใน `CLUSTER A` ทำให้ world size เป็น 3 แล้วระบบสั่งให้ใช้ pipeline ทั้งที่อีกสองเครื่องใช้ TP=2 ได้
  · การเข้ากลุ่มเดิมดูแค่ "ฮาร์ดแวร์ตรงกัน" ตอนนี้ต้องครบสามข้อ: **ฮาร์ดแวร์ตรงกัน · เป็นคนละเครื่องจริง ·
  มีขาอยู่ subnet เดียวกัน**
  - `stack_ready()` เลิกใช้ `best_gbps` (ซึ่งนับพอร์ตที่ยังไม่ได้ตั้ง IP · 169.254.x.x ด้วย) เปลี่ยนไปดู
    ลิงก์ที่ใช้ยิง NCCL ได้จริงตาม `fabric_links()` — เครื่องที่มีแต่พอร์ต link-local จึงไม่เข้ากลุ่มอีก
  - เครื่องที่ไม่มี subnet ร่วมกับกลุ่มไปอยู่ใน `excluded` (เหตุผล `no-shared-fabric`) — ไม่นับใน
    world size และ **ไม่ทำให้กลุ่มกลายเป็น "ยังไม่พร้อม"**
  - เครื่องเดียวกันที่ถูกเพิ่มไว้สองชื่อ (Tailscale/DNS/IP คนละทาง — ทะเบียนกันซ้ำไม่ได้) ถูกยุบเป็นตัวเดียว
    ด้วย hostname + ชุด IP บนสายเร็ว (`machine_identity()`) เหตุผล `same-machine`
  - เพิ่ม `usable_world_size` (เฉพาะเครื่องที่ตั้ง cluster IP ถูกต้องแล้ว) แสดงคู่กับ world size ทั้งใน
    หน้าเว็บและ CLI · การ์ดเครื่องในหน้าเว็บโชว์ hostname จริงเมื่อไม่ตรงกับชื่อในทะเบียน
  - `cluster_note()` แยก "สายช้าเกินไป" ออกจาก "สายเร็วพอแต่ยังไม่ได้ตั้ง IP" — คนละวิธีแก้

## [0.2.0] — 2026-08-06

**คุมหลายเครื่องจากหน้าเดียว + ทุกอย่างที่มาจากการรันจริง**

0.1.0 คือ CLI ที่สร้าง bundle ให้เครื่องตรงหน้าได้ · 0.2.0 คือระบบที่คุม **ฟลีตทั้งชุด**
จากเครื่องเดียว และเรียนรู้จากการเอาไปใช้จริงบน DGX Spark 4 เครื่อง + controller หนึ่งตัว

สามอย่างที่เปลี่ยนวิธีทำงานจริง ๆ:

1. **`lmds node`** — คุมทุกเครื่องผ่าน SSH โดยไม่ต้องมี daemon · ตรวจ ConnectX/200G แล้ว
   จับคู่ที่ stacked ได้เอง · ส่ง bundle ไปติดตั้งข้ามเครื่อง (`node push`)
2. **หน้าเว็บที่ทำได้เท่า CLI** — deploy wizard, ชุดทดสอบ, จัดการ, เกจทรัพยากร, หน้า login,
   สตรีมความคืบหน้าของงานยาว · โมเดลบนเครื่องอื่นคุมได้เท่ากับโมเดลในเครื่อง
3. **`lmds recipes` + `lmds smoke`** — สูตรที่ผ่านการรันจริงสำหรับคนที่ไม่มี API key
   และตัวพิสูจน์ว่า bundle รันได้จริง ไม่ใช่แค่สคริปต์ถูก

> **บทเรียนหลักของรอบนี้:** gate ที่ตรวจแบบ static ไม่พอ · บั๊กที่เจ็บที่สุดทุกตัว
> (image ที่ tag ไม่มีอยู่จริง, head container ที่ไม่เคย start, ชุดทดสอบที่ไปให้คะแนน
> เซิร์ฟเวอร์ของโมเดลอื่น, `disable` ที่รายงานสำเร็จทั้งที่ sudo ล้ม) **ผ่าน gate ทั้งหมด**
> แล้วไปตายตอนรันจริง — `lmds smoke` เกิดจากข้อนี้

รอบนี้เกือบทั้งหมดมาจาก **การรันจริงบน DGX Spark** — ทุกข้อคือปัญหาที่เจอหน้างานจริง

### Added

- **คุมหลายเครื่องจากเครื่องเดียว (fleet หลายเครื่อง)** — เครื่องที่คุณใช้เป็น *hub* คุมเครื่องอื่นผ่าน SSH
  · `lmds node add <ip> --user <u>` ถามรหัสผ่าน **ครั้งเดียว** เพื่อติดตั้ง SSH key ของ LMDS แล้วทิ้งทันที
  — **ทะเบียนไม่มีฟิลด์รหัสผ่านโดยตั้งใจ** (มีเทสกันไม่ให้เผลอเพิ่มกลับเข้ามา)
  · `node list [--check]` / `node set` / `node remove` / `node run <name> <คำสั่ง lmds...>` / `ps --all`
  · **node ไม่ต้องรัน daemon** และไม่ต้องเปิดพอร์ตเพิ่มนอกจาก 22 — hub เรียก `lmds agent info` ผ่าน SSH
  · **ไม่ต้องใช้ root** — user ที่อยู่ในกลุ่ม `docker` พอ
  · เครื่องหนึ่งล่มต้องไม่ทำให้หน้าเว็บพัง — แถวนั้นขึ้นว่าติดต่อไม่ได้แล้วจบ
- **ทรัพยากรสดต่อเครื่อง** — CPU (core + load 1 นาที) · RAM/Unified memory · **VRAM ที่ใช้จริง + %busy**
  · ดิสก์ (ใช้/ทั้งหมด) · ความเร็วสาย · **จำนวนโมเดลที่รันอยู่** (llama.cpp รันได้หลายตัวพร้อมกัน จึงเป็น
  ตัวเลข ไม่ใช่ใช่/ไม่ใช่) — แสดงทั้งหน้า "เครื่องนี้" และทุกเครื่องในทะเบียน จาก payload ชุดเดียวกัน
- **ตรวจ ConnectX / 200G / RDMA แล้วบอกว่าเครื่องไหน stacked ด้วยกันได้** — `lmds node cluster`
  · อ่านจาก `/sys` ล้วน (ไม่ต้อง root ไม่ต้องมี ethtool/ibstat): ความเร็วลิงก์, vendor `0x15b3`,
  `/sys/class/infiniband/*`, IP ของแต่ละ interface
  · จับกลุ่มเฉพาะเครื่องที่ **arch/profile/รุ่น GPU/จำนวน GPU ตรงกัน และมีสาย ≥ 25G ทั้งคู่** —
  ความเร็วที่รายงานเป็นของ **เครื่องที่ช้าที่สุดในกลุ่ม** เพราะ NCCL รอ rank ที่ช้าที่สุดเสมอ
- **กำหนด cluster IP ที่ NCCL จะใช้** — `lmds node set <name> --cluster-ip <ip>` (ตรวจว่าเป็น IPv4 ที่ใช้ได้จริง
  และตรงกับ interface ที่ตรวจพบ) · ระบบ **เสนอ** IP บนสายเร็วสุดให้ แต่ไม่ตั้งเอง เพราะเดาผิดแล้ว
  stacked จะค้างตอน NCCL init โดยไม่บอกสาเหตุ
- **`lmds node cluster --write <slug>`** — เขียน `cluster.env` ลง bundle
  (`MASTER_IP`/`WORKER_IP`/`SSH_USER`/`TRANSPORT_IP_*`/`NCCL_SOCKET_IFNAME`) → stacked controller
  source ไฟล์นี้**ก่อน default ทั้งหมด** แล้วข้ามการถาม IP ตอน `start` (env ภายนอกยังชนะไฟล์นี้เสมอ)
- **รองรับคลัสเตอร์เกิน 2 เครื่อง (เตรียมไว้ ยังไม่ได้รันจริง)** — controller วน worker ทุกตัวจาก
  `WORKER_IPS` ทุกขั้นตอน (prepare-runtime, sync/verify-worker, start ตาม node-rank, stop, status,
  logs, clear-fi-cache) · ค่าเริ่มต้นของ bundle 2 เครื่องยังเป็น worker เดียวเหมือนเดิมทุกประการ
  · target preset ใหม่ `dgx-spark-stacked-4` · `TargetSpec.node_count` แยก "หลาย GPU ในเครื่องเดียว"
  (RTX dual) ออกจาก "หลายเครื่องเครื่องละใบ" (Spark stacked) ซึ่งเดิมปนกันอยู่ที่ `gpu_count`
  · `lmds node cluster` เตือนเมื่อจำนวนเครื่องไม่เข้ากับ tensor parallel (3 เครื่อง = TP=3 หาร
  attention head ไม่ลง ต้องใช้ TP=2 + pipeline)
- **ที่อยู่สำรองต่อเครื่อง (`node set --alt-host`)** — เครื่องเดียวกันเข้าได้หลายทาง (LAN ที่ออฟฟิศ,
  Tailscale/VPN ตอนออกนอก) · hub ลองที่อยู่หลักก่อน ต่อไม่ถึงจึงค่อยลองสำรอง ไม่ต้องแก้ทะเบียน
  ตอนย้ายที่ทำงาน · **failover เฉพาะเมื่อต่อไม่ถึงจริง** (timeout/no route/refused) คำสั่งที่ต่อได้
  แต่ล้มด้วย exit code ของตัวเองจะไม่ถูกยิงซ้ำ — ไม่งั้น `start` จะทำงานสองรอบ
- **`lmds node ctl <เครื่อง> <slug> <คำสั่ง>`** — สั่ง *สคริปต์ controller* บนเครื่องปลายทางจาก hub
  · เดิมมีแต่ `node run` ที่สั่งได้เฉพาะ *คำสั่งของ lmds* ส่วนขั้นตอนของ stacked
  (`prepare-runtime`, `sync-worker`, `verify-worker`, `test-text`) ต้อง ssh เข้าไปเอง
  — runbook ถึงกับเขียนคำสั่ง `run-controller` ที่ไม่มีอยู่จริงไว้
- **`lmds prune`** — ล้างทะเบียนที่ชี้ไป bundle ที่ไม่มีแล้ว · เครื่องที่ใช้ **จัดการ** อย่างเดียว
  จะสะสมรายการปลอมจนสั่งการผิดเครื่องได้ (เจอจริงบน Mac: โชว์ 8 โมเดลทั้งที่ไม่มี GPU)
- **`lmds recipes` — สูตรที่รันผ่านจริง ใช้แทน LLM เมื่อลูกค้าไม่มี API key** · ทีม SI หลายรายแจ้งว่า
  ไม่มี provider ให้ใส่ จึงสร้างอะไรไม่ได้ · `--no-llm` ใช้ได้ก็จริงแต่ rule-based ไม่รู้เรื่องเฉพาะรุ่น
  ทำให้ **deploy ผ่านแต่ start ไม่ขึ้น** · แคตตาล็อกใน `src/lmds/recipes/catalog.yaml` เก็บ image,
  serving flags, parser, env ที่ทดสอบบนฮาร์ดแวร์แล้ว — ทุกสูตร**ต้องมี `source` และ `validated_on`**
  (มีเทสบังคับ) · ไม่แตะ context เพราะต้องมาจากเครื่องเป้าหมาย · `image_for` ผูก image กับสถาปัตยกรรม
  ที่ทดสอบมา ไม่ให้ build ของ DGX Spark ถูกใช้กับ RTX เงียบ ๆ
  · สูตรชุดแรก 7 รุ่นจากรีโป deployment ของทีม: DeepSeek-V4-Flash, Llama-3.3-70B, Qwen3.5-122B GPTQ,
  Qwen3-Coder-Next NVFP4, GLM-4.7-Flash, Gemma-4-31B, Nemotron-3-Super
- **`lmds scan` — หา weight ที่มีอยู่แล้วบนเครื่อง ไม่ว่าจะเก็บไว้แบบไหน** · เครื่องลูกค้ามักมีโมเดล
  อยู่ก่อนติดตั้ง LMDS และไม่ได้จัดระเบียบแบบเดียวกับเรา · ค้นจาก env (`HF_HOME`, `HF_HUB_CACHE`,
  `TRANSFORMERS_CACHE`, `MODEL_DIR`, `LLAMA_CACHE`) + ที่ที่นิยมวางกัน (`~/.cache/huggingface[/hub]`,
  `~/models`, `/models`, `/opt/models`, …) · รายงานชนิด/ขนาด/shard/path/**เลย์เอาต์ของ HF cache**
  · `--all` ค้นทุกเครื่องในทะเบียน · **อ่านอย่างเดียว ไม่ย้ายไม่ลบ** — weight เป็นของผู้ใช้
- **`--gpu-util` ปรับได้จากบรรทัดคำสั่ง** (vLLM ทั้ง single และ stacked) — unified memory ชน OOM
  ง่ายกว่าการ์ดแยกเพราะ CPU/GPU ใช้ pool เดียวกัน · ตรวจค่านอกช่วง 0.3–0.98 ด้วย `awk`
  เพราะ bash เทียบทศนิยมไม่ได้ (`(( ))` จะตัด `0.80` เป็น `0` เงียบ ๆ)
  · วัดจริง: 0.85 → ใช้ 109/121 GB (KV 221,056 tokens) · 0.80 → 103 GB (KV 184,080 tokens)
- **`lmds agent info`** — พิมพ์สถานะเครื่องเป็น JSON ให้ hub อ่าน (ปกติไม่ได้พิมพ์เอง)
- **`lmds node install <ชื่อ>` / `node add --install`** — ติดตั้งหรืออัปเดต LMDS บนเครื่องปลายทาง
  จาก hub (clone/pull จาก GitHub → `install.sh` บนเครื่องนั้น) · ข้ามขั้น Docker/toolkit เป็นค่าเริ่มต้น
  เพราะขั้นนั้นต้องใช้ sudo ที่ไม่มีคนกรอกรหัสผ่านผ่าน SSH (`--with-prereq` ถ้า sudo ผ่านโดยไม่ถาม)
  · เอกสารทุกฉบับระบุชัดแล้วว่า **ทุกเครื่องต้องมี `lmds` ติดตั้งอยู่** — "agent" คือตัวคำสั่งเอง
- **เสนอ cluster IP จาก fabric ที่ทุกเครื่องมีขาร่วมกัน** — DGX Spark มี fabric มากกว่าหนึ่งวง
  (`10.100.152.0/24` และ `10.100.153.0/24` บนเครื่องจริง) ปล่อยให้แต่ละเครื่องเลือกเองอาจได้คนละวง
  · เพิ่ม blocker `split-fabric` เมื่อ IP ที่ตั้งไว้อยู่คนละวง — ต่อกันไม่ติดทั้งที่แต่ละเครื่องดูถูกหมด
- **stacked controller: หา NCCL interface เองจาก cluster IP** (ทั้ง head และ worker) — ชื่อพอร์ตบน
  DGX Spark ยาวและไม่เหมือนกันทุกเส้น (`enp1s0f1np1` vs `enP2p1s0f1np1` คนละ fabric บนเครื่องเดียวกัน)
  ให้คนพิมพ์เองแล้วผิดจะเงียบ ๆ ตกไปใช้เส้นช้า · ค่าที่ตั้งเองยังชนะเสมอ
- **stacked controller: หา RoCE HCA เองจาก interface** (`/sys/class/infiniband/*/device/net/`)
  — ไม่ตั้ง `NCCL_IB_HCA` แล้ว NCCL ตกไปใช้ TCP ทำให้สาย 200G ทำงานได้เท่าอีเทอร์เน็ตธรรมดา
  ยืนยันบนเครื่องจริง: `10.100.152.1` → `enp1s0f1np1` → `rocep1s0f1`
- **stacked controller: ตรวจว่ารันบนเครื่อง head จริง** ก่อนเริ่ม — รันผิดเครื่องตายทันทีพร้อมเหตุผล
  แทนที่จะไปตายตอน NCCL init · เพิ่ม `UCX_NET_DEVICES` / `OMPI_MCA_btl_tcp_if_include`
  (สองตัวนี้เลือกเส้นเองแยกจาก NCCL ไม่บอกด้วยจะหลุดไปใช้ management NIC)
  — ทั้งสามข้อมาจากสคริปต์ Llama 3.3 70B ที่ผู้ใช้รันจริงบน DGX Spark
- **หน้าเว็บ: ส่วน Other machines + Cluster fabric** — เพิ่มเครื่อง, ดูทรัพยากรสด, สั่ง start/stop/doctor
  ข้ามเครื่อง (allowlist ฝั่ง server: `start stop restart repair doctor`), แก้ cluster IP ได้ในตาราง
- **เอกสารใหม่ [docs/FLEET-MULTI-NODE.md](docs/FLEET-MULTI-NODE.md)** — fleet vs stacked, สถาปัตยกรรม
  ที่ไม่มี daemon, ความปลอดภัย, cluster fabric และข้อจำกัดที่รู้ตัว

- **`lmds remove <slug>`** — ลบโมเดลออกจากเครื่องทั้งหมด: หยุดเซิร์ฟเวอร์ → ยกเลิก autostart →
  ลบ bundle + ZIP + ทะเบียน/log + runtime files + weight · แสดงรายการและขนาดให้ดูก่อนถามยืนยันเสมอ
  · `--keep-weights` เก็บ weight ไว้ (deploy ใหม่ได้โดยไม่ต้องโหลดหลายสิบ GB ซ้ำ)
- **`lmds repair <slug>`** — โหลดไฟล์ที่ขาด/เสียกลับมา (download resume → verify-files)
- **`lmds restart <slug>`**
- **`lmds logs <slug> -f`** — ตาม log แบบ realtime (`docker logs -f` / `tail -f`)
- **จัดการ container ที่ไม่ได้ deploy ผ่าน LMDS** — `lmds ps` สแกน `docker ps` และรับตัวที่ image
  ตรงกับ engine ที่รู้จัก (vLLM/llama.cpp/Ollama/TGI) เข้ามา · stop/restart/logs/enable ใช้ได้
  · **`stop` ของกลุ่มนี้ใช้ `docker stop` ไม่ใช่ `docker rm -f`** — ไม่ลบ container ของคุณทิ้ง
- **Tab completion** — เติมชื่อคำสั่ง (typer) + ชื่อ bundle + ชื่อ target preset
  (`lmds --install-completion` หรือให้ `install.sh` ถามตอนติดตั้ง)
- **`lmds hardware` ตรวจพื้นที่ดิสก์** ($HOME) พร้อมเตือนเมื่อเหลือ < 50 GB — ปิด PRD FR-2.1 ที่ค้าง
- **`lmds list` แสดงสถานะ** (● running / ◐ loading / ○ stopped / ⚠ controller หาย)
- **`verify-files` ฝั่ง safetensors ตรวจ shard ครบ + ขนาดตรงกับ Hub** และตรวจไฟล์ tokenizer
  (เดิมตรวจแค่ว่า config.json/index.json มีอยู่ — download ที่ขาดจึงหลุดไปพังตอน `start`)
- **รองรับไฟล์ runtime ภายนอก (`runtime_assets`)** — เคสอย่าง Nemotron-3-Super ที่ต้องมี parser
  plugin ซึ่งไม่ได้อยู่ใน repo ของโมเดล · คุมด้วย host allowlist (HTTPS จาก huggingface.co /
  raw.githubusercontent.com / github.com / gitlab.com) + **ผู้ใช้ต้องอนุมัติรายตัวเสมอ**
  · controller ได้คำสั่ง `prepare-runtime` ไปดึงไฟล์ + ตรวจ SHA-256 แล้ว mount แบบ read-only
- **`lmds web` — หน้าเว็บคุมโมเดล (เฟส 2 เริ่มแล้ว)** · หน้าเดียว: สถานะเครื่อง (unified memory
  ของ Spark แสดงคนละแบบกับ VRAM แยกของ RTX), รายการโมเดลพร้อมสถานะ, start/stop/restart,
  doctor และ logs แบบกางในแถวเดียวกัน
  - **ไม่ดึงอะไรจากอินเทอร์เน็ตเลย** — ไม่มี CDN/ฟอนต์/ไอคอนภายนอก ใช้ได้บนเครื่องหลัง proxy
    หรือ air-gapped · เทสบังคับข้อนี้ไว้แล้ว
  - **ความปลอดภัยตั้งแต่แรก** (PRD §9): หน้านี้สั่ง start/stop ได้ จึง bind `127.0.0.1` เป็นค่าเริ่มต้น
    · `--bind 0.0.0.0` เมื่อไม่ได้ตั้ง `--token` จะ**สุ่ม token ให้เอง**แล้วพิมพ์ลิงก์พร้อม token มาให้
    · เทียบ token ด้วย `compare_digest` และคุมทุกเส้นทาง API ไม่ใช่แค่บางอัน
  - ชั้นเว็บไม่มี logic ของตัวเอง เรียก core เดิมทั้งหมด — เทสเทียบผล doctor ของเว็บกับ CLI ว่าตรงกัน
  - อัปเดตหน้าแบบ**เฉพาะส่วนที่เปลี่ยน** ไม่ re-render ทั้ง DOM ทุกรอบ (ไม่งั้น panel ที่เปิดอยู่กระพริบ
    และปุ่มหายไปใต้เมาส์ระหว่างที่ผู้ใช้กำลังจะกด)
  - **deploy wizard บนเว็บ**: วางลิงก์ → เลือก target → วิเคราะห์ → เห็นแผน+fit → ปรับ context /
    อนุมัติ flag → สร้าง bundle ผ่าน 9 gates → ZIP · ครบทุกทางแยกเหมือน CLI: repo GGUF หลาย variant
    ให้เลือกไฟล์ (เรียงตามขนาด ไม่มี mmproj ปน), gated repo ขอ token, ไม่ fit บอกทางเลือกอื่น
    · **inspect ซ้ำหลังเลือกไฟล์ GGUF** เพื่ออ่าน header จริง — ไม่ทำขั้นนี้ fit จะได้แค่ `unknown`
    (เจอตอนทดสอบ: verdict `unknown` + context 8,192 กลายเป็น `fits` + 16,384 หลังแก้)
    · เพดาน context ตัดที่ฝั่ง server ไม่เชื่อค่าจากหน้าเว็บ · session ใช้ได้ครั้งเดียว กันกดซ้ำ
  - **download / start จากหน้าเว็บพร้อม progress สด** — สร้าง bundle เสร็จแล้วกดต่อได้ทันที
    ไม่ต้องกลับไป terminal · งานยาว (download หลายสิบ GB) รันเป็น subprocess แล้ว poll
    เอา output ล่าสุดมาแสดง · **หนึ่งโมเดลรันได้ทีละงาน** (download ซ้อน start = ไฟล์พัง)
    · ชื่อคำสั่งผ่าน allowlist ไม่ส่งต่อไปให้ shell ตรง ๆ
  - **ปุ่มเปลี่ยนตามสถานะจริง**: ยังไม่โหลด weight → ปุ่ม `download` + ป้าย "ยังไม่โหลดไฟล์"
    · โหลดครบแล้ว → `start` · ใช้ตัวตรวจชุดเดียวกับ `lmds doctor` ไม่คำนวณซ้ำคนละทาง
  - **`lmds web --background` / `--stop`** — เดิมหน้าเว็บกิน terminal ทั้งอัน ใช้ CLI ต่อไม่ได้เลย
    ต้องเลือกอย่างใดอย่างหนึ่ง (รายงานจากผู้ใช้จริง) · ตอนนี้รันคู่กันได้
  - **ตั้ง port / context / API key / bind ต่อโมเดลจากหน้าเว็บ** — เทียบเท่า
    `API_KEY=… ./<slug>-single.sh start --port … --context … --bind …` ของ CLI · ส่งผ่าน env
    ชุดเดียวกับที่ controller อ่านอยู่แล้ว · API key เก็บใน localStorage ของเบราว์เซอร์ ไม่ขึ้นเครื่อง
  - **`download` รัน `verify-files` ต่อให้อัตโนมัติ** — download อย่างเดียวไม่ตอบคำถาม
    "ไฟล์มาครบไหม" (CLI ให้รันต่อเสมอ) · ขั้นแรกล้ม = ไม่ทำขั้นถัดไป
  - **ปิดช่องว่างเทียบ CLI จนครบ** (รายงานจากผู้ใช้: "ถ้า feature ไม่ครบเหมือน CLI จะมี GUI ไปทำไม")
    — เพิ่มในแผง "จัดการ" ต่อโมเดล: `test-text`/`test-reasoning`/`test-tools`/`bench`/`stress`,
    `repair`, **`remove` พร้อมแสดงรายการ+ขนาดก่อนยืนยัน** (เลือกเก็บ weight ได้), autostart
    เปิด/ปิด, และคำสั่ง stacked ครบชุด (`prepare-runtime`/`sync-worker`/`verify-worker`/`clear-fi-cache`)
    · autostart ต้องใช้ sudo ซึ่งเว็บไม่มี tty — ล้มเหลวแล้วส่งคำสั่งกลับไปให้รันเอง ไม่ใช่ 500 เปล่า
  - **แยกปุ่ม "ทดสอบ" ออกจาก "จัดการ"** — สองเรื่องคนละจังหวะกัน (ตั้งค่าก่อน start / ทดสอบหลัง start)
  - **หน้าเว็บโชว์ข้อความจริงจาก controller ตอนงานล้ม** ไม่ใช่แค่ `exit 1` — เคสจริง:
    `client-config` ตายพร้อมเหตุผลที่ถูกต้อง (`context ต่อ slot เล็กเกิน (8000 = 32000/4)`)
    แต่เว็บกลืนข้อความไว้ ผู้ใช้เห็นแค่ "ล้มเหลว"
  - **ปรับ slots (`PARALLEL_SEQS`) ได้จากเว็บ** — เป็น knob ที่ข้อความ error ข้างบนบอกให้ปรับ
    แต่เดิมปรับจากเว็บไม่ได้
  - **UI เป็นภาษาอังกฤษทั้งหมด** (ตัว CLI ยังเป็นไทย) — หน้าเว็บเป็นสิ่งที่ส่งต่อให้ทีม/ลูกค้าดู
  - **ปุ่มขึ้นตามที่ controller ตัวนั้นรองรับจริง** — อ่าน dispatch table จากตัวสคริปต์เอง ไม่เดาจาก
    profile · เจอจริง: `test-vision` ไม่โผล่ให้ผู้ใช้เพราะ bundle สร้างก่อนมีคำสั่งนี้ · ตอนนี้บอกด้วยว่า
    "bundle นี้เก่ากว่า test-vision — deploy ใหม่เพื่อใช้งาน" แทนที่จะให้ปุ่มที่กดแล้วล้ม
  - ติดตั้ง: `install.sh` ลง `fastapi`/`uvicorn` ให้เอง (ล้มเหลวก็ไม่กระทบ CLI) · extra ชื่อ `web`
- **`test-vision` ใน controller ของโมเดล multimodal** — mmproj มาครบไม่ได้แปลว่า vision ทำงาน
  · สร้าง PNG สีแดงล้วนด้วย python stdlib (ไม่ต้องมีรูปในเครื่อง ไม่ต้องต่อเน็ต) แล้วถามโมเดลว่า
  เห็นสีอะไร · เดิมต้องเขียน curl + base64 เองซึ่งไม่มีใครทำ — ตอนนี้ `./<slug>-single.sh test-vision`
  หรือกดปุ่มในหน้าเว็บ · ขึ้นเฉพาะ bundle ที่มี mmproj จริง
- **`lmds list` / หน้าเว็บ เห็น bundle ทุกตัวบนดิสก์ ไม่ต้องรอ start ครั้งแรก** — เดิม controller
  เขียนทะเบียนเองตอน `start` เท่านั้น bundle ที่เพิ่งสร้างจึงหายไปจากรายการ ผู้ใช้ไม่รู้ว่าต้องไปต่อยังไง
  (รายงานจากผู้ใช้จริง: "สร้างเสร็จแล้วไม่มีหน้าอะไรให้กดต่อ")
  - `register_bundle()` ลงทะเบียนตั้งแต่ตอน generate ทั้ง CLI และเว็บ (ไม่เขียนทับทะเบียนของ
    controller ที่ start แล้ว)
  - **สแกนหา bundle ที่มีอยู่ก่อนแล้วด้วย** — ของที่สร้างไว้ก่อนหน้านี้ไม่มีทะเบียน ถ้าไม่สแกนก็ยัง
    ไม่โผล่อยู่ดี · หาใน `./bundles` ของโฟลเดอร์ปัจจุบัน, `~/bundles` และ `~/<โปรเจกต์>/bundles`
    รวมถึงเคส `bundles/bundles/` ที่เกิดจาก deploy ซ้อนโฟลเดอร์ · เพิ่มที่อื่นด้วย `LMDS_BUNDLE_DIRS`
- **ปุ่มบนหน้าเว็บไม่อัปเดตหลังงานเสร็จ ต้องกด F5 เอง** — คีย์เปรียบเทียบแถวไม่ได้นับสถานะ
  `downloaded`/งานที่รันอยู่ ปุ่มจึงค้างที่ `download` ทั้งที่โหลดเสร็จแล้ว (รายงานจากผู้ใช้จริง)
- **`lmds web` พิมพ์ IP จริงของเครื่องแทน `0.0.0.0`** — `0.0.0.0` เป็นที่อยู่สำหรับ bind ไม่ใช่ที่อยู่
  ที่เปิดในเบราว์เซอร์ได้ · เจอจากการใช้งานจริง: ผู้ใช้ต้องไปหา IP เอง
- **`lmds fleet.logs_text()`** — คืน log เป็นข้อความแทนพิมพ์ออกจอ (`logs_server` capture ไม่ได้)
- **`lmds doctor <slug>`** — ตรวจว่าทำไมโมเดลยัง download/start ไม่ผ่าน แล้วบอก**คำสั่งแก้ตรง ๆ**
  · ทุกข้อที่ตรวจมาจาก failure ที่เจอจริงตอน hardware validation 2026-08-03 ไม่ได้เดาว่าน่าจะพังตรงไหน:
  - **hf-token** — profile บอก gated แต่ไม่มี `HF_TOKEN` ใน env (เคสจริง: ผู้ใช้พิมพ์ token ตอน deploy
    แล้วเข้าใจว่าใช้ได้ตลอด ที่จริง controller อ่านจาก env เท่านั้น → 401 พร้อม traceback 60 บรรทัด)
  - **weights** — ไฟล์ที่ profile ประกาศไว้หายไป รวม **mmproj** (เคสที่ทำให้ multimodal กลายเป็น
    text-only เงียบ ๆ) และไฟล์ขนาด 0 ไบต์จาก download ที่ค้างกลางคัน
  - **permissions** — cache dir เขียนไม่ได้เพราะ container เคยสร้างเป็น root (จาก reference v8.2)
  - **port** — ถูกโปรเซสอื่นยึด (บอกด้วยว่าตัวไหน) · **disk** · **docker** · **runtime-image** · **server/health**
  · คำนวณล้วน ไม่ส่งอะไรให้ LLM ตีความ (PRD §8) · exit 2 เมื่อมีข้อที่บล็อกการรัน ใช้ใน script ได้
  · เป็นฐานของ `lmds repair` ขั้นวิเคราะห์ log (PRD FR-8) ต่อไป
- **ไล่ช่องว่าง stacked เทียบ reference v8.2 ตัวที่รันจริง** (`deepseek-v4-flash-nvfp4-stacked-v8.2`)
  — template ของเรา port มาจากรุ่นก่อนหน้า จึงขาดสิ่งที่ v8.2 เพิ่มจากการเจอหน้างาน:
  - **ซ่อมสิทธิ์ cache อัตโนมัติ** (`_ensure_local_owned_dir` / `_ensure_worker_owned_dir`) — คือที่มา
    ของคำว่า "permission-safe" ในชื่อไฟล์ v8.2 · docker เคยสร้าง cache เป็น root รอบถัดไป user
    เขียนไม่ได้แล้ว `start` ล้มแบบไล่สาเหตุยาก · ซ่อมด้วย container ตัวเดิม ไม่ต้องพึ่ง sudo บน host
  - **คืน shared memory ตอน `stop`** (`/dev/shm/psm_*`, `/dev/shm/sem.mp-*`) — mp backend ทิ้งไว้
    ไม่เก็บกวาดแล้ว `start` รอบหน้าชนของเก่า
  - **`clear-fi-cache`** — FlashInfer JIT cache ค้างจาก image เก่าทำให้โหลด TVM-FFI module
    คนละ signature แล้วพังตอน start · เดิมไม่มีคำสั่งกู้เลย ผู้ใช้ติดตาย
  - **`props`** — เรียก `/v1/models`
  - **แก้ port check ที่ใช้ไม่ได้จริง** — container รันด้วย `--network host` จึงไม่ publish port
    ตัวกรอง `docker ps --filter publish=` จับไม่เจอเลย · เปลี่ยนไปดู listening socket (`ss`/`netstat`)
- **`test-reasoning` / `test-tools` ตามฟีเจอร์ที่แผนเปิดจริง** (vLLM single + stacked) — เรา emit
  `--reasoning-parser` / `--tool-call-parser` ให้ vLLM มาตลอดแต่ไม่เคยมีทางพิสูจน์ว่า parser ตรงกับ
  โมเดลไหม · parser ผิดตัวจะเงียบจนลูกค้าเจอเอง · โมเดลที่ไม่เปิดฟีเจอร์จะไม่มีคำสั่งพวกนี้ติดมา
- **regression เทียบ controllers v3.0.0** (`tests/test_v3_regression.py`) — ROADMAP ประกาศกฎนี้ไว้
  ตั้งแต่ต้นว่า "ทุก PR ต้องผ่าน" แต่ไม่เคยมีอะไรบังคับ · port กฎทั้งชุดจาก `audit-controllers.py`
  ของ repo เดิม (13 ข้อ) มาเป็นเทส แทนการ vendor controller อ้างอิง 21 ไฟล์ (~400 KB) เข้ารีโป
  เพราะสิ่งที่ต้องคงไว้คือ *กฎ* ไม่ใช่ไฟล์ · รันกับ bundle ทุกแบบ (vLLM/llama.cpp × Spark/RTX + stacked)
  - **ทำให้ output ผ่านมาตรฐานจริง ๆ**: เดิมขาด 3 ข้อ — `SCRIPT_VERSION="${SCRIPT_VERSION:-X.Y.Z}"`,
    `banner()`/`info()` + dispatch `info|banner)`, และ `prompt_cluster_config()` ของ stacked
    · ตอนนี้ audit ให้ผล **0 error 0 warning เท่ากับ controller อ้างอิงทั้ง 21 ตัว**
  - `controller-contract` gate ตรวจ SCRIPT_VERSION/banner/info เพิ่ม · `stacked-contract` ตรวจ
    `prompt_cluster_config()` — bundle ที่ขาดจะไม่มี ZIP ออกมา
  - `info`/`banner` เป็นคำสั่งใหม่ของ controller: `./<slug>-single.sh info` บอกโมเดล/runtime/
    feature/context/endpoint/สถานะในหน้าจอเดียว
- **CI** (`.github/workflows/ci.yml`) — pytest บน Python 3.10/3.11/3.12, `bash -n` + shellcheck,
  secret scan · ก่อนหน้านี้ ROADMAP ประกาศกฎ "ทุก PR ต้องผ่านเทส" ไว้แต่ไม่มีอะไรบังคับ
- **`install.sh` ติดตั้ง prerequisites ให้เอง ไม่ใช่แค่ตรวจแล้วบอกให้ไปพิมพ์เอง**
  (เคสจริงจากการติดตั้งบนเครื่อง RTX 5090: ผู้ใช้ต้องไล่พิมพ์เอง 5 คำสั่ง — get.docker.com →
  `usermod` → keyring ของ nvidia → `apt install` → `nvidia-ctk runtime configure`)
  · ตอนนี้ถามติดตั้งให้ทั้ง **Docker**, **กลุ่ม `docker` ของ user**, **NVIDIA Container Toolkit
  (ครบ 5 ขั้น)** และ **`python3-venv`** แล้วทดสอบว่า Docker เห็น GPU จริง
  · ทุกขั้นที่ใช้ `sudo` ถามยืนยันก่อนและ **พิมพ์คำสั่งจริงให้เห็นก่อนรัน** · ตอบ `n` ได้ทุกข้อ
  · `LMDS_ASSUME_YES=1` ติดตั้งรวดเดียวไม่ต้องตอบ · `LMDS_SKIP_PREREQ=1` ข้ามทั้งหมด
  · ไม่ใช่ tty (CI/pipe) = ไม่แตะเครื่องเลย
  · **NVIDIA driver ยังไม่ทำให้โดยตั้งใจ** — ต้อง reboot และเคยเจอ `ubuntu-drivers install`
  ชน dependency บนเครื่องที่ driver ใช้งานได้อยู่แล้ว
- **`install.sh` แยกสาเหตุที่ `docker info` ล้มออกจากกัน** — daemon ไม่ขึ้น / user ไม่อยู่ในกลุ่ม /
  อยู่ในกลุ่มแล้วแต่ shell ยังไม่เห็น (กรณีหลังยืม `sg docker` ทำงานต่อได้ทันทีไม่ต้อง logout)
  · ตรวจด้วย `systemctl`/`id` ไม่ใช่ `sudo docker info` จะได้ไม่เด้งขอรหัสผ่านก่อนผู้ใช้อนุญาต
- **banner ลาย RTX อีก 4 ชุด** (นิ่ง 2 + เคลื่อนไหว 2: พัดลมการ์ดหมุน, VRAM ค่อย ๆ เต็มพร้อมข้อความ
  fit) — เดิมมี 9 ลายที่เป็นธีม DGX Spark/ทั่วไปล้วน ทั้งที่เครื่องเป้าหมายครึ่งหนึ่งเป็น Ubuntu + RTX
  · รวมเป็น 13 ลาย · เทสใหม่บังคับว่าทุก frame ของ animation เดียวกันต้องสูง/กว้างเท่ากัน
  (ไม่งั้นภาพกระตุกตอน `Live` วาดทับ)
- **`LICENSE`**, **`SECURITY.md`**, **`CONTRIBUTING.md`**, **`CHANGELOG.md`**, **`README.en.md`**

### Changed

- **help ของ controller เขียนใหม่เป็นภาษาอังกฤษ** แบ่งเป็น COMMANDS / OPTIONS / **API TOKEN** /
  ENVIRONMENT VARIABLES / EXAMPLES พร้อมค่า default จริงของ bundle นั้น
  — เดิมมีแค่รายการคำสั่งและไม่พูดถึงการตั้ง API token เลย
- **controller เตือนหลัง `start`** เมื่อ bind `0.0.0.0` และไม่มี API key (ค่า default = เปิดทั้งวง LAN)
- **retry/backoff ตอนเรียก LLM provider** — 429/5xx/เน็ตกระตุก retry 3 ครั้ง (เคารพ `Retry-After`)
  ก่อนยอมตกไป rule-based · เดิมพลาดครั้งเดียวก็ได้แผนคุณภาพต่ำลงโดยแทบไม่ทันสังเกต
- **fallback เมื่อ endpoint local ไม่รู้จัก `response_format`** — ยิงซ้ำโดยตัด field ออก
  (vLLM/llama.cpp server รุ่นเก่าตอบ 400 ทั้งคำขอ ทำให้เส้นทาง "ใช้โมเดล local เป็นสมอง" ใช้ไม่ได้เลย)
- **`config set-provider anthropic` ปฏิเสธตั้งแต่ตอนตั้งค่า** (เดิมตั้งผ่านแล้วไปพังตอน deploy)
- **`install.sh` ย้ายข้อความ "ต้องทำอะไรต่อ" ไปไว้บรรทัดสุดท้ายที่เดียว** — เดิมบอกเรื่อง PATH ตั้งแต่
  กลางสคริปต์แล้วโดน banner + เมนู provider ดันหายขึ้นไป ปิดท้ายด้วยการแนะให้รัน `lmds hardware`
  ซึ่ง **รันไม่ได้แน่นอนใน shell เดิม** · ตอนนี้สรุปเป็นข้อ ๆ และใส่ `source ~/.bashrc` /
  `newgrp docker` เป็นข้อแรกเมื่อจำเป็น
- **`install.sh` ไม่แนะให้ `set-key` ตอนเลือก provider แบบ OpenAI-compatible** — endpoint ในองค์กร
  ส่วนใหญ่ไม่ต้องใช้ key แต่ข้อความเดิมทำให้เข้าใจว่าตั้งค่าไม่สำเร็จ
- **`install.sh` ปิด banner ระหว่างเรียก `lmds`** (`LMDS_NO_BANNER=1`) — เดิม banner ขึ้นกลางการติดตั้ง
  หลายรอบจนกลบผลการตรวจเครื่อง
- **เวอร์ชันมี source of truth เดียว** — hatch dynamic version อ่านจาก `src/lmds/__init__.py`
- **`install.sh` ลองติดตั้ง extra `keyring` ให้** (เดิม key ตกไฟล์ 0600 เสมอโดยผู้ใช้ไม่รู้ตัว)
- **เอกสารทั้งหมดไล่ปรับให้ตรงกับโค้ด** — `docs/INSTALL.md` ขยายจาก 211 เป็น 520+ บรรทัด
  (ที่เก็บไฟล์/ดิสก์, pre-pull image, proxy/air-gapped, ใช้โมเดล local เป็นสมองแบบละเอียด,
  โมเดลถูกดึงมาและรันยังไง, smoke test) · README/USAGE/CLI_SPEC/PRD/ROADMAP แก้จุดที่ไม่ตรงโค้ด

- **port การปรับปรุงจาก single → stacked** — `verify-files` ตรวจ shard ทีละไฟล์ + ขนาดตรง Hub
  (เดิมนับจำนวนอย่างเดียว ซึ่งหยาบกว่าฝั่ง single ทั้งที่ stacked มีขั้น rsync ข้ามเครื่องเพิ่มอีกจุด
  ที่ไฟล์ขาดได้), คำเตือน endpoint ไม่มี API key, และ help ภาษาอังกฤษพร้อมหัวข้อ **API TOKEN**
  · ยังไม่ port: `runtime_assets` และ `wait-health` (ดู Known gaps)

### Known gaps (fleet)

- hub ยังไม่เก็บ cluster IP **ของตัวเอง** ในทะเบียน (ตัวเองไม่ได้อยู่ในทะเบียน) — ใช้ค่าที่ตรวจพบตอนเขียน `cluster.env`
- `lmds deploy` ยังไม่ push bundle ไปติดตั้งบน node ให้ — node ต้องมี LMDS อยู่ก่อน
- กลุ่ม stacked > 2 เครื่อง แสดงผลได้ แต่ `--write` ต้องระบุ `--worker` เอง (template เป็น head+worker คู่เดียว)
- fabric detection มีเทสครอบด้วย sysfs จำลอง — **ยังไม่ได้ยืนยันกับ ConnectX บนเครื่องจริง**

### Known gaps

- **stacked ยังไม่เคยรันจริงจาก bundle ที่ LMDS สร้าง** — reference v8.2 เคย hardware-validated
  (2026-07-22) แต่นั่นคือสคริปต์เขียนมือ · ตัวที่ generate ยังเป็น `static-validated` เท่านั้น
- **`runtime_assets` ยังไม่รองรับใน stacked** — ต้อง sync ไฟล์ plugin ไป worker และ mount ทั้งสอง node
  ทำครึ่งทางจะแย่กว่าไม่ทำ (head มี plugin แต่ worker ไม่มี = พังตอน start แบบไล่ยาก)
- **`wait-health` ยังไม่มีใน stacked** — ฝั่ง stacked มี `STARTUP_TIMEOUT` ยาวกว่าอยู่แล้ว ความจำเป็นน้อยกว่า

### Added (รอบย่อย)

- **`lmds smoke`** — พิสูจน์ว่า bundle รันได้จริง ไม่ใช่แค่สคริปต์ถูก:
  `download → verify-files → start → test-text → stop` · ล้มขั้นไหนหยุดตรงนั้น ·
  **หยุด server เสมอแม้ล้มกลางทาง** · `--on <เครื่อง>` รันข้ามเครื่องได้
- **`lmds rebuild`** — สร้าง bundle เดิมใหม่ด้วยตรรกะปัจจุบัน โดยเก็บค่าที่เคยตัดสินใจไว้
  (context/flags/target/GGUF) จาก `MODEL_PROFILE.yaml` และไม่เรียก LLM ซ้ำ ·
  ใช้ตอน image ที่ tag ถูกถอน หรือ template ใหม่มีตัวกันพลาดที่ของเก่าไม่มี
- **ย่อการ์ดเครื่องแล้วยังเห็น CPU / RAM / VRAM / GPU** — ชิปสรุปในหัวการ์ด ใช้เกณฑ์สี
  เดียวกับเกจข้างใน · อัปเดตแม้ตัวการ์ดถูกล็อกอยู่
- **ส่ง bundle ไปรันบนเครื่องอื่นได้** — `lmds node push <เครื่อง> <slug>` และปุ่ม
  *Run on another machine* ในแท็บ manage · wizard สร้าง bundle ลงเครื่องที่เปิดหน้าเว็บเสมอ
  ซึ่งบน controller ที่ไม่มี GPU แทบไม่มีประโยชน์ · ส่ง ZIP แทนสั่งให้ปลายทาง deploy เอง
  เพราะแผนที่ผู้ใช้อนุมัติต้องเป็นตัวเดียวกับที่ไปรัน
- **โมเดลบนเครื่องอื่นได้ชุดควบคุมเท่ากับโมเดลในเครื่อง** — เดิมตั้งได้แค่ port/context/gpu-util
  ส่วนในเครื่องตั้ง slots/bind/API key ได้ และมีชุดทดสอบครบ ทั้งที่เป็น controller ตัวเดียวกัน
  · node เปลี่ยนมาส่งค่าเป็น **env** เหมือน local (`jobs.controller_env`) และตรวจค่าด้วย
  `jobs.clean_options()` ตัวเดียวกันทั้งสองทาง · เพิ่ม endpoint สั่งคำสั่งของ controller
  ข้ามเครื่อง → ชุดทดสอบ + กลุ่ม stacked ครบ
- **cluster IP อยู่ในการ์ดของเครื่องนั้น + รั้วสีจับคู่ที่ stacked ได้** — เดิม cluster IP ของทุกเครื่อง
  กองรวมกันเป็นตารางท้ายหน้า อ่านแล้วไม่รู้ว่าแถวไหนของเครื่องไหนถ้าไม่ไล่อ่านชื่อทีละบรรทัด
  (ผู้ใช้จริงรายงาน) · ตอนนี้แถบ fabric / cluster IP / ชื่อคู่อยู่ใต้ชื่อเครื่องนั้นเลย · เครื่องที่จับคู่
  stacked ได้ถูกจัดให้อยู่ติดกันแล้วคร่อมด้วยรั้วสี + ป้าย `CLUSTER A/B` สีเดียวกัน · **ลบตารางเดิมทิ้ง**
  เพราะข้อมูลเดียวกันอยู่สองที่คือต้นเหตุความสับสน · ปุ่ม *Check cluster* ย้ายมาอยู่หัวข้อ *Other machines*
- **ระบบสีของทั้งหน้า** — ตระกูลสีเดียวไล่เฉด (ฟ้า → คราม → ม่วง → ชมพู) แทนพื้นดำแบน:
  พื้นหลังมีแสงจางสองมุม · การ์ด GPU และ *กี่ตัวรันอยู่* เป็นการ์ดไล่เฉดเต็มใบ · เกจทุกตัวใช้ stroke
  ไล่เฉด (นิยาม `<linearGradient>` ครั้งเดียวทั้งหน้า) · หัวข้อมีขีดสีนำ · ปุ่มหลักเป็นปุ่มไล่เฉด
  · **ความหมายของสียังเหมือนเดิมเป๊ะ** — เขียว/เหลือง/แดง = ปกติ/ใกล้เต็ม/เต็ม ไม่ได้ถูกกลืนไปกับ
  สีตกแต่ง · เพิ่มเทสว่า `url(#id)` ทุกตัวที่เกจอ้างถึงมี gradient รองรับจริง (ไม่งั้นเส้นเกจหายเงียบ ๆ)
- **ช่องกรอกแยกจากพื้นหลังเสมอ** — ผู้ใช้รายงานว่าพื้นหลังไปเสมอกับช่องกรอกจน "ดูพลาดได้"
  ซึ่งเป็นเรื่องกรอกผิดช่อง ไม่ใช่เรื่องความสวย · ลดแสงพื้นหลังลงกว่าครึ่ง **และ** ให้ช่องกรอกใช้
  ผิวจมลงไป + เงาใน + ขอบเข้มกว่าการ์ด + เปลี่ยนสีขอบตอนโฟกัส — แก้สองทางพร้อมกัน
- **หน้า login ของ GUI + ตั้ง token เองได้** — เดิม token อยู่ใน URL ซึ่งไปโผล่ใน history
  ของเบราว์เซอร์, log ของ proxy และ referrer · ตอนนี้ลิงก์ล้วน ไม่มี token และหน้าเว็บมีช่อง
  ให้กรอกก่อนวาดอะไร (เดิมโหลดโครงหน้าขึ้นมาก่อนแล้วค่อยพังตอนเรียก API คนที่ไม่มีสิทธิ์
  จึงเห็นชื่อเครื่อง) · ผ่านแล้วเบราว์เซอร์จำให้ มีปุ่ม Sign out
  · ที่มาของ token: `--token` → `$LMDS_WEB_TOKEN` → ที่จำไว้ → **ถามตอนสตาร์ตครั้งแรก**
  (Enter = สุ่มให้ · กรอกเองได้ ≥ 8 ตัว ไม่จำกัดชนิดตัวอักษร) → สุ่มให้เมื่อไม่มี tty
  · `?token=` ยังใช้ได้เพื่อความเข้ากันได้ แต่ถูกลบออกจากแถบที่อยู่ทันทีที่เปิด
- **กันเดา token** — ผิดติดกันเกิน 5 ครั้งจาก IP เดียวกันเริ่มหน่วงแบบทวีคูณ (สูงสุด 60 วินาที)
  คนพิมพ์ผิดไม่โดนลงโทษ บอตยิงรัวไม่คุ้ม · ล็อกอินผ่านล้างตัวนับ
- **`remove` สั่งจากหน้าเว็บได้แล้ว แบบมีขั้นยืนยันที่มีความหมาย** — กดครั้งแรก = `--dry-run`
  เห็นรายการ+ขนาดจริง แล้วถึงมีปุ่ม "ยืนยันลบถาวร" · server ต้องได้ค่ายืนยันที่ตรงกับ slug เป๊ะ
  (`yes`/`true` ไม่ผ่าน) · เพิ่ม `lmds remove --dry-run` ให้ใช้จาก CLI ได้ด้วย
- **กราฟ CPU / หน่วยความจำ / VRAM / ดิสก์** — เดิมเครื่องอื่นแสดงเป็นชิปข้อความ ส่วนเครื่องนี้
  เป็นแถบ คนละภาษาสองแบบในหน้าเดียว ทั้งที่การ์ด GPU ใต้มันเป็นเกจอยู่แล้ว · ตอนนี้เป็นเกจชุดเดียวกัน
  ทั้งสองฝั่ง พร้อมตัวเลขจริงใต้ทุกเกจ · สีเตือนก่อนของจะหมด (หน่วยความจำ ≥75%/≥90% ·
  ดิสก์กลับด้าน เหลือ ≤15%/≤5%) · unified ไม่มีเกจ VRAM แยกเพราะนับซ้ำกับ RAM
- **ลิงก์หน้าเว็บอยู่ยาว bookmark ได้** — token ถูกจำไว้ที่ `~/.config/lmds/web-token` (0600)
  และใช้ซ้ำทุกครั้งที่เปิด · restart/stop แล้วเปิดใหม่ก็ยังเป็นลิงก์เดิม เปลี่ยนเมื่อสั่ง `--new-token`
  หรือ `--token` เท่านั้น · เดิมสุ่มใหม่ทุกครั้ง ผู้ใช้ต้องกลับไปหา terminal ทุกรอบ
- **ตั้ง port / context / gpu-util ตอนสั่งรันโมเดลบนเครื่องอื่นได้จากหน้าเว็บ** — โมเดลในเครื่องมี
  แท็บ manage อยู่แล้ว แต่โมเดลบนเครื่องอื่นไม่มีเลย ต้อง ssh ไปแก้ `.sh` เอง ซึ่งขัดกับเหตุผล
  ที่มีหน้าเว็บตั้งแต่แรก · gpu-util ขึ้นเฉพาะ engine ที่รองรับจริง · ค่าจำไว้ในเบราว์เซอร์
  ไม่เขียนทับ bundle ปลายทาง · **server ตรวจค่าเอง** (ช่วงเดียวกับที่ controller ตรวจ) เพราะค่า
  พวกนี้ถูกต่อเป็นคำสั่งที่รันผ่าน SSH · ส่ง option ไปกับคำสั่งที่ไม่รับมัน = 400 ไม่ใช่เงียบ ๆ ทิ้ง
- **เมนูคำสั่งต่อโมเดลบนเครื่องอื่น** — เดิมโมเดลบนเครื่องอื่นมีแค่ `start`/`doctor` ทั้งที่ CLI ทำได้
  มากกว่านั้น · เพิ่มปุ่ม **⋯** ต่อโมเดล กาง `restart` · `doctor` · `logs` · `repair` ·
  `enable`/`disable` — ปุ่มขึ้นตามสถานะจริงของโมเดลนั้น · allowlist ฝั่ง server เพิ่ม
  `logs` (บังคับ `-n 300`) `enable` `disable` · **`remove` จงใจไม่อยู่ในเมนู** เพราะต้องใช้ `-y`
  ซึ่งข้ามหน้ายืนยันที่แสดงรายการ+ขนาดก่อนลบ weight หลายสิบ GB (มีเทสกันไม่ให้หลุดเข้ามา)
- **gate ตรวจ syntax ของ JS ในหน้าเว็บ** — JS พังตัวเดียว = หน้าขาวทั้งหน้าโดยที่เทส API
  ยังเขียวหมด · `node --check` ทุก `<script>` (ข้ามถ้าเครื่องไม่มี node)

### Fixed

รอบย่อยนี้มาจากการใช้งานจริงบน controller (Ubuntu VM) + dgx-msi — ทุกข้อเป็นเคสที่ผู้ใช้ทำตาม
คำแนะนำของตัวโปรแกรมเองแล้วเจอทางตัน

- **ชุดทดสอบให้คะแนนเซิร์ฟเวอร์ของโมเดลอื่น** — ทุก bundle ตั้งต้นที่พอร์ต 8000 เหมือนกัน ·
  `test-text` ของ gemma-4-31b ได้คำตอบกลับมาพร้อม `"model":"Qwen3-Coder-30B-A3B-Instruct"`
  แล้วรายงานว่า "ผ่าน" ทั้งที่ทดสอบคนละโมเดล (ตัวที่รันอยู่ก่อนบนพอร์ตนั้น)
  · controller ทุก template มี `assert_our_server()` อ่าน `/v1/models` ก่อนยิงทดสอบ ชื่อไม่ตรง
  = หยุดพร้อมบอกว่าใครยึดพอร์ตอยู่ · อ่านไม่ได้ = ไม่ฟันธง ปล่อยผ่าน (ไม่สร้าง false alarm)
  · bundle ที่สร้างไปแล้วไม่มีตัวตรวจนี้ หน้าเว็บจึงติดป้ายแดง `พอร์ตชนกับ <ชื่อ>` ให้แทน
- **`stop_refresher()` บอกว่าหยุดแล้วทั้งที่ยังไม่หยุด** — ตั้ง event แล้วคืนทันที thread จึงเขียน
  ผลลง cache หลังผู้เรียกคิดว่าหยุดไปแล้ว · ตอนนี้รอ thread จบจริง
- **ป้าย autostart แสดงสถานะไม่จริงกับทุกโมเดล** — `autostart` เป็นสตริง
  `enabled|disabled|absent|n/a` ซึ่ง**ทุกตัวเป็น truthy ใน JS** · หน้าเว็บเช็ก `m.autostart ? …`
  จึงติดป้าย "autostart" ให้ทุกโมเดลและเสนอปุ่ม `disable` ทั้งที่ไม่เคยเปิดเลย
  · เทียบ `=== "enabled"` ตรง ๆ และเครื่องที่ไม่มี systemd (`n/a`) ไม่มีปุ่มให้กด
- **`disable` รายงานว่าสำเร็จทั้งที่ไม่ได้ทำ** — `disable_autostart()` กลืน error ของ `sudo`
  ทุกตัวแล้วคืนค่าสำเร็จเสมอ · sudo ที่ขอรหัสผ่านไม่ได้ (ถูกเรียกผ่าน SSH จาก hub) จึงกลายเป็น
  "ปิด autostart แล้ว" ทั้งที่ยังเปิดอยู่ — ผู้ใช้จะรู้ตัวอีกทีตอน reboot แล้วโมเดลเด้งขึ้นมาเอง
  · ตอนนี้ตรวจสถานะจริงหลังรัน และบอกตั้งแต่แรกถ้าไม่มี unit ให้ปิด
- **`lmds restart <slug> --port 8001` รับ flag แล้วทิ้งเงียบ** — การแก้ passthrough รอบก่อน
  ไปโดนแต่ `start` (ตัวแปรคนละชื่อ) · ผู้ใช้เห็น "restarted" ทั้งที่ port ไม่เปลี่ยน ซึ่งแย่กว่า error
  เพราะไม่มีอะไรบอกว่าพลาด
- **`lmds logs` ของโมเดลที่ยังไม่เคยรัน โยน `tail: cannot open …` ดิบ ๆ** — อ่านเหมือนระบบพัง
  ทั้งที่แค่ยังไม่เคยสตาร์ต · บอกตรง ๆ พร้อมคำสั่งที่ต้องทำก่อน
- **`lmds remove` ผ่าน SSH ตอบแค่ `Aborted.`** — ไม่มี terminal ให้ยืนยัน ผู้ใช้จึงเห็นเหมือน
  คำสั่งทำงานแล้วไม่มีอะไรเกิดขึ้น · ตอนนี้ exit 2 พร้อมบอกว่าต้องใช้ `--dry-run` ดูก่อนแล้วเติม `-y`
- **โมเดลที่โหลดครบแล้วขึ้น "not downloaded" ตลอดกาล ปุ่ม start ไม่ขึ้น** — doctor นับ
  `projector_files` (mmproj) เป็นไฟล์บังคับ **และบังคับครบทุก precision** (BF16+F16+F32) ทั้งที่
  `llama-server` รับ `--mmproj` ได้ไฟล์เดียว และ controller ก็ไม่ได้โหลด mmproj มาด้วยซ้ำ
  → เรียกร้องไฟล์ที่ไม่มีใครจะโหลดให้ (gemma-4-31b-it-gguf บน dgx-veerasiam โหลดครบ 35 GB แล้ว)
  · แก้: แยกไฟล์ที่ขาดไม่ได้ (weight หลัก = FAIL) ออกจากไฟล์ทางเลือก (mmproj ขาด = **WARN**
  "โมเดลจะรับแต่ข้อความ" ไม่บล็อก) · มี precision ใดตัวหนึ่งก็พอ · `weights_present()` ใช้ตัวตรวจ
  ชุดเดียวกัน ป้าย "not downloaded" บนหน้าเว็บจึงหายตามไปด้วย
- **หน้าเว็บวาดทับตอนกำลังพิมพ์ จนกรอก port/context ไม่ทัน** — SSE ส่ง snapshot ทุก ~1 วิ แล้ว
  เขียนทับ body ของแถวเครื่องทั้งก้อน ตัวเลขที่พิมพ์ไปแล้วจึงหายทุกวินาที · หยุดวาดทับแถวที่
  **กางเมนูค้างอยู่ หรือมีเคอร์เซอร์อยู่ในช่องกรอก** จนกว่าผู้ใช้จะปิดเอง — และขึ้น `paused · Ns ago`
  บอกว่าตัวเลขที่เห็นเริ่มเก่า แทนที่จะเงียบไปเฉย ๆ
- **`lmds web --restart` ฟ้อง "พอร์ตไม่ว่าง" จากตัวที่ตัวเองเพิ่งฆ่า** — SIGTERM ไม่ได้คืน socket
  ทันที · รอให้ว่างจริงก่อนสตาร์ตใหม่
- **หน้าเว็บ "ใช้ได้บ้างไม่ได้บ้าง" แล้วสั่งรันใหม่ก็ error** — `lmds web -b` รอบสองขึ้นไป uvicorn
  bind ไม่ได้ (`address already in use`) แล้วตายใน 0.2 วินาที ซึ่ง `Popen` มองว่าสำเร็จ · CLI จึงเขียน
  PID ของศพทับ `web.pid` แล้วพิมพ์ token **ใหม่** ให้ผู้ใช้ ทั้งที่ตัวที่เสิร์ฟจริงเป็นตัวเก่าซึ่งถือ
  token คนละตัว → เปิดลิงก์ที่เพิ่ง copy มาแล้วเจอ `A token is required` · และ `lmds web --stop`
  ฆ่า PID ที่ตายไปแล้ว รายงานว่าสำเร็จ ทั้งที่ของจริงยังรันอยู่
  · แก้: จำ pid/port/bind/token ไว้ที่ `~/.lmds/run/web.json` (0600) — รันซ้ำจะพิมพ์ลิงก์ของ
  *ตัวที่เสิร์ฟจริง* แทนการสตาร์ตซ้อน · `-b` รอจนรับ connection ได้จริงก่อนบอกว่าสำเร็จ ตายก็พิมพ์
  ท้าย log ให้ · `--stop` ตรวจ cmdline ก่อนฆ่าเผื่อ PID ถูกใช้ซ้ำ · เพิ่ม `--status` / `--restart`
  · หน้า 401 เดิมบอก "open the link that lmds web printed" ซึ่งผู้ใช้ทำอยู่แล้ว — เปลี่ยนเป็นบอกว่า
  token ไม่ตรงกับตัวที่รันอยู่ แล้วชี้ไป `lmds web --status`

- **`lmds start <slug> --port 8001` ตอบ `No such option: --port`** — ทั้งที่ controller ของ bundle
  รองรับ flag นี้อยู่แล้ว · `start`/`restart` เปิด `ignore_unknown_options` แล้วส่ง flag ที่ไม่ใช่ของ
  `lmds` ต่อให้ controller ตรง ๆ — LMDS ไม่พยายามรู้จัก flag ทุกตัวเพราะแต่ละ engine มีไม่เท่ากัน
  และเปลี่ยนตามเวอร์ชัน · คำแนะนำใน `lmds ps` / `lmds list` แสดงตัวอย่างการส่ง flag ด้วยแล้ว
- **doctor บอกว่ายังไม่ได้ download ทั้งที่ weight อยู่ครบ** — `_weight_paths()` ดูแต่ `$HF_HOME/hub/`
  ส่วน weight ที่โหลดด้วย HF รุ่นเก่าอยู่ที่ `$HF_HOME/models--X` (เจอกับ DeepSeek V4 บน head node)
  · ตรวจทั้งสองเลย์เอาต์ และถ้ามี snapshot ใดก็ตามอยู่จริงก็ถือว่ามีแล้ว
- **กด doctor บนหน้าเว็บแล้วไม่มีอะไรเกิดขึ้น** — SSE ที่เพิ่งเพิ่มเข้ามา: snapshot รอบถัดไป (ทุก ~1 วิ)
  เขียนทับเนื้อในการ์ด node ทับผลลัพธ์ที่เพิ่งได้มา · ผลลัพธ์ที่ผู้ใช้สั่งเองถูก "ปัก" ไว้
  (`pinnedOutput`) จนกว่าจะกดปิด — snapshot อัปเดตแค่ส่วนที่ผู้ใช้ไม่ได้กำลังอ่านอยู่

- **เอกสารบอกคำสั่งที่ใช้ไม่ได้** — runbook เขียน `lmds node run <n> run-controller …` พร้อมหมายเหตุ
  ว่า "ยังไม่มีใน LMDS" · เขียนใหม่ทั้งฉบับให้ตรงกับคำสั่งจริง + เพิ่มเทสที่ตรวจว่าทุกคำสั่งใน
  หน้าเว็บมีอยู่จริงใน CLI (หน้าเว็บเคยแนะนำ `lmds deploy --topology stacked` ที่ไม่มีอยู่)
- **เทสเขียนทะเบียนลง `~/.lmds/run` ของเครื่องจริง** — `conftest` แยก `LMDS_CONFIG_DIR` แต่ลืม
  `LMDS_RUN_ROOT` · เทสทิ้งรายการค้างไว้ให้ผู้ใช้เห็นในหน้าเว็บ

- **stacked หา weight ไม่เจอเมื่อ HF cache เป็นเลย์เอาต์เก่า** — `$HF_HOME/models--X` (ไม่มี `hub/`)
  · controller ตรวจเจอทั้งสองแบบอยู่แล้ว แต่ vLLM ในคอนเทนเนอร์มองแค่ `hub/` จึงตาย
  `LocalEntryNotFoundError` ทั้งที่ `verify-files` เพิ่งบอกว่า 46 shards ครบ · ตั้ง `HF_HUB_CACHE`
  ให้ตรงกับของจริงทั้ง head และ worker — **ไม่ต้องย้ายไฟล์ของผู้ใช้**
- **DeepSeek V4 ตายตอน load_model** — สถาปัตยกรรมนี้ใช้ attention layout `fp8_ds_mla`
  ที่บังคับ kv-cache เป็น fp8 (`AssertionError: only supports fp8 kv-cache, got auto`)
  · เพิ่มตาราง `ARCH_REQUIREMENTS` ใน rule-based สำหรับข้อบังคับระดับสถาปัตยกรรมที่ไม่มี LLM ไปค้นให้
- **ล็อก runtime image ใช้ร่วมกันทั้งเครื่อง** (`$HF_HOME/.lmds-stacked-image-id`) — เครื่องเดียว
  รัน stacked หลายตัวที่ใช้คนละ image ไม่ได้ ตัวที่สองตายด้วย "image ต่างจากที่ lock ไว้"
  · แยกเป็นล็อกต่อ bundle
- **`lmds node run` กลืน flag ของคำสั่งปลายทาง** — `node run x logs y -n 100` ตอบ `No such option: -n`
- **Jinja หลุดเข้าไฟล์ผลลัพธ์ของ stacked controller** — `{% if report.gated %}` และ
  `{% if shard_files %}` ถูกวางไว้ใน `{% raw %}` จึงไม่เคยถูกแปลง สคริปต์ที่ส่งให้ผู้ใช้จึงมีบรรทัด
  `{%: command not found` และ **ไม่มีการตรวจ shard รายไฟล์เลย** · `bash -n` จับไม่ได้เพราะเป็น
  bash ที่ syntax ถูกต้อง — เจอตอนรัน `verify-files` บน DGX Spark จริง
- **gate ใหม่ `template-rendered`** — ปฏิเสธ bundle ที่มี Jinja tag เหลืออยู่ (กันคลาสบั๊กนี้ทั้งคลาส
  ไม่ใช่แค่เคสนี้) · quality gates เพิ่มเป็น 10 ด่าน
- **`install.sh` ล้มเมื่อรันซ้ำเพื่ออัปเดต** (`ensurepip ... returned non-zero exit status 1`)
  — venv เดิมอาจถูกสร้างด้วย python คนละตัว (เช่นเครื่องที่มี conda) การรัน `python3 -m venv`
  ทับของเดิมจึงพัง · ใช้ `--clear` เสมอและตายพร้อมบอกวิธีแก้ถ้าสร้างไม่ได้
  — พบตอนอัปเดต DGX Spark จริงสองเครื่อง ซึ่งเป็นทางอัปเดตที่เอกสารบอกไว้เอง

- **โมเดล multimodal GGUF ถูกเสิร์ฟเป็น text-only แบบเงียบ ๆ ทุกตัว** (เคสจริง:
  `unsloth/gemma-4-12b-it-GGUF` บน RTX 5090, 2026-08-03) — `plan.multimodal.projector_files`
  ไปถึงแค่ `SPECIAL_FILES.md` เท่านั้น controller ไม่เคยเห็นค่านี้เลย ผลคือ `download` โหลดไฟล์เดียว,
  `verify-files` ผ่าน, `start` ผ่าน, `/health` เขียว — แต่ `llama-server` ไม่ได้รับ `--mmproj`
  จึงรับแต่ข้อความ **ไม่มี error ให้เห็นสักจุด** · กระทบทั้ง DGX Spark (native) และ RTX (docker)
  เพราะใช้ template llama.cpp ตัวเดียวกัน — ที่ไม่เคยเจอเพราะโมเดลที่ hardware-validated ทั้งสามตัว
  เป็น text-only หรือเป็น vLLM (vision tower อยู่ใน safetensors อยู่แล้ว จึงไม่กระทบ)
  - ไฟล์ mmproj ถูกผนวกท้าย `MODEL_FILES` → `download`/`verify-files` (ขนาด + SHA-256) ครอบคลุมเอง
    · `MODEL_FILE` ยังเป็น weight เพราะ mmproj ต่อท้ายเสมอ
  - `server_args` ส่ง `--mmproj` จริง · env `MMPROJ_FILE` ตั้งว่างได้ถ้าอยากเสิร์ฟแบบข้อความล้วน
  - `harden_plan` บังคับ mmproj ให้ตรงไฟล์ที่มีจริงใน repo — ครอบคลุมทั้งกรณี LLM เดาชื่อผิด (เคยทำให้
    URL 404) และกรณี `--no-llm` ที่ไม่มีใครประกาศ (เปิด multimodal ให้เองเมื่อ repo มี mmproj,
    เลือกไฟล์เล็กสุด BF16 < F16 < F32) · `--mmproj` ถูกตัดจาก `extra_flags` เสมอ เพราะ path เป็นของ
    controller (native/docker คนละที่)
  - **gate ใหม่ `multimodal-assets`** (รวมเป็น 9 ด่าน) — profile ประกาศ mmproj แต่ controller ไม่โหลด
    หรือไม่ส่ง `--mmproj` = ไม่ผ่าน ไม่มี ZIP · bundle ที่มีบั๊กนี้เคยผ่าน gates ครบทุกด่าน
- **gated repo: `download` โยน traceback ของ Python 60 บรรทัดแทนที่จะบอกว่า "ยังไม่ได้ตั้ง token"**
  (เคสจริง `meta-llama/Llama-3.1-8B-Instruct` บน RTX 5090, 2026-08-03) — controller ตรวจ `HF_TOKEN`
  ก่อน download แล้ว die พร้อมขั้นตอนแก้ 3 ข้อ · เปิดเฉพาะ repo ที่ `gated` จริงตาม Hub API
- **token ที่พิมพ์ตอน `lmds deploy` ใช้ได้แค่ขั้นวิเคราะห์ แต่ไม่มีใครบอก** — ผู้ใช้พิมพ์ token ถูก
  ต้อง bundle ออกมาสวยงาม แล้วไปเจอ 401 ตอน `download` เพราะ controller อ่านจาก env `HF_TOKEN`
  เท่านั้น (เจตนา: ไม่ฝัง secret ลง bundle) · ตอนนี้บอกทันทีหลัง inspect พร้อมสองทางเลือก
  (`lmds config set-hf-token` หรือ `export HF_TOKEN=`)
- **`download` ล้มเมื่อ Hub ใช้ Xet backend** — `RuntimeError: Unable to parse string as hex hash value`
  กับ repo ตระกูล Llama · download รันในคอนเทนเนอร์ env บน host จึงไม่ถึงข้างใน — ส่ง
  `HF_HUB_DISABLE_XET` เข้าไปให้ และ**ลองซ้ำอัตโนมัติ**เมื่อรอบแรกล้ม (ไฟล์ที่โหลดแล้วยังอยู่ resume ต่อ)
- **help ของ controller vLLM: บรรทัด `start` หลุดการย่อหน้าไปชิดขอบ** — `{% raw %}{% endif -%}{% endraw %}` ของ Jinja
  กิน whitespace ของบรรทัดถัดไป · กระทบ 3 จุด (help, case dispatch, `docker_args+=(--entrypoint …)`)
  · เทสใหม่ไล่ตรวจการย่อหน้าในบล็อก COMMANDS ทุก template
- **โมเดล llama.cpp โหมด docker ถูกนับสองครั้งใน `lmds ps` / `lmds list`** (เจอจริงบน RTX 5090,
  2026-08-03) — process ใน container มองเห็นได้จาก process table ของ host ด้วย `_orphan_native`
  จึงเก็บมันมาเป็น "orphan" อีกแถว โดยใช้ค่า `--alias` เป็น slug ทำให้ดูเหมือนคนละโมเดล และ
  สั่ง `stop`/`logs` ตามชื่อนั้นไม่ได้ · กรองด้วย `/proc/<pid>/cgroup` + กันซ้ำด้วยพอร์ตอีกชั้น
- **`test-text` ดูเหมือนพังกับโมเดลสาย reasoning — ทั้ง 3 template** — `max_tokens: 64` ถูก
  chain-of-thought กินหมดก่อนจะได้ตอบ ผู้ใช้เห็นคำตอบว่างกับ `finish_reason: "length"`
  แล้วนึกว่าโมเดลเสีย · เจอสองรอบวันเดียวกัน: gemma-4-12b-it ฝั่ง llama.cpp (`reasoning_content`
  แยก field) แล้ว Qwen3-8B ฝั่ง vLLM (`<think>` อยู่ใน `content`) — รอบแรกแก้เฉพาะ llama.cpp
  ทั้งที่บั๊กเดียวกันอยู่ใน vLLM ทั้ง single และ stacked ด้วย · เพิ่มเป็น 512 ทุกตัวและสรุปผลเป็น
  ภาษาคนต่อท้าย โดยแยก "ยังคิดไม่จบ" ออกจาก "ตอบว่างจริง ๆ" · เทสคุมทั้ง 3 template แล้ว
- **`install.sh` จบเงียบกลางคันบนระบบที่ `df` ไม่รองรับ `--output`** — บรรทัดตรวจดิสก์เป็นคำสั่ง
  สุดท้ายของ branch และเจอ `pipefail` เข้าไปด้วย ทำให้ `set -e` ฆ่าสคริปต์ทิ้งก่อนถึงขั้นตั้ง
  provider/completion โดยไม่มี error ให้เห็น (เจอตอนทดสอบ installer นอก GNU coreutils)
- **`model.safetensors.index.json` ของ MoE/NVFP4 ชนเพดาน 4 MB จน deploy ไม่ได้**
  (เคสจริง: `w341e/Qwen3.5-122B-A10B-abliterated-NVFP4`) — index โตตาม *จำนวน tensor* ไม่ใช่ขนาดโมเดล
  แยก `INDEX_FILE_CAP` (64 MB) ออกจาก `SMALL_FILE_CAP` (4 MB) และแยก error ของขนาดไฟล์ metadata
  ออกจาก "ปัญหาเครือข่าย/Hub" ที่ทำให้ไล่ผิดทาง
- **`pytest` ตรง ๆ collect ไม่ผ่าน** — เพิ่ม `tests/__init__.py` (เทสหลายไฟล์ import helper กันเอง
  ผ่าน `tests.*` · เดิมผ่านเฉพาะเมื่อรัน `python -m pytest`)
- **สัญลักษณ์ ⚠ ใน `lmds list` ทับสถานะ running** — โมเดลที่รันอยู่แต่ bundle ถูกลบเคยแสดงเป็น ⚠
  แทน ● · ตอนนี้ ⚠ ขึ้นเฉพาะตอนหยุดอยู่ (ซึ่งเป็นตอนที่ start/restart ใช้ไม่ได้จริง)
- **`lmds ps` / `lmds list` ไม่บอกว่าเอาอะไรไปสั่ง** — ตอนนี้พิมพ์คำสั่งจริงพร้อม slug ในตารางให้ copy ได้เลย

### Validated

- 🎉 **DeepSeek-V4-Flash-NVFP4 ผ่านบน DGX Spark 2 เครื่องผ่าน LMDS** — โมเดล MoE 157 GB (46 shards)
  · **ต้องถูกพร้อมกัน 6 อย่างถึงจะ start ขึ้น** และไม่มีอันไหนบอกสาเหตุตรง ๆ: image ที่มี kernel
  ของ DeepSeek V4 · `HF_HUB_CACHE` ตรง cache layout · `kv-cache-dtype nvfp4_ds_mla` ·
  **`cudagraph_mode PIECEWISE`** (ตัวสุดท้ายที่ติด — `Expected 7 but got 8 arguments`) ·
  ล็อก image ต่อ bundle · `clear-fi-cache` ที่ลบไฟล์ของ root ได้
  · ทั้งหมดอยู่ในสูตรแล้ว — ครั้งต่อไปคำสั่งเดียวจบ ไม่ต้องมี API key

- 🎉 **stacked (multi-node) ผ่านบนฮาร์ดแวร์จริงเป็นครั้งแรก** — `meta-llama/Llama-3.3-70B-Instruct`
  บน **DGX Spark 2 เครื่อง** (gigabyte01 + gigabyte02) ผ่าน LMDS ตั้งแต่ `deploy` จนถึง `test-text`:
  `prepare-runtime → verify-files (30 shards + ขนาดตรงกับ Hub) → sync-worker → verify-worker →
  start → test-text` · vLLM 26.05 (NGC), TP=2 nnodes=2, **`mp` backend ไม่ใช้ Ray**,
  NCCL ผ่าน RoCE `enp1s0f1np1`/`rocep1s0f1` ที่ระบบหาให้เอง, context 65,536, โหลด 8 นาที,
  `/health` ผ่าน, `test-text` ตอบถูก
  · **คำตอบของคำถามค้างเรื่อง Ray**: vLLM native multi-node (`--nnodes/--node-rank/--headless`)
  ใช้แทน Ray cluster ได้จริงบน DGX Spark — ชิ้นส่วนน้อยกว่า ไม่ต้องมี Ray/tmux/run_cluster.sh
  · การรันจริงครั้งนี้เจอบั๊ก 3 ตัวที่ static gate จับไม่ได้ (head ไม่เคย start, Jinja หลุด,
  `node run` กลืน flag) — ดูหัวข้อ Fixed

- **hardware-validated ตัวที่สอง**: `Qwen3.5-122B-A10B-abliterated-NVFP4` (safetensors + NVFP4 + MoE)
  บน DGX Spark เครื่องเดียว — vLLM 0.26.0, FLASHINFER_CUTLASS NvFp4 MoE backend, context 65,536,
  `/health` ผ่าน (ตัวแรกคือ Qwen3-Coder-30B-A3B GGUF native build, 2026-07-21)
- 🎉 **hardware-validated ตัวที่หก — เกณฑ์ MVP ของเฟส 1 ครบทุกข้อ**:
  `meta-llama/Llama-3.1-8B-Instruct` (**gated repo** — ข้อสุดท้ายที่เหลือ) บน RTX 5090 —
  vLLM 0.26.0, `/health` ผ่านที่ context 65,536, `test-text` ตอบถูก (`2+2 เท่ากับ 4`)
  · ระหว่างทาง `verify-files` จับ download ที่ค้างจาก Xet ได้เอง (`ไฟล์จำเป็นหายไป: tokenizer.json`)
  ก่อนจะหลุดไปพังตอน `start` — ด่านนี้ทำงานตามที่ออกแบบไว้
  · รวม hardware-validated **6 ครั้ง บน 2 เครื่อง** ครบทั้ง 4 ช่องของเมทริกซ์ engine × สถาปัตยกรรม
  (llama.cpp/vLLM × ARM64-unified/x86_64-discrete)
- **hardware-validated ตัวที่ห้า — ปิดตระกูล *dense safetensors* และเส้นทาง *vLLM บน x86_64***:
  `Qwen/Qwen3-8B` (dense safetensors, BF16 ~16 GB) บน **RTX 5090** — vLLM 0.26.0 docker,
  `/health` ผ่านที่ context 32,768, `test-text` ตอบได้ · ก่อนหน้านี้ vLLM เคยรันแต่บน ARM64/unified
  ของ DGX Spark เท่านั้น สูตร discrete VRAM ของ vLLM จึงไม่เคยถูกพิสูจน์เลย
  · **ผลที่ขัดกับที่คาดไว้**: `gpu-memory-utilization 0.85` ผ่านได้ทั้งที่จอต่ออยู่การ์ดใบเดียวกัน
  (Xorg + gnome ใช้ ~640 MiB) — ไม่ต้องลดค่าลงอย่างที่กลัว
- **hardware-validated ตัวที่สี่ — และเป็น *เครื่อง RTX เครื่องแรก* ของโปรเจกต์**:
  `unsloth/gemma-4-12b-it-GGUF` UD-Q8_K_XL (GGUF + multimodal) บน **RTX 5090** (x86_64,
  Blackwell SM120, VRAM 32 GB แบบ discrete) — docker `ghcr.io/ggml-org/llama.cpp:server-cuda`,
  `/health` ผ่านที่ context 16,384, `test-text` ~96 tok/s และ **ยืนยัน vision ด้วยภาพจริง**
  (ส่ง PNG สีแดง → ตอบ "สีแดงเข้ม" ถูกต้อง) · ปิดช่องว่างที่ค้างมาตลอด: เดิม hardware validation
  ทั้งหมดอยู่บน DGX Spark เครื่องเดียว สูตร discrete VRAM + เส้นทาง x86_64 ไม่เคยเจอเครื่องจริงเลย
  · `rtx-5090` เปลี่ยนจาก `tested=False` เป็น `True` แล้ว (ไม่ถูกหัก budget แบบ conservative อีก)
  · การรันครั้งนี้ทำให้เจอบั๊ก 4 ตัวที่แก้ไปแล้วในรอบนี้ (mmproj, นับซ้ำใน `lmds ps`,
  `test-text` กับโมเดล reasoning, `install.sh` ไม่ติดตั้ง prerequisites)
- **hardware-validated ตัวที่สาม**: `Qwen3-Coder-30B-A3B-Instruct` UD-Q8_K_XL (GGUF, MoE) บน DGX Spark
  ที่ **context 262,144** — 4 เท่าของที่แผนแนะนำ, native build llama.cpp b10227, `test-text` ตอบถูก
  ~58 tok/s · ยืนยันว่าสูตร unified memory ของ Fit Analyzer คำนวณถูกแม้ที่ context สูงมาก

---

## [0.1.0] — 2026-07-24

เฟส 1 CLI MVP: M1–M7a + M8 (stacked multi-node)

- `lmds` ครบ flow: `inspect` → `plan` → `deploy` (ขั้นยืนยัน + อนุมัติ flag รายตัว) → 8 quality gates → ZIP
- Resolver + Inspector สำหรับ Hugging Face (safetensors / GGUF / ลิงก์ไฟล์ตรง, GGUF header ผ่าน HTTP Range)
- Hardware profiler + Fit analyzer (คำนวณล้วน: KV cache จากมิติจริง, สูตรแยก unified/discrete)
- Brain: adapter OpenAI / Gemini / MiniMax / OpenAI-compatible + rule-based degraded mode
- Generator: template single-vllm, single-llamacpp, stacked-vllm ตาม controller contract v3.0.0
- Fleet: `ps` / `list` / `start` / `stop` / `logs` / `enable` / `disable` (systemd autostart)

รายละเอียดต่อ milestone: [docs/ROADMAP.md](docs/ROADMAP.md)
