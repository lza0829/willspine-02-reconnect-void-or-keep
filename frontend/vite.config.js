import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 本地前后端联调：/api 转到本机 uvicorn（后端默认 13700，与 docker-compose 对齐）。
// 可用 VITE_API_TARGET 覆盖后端地址（例如 http://127.0.0.1:8000）。
const apiTarget = process.env.VITE_API_TARGET || "http://127.0.0.1:13700";
const apiProxy = {
  "/api": { target: apiTarget, changeOrigin: true },
};

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: apiProxy,
  },
  preview: {
    host: true,
    port: 4173,
    proxy: apiProxy,
  },
});
