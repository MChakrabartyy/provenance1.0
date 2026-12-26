import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The API compares the Origin and Host headers, so the proxy must leave Host alone.
const backend = { target: process.env.UNSUM_API ?? "http://localhost:8000", changeOrigin: false };
const api = { "/api": backend, "/mcp": backend };

export default defineConfig({
  plugins: [react()],
  server: { proxy: api },
  preview: { proxy: api },
});
