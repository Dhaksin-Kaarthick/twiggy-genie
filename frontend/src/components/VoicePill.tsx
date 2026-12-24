import React, { useEffect, useRef, useState } from 'react';
import { ArrowLeft, Mic } from 'lucide-react';
import './VoicePill.css';

const LOOP = 4.8;
const SYLLABLES: readonly (readonly [number, number, number])[] = [
  [0.1, 0.16, 0.9],
  [0.3, 0.12, 0.7],
  [0.5, 0.2, 1],
  [0.95, 0.14, 0.8],
  [1.15, 0.1, 0.6],
  [1.3, 0.22, 0.95],
  [1.9, 0.16, 0.85],
  [2.12, 0.12, 0.7],
  [2.3, 0.18, 0.9],
  [2.55, 0.1, 0.5],
  [3.05, 0.24, 1],
  [3.4, 0.12, 0.75],
  [3.6, 0.16, 0.9],
];
const MIC_BINS: readonly (readonly [number, number])[] = [
  [1, 4],
  [4, 11],
  [11, 33],
];
const MIC_GAIN = 2.2;
const DT_MAX = 0.05;
const SLIDE_MIN = 4;
const SAMPLE_TIME = 1 / 15;
const WAVE_MAX = 80;

export type VoicePillStopReason =
  | 'release'
  | 'tap'
  | 'key'
  | 'escape'
  | 'blur'
  | 'cancel'
  | 'disabled'
  | 'mic-denied'
  | 'unmount';

export interface VoicePillProps {
  accentColor?: string;
  iconColor?: string;
  background?: string;
  size?: number;
  shape?: 'pill' | 'rounded';
  reach?: number;
  showTime?: boolean;
  waveform?: boolean;
  slideToCancel?: boolean;
  cancelDistance?: number;
  attack?: number;
  release?: number;
  sensitivity?: number;
  floor?: number;
  openDuration?: number;
  pressScale?: number;
  mode?: 'auto' | 'hold' | 'toggle';
  holdAfter?: number;
  reactive?: 'simulated' | 'mic';
  /** Optional external MediaStream (avoids opening a second microphone stream). */
  externalStream?: MediaStream | null;
  /** Optional external active state sync (collapses capsule if parent stops/errors). */
  active?: boolean;
  /** Optional signal (e.g. error message) that forces an expanded pill back to idle. */
  resetSignal?: string | null;
  disabled?: boolean;
  ariaLabel?: string;
  title?: string;
  onStart?: (payload: { source: 'simulated' | 'mic' }) => void;
  onStop?: (payload: { reason: VoicePillStopReason; duration: number }) => void;
  className?: string;
}

interface AudioState {
  ctx: AudioContext;
  stream: MediaStream | null;
  ownsStream: boolean;
  src: MediaStreamAudioSourceNode | null;
  analyser: AnalyserNode | null;
  buf: Uint8Array<ArrayBuffer> | null;
}

interface PillState {
  listening: boolean;
  pointerId: number | null;
  ownPress: boolean;
  downX: number;
  sliding: boolean;
  hist: number[];
  tick: number;
  acc: number;
  downAt: number;
  startedAt: number;
  raf: number;
  last: number;
  env: number;
  t0: number;
  audio: AudioState | null;
}

const simulatedLevel = (t: number) => {
  const u = t % LOOP;
  let a = 0.06;
  for (const [s, d, p] of SYLLABLES) {
    const x = (u - s) / d;
    if (x >= 0 && x <= 1) a = Math.max(a, p * 0.5 * (1 - Math.cos(2 * Math.PI * x)));
  }
  return a * (0.7 + 0.3 * Math.abs(Math.sin(2 * Math.PI * 7.1 * u)));
};

const micLevel = (analyser: AnalyserNode, buf: Uint8Array<ArrayBuffer>) => {
  analyser.getByteFrequencyData(buf);
  let total = 0;
  for (const [lo, hi] of MIC_BINS) {
    let sum = 0;
    for (let i = lo; i < hi; i += 1) sum += buf[i];
    total += sum / ((hi - lo) * 255);
  }
  return (total / MIC_BINS.length) * MIC_GAIN;
};

