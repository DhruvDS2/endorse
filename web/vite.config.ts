declare const process: { env: Record<string, string | undefined> };
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const proxy = { "/api": "http://localhost:8002" };

export default defineConfig({
  plugins: [react()],
  define: { __PANEL_URL__: JSON.stringify(process.env.PANEL_URL ?? "http://localhost:8001") },
  server: { port: 5173, proxy },
  preview: { port: 4173, proxy },
});
