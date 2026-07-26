import { useState, useEffect, useCallback, useRef } from "react";

function getCharacterVoiceProps(characterName = "", summary = "") {
  let hash = 0;
  for (let i = 0; i < characterName.length; i++) {
    hash = characterName.charCodeAt(i) + ((hash << 5) - hash);
  }
  const normHash = Math.abs(hash);

  // Pitch range: 0.7 (deep/grave) to 1.3 (lively/high)
  const pitch = 0.8 + ((normHash % 50) / 100); 

  // Rate range: 0.9 (measured) to 1.15 (energetic)
  const rate = 0.9 + ((normHash % 25) / 100);

  return { pitch, rate };
}

export function useSpeech() {
  const [isSupported, setIsSupported] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const [speakingId, setSpeakingId] = useState(null);
  const [autoSpeak, setAutoSpeak] = useState(() => {
    return localStorage.getItem("narrava_autospeak") === "true";
  });
  const voicesRef = useRef([]);

  useEffect(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      setIsSupported(true);
      const updateVoices = () => {
        voicesRef.current = window.speechSynthesis.getVoices();
      };
      updateVoices();
      window.speechSynthesis.onvoiceschanged = updateVoices;
    }
  }, []);

  const toggleAutoSpeak = useCallback(() => {
    setAutoSpeak((prev) => {
      const next = !prev;
      localStorage.setItem("narrava_autospeak", String(next));
      if (!next && window.speechSynthesis) {
        window.speechSynthesis.cancel();
        setIsPlaying(false);
        setSpeakingId(null);
      }
      return next;
    });
  }, []);

  const stop = useCallback(() => {
    if (typeof window !== "undefined" && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    setIsPlaying(false);
    setSpeakingId(null);
  }, []);

  const speak = useCallback((messageId, text, characterName = "", personalitySummary = "") => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;

    window.speechSynthesis.cancel();

    if (speakingId === messageId && isPlaying) {
      setIsPlaying(false);
      setSpeakingId(null);
      return;
    }

    const cleanText = text.replace(/[*_~`]/g, ""); // Strip markdown formatting symbols
    const utterance = new SpeechSynthesisUtterance(cleanText);

    const { pitch, rate } = getCharacterVoiceProps(characterName, personalitySummary);
    utterance.pitch = pitch;
    utterance.rate = rate;

    // Pick best English voice if available
    const englishVoices = voicesRef.current.filter((v) => v.lang.startsWith("en"));
    if (englishVoices.length > 0) {
      let hash = 0;
      for (let i = 0; i < characterName.length; i++) hash += characterName.charCodeAt(i);
      utterance.voice = englishVoices[hash % englishVoices.length];
    }

    utterance.onstart = () => {
      setIsPlaying(true);
      setSpeakingId(messageId);
    };

    utterance.onend = () => {
      setIsPlaying(false);
      setSpeakingId(null);
    };

    utterance.onerror = () => {
      setIsPlaying(false);
      setSpeakingId(null);
    };

    window.speechSynthesis.speak(utterance);
  }, [speakingId, isPlaying]);

  return {
    isSupported,
    isPlaying,
    speakingId,
    autoSpeak,
    toggleAutoSpeak,
    speak,
    stop,
  };
}
