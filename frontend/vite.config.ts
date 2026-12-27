import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev-Proxy: das Backend läuft separat (z. B. uvicorn auf :8080),
// das Frontend-Dev-Setup läuft auf :5173 und reicht /api an das Backend weiter.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8080",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
});
