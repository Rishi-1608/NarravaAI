// Kokoro-82M text-to-speech, run in the browser (no server cost).
// Messages in:  { type: "speak", id, text, voice } | { type: "stop" }
// Messages out: { type: "progress", progress } while the model downloads (0-100)
//               { type: "ready", device }
//               { type: "chunk", id, audio: Float32Array, samplingRate }
//               { type: "done", id } | { type: "error", id, error }
import { KokoroTTS, TextSplitterStream } from "kokoro-js";

const MODEL = "onnx-community/Kokoro-82M-v1.0-ONNX";
let ttsPromise = null;
let current = null; // id being spoken; a new speak or stop replaces it

async function hasWebGPU() {
  try {
    return Boolean(self.navigator?.gpu && (await self.navigator.gpu.requestAdapter()));
  } catch {
    return false;
  }
}

function load() {
  if (!ttsPromise) {
    ttsPromise = (async () => {
      const webgpu = await hasWebGPU();
      const files = {};
      const tts = await KokoroTTS.from_pretrained(MODEL, {
        dtype: webgpu ? "fp32" : "q8",
        device: webgpu ? "webgpu" : "wasm",
        progress_callback: (p) => {
          // One event per file; report bytes over all files seen so far.
          if (p.status === "progress" && p.total) {
            files[p.file] = [p.loaded, p.total];
            const [loaded, total] = Object.values(files).reduce((a, [l, t]) => [a[0] + l, a[1] + t], [0, 0]);
            self.postMessage({ type: "progress", progress: Math.round((loaded / total) * 100) });
          }
        },
      });
      self.postMessage({ type: "ready", device: webgpu ? "webgpu" : "wasm" });
      return tts;
    })();
    ttsPromise.catch(() => {
      ttsPromise = null; // allow a retry later
    });
  }
  return ttsPromise;
}

self.onmessage = async ({ data }) => {
  if (data.type === "stop") {
    current = null;
    return;
  }
  if (data.type !== "speak") return;
  const { id, text, voice } = data;
  current = id;
  try {
    const tts = await load();
    // Pass a closed splitter: given a plain string, kokoro-js 1.2.1 never closes
    // its own splitter, so the last sentence is never spoken and the stream hangs.
    const splitter = new TextSplitterStream();
    splitter.push(text);
    splitter.close();
    for await (const { audio } of tts.stream(splitter, { voice })) {
      if (current !== id) return; // stopped or replaced
      const samples = audio.audio;
      self.postMessage({ type: "chunk", id, audio: samples, samplingRate: audio.sampling_rate }, [samples.buffer]);
    }
    if (current === id) self.postMessage({ type: "done", id });
  } catch (err) {
    self.postMessage({ type: "error", id, error: String(err?.message || err) });
  }
};
