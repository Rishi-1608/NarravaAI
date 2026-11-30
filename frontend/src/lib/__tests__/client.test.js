import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// A tiny localStorage for the node test environment.
beforeEach(() => {
  const store = new Map();
  globalThis.localStorage = {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  };
});

afterEach(() => vi.unstubAllGlobals());

function sseResponse(chunks) {
  const enc = new TextEncoder();
  const body = new ReadableStream({
    start(controller) {
      chunks.forEach((c) => controller.enqueue(enc.encode(c)));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

describe("streamMessage", () => {
  it("joins pieces, even when an event is split across network chunks", async () => {
    const { streamMessage } = await import("../api.js");
    vi.stubGlobal("fetch", vi.fn(async () =>
      sseResponse(['data: {"delta": "Fear, "}\n\nda', 'ta: {"delta": "of course."}\n\n', 'data: {"done": true}\n\n'])
    ));
    const seen = [];
    const text = await streamMessage("b", "c", "hi", { untilChapter: 3, onDelta: (t) => seen.push(t) });
    expect(text).toBe("Fear, of course.");
    expect(seen).toEqual(["Fear, ", "Fear, of course."]);
    const body = JSON.parse(fetch.mock.calls[0][1].body);
    expect(body).toEqual({ message: "hi", until_chapter: 3 });
  });

  it("throws the server's message when no provider answered", async () => {
    const { streamMessage, ApiError } = await import("../api.js");
    vi.stubGlobal("fetch", vi.fn(async () => sseResponse(['data: {"error": "The AI service didn\'t answer."}\n\n'])));
    await expect(streamMessage("b", "c", "hi")).rejects.toBeInstanceOf(ApiError);
  });

  it("keeps what was written if the stream breaks midway", async () => {
    const { streamMessage } = await import("../api.js");
    vi.stubGlobal("fetch", vi.fn(async () => sseResponse(['data: {"delta": "Half a "}\n\n', 'data: {"error": "x"}\n\n'])));
    expect(await streamMessage("b", "c", "hi")).toBe("Half a ");
  });
});

describe("reading progress", () => {
  it("is remembered per book", async () => {
    const { getReadUntil } = await import("../readingProgress.js");
    localStorage.setItem("narrava_until_b1", "4");
    expect(getReadUntil("b1")).toBe(4);
    expect(getReadUntil("b2")).toBeNull();
    expect(getReadUntil(null)).toBeNull();
  });
});

describe("voiceFor", () => {
  it("is stable per character and follows the profile's pronouns", async () => {
    const { voiceFor } = await import("../../hooks/useSpeech.js");
    const she = voiceFor("Rasoolan Bibi", "She waits for her husband; her letters are short.");
    const he = voiceFor("Abdul Hamid", "He is steady; his men trust him.");
    expect(she).toMatch(/^[ab]f_/);
    expect(he).toMatch(/^[ab]m_/);
    expect(voiceFor("Abdul Hamid", "He is steady; his men trust him.")).toBe(he);
  });
});
