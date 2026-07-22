// Thin wrapper around the Novel Character Chat backend.
// Endpoints match app/routers/{upload,characters,chat}.py exactly.
// Intentionally untouched by the redesign: same 4 endpoints, same
// request/response shapes, so the FastAPI backend needs zero changes.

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

/** POST /upload — multipart form, field name "file". Returns BookUploadResponse. */
export async function uploadNovel(file, { onProgress } = {}) {
  const form = new FormData();
  form.append("file", file);

  // Use XHR instead of fetch so we can report upload progress for large PDFs.
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${BASE_URL}/upload`);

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

/** GET /books/{book_id}/characters — returns CharactersResponse. */
export async function fetchCharacters(bookId) {
  const response = await fetch(`${BASE_URL}/books/${bookId}/characters`);
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** POST /chat/{book_id}/{character_id} — body { message }. Returns ChatResponse. */
export async function sendMessage(bookId, characterId, message) {
  const response = await fetch(`${BASE_URL}/chat/${bookId}/${characterId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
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

export { BASE_URL, ApiError };
