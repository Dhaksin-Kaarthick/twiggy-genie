import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api';

export type VoiceLocale = 'en-IN' | 'hinglish' | 'hi-IN';
export type VoiceInputMode = 'native' | 'fallback' | 'unsupported';
export type VoiceErrorKind =
  | 'unsupported'
  | 'insecure-context'
  | 'permission-denied'
  | 'permission-revoked'
  | 'no-microphone'
  | 'mic-busy'
  | 'network'
  | 'service-error'
  | 'no-speech'
  | 'empty-transcript'
  | 'auth-required'
  | 'rate-limit'
  | 'fallback-disabled'
  | 'audio-too-large'
  | 'unknown';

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

interface UseVoiceOrderingOptions {
  isAuthenticated?: boolean;
  onTranscriptReady?: (text: string) => void;
}

const MAX_RECORDING_SECONDS = 60;
const FALLBACK_MIME_CANDIDATES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/ogg;codecs=opus',
  'audio/ogg',
  'audio/mp4',
];

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === 'undefined') return null;
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

function hasMediaRecordingSupport(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof navigator !== 'undefined' &&
    Boolean(navigator.mediaDevices && typeof navigator.mediaDevices.getUserMedia === 'function') &&
    typeof window.MediaRecorder !== 'undefined'
  );
}

function pickRecorderMimeType(): string {
  if (typeof window === 'undefined' || typeof window.MediaRecorder === 'undefined') return '';
  if (typeof window.MediaRecorder.isTypeSupported !== 'function') return '';
  for (const candidate of FALLBACK_MIME_CANDIDATES) {
    try {
      if (window.MediaRecorder.isTypeSupported(candidate)) return candidate;
    } catch {
      // ignore invalid mime probe
    }
  }
  return '';
}

function toSpeechRecognitionLang(locale: VoiceLocale): string {
  if (locale === 'hi-IN') return 'hi-IN';
  // Web Speech API uses en-IN for both English and Romanized Hinglish speech.
  return 'en-IN';
}

