import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Pinned to 5173 on purpose: the FastAPI backend's CORS allow-list
// (app/core/config.py -> ALLOWED_ORIGINS) only permits
// http://localhost:5173 and http://127.0.0.1:5173.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
  },
});
