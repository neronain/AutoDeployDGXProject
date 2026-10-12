# LMDS dashboard (frontend)

หน้า monitoring แยกจากคอนโซลหลัก (`src/lmds/web/static/index.html`) — sidebar + กราฟเทรนด์
ของ health/usage ตามแนว [sparkDash](https://github.com/MiaAI-Lab/sparkDash) (Apache-2.0) แต่เขียนขึ้น
ใหม่ทั้งหมด ไม่ได้ copy ไฟล์มา (ดู `THIRD-PARTY-LICENSES` ถ้ามีการยกโค้ดจริงมาในอนาคต)

## ทำไมแยกจากคอนโซลเดิม

`index.html` เดิมไม่ใช่แค่หน้าแสดงผล — มี 41 action buttons และ ~201 ฟังก์ชัน (start/stop,
fix-docker, cluster pairing, script editing, self-update ฯลฯ) พร้อมเทสที่ยืนยันข้อความ/ฟังก์ชัน
เฉพาะเจาะจงในไฟล์นั้น การรวมสองหน้าเข้าด้วยกันจะหมายถึงเขียน control logic ทั้งหมดใหม่เป็น React
และรื้อเทสเดิม — ใหญ่กว่าและเสี่ยงกว่าสิ่งที่ sparkDash เองทำ (sparkDash เป็น monitoring ล้วน
ไม่มีปุ่มคุมเครื่อง) จึงแยกเป็นหน้าใหม่ที่ `/dashboard` คุยกับ endpoint เดิม (`/api/health/fleet`,
`/api/usage/fleet`, `/metrics`) ที่ยังไม่มี UI เลยตั้งแต่พอร์ตมาจาก sparkDash — ไม่แตะ `/` เลย
นอกจากเพิ่มลิงก์เดียวที่หัวหน้า

## ทำไม build output ถึง commit เข้า repo

LMDS เป็นแพ็กเกจที่ติดตั้งผ่าน `pip`/`uv` — เครื่อง hub/node ไม่มี `node`/`npm` และไม่มี CI build
step ให้ compile ตอน install ผลลัพธ์ของ `npm run build` (ไปอยู่ที่ `../src/lmds/web/dashboard_static/`
ตาม `vite.config.js`) จึง**เป็นซอร์สที่ต้อง commit** เหมือนที่ `static/index.html` เองก็เป็นไฟล์
ที่ "build" มาแล้ว (เขียนมือ) — `frontend/node_modules` และ `frontend/dist` (ถ้ามี) ถูก gitignore
ไว้ มีแค่ `src/lmds/web/dashboard_static/` ที่ติดไปกับ repo

**ทุกครั้งที่แก้ `frontend/src/`ต้อง build ใหม่แล้ว commit ทั้งสองส่วนพร้อมกัน** ไม่งั้นโค้ดกับ
ของที่เสิร์ฟจริงจะไม่ตรงกัน

```bash
cd frontend
npm install        # ครั้งแรกเท่านั้น
npm run build       # เขียนทับ ../src/lmds/web/dashboard_static/
cd ..
git add src/lmds/web/dashboard_static frontend/src   # ห้าม git add -A
```

`tests/test_dashboard_build_parses.py` เช็คว่า build output ที่ commit ไว้ parse ผ่านจริง
(เหตุผลเดียวกับ `tests/test_console_html_parses.py`) — ลืม build ก่อน commit เทสนี้จะจับได้

## รันตอนพัฒนา

```bash
npm run dev
```

เปิด `http://localhost:5173/` แล้ว dev server จะ proxy `/api`, `/metrics`, `/fonts` ไปที่
`lmds web` จริงที่ `127.0.0.1:8600` (ตั้ง `LMDS_DEV_PROXY=http://<hub>:8600` เพื่อชี้ไปเครื่องอื่น
เช่น hub จริงผ่าน `orb -m Autodeploy` ตอน verify กับข้อมูลจริง)

## ทางเลือกที่ตั้งใจเลือกไว้ (v1)

- **Hash routing** (`HashRouter`) — FastAPI เสิร์ฟด้วย `StaticFiles` ธรรมดา ไม่ต้องเขียน
  catch-all route ให้ `/dashboard/nodes/msi-1` เด้งกลับ `index.html` เอง
- **plain JS ไม่ใช่ TypeScript** — repo นี้ไม่มี type-checking gate มาก่อน และสไตล์เดิมเน้น
  เครื่องมือน้อย คอมเมนต์ไทยอธิบายเหตุผลเยอะ
- **ไม่มีไลบรารีชาร์ต** — กราฟเทรนด์เป็นเส้นเดียวง่าย ๆ วาดด้วย SVG มือเปล่า
  (`src/components/Sparkline.jsx`) ไม่คุ้มที่จะดึง dependency ใหญ่
- **auth ใช้ token เดิมของคอนโซล** — คีย์ `lmds:token` ใน localStorage เดียวกัน (origin เดียวกัน)
  และ header `x-lmds-token` แบบเดียวกับ `/` — เข้าเครื่องเดียวไม่ต้อง login ซ้ำสองหน้า