const drawWave = (
  s: PillState,
  canvas: HTMLCanvasElement,
  level: number,
  color: string,
  floor: number,
  dt: number
) => {
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const rect = canvas.getBoundingClientRect();
  const W = Math.max(1, Math.round(rect.width * dpr));
  const H = Math.max(1, Math.round(rect.height * dpr));
  if (canvas.width !== W || canvas.height !== H) {
    canvas.width = W;
    canvas.height = H;
  }
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  s.acc = Math.max(s.acc, level);
  s.tick += dt;
  if (s.tick >= SAMPLE_TIME) {
    s.tick %= SAMPLE_TIME;
    s.hist.push(s.acc);
    s.acc = 0;
    if (s.hist.length > WAVE_MAX) s.hist.shift();
  }
  const bw = 2 * dpr;
  const step = 3 * dpr;
  const shift = (s.tick / SAMPLE_TIME) * step;
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = color;
  for (let i = 0; i < s.hist.length; i += 1) {
    const v = s.hist[s.hist.length - 1 - i];
    const x = W - (i + 1) * step - shift;
    if (x + bw < 0) break;
    const h = Math.max(bw, (floor + (1 - floor) * v) * H);
    const t = Math.min(1, Math.max(0, (x + bw / 2) / (W * 0.55)));
    const fade = t * t * (3 - 2 * t);
    ctx.globalAlpha = (0.35 + 0.65 * v) * fade;
    ctx.beginPath();
    ctx.roundRect(x, (H - h) / 2, bw, h, bw / 2);
    ctx.fill();
  }
  ctx.globalAlpha = 1;
};