function cleanTextForSpeech(raw: string): string {
  return raw
    .replace(/`[^`]+`/g, '')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/[*_#>]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('Failed to read recorded audio.'));
    reader.onload = () => {
      const result = typeof reader.result === 'string' ? reader.result : '';
      const comma = result.indexOf(',');
      resolve(comma >= 0 ? result.slice(comma + 1) : result);
    };
    reader.readAsDataURL(blob);
  });
}

function mapMediaError(err: unknown): { kind: VoiceErrorKind; message: string } {
  const name = err && typeof err === 'object' && 'name' in err ? String((err as { name: string }).name) : '';
  if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
    return {
      kind: 'permission-denied',
      message: 'Microphone permission denied. Enable microphone access in your browser site settings and try again.',
    };
  }
  if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
    return {
      kind: 'no-microphone',
      message: 'No microphone was detected on this device. Please connect a microphone or type your message.',
    };
  }
  if (name === 'NotReadableError' || name === 'TrackStartError') {
    return {
      kind: 'mic-busy',
      message: 'Your microphone is already in use by another app or unavailable. Close it and try again.',
    };
  }
  if (name === 'SecurityError') {
    return {
      kind: 'insecure-context',
      message: 'Microphone access requires HTTPS (or localhost). Please use a secure connection or type your message.',
    };
  }
  return {
    kind: 'service-error',
    message: 'Could not access the microphone. Please check your device settings or type your message.',
  };
}

function mapTranscribeError(err: unknown): { kind: VoiceErrorKind; message: string } {
  const msg = err instanceof Error ? err.message : String(err || '');
  const lower = msg.toLowerCase();
  if (lower.includes('401') || lower.includes('unauthorized') || lower.includes('authentication')) {
    return { kind: 'auth-required', message: 'Please sign in to use voice transcription.' };
  }
  if (lower.includes('429') || lower.includes('rate_limit') || lower.includes('quota')) {
    return { kind: 'rate-limit', message: 'Voice transcription quota/rate limit reached. Please wait briefly or type your message.' };
  }
  if (lower.includes('voice_transcription_disabled') || lower.includes('voice_transcription_unavailable')) {
    return {
      kind: 'fallback-disabled',
      message: 'This browser does not support native speech recognition, and server transcription is not enabled. Please type your message.',
    };
  }
  if (lower.includes('413') || lower.includes('audio_too_large')) {
    return { kind: 'audio-too-large', message: 'Recording is too large. Please record a shorter message.' };
  }
  if (lower.includes('failed to fetch') || lower.includes('networkerror') || lower.includes('network')) {
    return { kind: 'network', message: 'Network error while transcribing audio. Check your connection and try again.' };
  }
  return {
    kind: 'service-error',
    message: msg ? `Transcription error: ${msg}` : 'Voice transcription service failed. Please try again or type your message.',
  };
}

export function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

export function useVoiceOrdering(options: UseVoiceOrderingOptions = {}) {
  const { isAuthenticated = false, onTranscriptReady } = options;
  const onTranscriptReadyRef = useRef(onTranscriptReady);
  onTranscriptReadyRef.current = onTranscriptReady;

  const [nativeSttSupported, setNativeSttSupported] = useState(false);
  const [nativeUnavailable, setNativeUnavailable] = useState(false);
  const [fallbackNotice, setFallbackNotice] = useState<string | null>(null);
  const [mediaRecorderSupported, setMediaRecorderSupported] = useState(false);
  const [isSecure, setIsSecure] = useState(true);
  const [fallbackEnabled, setFallbackEnabled] = useState<boolean | null>(null);
  const [fallbackReason, setFallbackReason] = useState<string | null>(null);
  const [maxAudioBytes, setMaxAudioBytes] = useState<number>(5 * 1024 * 1024);
  const [micPermission, setMicPermission] = useState<PermissionState | 'unknown'>('unknown');

  const [ttsSupported, setTtsSupported] = useState(false);
  const [ttsError, setTtsError] = useState<string | null>(null);
  const [ttsEnabled, setTtsEnabled] = useState(false);

  const [listening, setListening] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [activeMode, setActiveMode] = useState<VoiceInputMode | null>(null);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [mediaStream, setMediaStream] = useState<MediaStream | null>(null);
  const [locale, setLocale] = useState<VoiceLocale>('en-IN');
  const [interimTranscript, setInterimTranscript] = useState('');
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [voiceErrorKind, setVoiceErrorKind] = useState<VoiceErrorKind | null>(null);

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const permStatusRef = useRef<PermissionStatus | null>(null);
  const startingRef = useRef(false);
  const mountedRef = useRef(true);
  const cancelFallbackRef = useRef(false);
  const sessionIdRef = useRef(0);
  const nativeUnavailableRef = useRef(false);
  const nativeInitFailuresRef = useRef(0);
  const listeningRef = useRef(false);
  const activeModeRef = useRef<VoiceInputMode | null>(null);
  const nativeFinalRef = useRef('');
  const nativeGotTranscriptRef = useRef(false);

  listeningRef.current = listening;
  activeModeRef.current = activeMode;

  const setErrorState = useCallback((kind: VoiceErrorKind, message: string) => {
    setVoiceErrorKind(kind);
    setVoiceError(message);
  }, []);

  const clearTimer = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const releaseMediaStream = useCallback(() => {
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => {
        try {
          track.stop();
        } catch {
          // ignore track stop error
        }
      });
      mediaStreamRef.current = null;
      if (mountedRef.current) setMediaStream(null);
    }
  }, []);

  const stopAllResources = useCallback(
    (abortFallback = true) => {
      clearTimer();
      if (abortFallback) {
        cancelFallbackRef.current = true;
        sessionIdRef.current += 1;
      }
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {
          // ignore
        }
        recognitionRef.current = null;
      }
      if (mediaRecorderRef.current) {
        const mr = mediaRecorderRef.current;
        if (abortFallback) {
          mr.ondataavailable = null;
          mr.onstop = null;
          mr.onerror = null;
        }
        try {
          if (mr.state !== 'inactive') mr.stop();
        } catch {
          // ignore
        }
        if (abortFallback) mediaRecorderRef.current = null;
      }
      releaseMediaStream();
    },
    [clearTimer, releaseMediaStream]
  );

  // Detect browser capabilities & monitor microphone permission revocation.
  useEffect(() => {
    mountedRef.current = true;
    const secure = typeof window === 'undefined' ? true : window.isSecureContext !== false;
    setIsSecure(secure);
    setNativeSttSupported(Boolean(getSpeechRecognitionCtor()));
    setMediaRecorderSupported(hasMediaRecordingSupport());
    setTtsSupported(
      typeof window !== 'undefined' &&
        'speechSynthesis' in window &&
        typeof window.SpeechSynthesisUtterance !== 'undefined'
    );

    let cancelled = false;
    if (typeof navigator !== 'undefined' && navigator.permissions?.query) {
      navigator.permissions
        .query({ name: 'microphone' as PermissionName })
        .then((status) => {
          if (cancelled) return;
          permStatusRef.current = status;
          setMicPermission(status.state);
          status.onchange = () => {
            if (!mountedRef.current) return;
            setMicPermission(status.state);
            if (status.state === 'denied' && listeningRef.current) {
              stopAllResources(true);
              setListening(false);
              setTranscribing(false);
              setActiveMode(null);
              setRecordingSeconds(0);
              setInterimTranscript('');
              setErrorState(
                'permission-revoked',
                'Microphone permission was revoked while recording. Recording has stopped — re-enable mic access or type your message.'
              );
            }
          };
        })
        .catch(() => {
          // Firefox / older browsers may reject permissions.query({ name: 'microphone' })
        });
    }

    return () => {
      cancelled = true;
      mountedRef.current = false;
      if (permStatusRef.current) {
        permStatusRef.current.onchange = null;
        permStatusRef.current = null;
      }
      stopAllResources(true);
      if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, [setErrorState, stopAllResources]);

  // Query server-side transcription fallback status when authenticated (no secrets exposed).
  useEffect(() => {
    if (!isAuthenticated) {
      setFallbackEnabled(null);
      setFallbackReason(null);
      return;
    }
    let cancelled = false;
    api
      .voiceStatus()
      .then((res) => {
        if (cancelled) return;
        setFallbackEnabled(Boolean(res.enabled));
        setFallbackReason(res.reason || null);
        if (res.max_audio_bytes) setMaxAudioBytes(res.max_audio_bytes);
      })
      .catch(() => {
        if (cancelled) return;
        setFallbackEnabled(false);
        setFallbackReason('Could not check server transcription availability.');
      });
    return () => {
      cancelled = true;
    };
  }, [isAuthenticated]);

  const sttMode: VoiceInputMode = !isSecure
    ? 'unsupported'
    : nativeSttSupported && !nativeUnavailable
      ? 'native'
      : mediaRecorderSupported && fallbackEnabled !== false
        ? 'fallback'
        : 'unsupported';

  const sttSupported = sttMode !== 'unsupported';

  const startTimer = useCallback((onMaxReached: () => void) => {
    clearTimer();
    setRecordingSeconds(0);
    let elapsed = 0;
    timerRef.current = window.setInterval(() => {
      elapsed += 1;
      if (mountedRef.current) setRecordingSeconds(elapsed);
      if (elapsed >= MAX_RECORDING_SECONDS) {
        onMaxReached();
      }
    }, 1000);
  }, [clearTimer]);

  const stopListening = useCallback(() => {
    clearTimer();
    if (activeModeRef.current === 'fallback' && mediaRecorderRef.current) {
      const mr = mediaRecorderRef.current;
      try {
        if (mr.state !== 'inactive') {
          mr.stop();
        }
      } catch {
        releaseMediaStream();
        setListening(false);
        setActiveMode(null);
      }
      return;
    }
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // ignore
      }
    }
    setListening(false);
  }, [clearTimer, releaseMediaStream]);

  const cancelListening = useCallback(() => {
    stopAllResources(true);
    setListening(false);
    setTranscribing(false);
    setActiveMode(null);
    setRecordingSeconds(0);
    setInterimTranscript('');
    setVoiceError(null);
    setVoiceErrorKind(null);
    setFallbackNotice(null);
  }, [stopAllResources]);

  const startNativeRecognition = useCallback(
    (Ctor: SpeechRecognitionCtor, sessionId: number, onRecoverableFailure: (reason: string, detail: string) => void) => {
      const rec = new Ctor();
      rec.lang = toSpeechRecognitionLang(locale);
      rec.interimResults = true;
      rec.continuous = false;

      nativeFinalRef.current = '';
      nativeGotTranscriptRef.current = false;
      let sawError = false;
      let handedOffToFallback = false;

      rec.onresult = (event) => {
        if (!mountedRef.current || sessionId !== sessionIdRef.current) return;
        let interim = '';
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const res = event.results[i];
          const piece = res?.[0]?.transcript || '';
          if (res?.isFinal) nativeFinalRef.current += `${piece} `;
          else interim += piece;
        }
        const combined = `${nativeFinalRef.current}${interim}`.trim();
        if (combined) {
          nativeGotTranscriptRef.current = true;
          nativeInitFailuresRef.current = 0;
          setInterimTranscript(combined);
          onTranscriptReadyRef.current?.(combined);
        }
      };

      rec.onerror = (event) => {
        sawError = true;
        clearTimer();
        recognitionRef.current = null;
        if (!mountedRef.current || sessionId !== sessionIdRef.current) return;
        try {
          rec.abort();
        } catch {
          // ignore
        }
        setListening(false);
        setActiveMode(null);
        setRecordingSeconds(0);

        const code = event.error;
        if (code === 'not-allowed') {
          setErrorState(
            'permission-denied',
            'Microphone permission denied. Enable mic access in your browser site settings or type your message.'
          );
          return;
        }

        // Recoverable browser/service failures (e.g. Brave blocks Google Speech API -> "network",
        // privacy policies -> "service-not-allowed", missing locale pack -> "language-not-supported").
        if (
          (code === 'network' || code === 'service-not-allowed' || code === 'language-not-supported') &&
          !nativeGotTranscriptRef.current
        ) {
          handedOffToFallback = true;
          nativeUnavailableRef.current = true;
          setNativeUnavailable(true);
          const detail =
            code === 'network'
              ? 'Using server transcription (browser speech API blocked).'
              : code === 'service-not-allowed'
                ? 'Using server transcription (browser speech disabled).'
                : `Using server transcription for ${locale}.`;
          onRecoverableFailure(code, detail);
          return;
        }

        if (code === 'audio-capture') {
          setErrorState(
            'no-microphone',
            'No microphone could be captured. Check that your mic is connected and not in use.'
          );
        } else if (code === 'no-speech') {
          setErrorState('no-speech', 'No speech detected. Speak clearly after tapping the mic and try again.');
        } else if (code !== 'aborted') {
          setErrorState('service-error', `Voice recognition error (${code}). Please try again or type your message.`);
        }
      };

      rec.onend = () => {
        clearTimer();
        recognitionRef.current = null;
        if (!mountedRef.current || handedOffToFallback || sessionId !== sessionIdRef.current) return;
        setListening(false);
        setActiveMode(null);
        setRecordingSeconds(0);
        if (!sawError && !nativeGotTranscriptRef.current) {
          setErrorState('empty-transcript', 'No speech was captured. Please try speaking again or type your message.');
        } else {
          setInterimTranscript('');
        }
      };

      recognitionRef.current = rec;
      setActiveMode('native');
      setListening(true);
      setInterimTranscript('');
      startTimer(() => {
        try {
          rec.stop();
        } catch {
          // ignore
        }
      });

      try {
        rec.start();
      } catch {
        clearTimer();
        recognitionRef.current = null;
        setListening(false);
        setActiveMode(null);
        nativeInitFailuresRef.current += 1;
        if (nativeInitFailuresRef.current >= 1) {
          nativeUnavailableRef.current = true;
          setNativeUnavailable(true);
          onRecoverableFailure(
            'init-failed',
            'Using server transcription (browser speech unavailable).'
          );
        } else {
          setErrorState('service-error', 'Could not start speech recognition. Please try again or type your message.');
        }
      }
    },
    [clearTimer, locale, setErrorState, startTimer]
  );

  const startFallbackRecording = useCallback(async (sessionId: number) => {
    if (!isAuthenticated) {
      setErrorState('auth-required', 'Please sign in to use voice input in this browser.');
      return;
    }
    let serverReady = fallbackEnabled;
    let serverReason = fallbackReason;
    // Re-check once on mic click if initial status check failed (e.g. Render cold start/deploy).
    if (serverReady === false || serverReady === null) {
      try {
        const st = await api.voiceStatus();
        if (!mountedRef.current || sessionId !== sessionIdRef.current) return;
        serverReady = Boolean(st.enabled);
        serverReason = st.reason || null;
        setFallbackEnabled(serverReady);
        setFallbackReason(serverReason);
        if (st.max_audio_bytes) setMaxAudioBytes(st.max_audio_bytes);
      } catch {
        if (!mountedRef.current || sessionId !== sessionIdRef.current) return;
        serverReady = false;
        serverReason = 'Could not check server transcription availability.';
      }
    }
    if (serverReady === false) {
      setFallbackNotice(null);
      setErrorState(
        'fallback-disabled',
        serverReason || 'Native speech recognition is unsupported in this browser and server transcription is unavailable.'
      );
      return;
    }
    if (!hasMediaRecordingSupport()) {
      setErrorState(
        'unsupported',
        'Voice input and microphone recording are not supported in this browser. Please type your message instead.'
      );
      return;
    }

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      if (!mountedRef.current || sessionId !== sessionIdRef.current) return;
      const mapped = mapMediaError(err);
      setErrorState(mapped.kind, mapped.message);
      return;
    }

    if (!mountedRef.current || sessionId !== sessionIdRef.current) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }

    // Listen for live track termination (e.g. mic unplugged or revoked mid-recording).
    stream.getAudioTracks().forEach((track) => {
      track.onended = () => {
        if (!mountedRef.current || sessionId !== sessionIdRef.current || !listeningRef.current) return;
        stopAllResources(true);
        setListening(false);
        setActiveMode(null);
        setRecordingSeconds(0);
        setErrorState(
          'permission-revoked',
          'Microphone stream stopped unexpectedly (permission revoked or device disconnected).'
        );
      };
    });

    const preferredMime = pickRecorderMimeType();
    let recorder: MediaRecorder;
    try {
      recorder = preferredMime
        ? new MediaRecorder(stream, { mimeType: preferredMime })
        : new MediaRecorder(stream);
    } catch {
      stream.getTracks().forEach((t) => t.stop());
      setErrorState('unsupported', 'Could not initialize audio recording in this browser. Please type your message.');
      return;
    }

    mediaStreamRef.current = stream;
    setMediaStream(stream);
    mediaRecorderRef.current = recorder;
    chunksRef.current = [];
    cancelFallbackRef.current = false;

    recorder.ondataavailable = (ev: BlobEvent) => {
      if (sessionId !== sessionIdRef.current) return;
      if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
    };

    recorder.onerror = () => {
      clearTimer();
      releaseMediaStream();
      mediaRecorderRef.current = null;
      if (!mountedRef.current || sessionId !== sessionIdRef.current) return;
      setListening(false);
      setActiveMode(null);
      setRecordingSeconds(0);
      setErrorState('service-error', 'Microphone recording encountered an error. Please try again.');
    };

    recorder.onstop = async () => {
      clearTimer();
      releaseMediaStream();
      const recordedMime = recorder.mimeType || preferredMime || 'audio/webm';
      const chunks = chunksRef.current;
      chunksRef.current = [];
      mediaRecorderRef.current = null;

      if (!mountedRef.current || cancelFallbackRef.current || sessionId !== sessionIdRef.current) {
        if (mountedRef.current && sessionId === sessionIdRef.current) {
          setListening(false);
          setActiveMode(null);
          setRecordingSeconds(0);
        }
        return;
      }

      setListening(false);
      setActiveMode(null);
      setRecordingSeconds(0);

      const blob = new Blob(chunks, { type: recordedMime });
      if (blob.size < 200) {
        setErrorState('empty-transcript', 'Recording was too short or empty. Hold/speak a bit longer and try again.');
        return;
      }
      if (blob.size > maxAudioBytes) {
        const maxMb = (maxAudioBytes / (1024 * 1024)).toFixed(1);
        setErrorState('audio-too-large', `Recording exceeds ${maxMb} MB. Please record a shorter message.`);
        return;
      }

      setTranscribing(true);
      try {
        const audioBase64 = await blobToBase64(blob);
        if (!mountedRef.current || cancelFallbackRef.current || sessionId !== sessionIdRef.current) return;
        const result = await api.transcribeAudio({
          audio_base64: audioBase64,
          mime_type: recordedMime,
          language: locale,
        });
        if (!mountedRef.current || cancelFallbackRef.current || sessionId !== sessionIdRef.current) return;
        const text = (result.transcript || '').trim();
        if (!text || result.empty) {
          setErrorState('empty-transcript', 'No speech detected in the recording. Please try again or type your message.');
          return;
        }
        setVoiceError(null);
        setVoiceErrorKind(null);
        onTranscriptReadyRef.current?.(text);
      } catch (err) {
        if (!mountedRef.current || cancelFallbackRef.current || sessionId !== sessionIdRef.current) return;
        const mapped = mapTranscribeError(err);
        setErrorState(mapped.kind, mapped.message);
      } finally {
        if (mountedRef.current && sessionId === sessionIdRef.current) setTranscribing(false);
      }
    };

    setActiveMode('fallback');
    setListening(true);
    setInterimTranscript('');
    startTimer(() => {
      try {
        if (recorder.state !== 'inactive') recorder.stop();
      } catch {
        // ignore
      }
    });

    try {
      recorder.start();
    } catch {
      clearTimer();
      releaseMediaStream();
      mediaRecorderRef.current = null;
      setListening(false);
      setActiveMode(null);
      setErrorState('service-error', 'Could not start microphone recording. Please try again.');
    }
  }, [
    clearTimer,
    fallbackEnabled,
    fallbackReason,
    isAuthenticated,
    locale,
    maxAudioBytes,
    releaseMediaStream,
    setErrorState,
    startTimer,
    stopAllResources,
  ]);

  const startListening = useCallback(async () => {
    if (listeningRef.current || transcribing || startingRef.current) return;
    startingRef.current = true;
    setVoiceError(null);
    setVoiceErrorKind(null);
    setInterimTranscript('');

    try {
      if (typeof window !== 'undefined' && window.isSecureContext === false) {
        setErrorState(
          'insecure-context',
          'Voice input requires HTTPS (or localhost). Please use a secure connection or type your message.'
        );
        return;
      }

      const sessionId = sessionIdRef.current + 1;
      sessionIdRef.current = sessionId;

      const Ctor = getSpeechRecognitionCtor();
      if (Ctor && !nativeUnavailableRef.current) {
        setFallbackNotice(null);
        startNativeRecognition(Ctor, sessionId, (code, detail) => {
          if (!mountedRef.current || sessionId !== sessionIdRef.current) return;
          if (!isAuthenticated) {
            setErrorState(
              'auth-required',
              `${detail} Please sign in to use server-side voice transcription instead.`
            );
            return;
          }
          if (!hasMediaRecordingSupport()) {
            setErrorState(
              'unsupported',
              `${detail} Microphone recording is also unsupported in this browser. Please type your message.`
            );
            return;
          }
          setFallbackNotice(`${detail} Audio isn't stored.`);
          void startFallbackRecording(sessionId);
        });
        return;
      }

      // Browser lacks native Web Speech API (Firefox) OR native recognition already failed
      // in this session (e.g. Brave blocking Google Speech servers) -> use server STT fallback.
      await startFallbackRecording(sessionId);
    } finally {
      startingRef.current = false;
    }
  }, [
    isAuthenticated,
    setErrorState,
    startFallbackRecording,
    startNativeRecognition,
    transcribing,
  ]);

  const speak = useCallback(
    (rawText: string) => {
      if (!ttsEnabled || !ttsSupported || typeof window === 'undefined') return;
      const cleaned = cleanTextForSpeech(rawText);
      if (!cleaned) return;
      const textToRead =
        cleaned.length > 360
          ? `${cleaned.slice(0, 320)}. Check the chat screen for full menu details.`
          : cleaned;
      try {
        const synth = window.speechSynthesis;
        synth.cancel();
        const targetLang = toSpeechRecognitionLang(locale).toLowerCase();
        const baseLang = targetLang.split('-')[0];
        const voices = typeof synth.getVoices === 'function' ? synth.getVoices() : [];
        const matchedVoice =
          voices.find((v) => v.lang.toLowerCase() === targetLang) ||
          voices.find((v) => v.lang.toLowerCase().startsWith(`${baseLang}-`)) ||
          voices.find((v) => v.default) ||
          voices[0] ||
          null;

        const utt = new SpeechSynthesisUtterance(textToRead);
        if (matchedVoice) {
          utt.voice = matchedVoice;
          utt.lang = matchedVoice.lang;
        } else {
          utt.lang = toSpeechRecognitionLang(locale);
        }
        utt.rate = 1.02;
        utt.onerror = (ev) => {
          if (ev.error === 'canceled' || ev.error === 'interrupted') return;
          if (!mountedRef.current) return;
          const currentVoices = typeof synth.getVoices === 'function' ? synth.getVoices() : [];
          if (ev.error === 'synthesis-failed' && currentVoices.length === 0) {
            setTtsError(
              'No speech voices are available on this browser/device. Install a system voice (e.g. espeak-ng on Linux) or read replies in chat.'
            );
          } else if (ev.error === 'voice-unavailable' || ev.error === 'language-unavailable') {
            setTtsError(
              `No speech voice is installed for ${locale === 'hi-IN' ? 'Hindi' : 'English'} on this device.`
            );
          } else if (ev.error === 'not-allowed') {
            setTtsError('Audio playback was blocked by the browser. Interact with the page and try again.');
          } else {
            setTtsError('Speech playback failed in this browser. Responses remain readable in chat.');
          }
        };
        setTtsError(null);
        synth.speak(utt);
      } catch {
        setTtsError('Text-to-speech failed in this browser.');
      }
    },
    [locale, ttsEnabled, ttsSupported]
  );

  const toggleTts = useCallback(() => {
    if (!ttsSupported) {
      setTtsError('Text-to-speech (speech synthesis) is not supported in this browser.');
      return;
    }
    setTtsError(null);
    setTtsEnabled((prev) => {
      const next = !prev;
      if (!next && typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
      return next;
    });
  }, [ttsSupported]);

  const clearError = useCallback(() => {
    setVoiceError(null);
    setVoiceErrorKind(null);
    setTtsError(null);
    setFallbackNotice(null);
  }, []);

  return {
    sttSupported,
    sttMode,
    nativeSttSupported,
    nativeUnavailable,
    fallbackNotice,
    mediaRecorderSupported,
    fallbackEnabled,
    fallbackReason,
    isSecure,
    micPermission,
    ttsSupported,
    ttsEnabled,
    ttsError,
    listening,
    transcribing,
    activeMode,
    recordingSeconds,
    mediaStream,
    locale,
    setLocale,
    interimTranscript,
    voiceError,
    voiceErrorKind,
    toggleTts,
    startListening,
    stopListening,
    cancelListening,
    clearError,
    speak,
  };
}
