import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// LMDS เป็นแพ็กเกจที่ติดตั้งด้วย pip/uv — ไม่มี build step บน hub/node จริง ดังนั้น output ของ
// `npm run build` ต้อง commit เข้า repo ตรงใน src/lmds/web/dashboard_static/ (ดู frontend/README.md)
// base ต้องเป็น /dashboard/ เพราะ FastAPI mount ไว้ที่พาธนั้น ไม่ใช่ที่ root (root คือคอนโซลเดิม)
export default defineConfig({
  base: '/dashboard/',
  plugins: [react()],
  build: {
    outDir: '../src/lmds/web/dashboard_static',
    emptyOutDir: true,
  },
  server: {
    // dev server คุยกับ `lmds web` จริงที่พอร์ตมาตรฐาน 8600 — ตั้ง LMDS_DEV_PROXY เพื่อชี้ไปเครื่องอื่น
    // (เช่น hub จริงผ่าน orb) ตอน verify กับข้อมูลจริงโดยไม่ต้องรันแพ็กเกจเวอร์ชัน dev ขึ้นมาเอง
    proxy: {
      '/api': process.env.LMDS_DEV_PROXY || 'http://127.0.0.1:8600',
      '/metrics': process.env.LMDS_DEV_PROXY || 'http://127.0.0.1:8600',
      '/fonts': process.env.LMDS_DEV_PROXY || 'http://127.0.0.1:8600',
    },
  },
})
