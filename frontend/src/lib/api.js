// Thin wrapper around the Novel Character Chat backend.
// Endpoints match app/routers/{auth,upload,characters,chat,groups}.py exactly.

const BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function parseErrorDetail(response) {
  try {
    const body = await response.json();
    return body.detail || response.statusText;
  } catch {
    return response.statusText || "Something went wrong talking to the backend.";
  }
}

function getHeaders(extraHeaders = {}) {
  const headers = { ...extraHeaders };
  const token = localStorage.getItem("narrava_token");
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  return headers;
}

// --- Auth Endpoints ---

export async function login(username, password) {
  const response = await fetch(`${BASE_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  const data = await response.json();
  localStorage.setItem("narrava_token", data.token);
  localStorage.setItem("narrava_username", data.username);
  localStorage.setItem("narrava_user_id", data.user_id);
  return data;
}

export async function signup(username, password) {
  const response = await fetch(`${BASE_URL}/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  const data = await response.json();
  localStorage.setItem("narrava_token", data.token);
  localStorage.setItem("narrava_username", data.username);
  localStorage.setItem("narrava_user_id", data.user_id);
  return data;
}

export async function logout() {
  try {
    await fetch(`${BASE_URL}/auth/logout`, {
      method: "POST",
      headers: getHeaders(),
    });
  } catch (err) {
    console.error("Logout request failed:", err);
  } finally {
    localStorage.removeItem("narrava_token");
    localStorage.removeItem("narrava_username");
    localStorage.removeItem("narrava_user_id");
  }
}

export function isAuthenticated() {
  return !!localStorage.getItem("narrava_token");
}

export function getUsername() {
  return localStorage.getItem("narrava_username") || "";
}

// --- Novel Upload & Library Endpoints ---

const JOB_KEY = "narrava_upload_job";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** GET /upload/jobs/{id} */
export async function fetchUploadJob(jobId) {
  const response = await fetch(`${BASE_URL}/upload/jobs/${jobId}`, { headers: getHeaders() });
  if (!response.ok) throw new ApiError(await parseErrorDetail(response), response.status);
  return response.json();
}

/** GET /upload/jobs/active — the caller's in-flight upload, or null. */
export async function fetchActiveUploadJob() {
  const response = await fetch(`${BASE_URL}/upload/jobs/active`, { headers: getHeaders() });
  if (!response.ok) return null;
  return response.json();
}

/**
 * Poll a job until it finishes. Calls onJob(job) on every change and
 * resolves with the BookUploadResponse. Tolerates brief network blips.
 */
export async function followUploadJob(jobId, { onJob, intervalMs = 900 } = {}) {
  localStorage.setItem(JOB_KEY, jobId);
  let failures = 0;
  let lastKey = "";
  try {
    for (;;) {
      let job;
      try {
        job = await fetchUploadJob(jobId);
        failures = 0;
      } catch (err) {
        if (err.status === 404 || ++failures >= 5) throw err;
        await sleep(intervalMs * 2);
        continue;
      }
      const key = `${job.stage}|${job.progress}|${job.message}`;
      if (key !== lastKey) {
        lastKey = key;
        onJob?.(job);
      }
      if (job.status === "done") return job.result;
      if (job.status === "failed") throw new ApiError(job.error || "The upload didn't finish.", 500);
      await sleep(intervalMs);
    }
  } finally {
    localStorage.removeItem(JOB_KEY);
  }
}

/** POST /upload — sends the PDF, then follows the background job to completion. */
export async function uploadNovel(file, { onProgress, onJob } = {}) {
  const job = await sendUpload(file, { onProgress });
  onJob?.(job);
  return followUploadJob(job.job_id, { onJob });
}

/** POST /upload — multipart form, field name "file". Returns the queued UploadJob (202). */
function sendUpload(file, { onProgress } = {}) {
  const form = new FormData();
  form.append("file", file);

  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${BASE_URL}/upload`);

    // Append Authorization token to upload request
    const token = localStorage.getItem("narrava_token");
    if (token) {
      xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    }

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) {
        onProgress(Math.round((e.loaded / e.total) * 100));
      }
    };

    xhr.onload = () => {
      let body;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        body = null;
      }
      if (xhr.status >= 200 && xhr.status < 300 && body) {
        resolve(body);
      } else {
        reject(new ApiError(body?.detail || "Upload failed.", xhr.status));
      }
    };

    xhr.onerror = () => {
      reject(new ApiError("Couldn't reach the backend. Is it running at " + BASE_URL + "?", 0));
    };

    xhr.send(form);
  });
}

/** GET /books — returns BookInfo[]. */
export async function fetchBooks() {
  const response = await fetch(`${BASE_URL}/books`, {
    headers: getHeaders(),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** GET /books/{book_id}/characters — returns CharactersResponse. */
export async function fetchCharacters(bookId) {
  const response = await fetch(`${BASE_URL}/books/${bookId}/characters`, {
    headers: getHeaders(),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** GET /books/{book_id}/wiki/export — saves the book's OKF wiki (Markdown zip). */
export async function downloadWiki(bookId) {
  const response = await fetch(`${BASE_URL}/books/${bookId}/wiki/export`, { headers: getHeaders() });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  const name = /filename="([^"]+)"/.exec(response.headers.get("content-disposition") || "")?.[1] || "book-wiki.zip";
  const url = URL.createObjectURL(await response.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** DELETE /books/{book_id} */
export async function deleteBook(bookId) {
  const response = await fetch(`${BASE_URL}/books/${bookId}`, {
    method: "DELETE",
    headers: getHeaders(),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

// --- Chat Endpoints ---

/** POST /chat/{book_id}/{character_id}?scenario= — body { message }. Returns ChatResponse. */
export async function sendMessage(bookId, characterId, message, scenario = null, untilChapter = null) {
  let url = `${BASE_URL}/chat/${bookId}/${characterId}`;
  if (scenario) url += `?scenario=${encodeURIComponent(scenario)}`;
  const response = await fetch(url, {
    method: "POST",
    headers: getHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ message, until_chapter: untilChapter }),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** GET /chat/{book_id}/{character_id}/history?scenario= — returns ChatHistoryResponse. */
export async function fetchChatHistory(bookId, characterId, scenario = null) {
  let url = `${BASE_URL}/chat/${bookId}/${characterId}/history`;
  if (scenario) url += `?scenario=${encodeURIComponent(scenario)}`;
  const response = await fetch(url, {
    headers: getHeaders(),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** GET /health */
export async function checkHealth() {
  try {
    const response = await fetch(`${BASE_URL}/health`);
    return response.ok;
  } catch {
    return false;
  }
}

// --- Group Chat Endpoints ---

/** POST /groups/{book_id} — body { name?, character_ids }. Returns GroupInfo. */
export async function createGroup(bookId, characterIds, name = "") {
  const response = await fetch(`${BASE_URL}/groups/${bookId}`, {
    method: "POST",
    headers: getHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ name, character_ids: characterIds }),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** GET /groups/{book_id} — returns GroupInfo[]. */
export async function listGroups(bookId) {
  const response = await fetch(`${BASE_URL}/groups/${bookId}`, {
    headers: getHeaders(),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** GET /groups/{book_id}/{group_id} — returns GroupHistoryResponse. */
export async function fetchGroup(bookId, groupId) {
  const response = await fetch(`${BASE_URL}/groups/${bookId}/${groupId}`, {
    headers: getHeaders(),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** PATCH /groups/{book_id}/{group_id}/members — body { character_ids }. Returns GroupInfo. */
export async function addGroupMembers(bookId, groupId, characterIds) {
  const response = await fetch(`${BASE_URL}/groups/${bookId}/${groupId}/members`, {
    method: "PATCH",
    headers: getHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ character_ids: characterIds }),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** POST /groups/{book_id}/{group_id}/chat — body { message }. Returns GroupChatResponse. */
export async function sendGroupMessage(bookId, groupId, message, untilChapter = null) {
  const response = await fetch(`${BASE_URL}/groups/${bookId}/${groupId}/chat`, {
    method: "POST",
    headers: getHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ message, until_chapter: untilChapter }),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

// --- Universal (Cross-Book) Group Chat Endpoints ---

/** GET /books/all/characters — returns CharacterProfile[] across all user books. */
export async function fetchAllCharacters() {
  const response = await fetch(`${BASE_URL}/books/all/characters`, {
    headers: getHeaders(),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** POST /groups/universal — body { name?, characters: [{book_id, character_id}] }. Returns GroupInfo. */
export async function createUniversalGroup(characterDescriptors, name = "") {
  const response = await fetch(`${BASE_URL}/groups/universal`, {
    method: "POST",
    headers: getHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ name, characters: characterDescriptors }),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** GET /groups/universal — returns GroupInfo[]. */
export async function listUniversalGroups() {
  const response = await fetch(`${BASE_URL}/groups/universal`, {
    headers: getHeaders(),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** GET /groups/universal/{group_id}?scenario= — returns GroupHistoryResponse. */
export async function fetchUniversalGroup(groupId, scenario = null) {
  let url = `${BASE_URL}/groups/universal/${groupId}`;
  if (scenario) url += `?scenario=${encodeURIComponent(scenario)}`;
  const response = await fetch(url, {
    headers: getHeaders(),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** POST /groups/universal/{group_id}/chat?scenario= — body { message }. Returns GroupChatResponse. */
export async function sendUniversalGroupMessage(groupId, message, scenario = null) {
  let url = `${BASE_URL}/groups/universal/${groupId}/chat`;
  if (scenario) url += `?scenario=${encodeURIComponent(scenario)}`;
  const response = await fetch(url, {
    method: "POST",
    headers: getHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ message }),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

export { BASE_URL, ApiError };

/**
 * POST /chat/{book_id}/{character_id}/stream — the reply as it is written.
 * Calls onDelta(textSoFar) for each piece and resolves with the full reply.
 * Throws ApiError if no AI provider answered (before any text arrived).
 */
export async function streamMessage(bookId, characterId, message, { scenario = null, untilChapter = null, onDelta } = {}) {
  let url = `${BASE_URL}/chat/${bookId}/${characterId}/stream`;
  if (scenario) url += `?scenario=${encodeURIComponent(scenario)}`;
  const response = await fetch(url, {
    method: "POST",
    headers: getHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ message, until_chapter: untilChapter }),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let text = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const event = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const data = event.split("\n").filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trim()).join("");
      if (!data) continue;
      const msg = JSON.parse(data);
      if (msg.error) {
        if (text) return text; // keep what was already written
        throw new ApiError(msg.error, 502);
      }
      if (msg.delta) {
        text += msg.delta;
        onDelta?.(text);
      }
    }
  }
  return text;
}

/** GET /books/{book_id}/wiki — the wiki's pages (no content). */
export async function fetchWikiList(bookId) {
  const response = await fetch(`${BASE_URL}/books/${bookId}/wiki`, { headers: getHeaders() });
  if (!response.ok) throw new ApiError(await parseErrorDetail(response), response.status);
  return response.json();
}

/** GET /books/{book_id}/wiki/page?path= — one page with its Markdown. */
export async function fetchWikiPage(bookId, path) {
  const response = await fetch(`${BASE_URL}/books/${bookId}/wiki/page?path=${encodeURIComponent(path)}`, { headers: getHeaders() });
  if (!response.ok) throw new ApiError(await parseErrorDetail(response), response.status);
  return response.json();
}

/** POST /books/{book_id}/wiki/rebuild — build a wiki for a book read before wikis existed. */
export async function rebuildWiki(bookId) {
  const response = await fetch(`${BASE_URL}/books/${bookId}/wiki/rebuild`, { method: "POST", headers: getHeaders() });
  if (!response.ok) throw new ApiError(await parseErrorDetail(response), response.status);
  return response.json();
}

/** POST /share — a public, read-only snapshot of a 1:1 chat. Returns { id }. */
export async function createShare(bookId, characterId, scenario = null) {
  const response = await fetch(`${BASE_URL}/share`, {
    method: "POST",
    headers: getHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ book_id: bookId, character_id: characterId, scenario }),
  });
  if (!response.ok) throw new ApiError(await parseErrorDetail(response), response.status);
  return response.json();
}

/** GET /share/{id} — no login needed. */
export async function fetchShare(shareId) {
  const response = await fetch(`${BASE_URL}/share/${encodeURIComponent(shareId)}`);
  if (!response.ok) throw new ApiError(await parseErrorDetail(response), response.status);
  return response.json();
}

export function shareUrl(shareId) {
  return `${window.location.origin}${window.location.pathname}?share=${encodeURIComponent(shareId)}`;
}