const formatClock = (ms: number) => {
  const s = Math.floor(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
};

const attachStream = (s: PillState, stream: MediaStream, ownsStream: boolean) => {
  const w = window as unknown as { AudioContext?: typeof AudioContext; webkitAudioContext?: typeof AudioContext };
  const Ctx = w.AudioContext || w.webkitAudioContext;
  if (!Ctx) return;
  if (!s.audio) {
    s.audio = {
      ctx: new Ctx(),
      stream: null,
      ownsStream: false,
      src: null,
      analyser: null,
      buf: null,
    };
  }
  const a = s.audio;
  if (a.stream === stream && a.analyser) return;
  if (a.src) {
    try {
      a.src.disconnect();
    } catch {
      // ignore
    }
  }
  if (a.stream && a.ownsStream && a.stream !== stream) {
    a.stream.getTracks().forEach((t) => t.stop());
  }
  if (a.ctx.state === 'suspended') {
    a.ctx.resume().catch(() => {});
  }
  a.stream = stream;
  a.ownsStream = ownsStream;
  a.src = a.ctx.createMediaStreamSource(stream);
  a.analyser = a.ctx.createAnalyser();
  a.analyser.fftSize = 256;
  a.analyser.smoothingTimeConstant = 0;
  a.src.connect(a.analyser);
  a.buf = new Uint8Array(new ArrayBuffer(a.analyser.frequencyBinCount));
};

const openMic = async (s: PillState) => {
  const w = window as unknown as { AudioContext?: typeof AudioContext; webkitAudioContext?: typeof AudioContext };
  const Ctx = w.AudioContext || w.webkitAudioContext;
  if (!Ctx || !navigator.mediaDevices?.getUserMedia) throw new Error('unsupported');
  const startedAt = s.startedAt;
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  if (!s.listening || s.startedAt !== startedAt) {
    stream.getTracks().forEach((t) => t.stop());
    return;
  }
  attachStream(s, stream, true);
};

const closeMic = (s: PillState) => {
  const a = s.audio;
  if (!a?.stream) return;
  if (a.ownsStream) {
    a.stream.getTracks().forEach((t) => t.stop());
  }
  try {
    a.src?.disconnect();
  } catch {
    // ignore
  }
  a.stream = null;
  a.ownsStream = false;
  a.src = null;
  a.analyser = null;
  a.buf = null;
};

export default function VoicePill({
  accentColor = '#fafafa',
  iconColor = '#d4d4d8',
  background = '#1c1c1e',
  size = 28,
  shape = 'pill',
  reach = 8,
  showTime = true,
  waveform = true,
  slideToCancel = true,
  cancelDistance = 64,
  attack = 40,
  release = 240,
  sensitivity = 1,
  floor = 0.1,
  openDuration = 200,
  pressScale = 0.95,
  mode = 'auto',
  holdAfter = 300,
  reactive = 'simulated',
  externalStream = null,
  active,
  resetSignal,
  disabled = false,
  ariaLabel = 'Dictate',
  title,
  onStart,
  onStop,
  className = '',
}: VoicePillProps) {
  const [listening, setListening] = useState(false);
  const [pressed, setPressed] = useState(false);
  const [input, setInput] = useState<'pointer' | 'key'>('pointer');
  const timeRef = useRef<HTMLSpanElement>(null);
  const rootRef = useRef<HTMLButtonElement>(null);
  const waveRef = useRef<HTMLCanvasElement>(null);
  const st = useRef<PillState>({
    listening: false,
    pointerId: null,
    ownPress: false,
    downX: 0,
    sliding: false,
    hist: [],
    tick: 0,
    acc: 0,
    downAt: 0,
    startedAt: 0,
    raf: 0,
    last: 0,
    env: 0,
    t0: 0,
    audio: null,
  });
  const cfg = useRef({
    attack,
    release,
    sensitivity,
    floor,
    mode,
    holdAfter,
    reactive,
    showTime,
    waveform,
    slideToCancel,
    cancelDistance,
    accentColor,
    onStart,
    onStop,
  });
  cfg.current = {
    attack,
    release,
    sensitivity,
    floor,
    mode,
    holdAfter,
    reactive,
    showTime,
    waveform,
    slideToCancel,
    cancelDistance,
    accentColor,
    onStart,
    onStop,
  };

  const frame = (now: number) => {
    const s = st.current;
    const c = cfg.current;
    const dt = Math.min((now - s.last) / 1000, DT_MAX);
    s.last = now;
    let target = 0;
    if (s.listening) {
      if (s.audio?.analyser && s.audio.buf) target = micLevel(s.audio.analyser, s.audio.buf);
      else target = simulatedLevel((now - s.t0) / 1000);
    }
    target = Math.min(1, target * c.sensitivity);
    const tau = Math.max(1, target > s.env ? c.attack : c.release) / 1000;
    s.env += (target - s.env) * (1 - Math.exp(-dt / tau));
    if (s.listening && c.showTime && timeRef.current) {
      const text = formatClock(now - s.startedAt);
      if (timeRef.current.textContent !== text) timeRef.current.textContent = text;
    }
    if (s.listening && c.waveform && waveRef.current) {
      drawWave(s, waveRef.current, s.env, c.accentColor, c.floor, dt);
    }
    s.raf = s.listening ? requestAnimationFrame(frame) : 0;
  };

  const end = (reason: VoicePillStopReason, notify = true) => {
    const s = st.current;
    const c = cfg.current;
    if (!s.listening) return;
    s.listening = false;
    closeMic(s);
    setListening(false);
    setInput(reason === 'key' || reason === 'escape' ? 'key' : 'pointer');
    if (notify) {
      c.onStop?.({ reason, duration: Math.round(performance.now() - s.startedAt) });
    }
  };

  const begin = (kind: 'pointer' | 'key', notify = true) => {
    const s = st.current;
    const c = cfg.current;
    if (s.listening || disabled) return;
    s.listening = true;
    s.hist = Array(WAVE_MAX).fill(0);
    s.tick = 0;
    s.acc = 0;
    s.env = 0;
    s.startedAt = performance.now();
    s.t0 = s.startedAt;
    s.last = s.startedAt;
    if (timeRef.current) timeRef.current.textContent = '0:00';
    setListening(true);
    setInput(kind);
    if (!s.raf) s.raf = requestAnimationFrame(frame);
    if (notify) {
      c.onStart?.({ source: c.reactive });
    }
    if (externalStream) {
      attachStream(s, externalStream, false);
    } else if (c.reactive === 'mic' && notify) {
      const startedAt = s.startedAt;
      openMic(s).catch(() => {
        if (s.startedAt === startedAt) end('mic-denied');
      });
    }
  };

  // Attach parent's live MediaStream (from MediaRecorder fallback) without double getUserMedia.
  useEffect(() => {
    const s = st.current;
    if (externalStream && s.listening) {
      try {
        attachStream(s, externalStream, false);
      } catch {
        // fallback gracefully to simulated waveform
      }
    } else if (!externalStream && s.audio && !s.audio.ownsStream) {
      closeMic(s);
    }
  }, [externalStream, listening]);

  // Sync capsule visually when parent hook controls listening (e.g. error, 60s cap, revoke).
  useEffect(() => {
    if (active === undefined) return;
    if (active && !st.current.listening) {
      begin('pointer', false);
    } else if (!active && st.current.listening) {
      end('disabled', false);
    }
  }, [active]);

  // Collapse immediately if parent reports an error while starting before `active` ever flipped true.
  useEffect(() => {
    if (resetSignal && st.current.listening) {
      end('mic-denied', false);
    }
  }, [resetSignal]);

  const settleSlide = () => {
    const s = st.current;
    const root = rootRef.current;
    s.sliding = false;
    if (!root) return;
    delete root.dataset.sliding;
    root.style.setProperty('--vp-slide', '0px');
    root.style.setProperty('--vp-cancel', '0');
  };

  const onPointerMove = (e: React.PointerEvent<HTMLButtonElement>) => {
    const s = st.current;
    const c = cfg.current;
    const root = rootRef.current;
    if (!root || s.pointerId !== e.pointerId || !c.slideToCancel || !s.listening || !s.ownPress) return;
    const dx = e.clientX - s.downX;
    if (!s.sliding && dx > -SLIDE_MIN) return;
    s.sliding = true;
    root.dataset.sliding = '';
    const pull = Math.min(c.cancelDistance + 24, Math.max(0, -dx));
    root.style.setProperty('--vp-slide', `${-pull}px`);
    const progress = Math.min(1, pull / c.cancelDistance);
    root.style.setProperty('--vp-cancel', progress.toFixed(3));
    if (progress >= 1) {
      settleSlide();
      end('cancel');
    }
  };

  const onPointerDown = (e: React.PointerEvent<HTMLButtonElement>) => {
    const s = st.current;
    if (disabled || e.button !== 0 || !e.isPrimary || s.pointerId !== null) return;
    s.pointerId = e.pointerId;
    s.downX = e.clientX;
    s.downAt = performance.now();
    try {
      e.currentTarget.setPointerCapture(e.pointerId);
    } catch {
      // ignore
    }
    setPressed(true);
    s.ownPress = !s.listening;
    if (!s.listening) begin('pointer');
  };

  const onPointerUp = (e: React.PointerEvent<HTMLButtonElement>) => {
    const s = st.current;
    const c = cfg.current;
    if (e.pointerId !== s.pointerId) return;
    s.pointerId = null;
    setPressed(false);
    if (s.sliding) settleSlide();
    try {
      if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId);
    } catch {
      // ignore
    }
    if (!s.listening) return;
    if (e.type !== 'pointerup') {
      end('cancel');
      return;
    }
    const held = performance.now() - s.downAt;
    const isHold = c.mode === 'hold' || (c.mode === 'auto' && held >= c.holdAfter);
    if (s.ownPress) {
      if (isHold) end('release');
    } else {
      end(held < c.holdAfter ? 'tap' : 'release');
    }
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
    if (e.key === 'Escape') {
      end('escape');
      return;
    }
    if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) {
      e.preventDefault();
      if (st.current.listening) end('key');
      else begin('key');
    }
  };

  const onClick = (e: React.MouseEvent<HTMLButtonElement>) => {
    if (e.detail === 0 && st.current.pointerId === null && !(e.nativeEvent as PointerEvent).pointerType) {
      if (st.current.listening) end('key');
      else begin('key');
    }
  };

  useEffect(() => {
    if (!pressed && !listening) return undefined;
    const stop = () => {
      st.current.pointerId = null;
      setPressed(false);
      settleSlide();
      end('blur');
    };
    const onVis = () => {
      if (document.hidden) stop();
    };
    window.addEventListener('blur', stop);
    document.addEventListener('visibilitychange', onVis);
    return () => {
      window.removeEventListener('blur', stop);
      document.removeEventListener('visibilitychange', onVis);
    };
  }, [pressed, listening]);

  useEffect(() => {
    if (disabled) end('disabled');
  }, [disabled]);

  useEffect(() => {
    const s = st.current;
    return () => {
      end('unmount', false);
      cancelAnimationFrame(s.raf);
      s.audio?.ctx.close().catch(() => {});
    };
  }, []);

  const radius = shape === 'rounded' ? Math.round(size * 0.29) : size / 2;
  const hit = Math.max(0, Math.min(10, (44 - size) / 2));
  const timeSize = Math.max(10, Math.round(size * 0.32));
  const clockW = showTime ? Math.round(timeSize * 2.7) + 4 : 0;
  const waveW = waveform ? Math.round(size * 1.95) : 0;
  const extra = clockW + waveW;

  return (
    <button
      type="button"
      disabled={disabled}
      aria-label={ariaLabel}
      aria-pressed={listening}
      title={title}
      className={`voice-pill${className ? ` ${className}` : ''}`}
      data-state={listening ? 'listening' : 'idle'}
      data-pressed={pressed ? '' : undefined}
      data-input={input}
      data-time={showTime ? '' : undefined}
      ref={rootRef}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      onLostPointerCapture={onPointerUp}
      onKeyDown={onKeyDown}
      onClick={onClick}
      onContextMenu={(e) => e.preventDefault()}
      style={
        {
          '--vp-accent': accentColor,
          '--vp-icon': iconColor,
          '--vp-bg': background,
          '--vp-size': `${size}px`,
          '--vp-radius': `${radius}px`,
          '--vp-reach': `${reach}px`,
          '--vp-extra': `${extra}px`,
          '--vp-clock-w': `${clockW}px`,
          '--vp-wave-w': `${waveW}px`,
          '--vp-stop': `${Math.round(size * 0.3)}px`,
          '--vp-icon-size': `${Math.round(size * 0.48)}px`,
          '--vp-time-size': `${timeSize}px`,
          '--vp-open': `${openDuration}ms`,
          '--vp-press': pressScale,
          '--vp-hit': `${hit}px`,
        } as React.CSSProperties
      }
    >
      <span className="voice-pill__capsule" aria-hidden="true" />
      {waveform ? <canvas ref={waveRef} className="voice-pill__wave" aria-hidden="true" /> : null}
      {slideToCancel ? (
        <span className="voice-pill__cancel" aria-hidden="true">
          <ArrowLeft size={12} strokeWidth={2.2} />
          <span>Cancel</span>
        </span>
      ) : null}
      {showTime ? (
        <span ref={timeRef} className="voice-pill__time" aria-hidden="true">
          0:00
        </span>
      ) : null}
      <span className="voice-pill__glyph">
        <span className="voice-pill__mic">
          <Mic size={Math.round(size * 0.48)} strokeWidth={2} />
        </span>
        <span className="voice-pill__stop" aria-hidden="true" />
      </span>
    </button>
  );
}
