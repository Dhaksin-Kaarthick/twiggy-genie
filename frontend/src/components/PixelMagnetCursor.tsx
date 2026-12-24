import React, { useEffect, useRef } from 'react';

interface PixelMagnetCursorProps {
  colors?: string[];
  count?: number;
  maxRadius?: number;
  minSize?: number;
  maxSize?: number;
}

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  angle: number;
  orbit: number;
  speed: number;
  size: number;
  color: string;
  alpha: number;
  spring: number;
  damping: number;
}

const DEFAULT_COLORS = ['#75B64A', '#355C36', '#9DCF81', '#5E9A38', '#C2E2B0', '#F4D58B'];

/**
 * Lightweight, pointer-events-none canvas pixel swarm that magnetically follows
 * the cursor across the entire application. Automatically disabled on touch
 * devices and when prefers-reduced-motion is enabled.
 */
const PixelMagnetCursor: React.FC<PixelMagnetCursorProps> = ({
  colors = DEFAULT_COLORS,
  count = 22,
  maxRadius = 38,
  minSize = 3,
  maxSize = 6,
}) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;

    const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    const coarsePointer = window.matchMedia?.('(pointer: coarse)').matches ?? false;
    if (reduceMotion || coarsePointer) return undefined;

    const ctx = canvas.getContext('2d');
    if (!ctx) return undefined;

    let dpr = Math.min(window.devicePixelRatio || 1, 2);
    let width = window.innerWidth;
    let height = window.innerHeight;

    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();

    const particles: Particle[] = Array.from({ length: count }, (_, i) => {
      const size = minSize + Math.random() * (maxSize - minSize);
      return {
        x: width / 2,
        y: height / 2,
        vx: 0,
        vy: 0,
        angle: (Math.PI * 2 * i) / count + Math.random() * 0.6,
        orbit: 10 + Math.random() * Math.max(8, maxRadius - 10),
        speed: (Math.random() < 0.5 ? -1 : 1) * (0.9 + Math.random() * 1.6),
        size,
        color: colors[i % colors.length],
        alpha: i % colors.length === colors.length - 1 ? 0.72 : 0.45 + Math.random() * 0.35,
        spring: 0.065 + Math.random() * 0.055,
        damping: 0.76 + Math.random() * 0.08,
      };
    });

    const pointer = {
      x: width / 2,
      y: height / 2,
      active: false,
      hoverInteractive: false,
      lastMove: 0,
      presence: 0,
      burst: 0,
    };

    let raf = 0;
    let lastTime = performance.now();
    let alive = true;

    const isInteractive = (target: EventTarget | null) => {
      if (!(target instanceof Element)) return false;
      return Boolean(target.closest('a, button, [role="button"], input, select, textarea, label'));
    };

    const tick = (now: number) => {
      raf = 0;
      if (!alive) return;

      const dt = Math.min(0.05, Math.max(0.004, (now - lastTime) / 1000));
      lastTime = now;

      const idleMs = now - pointer.lastMove;
      const targetPresence = pointer.active && idleMs < 2400 ? 1 : 0;
      pointer.presence += (targetPresence - pointer.presence) * (1 - Math.exp(-dt * (targetPresence > pointer.presence ? 10 : 3.2)));
      if (Math.abs(targetPresence - pointer.presence) < 0.01) pointer.presence = targetPresence;

      pointer.burst *= Math.exp(-dt * 7.5);
      if (pointer.burst < 0.01) pointer.burst = 0;

      ctx.clearRect(0, 0, width, height);

      if (pointer.presence > 0.01) {
        const orbitScale = pointer.hoverInteractive ? 0.68 : 1;
        const speedScale = pointer.hoverInteractive ? 1.55 : 1;

        for (let i = 0; i < particles.length; i++) {
          const p = particles[i];
          p.angle += p.speed * speedScale * dt;
          const r = p.orbit * orbitScale + pointer.burst * (22 + (i % 5) * 6);
          const tx = pointer.x + Math.cos(p.angle) * r;
          const ty = pointer.y + Math.sin(p.angle) * r;

          p.vx += (tx - p.x) * p.spring;
          p.vy += (ty - p.y) * p.spring;
          p.vx *= p.damping;
          p.vy *= p.damping;
          p.x += p.vx;
          p.y += p.vy;

          const s = p.size * (pointer.hoverInteractive ? 1.15 : 1) * (0.65 + 0.35 * pointer.presence);
          ctx.globalAlpha = p.alpha * pointer.presence;
          ctx.fillStyle = p.color;
          const half = s / 2;
          ctx.fillRect(Math.round(p.x - half), Math.round(p.y - half), Math.max(2, Math.round(s)), Math.max(2, Math.round(s)));
        }
        ctx.globalAlpha = 1;
      }

      if (pointer.presence > 0.01 || targetPresence > 0 || pointer.burst > 0) {
        raf = requestAnimationFrame(tick);
      }
    };

    const wake = () => {
      if (raf || !alive) return;
      lastTime = performance.now();
      raf = requestAnimationFrame(tick);
    };

    const onMove = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse' && e.pointerType !== 'pen') return;
      if (!pointer.active) {
        for (const p of particles) {
          p.x = e.clientX + (Math.random() - 0.5) * 16;
          p.y = e.clientY + (Math.random() - 0.5) * 16;
          p.vx = 0;
          p.vy = 0;
        }
      }
      pointer.x = e.clientX;
      pointer.y = e.clientY;
      pointer.active = true;
      pointer.lastMove = performance.now();
      pointer.hoverInteractive = isInteractive(e.target);
      wake();
    };

    const onDown = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse' && e.pointerType !== 'pen') return;
      pointer.x = e.clientX;
      pointer.y = e.clientY;
      pointer.active = true;
      pointer.lastMove = performance.now();
      pointer.burst = 1;
      wake();
    };

    const onOut = (e: PointerEvent) => {
      if (e.relatedTarget) return;
      pointer.active = false;
      wake();
    };

    window.addEventListener('resize', resize, { passive: true });
    window.addEventListener('pointermove', onMove, { passive: true });
    window.addEventListener('pointerdown', onDown, { passive: true });
    document.addEventListener('pointerout', onOut);

    return () => {
      alive = false;
      cancelAnimationFrame(raf);
      window.removeEventListener('resize', resize);
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerdown', onDown);
      document.removeEventListener('pointerout', onOut);
    };
  }, [colors, count, maxRadius, maxSize, minSize]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="fixed inset-0 z-[60] pointer-events-none"
    />
  );
};

export default PixelMagnetCursor;
