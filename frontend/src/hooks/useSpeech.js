import { useCallback, useEffect, useRef, useState } from "react";

/*
 * Read replies aloud.
 *
 * Kokoro-82M runs in a Web Worker in the browser (natural voices, no server
 * cost). The model (~90 MB) downloads on the first Listen and is cached by the
 * browser after that. Audio arrives sentence by sentence and is played back to
 * back. If Kokoro can't run here, the browser's built-in speechSynthesis is used.
 *
 * Kokoro's voices are English; Hindi or Hinglish text will sound off.
 */

// Better-graded Kokoro voices, by the character's apparent gender.
const VOICES = {
  female: ["af_heart", "af_bella", "af_nicole", "bf_emma", "af_aoede", "af_kore", "af_sarah"],
  male: ["am_fenrir", "am_michael", "am_puck", "bm_george", "bm_fable"],
};

function hashOf(s = "") {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
  return Math.abs(h);
}

function genderOf(summary = "") {
  const text = ` ${summary.toLowerCase()} `;
  const count = (re) => (text.match(re) || []).length;
  const she = count(/\b(she|her|hers|herself|woman|girl|mother|wife|daughter|sister|queen)\b/g);
  const he = count(/\b(he|him|his|himself|man|boy|father|husband|son|brother|king)\b/g);
  return she > he ? "female" : "male";
}

export function voiceFor(characterName = "", summary = "") {
  const pool = VOICES[genderOf(summary)];
  return pool[hashOf(characterName) % pool.length];
}

const DEVANAGARI = /[\u0900-\u097F]/;
const clean = (text) => text.replace(/[*_~`#>]/g, "").replace(/\s+/g, " ").trim();

export function useSpeech() {
  const browserTTS = typeof window !== "undefined" && "speechSynthesis" in window;
  const kokoroPossible = typeof window !== "undefined" && "Worker" in window && ("AudioContext" in window || "webkitAudioContext" in window);
  const [isPlaying, setIsPlaying] = useState(false);
  const [speakingId, setSpeakingId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [autoSpeak, setAutoSpeak] = useState(() => localStorage.getItem("narrava_autospeak") === "true");

  const workerRef = useRef(null);
  const kokoroFailed = useRef(!kokoroPossible);
  const audioRef = useRef(null); // { ctx, sources, nextTime, id, done }
  const speakingRef = useRef(null);

  const finish = useCallback(() => {
    speakingRef.current = null;
    setIsPlaying(false);
    setSpeakingId(null);
    setLoading(false);
  }, []);

  const stopAudio = useCallback(() => {
    const a = audioRef.current;
    if (a) {
      a.sources.forEach((s) => {
        try {
          s.onended = null;
          s.stop();
        } catch {
          /* already stopped */
        }
      });
      a.sources = [];
      a.nextTime = 0;
      a.id = null;
    }
    workerRef.current?.postMessage({ type: "stop" });
    if (browserTTS) window.speechSynthesis.cancel();
  }, [browserTTS]);

  const stop = useCallback(() => {
    stopAudio();
    finish();
  }, [stopAudio, finish]);

  useEffect(() => () => {
    stopAudio();
    workerRef.current?.terminate();
  }, [stopAudio]);

  const speakWithBrowser = useCallback(
    (id, text, name) => {
      if (!browserTTS) return finish();
      const u = new SpeechSynthesisUtterance(text);
      const lang = DEVANAGARI.test(text) ? "hi" : "en";
      const voices = window.speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith(lang));
      if (voices.length) u.voice = voices[hashOf(name) % voices.length];
      u.lang = lang === "hi" ? "hi-IN" : u.voice?.lang || "en-US";
      u.onstart = () => {
        setIsPlaying(true);
        setSpeakingId(id);
        setLoading(false);
      };
      u.onend = u.onerror = () => speakingRef.current === id && finish();
      window.speechSynthesis.speak(u);
    },
    [browserTTS, finish]
  );

  const ensureWorker = useCallback(() => {
    if (workerRef.current) return workerRef.current;
    const worker = new Worker(new URL("../tts/tts.worker.js", import.meta.url), { type: "module" });
    worker.onmessage = ({ data }) => {
      const a = audioRef.current;
      if (data.type === "progress") setProgress(data.progress);
      else if (data.type === "ready") setProgress(100);
      else if (data.type === "chunk" && a && data.id === a.id) {
        const buffer = a.ctx.createBuffer(1, data.audio.length, data.samplingRate);
        buffer.copyToChannel(data.audio, 0);
        const src = a.ctx.createBufferSource();
        src.buffer = buffer;
        src.connect(a.ctx.destination);
        const at = Math.max(a.ctx.currentTime + 0.02, a.nextTime);
        src.start(at);
        a.nextTime = at + buffer.duration;
        a.sources.push(src);
        src.onended = () => {
          a.sources = a.sources.filter((s) => s !== src);
          if (a.done && !a.sources.length && speakingRef.current === data.id) finish();
        };
        setLoading(false);
        setIsPlaying(true);
      } else if (data.type === "done" && a && data.id === a.id) {
        a.done = true;
        if (!a.sources.length) finish();
      } else if (data.type === "error" && data.id === speakingRef.current) {
        console.warn("Kokoro TTS failed; using the browser voice instead:", data.error);
        kokoroFailed.current = true;
        speakWithBrowser(data.id, data.text || audioRef.current?.text || "", "");
      }
    };
    worker.onerror = (e) => {
      console.warn("Kokoro worker failed to start:", e.message);
      kokoroFailed.current = true;
      workerRef.current = null;
      const a = audioRef.current;
      if (speakingRef.current && a) speakWithBrowser(speakingRef.current, a.text, "");
    };
    workerRef.current = worker;
    return worker;
  }, [finish, speakWithBrowser]);

  const speak = useCallback(
    (messageId, text, characterName = "", personalitySummary = "") => {
      const wasThis = speakingRef.current === messageId;
      stopAudio();
      if (wasThis) return finish(); // second click on the same line = stop

      const body = clean(text);
      if (!body) return;
      speakingRef.current = messageId;
      setSpeakingId(messageId);

      // Kokoro only speaks English; Hindi in Devanagari goes to the browser's Hindi voice.
      if (kokoroFailed.current || DEVANAGARI.test(body)) return speakWithBrowser(messageId, body, characterName);

      if (!audioRef.current) {
        const Ctx = window.AudioContext || window.webkitAudioContext;
        audioRef.current = { ctx: new Ctx(), sources: [], nextTime: 0 };
      }
      const a = audioRef.current;
      a.ctx.resume?.();
      Object.assign(a, { id: messageId, done: false, text: body, nextTime: 0 });
      setLoading(true);
      ensureWorker().postMessage({ type: "speak", id: messageId, text: body, voice: voiceFor(characterName, personalitySummary) });
    },
    [ensureWorker, finish, speakWithBrowser, stopAudio]
  );

  const toggleAutoSpeak = useCallback(() => {
    setAutoSpeak((prev) => {
      const next = !prev;
      localStorage.setItem("narrava_autospeak", String(next));
      if (!next) stop();
      return next;
    });
  }, [stop]);

  return {
    isSupported: kokoroPossible || browserTTS,
    isPlaying,
    speakingId,
    loading,
    progress,
    autoSpeak,
    toggleAutoSpeak,
    speak,
    stop,
  };
}
