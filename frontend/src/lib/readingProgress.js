import { useCallback, useEffect, useState } from "react";

// How far the reader has got in each book (a chapter idx), kept in this
// browser. null = finished / no spoiler limit.
const key = (bookId) => `narrava_until_${bookId}`;

export function getReadUntil(bookId) {
  if (!bookId) return null;
  const raw = localStorage.getItem(key(bookId));
  const n = raw == null ? NaN : Number(raw);
  return Number.isFinite(n) ? n : null;
}

export function useReadUntil(bookId) {
  const [until, setUntilState] = useState(() => getReadUntil(bookId));
  useEffect(() => setUntilState(getReadUntil(bookId)), [bookId]);
  const setUntil = useCallback(
    (value) => {
      if (!bookId) return;
      if (value == null) localStorage.removeItem(key(bookId));
      else localStorage.setItem(key(bookId), String(value));
      setUntilState(value);
    },
    [bookId]
  );
  return [until, setUntil];
}
