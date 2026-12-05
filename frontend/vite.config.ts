import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    host: "127.0.0.1",
    port: 8742,
    strictPort: true,
    proxy: {
      "/api": { target: "http://127.0.0.1:8741", changeOrigin: true },
      "/ws": { target: "ws://127.0.0.1:8741", ws: true },
    },
  },
});
