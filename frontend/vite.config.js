import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Pinned to 5173 on purpose: the FastAPI backend's CORS allow-list
// (app/core/config.py -> ALLOWED_ORIGINS) only permits
// http://localhost:5173 and http://127.0.0.1:5173.
// Cross-origin isolation lets the in-browser TTS (ONNX WebAssembly) use
// several threads; without it speech is generated ~4x slower than it plays.
// "credentialless" keeps cross-origin fetches (the API, the model download
// from Hugging Face) working without them sending CORP headers.
// Production sets the same headers in vercel.json.
const ISOLATION_HEADERS = {
  "Cross-Origin-Opener-Policy": "same-origin",
  "Cross-Origin-Embedder-Policy": "credentialless",
};

export default defineConfig({
  plugins: [react()],
  // The text-to-speech worker imports kokoro-js as an ES module.
  worker: { format: "es" },
  server: {
    port: 5173,
    strictPort: true,
    headers: ISOLATION_HEADERS,
  },
  preview: { headers: ISOLATION_HEADERS },
});
