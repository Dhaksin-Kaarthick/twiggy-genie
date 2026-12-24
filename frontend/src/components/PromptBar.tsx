import React, { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { animate, useMotionValue, useMotionValueEvent, useReducedMotion } from 'motion/react';
import { Check, ChevronDown, Plus } from 'lucide-react';
import './PromptBar.css';

const ARROW_UP = [12, 4, 19, 11, 12.35, 4.35, 12.35, 20, 11.65, 20, 11.65, 4.35, 5, 11];
const SQUARE = [12, 6, 18, 6, 18, 12, 18, 18, 6, 18, 6, 12, 6, 6];
const EASE_IN_OUT: [number, number, number, number] = [0.77, 0, 0.175, 1];
const LINE = 22;

export interface PromptBarSource {
  key: string;
  name: string;
  description?: string;
  icon: React.ReactNode;
  insertText?: string;
}

export interface PromptBarCommand {
  key: string;
  name: string;
  description?: string;
  insertText?: string;
}

export interface PromptBarModel {
  key: string;
  name: string;
  tag?: string;
}

export interface PromptBarProps {
  value?: string;
  onChangeValue?: (next: string) => void;
  placeholder?: string;
  sources?: PromptBarSource[];
  commands?: PromptBarCommand[];
  models?: PromptBarModel[];
  defaultModel?: string;
  busy?: boolean;
  onSend?: (text: string) => void;
  onStop?: () => void;
  leftControls?: React.ReactNode;
  rightControls?: React.ReactNode;
  inputRef?: React.RefObject<HTMLTextAreaElement>;
  background?: string;
  color?: string;
  menuBackground?: string;
  sparkColor?: string;
  radius?: number;
  maxRows?: number;
  morphDuration?: number;
  squash?: number;
  tilt?: number;
  pressScale?: number;
  className?: string;
}

const mix = (a: number, b: number, t: number) => a + (b - a) * t;
const pathAt = (a: number[], b: number[], t: number) => {
  let d = '';
  for (let i = 0; i < a.length; i += 2) {
    d += `${i ? 'L' : 'M'}${mix(a[i], b[i], t).toFixed(2)} ${mix(a[i + 1], b[i + 1], t).toFixed(2)}`;
  }
  return `${d}Z`;
};

const parseToken = (draft: string) => {
  const m = /(^|\s)([@/])([\w-]*)$/.exec(draft);
  if (!m) return null;
  return { kind: m[2] === '@' ? 'at' : 'slash', query: m[3].toLowerCase(), start: m.index + m[1].length } as const;
};

function SendGlyph({
  busy,
  morphDuration,
  squash,
  tilt,
}: {
  busy: boolean;
  morphDuration: number;
  squash: number;
  tilt: number;
}) {
  const reduce = useReducedMotion();
  const svgRef = useRef<SVGSVGElement>(null);
  const pathRef = useRef<SVGPathElement>(null);
  const dir = useRef(busy ? 1 : -1);
  const t = useMotionValue(busy ? 1 : 0);

  useEffect(() => {
    const target = busy ? 1 : 0;
    dir.current = busy ? 1 : -1;
    if (t.get() === target) return undefined;
    const controls = animate(
      t,
      target,
      reduce ? { duration: 0 } : { duration: morphDuration / 1000, ease: EASE_IN_OUT }
    );
    return () => controls.stop();
  }, [busy, morphDuration, reduce, t]);

  useMotionValueEvent(t, 'change', (v) => {
    pathRef.current?.setAttribute('d', pathAt(ARROW_UP, SQUARE, v));
    const goo = reduce ? 0 : Math.sin(v * Math.PI);
    const sx = 1 - squash * goo;
    if (svgRef.current) {
      svgRef.current.style.transform = goo ? `rotate(${dir.current * tilt * goo}deg) scale(${sx}, ${1 / sx})` : '';
    }
  });

  return (
    <svg
      ref={svgRef}
      className="prompt-bar__glyph"
      viewBox="0 0 24 24"
      aria-hidden="true"
      fill="currentColor"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinejoin="round"
    >
      <path ref={pathRef} d={pathAt(ARROW_UP, SQUARE, t.get())} />
    </svg>
  );
}

export default function PromptBar({
  value,
  onChangeValue,
  placeholder = 'Ask Genie in English, Hinglish, or Hindi…',
  sources = [],
  commands = [],
  models = [],
  defaultModel = '',
  busy = false,
  onSend,
  onStop,
  leftControls,
  rightControls,
  inputRef: externalInputRef,
  background = '#f7f9f4',
  color = '#30362f',
  menuBackground = '#ffffff',
  sparkColor = '#75b64a',
  radius = 22,
  maxRows = 5,
  morphDuration = 240,
  squash = 0.12,
  tilt = 8,
  pressScale = 0.96,
  className = '',
}: PromptBarProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const internalInputRef = useRef<HTMLTextAreaElement>(null);
  const inputRef = externalInputRef ?? internalInputRef;
  const glowRef = useRef<HTMLSpanElement>(null);
  const rowRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const lastOpen = useRef<string | null>(null);
  const latest = useRef({ onSend, onStop });
  latest.current = { onSend, onStop };

  const [internalDraft, setInternalDraft] = useState('');
  const draft = value !== undefined ? value : internalDraft;
  const setDraft = useCallback(
    (next: string) => {
      if (onChangeValue) onChangeValue(next);
      if (value === undefined) setInternalDraft(next);
    },
    [onChangeValue, value]
  );

  const [modelKey, setModelKey] = useState(defaultModel);
  const [plusOpen, setPlusOpen] = useState(false);
  const [modelOpen, setModelOpen] = useState(false);
  const [dismissed, setDismissed] = useState(false);
  const [active, setActive] = useState(0);
  const [pressed, setPressed] = useState(false);

  const model = models.find((m) => m.key === modelKey) ?? models[0];
  const menuId = useId();
  const token = dismissed || modelOpen ? null : parseToken(draft);
  const open = plusOpen ? 'at' : token?.kind ?? (modelOpen ? 'model' : null);
  const query = plusOpen ? '' : token?.query ?? '';

  const list = useMemo(() => {
    if (open === 'at') {
      return sources.filter(
        (s) => s.name.toLowerCase().includes(query) || (s.description || '').toLowerCase().includes(query)
      );
    }
    if (open === 'slash') {
      return commands.filter(
        (c) =>
          c.name.replace(/^\//, '').toLowerCase().startsWith(query) ||
          (c.description || '').toLowerCase().includes(query)
      );
    }
    if (open === 'model') return models;
    return [];
  }, [open, query, sources, commands, models]);

  const cursor = Math.min(active, Math.max(0, list.length - 1));
  const canSend = draft.trim().length > 0;
  const armed = busy || canSend;

  const focusInput = () => inputRef.current?.focus({ preventScroll: true });
  const closeMenus = useCallback(() => {
    setPlusOpen(false);
    setModelOpen(false);
  }, []);

  useLayoutEffect(() => {
    const glow = glowRef.current;
    if (!glow || !open) return;
    const row = rowRefs.current[cursor];
    if (!row) {
      glow.style.opacity = '0';
      return;
    }
    const fresh = lastOpen.current !== open;
    lastOpen.current = open;
    if (fresh) glow.style.transition = 'none';
    const menu = row.parentElement;
    if (menu) {
      if (row.offsetTop < menu.scrollTop) menu.scrollTop = row.offsetTop;
      if (row.offsetTop + row.offsetHeight > menu.scrollTop + menu.clientHeight) {
        menu.scrollTop = row.offsetTop + row.offsetHeight - menu.clientHeight;
      }
    }
    glow.style.top = `${row.offsetTop}px`;
    glow.style.height = `${row.offsetHeight}px`;
    glow.style.opacity = '1';
    if (fresh) {
      void glow.offsetHeight;
      glow.style.transition = '';
    }
  }, [open, cursor, list]);

  useEffect(() => {
    if (!open) lastOpen.current = null;
  }, [open]);

  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) {
        closeMenus();
        setDismissed(true);
      }
    };
    document.addEventListener('pointerdown', onDown);
    return () => document.removeEventListener('pointerdown', onDown);
  }, [open, closeMenus]);

  useLayoutEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = '0px';
    const max = LINE * maxRows;
    el.style.height = `${Math.min(el.scrollHeight, max)}px`;
    el.style.overflowY = el.scrollHeight > max ? 'auto' : 'hidden';
  }, [draft, maxRows, inputRef]);

  const pick = (row: PromptBarSource | PromptBarCommand | PromptBarModel) => {
    if (open === 'model') {
      setModelKey(row.key);
      setModelOpen(false);
      focusInput();
      return;
    }
    const head = token ? draft.slice(0, token.start) : draft;
    const insert = 'insertText' in row && row.insertText ? row.insertText : `${row.name} `;
    setDraft(`${head}${head && !head.endsWith(' ') ? ' ' : ''}${insert}`);
    setPlusOpen(false);
    setDismissed(false);
    focusInput();
  };

  const send = () => {
    if (!canSend || busy) return;
    latest.current.onSend?.(draft.trim());
    setDraft('');
    setDismissed(false);
    closeMenus();
    focusInput();
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.nativeEvent.isComposing) return;
    if (open && list.length) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        setActive((cursor + (e.key === 'ArrowDown' ? 1 : list.length - 1)) % list.length);
        return;
      }
      if ((e.key === 'Enter' && !e.shiftKey) || (e.key === 'Tab' && !e.shiftKey)) {
        e.preventDefault();
        pick(list[cursor]);
        return;
      }
    }
    if (e.key === 'Escape') {
      if (open) {
        e.preventDefault();
        setDismissed(true);
        closeMenus();
      }
      return;
    }
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  return (
    <div
      ref={rootRef}
      onBlur={(e) => {
        if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget as Node)) {
          closeMenus();
          setDismissed(true);
        }
      }}
      className={`prompt-bar${className ? ` ${className}` : ''}`}
      data-busy={busy ? '' : undefined}
      style={
        {
          '--pb-bg': background,
          '--pb-ink': color,
          '--pb-menu': menuBackground,
          '--pb-radius': `${radius}px`,
          '--pb-spark': sparkColor,
          '--pb-press': pressScale,
        } as React.CSSProperties
      }
    >
      {open ? (
        <div
          className="prompt-bar__menu"
          key={open}
          id={menuId}
          role={list.length ? 'listbox' : 'status'}
          aria-label={open === 'at' ? 'Quick filters' : open === 'slash' ? 'Commands' : 'Models'}
          data-kind={open}
        >
          <span ref={glowRef} className="prompt-bar__glow" aria-hidden="true" />
          {list.map((row, i) => (
            <button
              key={row.key}
              ref={(el) => {
                rowRefs.current[i] = el;
              }}
              type="button"
              role="option"
              tabIndex={-1}
              id={`${menuId}-${i}`}
              aria-selected={i === cursor}
              className="prompt-bar__row"
              onMouseDown={(e) => e.preventDefault()}
              onPointerMove={(e) => {
                if (e.pointerType === 'mouse') setActive(i);
              }}
              onClick={() => pick(row)}
            >
              {open === 'at' && 'icon' in row ? (
                <span className="prompt-bar__row-icon">{(row as PromptBarSource).icon}</span>
              ) : null}
              <span className="prompt-bar__row-name">{row.name}</span>
              {'description' in row && row.description ? (
                <span className="prompt-bar__row-desc">{row.description}</span>
              ) : null}
              {open === 'model' && 'tag' in row ? (
                <>
                  <span className="prompt-bar__row-tag">{row.tag}</span>
                  <span className="prompt-bar__row-check" data-on={row.key === model?.key ? '' : undefined}>
                    <Check size={13} strokeWidth={2.5} />
                  </span>
                </>
              ) : null}
            </button>
          ))}
          {list.length === 0 ? <div className="prompt-bar__empty">No matches for “{query}”</div> : null}
        </div>
      ) : null}

      <div
        className="prompt-bar__field"
        role="presentation"
        onPointerDown={(e) => {
          if (e.target === e.currentTarget || e.target === inputRef.current) closeMenus();
        }}
        onClick={(e) => {
          if (!(e.target as HTMLElement).closest('button')) focusInput();
        }}
      >
        <textarea
          ref={inputRef}
          className="prompt-bar__input"
          rows={1}
          value={draft}
          placeholder={placeholder}
          aria-label="Prompt"
          aria-autocomplete="list"
          aria-controls={open ? menuId : undefined}
          aria-activedescendant={open && list.length ? `${menuId}-${cursor}` : undefined}
          onChange={(e) => {
            setDraft(e.target.value);
            setDismissed(false);
            closeMenus();
            setActive(0);
          }}
          onKeyDown={onKeyDown}
        />

        <div className="prompt-bar__bar">
          {sources.length > 0 ? (
            <button
              type="button"
              className="prompt-bar__tool"
              aria-label="Add quick filter or preference"
              title="Quick filters (@)"
              aria-haspopup="listbox"
              aria-expanded={plusOpen}
              data-on={plusOpen ? '' : undefined}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => {
                setDismissed(true);
                setModelOpen(false);
                setActive(0);
                setPlusOpen((v) => !v);
                focusInput();
              }}
            >
              <Plus size={18} strokeWidth={2.2} />
            </button>
          ) : null}
          {models.length > 0 ? (
            <button
              type="button"
              className="prompt-bar__pick"
              aria-label="Choose model"
              title={model?.name}
              aria-haspopup="listbox"
              aria-expanded={modelOpen}
              data-on={modelOpen ? '' : undefined}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => {
                setDismissed(true);
                setPlusOpen(false);
                setActive(Math.max(0, models.indexOf(model)));
                setModelOpen((v) => !v);
                focusInput();
              }}
            >
              <span>{model?.name}</span>
              <ChevronDown size={13} strokeWidth={2} />
            </button>
          ) : null}
          {leftControls}
          <span className="prompt-bar__spacer" />
          {rightControls}
          <button
            type="button"
            className="prompt-bar__send"
            disabled={!armed}
            aria-label={busy ? 'Stop' : 'Send'}
            data-armed={armed ? '' : undefined}
            data-pressed={pressed ? '' : undefined}
            onMouseDown={(e) => e.preventDefault()}
            onPointerDown={(e) => {
              if (e.button === 0 && armed) setPressed(true);
            }}
            onPointerUp={() => setPressed(false)}
            onPointerCancel={() => setPressed(false)}
            onPointerLeave={() => setPressed(false)}
            onClick={() => {
              if (busy) latest.current.onStop?.();
              else send();
            }}
          >
            <SendGlyph busy={busy} morphDuration={morphDuration} squash={squash} tilt={tilt} />
          </button>
        </div>
      </div>
    </div>
  );
}
