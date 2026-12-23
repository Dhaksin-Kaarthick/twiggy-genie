import { useCallback, useEffect, useRef, useState } from 'react';

export type VoiceLocale = 'en-IN' | 'hi-IN';

interface SpeechRecognitionResultLike {
  0: { transcript: string };
  isFinal: boolean;
}

interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: ArrayLike<SpeechRecognitionResultLike>;
}

interface SpeechRecognitionErrorEventLike {
  error: string;
}

interface SpeechRecognitionLike {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === 'undefined') return null;
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

function cleanTextForSpeech(raw: string): string {
  return raw
    .replace(/`[^`]+`/g, '')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/[*_#>]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export function useVoiceOrdering() {
  const [sttSupported, setSttSupported] = useState(false);
  const [ttsSupported, setTtsSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [locale, setLocale] = useState<VoiceLocale>('en-IN');
  const [transcript, setTranscript] = useState('');
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [ttsEnabled, setTtsEnabled] = useState(false);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);

  useEffect(() => {
    setSttSupported(Boolean(getSpeechRecognitionCtor()));
    setTtsSupported(typeof window !== 'undefined' && 'speechSynthesis' in window);
    return () => {
      try {
        recognitionRef.current?.abort();
      } catch {
        // ignore cleanup error
      }
      if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  const stopListening = useCallback(() => {
    try {
      recognitionRef.current?.stop();
    } catch {
      // ignore
    }
    setListening(false);
  }, []);

  const startListening = useCallback(() => {
    setVoiceError(null);
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setVoiceError('Voice input is not supported in this browser. Please type your message instead.');
      return;
    }
    try {
      recognitionRef.current?.abort();
    } catch {
      // ignore
    }
    const rec = new Ctor();
    rec.lang = locale;
    rec.interimResults = true;
    rec.continuous = false;

    let finalText = '';
    rec.onresult = (event) => {
      let interim = '';
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const res = event.results[i];
        const piece = res?.[0]?.transcript || '';
        if (res?.isFinal) finalText += piece + ' ';
        else interim += piece;
      }
      setTranscript(`${finalText}${interim}`.trim());
    };
    rec.onerror = (event) => {
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        setVoiceError('Microphone permission denied. Enable mic access in your browser settings or type instead.');
      } else if (event.error === 'no-speech') {
        setVoiceError('No speech detected. Try again or type your message.');
      } else if (event.error !== 'aborted') {
        setVoiceError(`Voice recognition error (${event.error}). You can edit or type instead.`);
      }
      setListening(false);
    };
    rec.onend = () => {
      setListening(false);
    };

    recognitionRef.current = rec;
    setTranscript('');
    setListening(true);
    try {
      rec.start();
    } catch {
      setListening(false);
      setVoiceError('Could not start microphone recording. Please try again.');
    }
  }, [locale]);

  const speak = useCallback(
    (rawText: string) => {
      if (!ttsEnabled || !ttsSupported || typeof window === 'undefined') return;
      const cleaned = cleanTextForSpeech(rawText);
      if (!cleaned) return;
      // Avoid automatically reading excessively long menus aloud
      const textToRead =
        cleaned.length > 360
          ? `${cleaned.slice(0, 320)}. Check the chat screen for full menu details.`
          : cleaned;
      try {
        window.speechSynthesis.cancel();
        const utt = new SpeechSynthesisUtterance(textToRead);
        utt.lang = locale;
        utt.rate = 1.02;
        window.speechSynthesis.speak(utt);
      } catch {
        // ignore synthesis errors
      }
    },
    [locale, ttsEnabled, ttsSupported]
  );

  const toggleTts = useCallback(() => {
    setTtsEnabled((prev) => {
      const next = !prev;
      if (!next && typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
      return next;
    });
  }, []);

  const clearTranscript = useCallback(() => {
    setTranscript('');
    setVoiceError(null);
  }, []);

  return {
    sttSupported,
    ttsSupported,
    listening,
    locale,
    setLocale,
    transcript,
    setTranscript,
    voiceError,
    ttsEnabled,
    toggleTts,
    startListening,
    stopListening,
    clearTranscript,
    speak,
  };
}
