/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Monolith deploy: FastAPI (app/app.py) serves the built bundle from ../app/static (hashed files under /assets/).
// Local dev: Vite proxies /api to the FastAPI backend on :8000.
export default defineConfig({
  base: "/",
  plugins: [react(), tailwindcss()],
  build: {
    outDir: "../app/static",
    assetsDir: "assets",
    emptyOutDir: true,
    chunkSizeWarningLimit: 1600,
    rollupOptions: {
      output: {
        // Only the always-needed vendors get their own long-cached chunks. Recharts (Overview) and React Flow (Data
        // Model) stay with the lazy pages that import them, so they are never preloaded on first paint.
        manualChunks(id: string) {
          if (/node_modules\/(framer-motion|motion-dom|motion-utils)\//.test(id)) return "motion";
          if (/node_modules\/(react|react-dom|scheduler|react-router|react-router-dom)\//.test(id)) return "react";
          return undefined;
        },
      },
    },
  },
  server: { port: 5173, proxy: { "/api": { target: "http://localhost:8000", changeOrigin: true } } },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    unstubGlobals: true,
    css: false,
    testTimeout: 20000,
  },
});
