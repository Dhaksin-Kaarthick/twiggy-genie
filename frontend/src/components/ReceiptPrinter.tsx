import React, { useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { Check, Copy, Download, Printer, RotateCcw, Scissors, ShieldCheck, X } from 'lucide-react';
import { Order, OrderPreview } from '../types';

export interface ReceiptRestaurantGroup {
  name: string;
  city?: string | null;
  orderId?: string;
  status?: string;
  etaMinutes?: number;
  subtotal: number;
  deliveryFee: number;
  tax: number;
  total: number;
  items: {
    name: string;
    quantity: number;
    unitPrice: number;
    lineTotal: number;
  }[];
}

export interface ReceiptData {
  referenceId: string;
  referenceLabel: 'ORDER ID' | 'CHECKOUT ID' | 'CONFIRMATION ID';
  title: string;
  isPreview?: boolean;
  statusLabel: string;
  timestamp: string;
  addressLine?: string;
  highValueConfirmed?: boolean;
  groups: ReceiptRestaurantGroup[];
  subtotal: number;
  deliveryFee: number;
  tax: number;
  total: number;
  etaMinutes?: number;
  safetyNote: string;
}

export function buildReceiptFromOrders(orders: Order[], checkoutId?: string | null): ReceiptData {
  const first = orders[0];
  const isMulti = orders.length > 1;
  const subtotal = orders.reduce((s, o) => s + o.subtotal, 0);
  const deliveryFee = orders.reduce((s, o) => s + o.delivery_fee, 0);
  const tax = orders.reduce((s, o) => s + o.tax, 0);
  const total = orders.reduce((s, o) => s + o.total_amount, 0);
  const maxEta = Math.max(...orders.map((o) => o.eta_minutes || 0));
  const rawTime = first?.created_at ? new Date(first.created_at) : new Date();
  const formattedTime = Number.isNaN(rawTime.getTime())
    ? new Date().toLocaleString('en-IN')
    : rawTime.toLocaleString('en-IN', {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });

  return {
    referenceId: checkoutId || first?.id || 'ORDER',
    referenceLabel: isMulti && checkoutId ? 'CHECKOUT ID' : 'ORDER ID',
    title: isMulti ? `Consolidated Order (${orders.length} Kitchens)` : first?.restaurant_name || 'Twiggy Kitchen',
    isPreview: false,
    statusLabel: isMulti
      ? orders.every((o) => o.status === 'CANCELLED')
        ? 'CANCELLED'
        : orders.some((o) => o.status === 'CANCELLED')
        ? 'PARTIAL CANCELLED'
        : first?.status.replace(/_/g, ' ') || 'PLACED'
      : first?.status.replace(/_/g, ' ') || 'PLACED',
    timestamp: formattedTime,
    addressLine: first?.delivery_address?.line1,
    highValueConfirmed: orders.some((o) => o.high_value_confirmed),
    groups: orders.map((o) => ({
      name: o.restaurant_name || o.restaurant_id,
      city: o.restaurant_city,
      orderId: o.id,
      status: o.status.replace(/_/g, ' '),
      etaMinutes: o.eta_minutes,
      subtotal: o.subtotal,
      deliveryFee: o.delivery_fee,
      tax: o.tax,
      total: o.total_amount,
      items: o.items.map((it) => ({
        name: it.name,
        quantity: it.quantity,
        unitPrice: it.unit_price,
        lineTotal: it.line_total,
      })),
    })),
    subtotal,
    deliveryFee,
    tax,
    total,
    etaMinutes: maxEta || undefined,
    safetyNote: 'Diet, allergens & confirmation verified by backend.',
  };
}

export function buildReceiptFromPreview(preview: OrderPreview): ReceiptData {
  const groups: ReceiptRestaurantGroup[] =
    preview.checkout_groups && preview.checkout_groups.length > 0
      ? preview.checkout_groups.map((g) => ({
          name: g.restaurant.name,
          city: g.restaurant.city,
          etaMinutes: g.eta?.eta_minutes,
          subtotal: g.subtotal,
          deliveryFee: g.delivery_fee,
          tax: g.tax,
          total: g.total_amount,
          items: g.items.map((it) => ({
            name: it.name,
            quantity: it.quantity,
            unitPrice: it.unit_price,
            lineTotal: it.line_total,
          })),
        }))
      : [
          {
            name: preview.restaurant.name,
            city: preview.restaurant.city,
            etaMinutes: preview.eta?.eta_minutes,
            subtotal: preview.subtotal,
            deliveryFee: preview.delivery_fee,
            tax: preview.tax,
            total: preview.total_amount,
            items: preview.items.map((it) => ({
              name: it.name,
              quantity: it.quantity,
              unitPrice: it.unit_price,
              lineTotal: it.line_total,
            })),
          },
        ];

  return {
    referenceId: preview.confirmation_id,
    referenceLabel: 'CONFIRMATION ID',
    title: preview.is_multi_restaurant
      ? `Order Preview (${groups.length} Kitchens)`
      : preview.restaurant.name,
    isPreview: true,
    statusLabel: 'AWAITING APPROVAL',
    timestamp: new Date().toLocaleString('en-IN', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    }),
    addressLine: preview.delivery_address?.line1,
    highValueConfirmed: false,
    groups,
    subtotal: preview.subtotal,
    deliveryFee: preview.delivery_fee,
    tax: preview.tax,
    total: preview.total_amount,
    etaMinutes: preview.eta?.eta_minutes,
    safetyNote: preview.requires_high_value_confirm
      ? 'PREVIEW ONLY — high-value double confirmation required.'
      : 'PREVIEW ONLY — not placed until you approve.',
  };
}

function receiptToPlainText(data: ReceiptData): string {
  const lines = [
    '================================',
    '          TWIGGY GENIE          ',
    '     Good Food, Made Personal   ',
    '================================',
    `${data.referenceLabel}: ${data.referenceId}`,
    `STATUS: ${data.statusLabel}`,
    `TIME:   ${data.timestamp}`,
  ];
  if (data.addressLine) lines.push(`DELIVER: ${data.addressLine}`);
  lines.push('--------------------------------');
  for (const g of data.groups) {
    lines.push(`${g.name}${g.city ? ` (${g.city})` : ''}`);
    for (const it of g.items) {
      lines.push(`  ${it.quantity}x ${it.name} — ₹${it.lineTotal}`);
    }
    if (data.groups.length > 1) {
      lines.push(`  Kitchen Total: ₹${g.total} (Sub ₹${g.subtotal} + Deliv ₹${g.deliveryFee} + Tax ₹${g.tax})`);
    }
    lines.push('--------------------------------');
  }
  lines.push(`SUBTOTAL:     ₹${data.subtotal}`);
  lines.push(`DELIVERY FEE: ₹${data.deliveryFee}`);
  lines.push(`TAX (5%):     ₹${data.tax}`);
  lines.push(`TOTAL:        ₹${data.total}`);
  if (data.etaMinutes) lines.push(`EST. ETA:     ${data.etaMinutes} min`);
  lines.push('--------------------------------');
  lines.push(data.safetyNote);
  lines.push('================================');
  return lines.join('\n');
}

function Barcode({ seed }: { seed: string }) {
  const bars = useMemo(() => {
    let h = 2166136261;
    for (let i = 0; i < seed.length; i++) {
      h ^= seed.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    const out: { w: number; gap: number }[] = [];
    for (let i = 0; i < 34; i++) {
      h = Math.imul(h ^ (i * 131), 16777619);
      const w = (Math.abs(h) % 3) + 1;
      const gap = (Math.abs(h >> 4) % 2) + 1;
      out.push({ w, gap });
    }
    return out;
  }, [seed]);

  let x = 0;
  const nodes = bars.map((b, i) => {
    const cur = x;
    x += b.w + b.gap;
    return <rect key={i} x={cur} y={0} width={b.w} height={28} fill="#30362F" rx={0.4} />;
  });

  return (
    <svg
      viewBox={`0 0 ${Math.max(x, 1)} 28`}
      className="w-full max-w-[200px] h-7 mx-auto opacity-85"
      aria-hidden="true"
    >
      {nodes}
    </svg>
  );
}

const SERRATED_BOTTOM_CLIP =
  'polygon(0% 0%, 100% 0%, 100% calc(100% - 8px), 97% 100%, 94% calc(100% - 8px), 91% 100%, 88% calc(100% - 8px), 85% 100%, 82% calc(100% - 8px), 79% 100%, 76% calc(100% - 8px), 73% 100%, 70% calc(100% - 8px), 67% 100%, 64% calc(100% - 8px), 61% 100%, 58% calc(100% - 8px), 55% 100%, 52% calc(100% - 8px), 49% 100%, 46% calc(100% - 8px), 43% 100%, 40% calc(100% - 8px), 37% 100%, 34% calc(100% - 8px), 31% 100%, 28% calc(100% - 8px), 25% 100%, 22% calc(100% - 8px), 19% 100%, 16% calc(100% - 8px), 13% 100%, 10% calc(100% - 8px), 7% 100%, 4% calc(100% - 8px), 0% 100%)';

const SERRATED_BOTH_CLIP =
  'polygon(0% 8px, 3% 0px, 6% 8px, 9% 0px, 12% 8px, 15% 0px, 18% 8px, 21% 0px, 24% 8px, 27% 0px, 30% 8px, 33% 0px, 36% 8px, 39% 0px, 42% 8px, 45% 0px, 48% 8px, 51% 0px, 54% 8px, 57% 0px, 60% 8px, 63% 0px, 66% 8px, 69% 0px, 72% 8px, 75% 0px, 78% 8px, 81% 0px, 84% 8px, 87% 0px, 90% 8px, 93% 0px, 96% 8px, 100% 0px, 100% calc(100% - 8px), 97% 100%, 94% calc(100% - 8px), 91% 100%, 88% calc(100% - 8px), 85% 100%, 82% calc(100% - 8px), 79% 100%, 76% calc(100% - 8px), 73% 100%, 70% calc(100% - 8px), 67% 100%, 64% calc(100% - 8px), 61% 100%, 58% calc(100% - 8px), 55% 100%, 52% calc(100% - 8px), 49% 100%, 46% calc(100% - 8px), 43% 100%, 40% calc(100% - 8px), 37% 100%, 34% calc(100% - 8px), 31% 100%, 28% calc(100% - 8px), 25% 100%, 22% calc(100% - 8px), 19% 100%, 16% calc(100% - 8px), 13% 100%, 10% calc(100% - 8px), 7% 100%, 4% calc(100% - 8px), 0% 100%)';

interface Props {
  data: ReceiptData;
  onClose?: () => void;
  compact?: boolean;
}

export default function ReceiptPrinter({ data, onClose, compact = false }: Props) {
  const [printCycle, setPrintCycle] = useState(0);
  const [isPrinting, setIsPrinting] = useState(true);
  const [isTornOff, setIsTornOff] = useState(false);
  const [copied, setCopied] = useState(false);

  const handleReprint = () => {
    setIsTornOff(false);
    setIsPrinting(true);
    setPrintCycle((c) => c + 1);
  };

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(receiptToPlainText(data));
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  const handleDownload = () => {
    const blob = new Blob([receiptToPlainText(data)], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `twiggy-receipt-${data.referenceId.replace(/[^a-zA-Z0-9_-]/g, '')}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const paperContent = (
    <div style={{ filter: 'drop-shadow(0 12px 18px rgba(38, 66, 39, 0.22))' }}>
      <div
        className="relative bg-[#FFFEFA] text-[#30362F] font-mono text-[11px] leading-relaxed border-x border-[#E9EDE5] select-text"
        style={{
          clipPath: isTornOff ? SERRATED_BOTH_CLIP : SERRATED_BOTTOM_CLIP,
        }}
      >
      {/* Faint thermal paper texture sheen */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[repeating-linear-gradient(0deg,rgba(53,92,54,0.015)_0px,rgba(53,92,54,0.015)_1px,transparent_1px,transparent_4px)]"
      />

      <div className={`relative z-10 px-5 ${isTornOff ? 'pt-6' : 'pt-4'} pb-6 space-y-3`}>
        {/* Brand Header */}
        <div className="text-center border-b border-dashed border-[#C7D2BF] pb-3">
          <div className="font-display text-base font-semibold tracking-[0.14em] text-[#355C36]">
            TWIGGY GENIE
          </div>
          <div className="text-[10px] text-[#858B80] tracking-wide uppercase">
            Good Food, Made Personal
          </div>
          <div className="mt-2 inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[9px] font-semibold tracking-wider uppercase bg-[#E9F2E3] text-[#355C36] border border-[#DCEFD0]">
            {data.statusLabel}
          </div>
          {data.isPreview && (
            <div className="mt-1.5 text-[9px] font-semibold text-[#B8891F] tracking-widest uppercase">
              *** Preview — Not Placed ***
            </div>
          )}
        </div>

        {/* Metadata */}
        <div className="space-y-1 text-[10px] border-b border-dashed border-[#C7D2BF] pb-2.5">
          <div className="flex justify-between gap-2">
            <span className="text-[#858B80] shrink-0">{data.referenceLabel}</span>
            <span className="font-semibold text-right break-all">{data.referenceId}</span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-[#858B80]">DATE</span>
            <span className="text-right">{data.timestamp}</span>
          </div>
          {data.addressLine && (
            <div className="flex justify-between gap-2">
              <span className="text-[#858B80] shrink-0">DELIVER</span>
              <span className="text-right truncate max-w-[190px]">{data.addressLine}</span>
            </div>
          )}
          {data.etaMinutes && (
            <div className="flex justify-between gap-2">
              <span className="text-[#858B80]">EST. ETA</span>
              <span>{data.etaMinutes} min</span>
            </div>
          )}
        </div>

        {/* Line Items per Restaurant */}
        <div className="space-y-3 border-b border-dashed border-[#C7D2BF] pb-3">
          {data.groups.map((g, gi) => (
            <div key={`${g.name}-${gi}`} className="space-y-1">
              <div className="flex items-baseline justify-between gap-2 font-semibold text-[#355C36]">
                <span className="truncate">
                  {g.name}
                  {g.city ? ` (${g.city})` : ''}
                </span>
                {data.groups.length > 1 && <span className="shrink-0">₹{g.total}</span>}
              </div>
              {g.orderId && data.groups.length > 1 && (
                <div className="text-[9px] text-[#858B80]">
                  {g.orderId} • {g.status}
                </div>
              )}
              <div className="space-y-1 pt-0.5">
                {g.items.map((it, ii) => (
                  <div key={`${it.name}-${ii}`} className="flex items-start justify-between gap-2 text-[11px]">
                    <span className="text-[#30362F]">
                      {it.quantity}× {it.name}
                    </span>
                    <span className="tabular-nums shrink-0 font-medium">₹{it.lineTotal}</span>
                  </div>
                ))}
              </div>
              {data.groups.length > 1 && (
                <div className="text-[9px] text-[#858B80] pt-0.5">
                  Sub ₹{g.subtotal} • Deliv ₹{g.deliveryFee} • Tax ₹{g.tax}
                </div>
              )}
            </div>
          ))}
        </div>

        {/* Totals */}
        <div className="space-y-1 text-[11px]">
          <div className="flex justify-between text-[#858B80]">
            <span>SUBTOTAL</span>
            <span className="tabular-nums">₹{data.subtotal}</span>
          </div>
          <div className="flex justify-between text-[#858B80]">
            <span>DELIVERY FEE</span>
            <span className="tabular-nums">₹{data.deliveryFee}</span>
          </div>
          <div className="flex justify-between text-[#858B80]">
            <span>TAX (5%)</span>
            <span className="tabular-nums">₹{data.tax}</span>
          </div>
          <div className="flex justify-between items-baseline text-sm font-bold text-[#355C36] border-t border-[#30362F] pt-2 mt-1.5">
            <span>TOTAL</span>
            <span className="tabular-nums">₹{data.total}</span>
          </div>
        </div>

        {/* Safety Footer & Barcode */}
        <div className="pt-2 border-t border-dashed border-[#C7D2BF] text-center space-y-2.5">
          {data.highValueConfirmed && (
            <div className="text-[9px] px-2 py-0.5 rounded-full inline-block bg-[#FBF4DE] border border-[#F4D58B] text-[#6B5016] font-semibold">
              HIGH-VALUE DOUBLE CONFIRMED
            </div>
          )}
          <div className="flex items-center justify-center gap-1 text-[10px] text-[#355C36]">
            <ShieldCheck className="w-3.5 h-3.5 text-[#75B64A] shrink-0" />
            <span>{data.safetyNote}</span>
          </div>
          <Barcode seed={data.referenceId} />
          <div className="text-[9px] tracking-[0.18em] text-[#858B80] uppercase">
            {data.isPreview ? 'Safe preview receipt' : 'Thank you for ordering!'}
          </div>
        </div>
      </div>

      {/* Bottom spacer for transparent serrated tear edge */}
      <div className="h-3 w-full" aria-hidden="true" />
      </div>
    </div>
  );

  return (
    <div className={`w-full ${compact ? 'max-w-sm' : 'max-w-[360px]'} mx-auto`}>
      {/* Thermal Printer Hardware Body */}
      <div className="relative z-20 rounded-t-3xl rounded-b-xl bg-gradient-to-b from-[#3A4338] to-[#283027] p-4 pb-3 shadow-[0_12px_28px_-12px_rgba(38,66,39,0.55)] border border-[#495547]">
        <div className="flex items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <span
              className={`w-2.5 h-2.5 rounded-full transition-colors ${
                isPrinting
                  ? 'bg-[#75B64A] shadow-[0_0_10px_#75B64A] animate-pulse'
                  : 'bg-[#C2E2B0]'
              }`}
            />
            <span className="font-mono text-[10px] tracking-[0.16em] text-[#DCEFD0]/90 uppercase inline-flex items-center gap-1.5">
              <Printer className="w-3.5 h-3.5 text-[#9DCF81]" />
              Twiggy Thermal 80mm
            </span>
          </div>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={handleReprint}
              title="Reprint receipt"
              className="w-7 h-7 rounded-full bg-white/10 hover:bg-white/20 text-[#DCEFD0] flex items-center justify-center transition"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
            {onClose && (
              <button
                type="button"
                onClick={onClose}
                aria-label="Close receipt printer"
                className="w-7 h-7 rounded-full bg-white/10 hover:bg-white/20 text-[#DCEFD0] flex items-center justify-center transition"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* Paper Exit Slot */}
        <div className="h-2.5 rounded-full bg-[#151A14] shadow-inner border border-black/40 relative overflow-hidden">
          <div className="absolute inset-x-3 top-1/2 -translate-y-1/2 h-[2px] bg-[#2D362B]" />
        </div>
      </div>

      {/* Receipt Feed Chute */}
      <div className="relative z-10 px-4 -mt-1">
        <AnimatePresence mode="wait">
          {!isTornOff ? (
            <motion.div
              key={`attached-${printCycle}`}
              className="overflow-hidden pt-0 pb-3"
              initial={{ opacity: 1 }}
              exit={{ y: 90, rotate: -4, opacity: 0, transition: { duration: 0.36, ease: 'easeIn' } }}
            >
              <motion.div
                initial={{ y: '-96%' }}
                animate={{ y: '0%' }}
                transition={{ duration: 1.15, ease: [0.22, 1, 0.36, 1] }}
                onAnimationComplete={() => setIsPrinting(false)}
                drag="y"
                dragConstraints={{ top: 0, bottom: 90 }}
                dragElastic={0.18}
                onDragEnd={(_e, info) => {
                  if (info.offset.y > 55) setIsTornOff(true);
                }}
                className="cursor-grab active:cursor-grabbing"
                title="Drag down to tear off receipt"
              >
                {paperContent}
              </motion.div>

              {/* Tear Action Hint */}
              <div className="mt-3 flex items-center justify-between gap-2 px-1">
                <span className="text-[10px] text-[#858B80]">
                  {isPrinting ? 'Printing receipt…' : 'Drag paper down or tear off'}
                </span>
                <button
                  type="button"
                  disabled={isPrinting}
                  onClick={() => setIsTornOff(true)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[#355C36] hover:bg-[#75B64A] text-white text-[11px] font-medium transition disabled:opacity-50"
                >
                  <Scissors className="w-3.5 h-3.5" />
                  <span>Tear off</span>
                </button>
              </div>
            </motion.div>
          ) : (
            <motion.div
              key={`torn-${printCycle}`}
              initial={{ y: -16, rotate: -2.5, opacity: 0, scale: 0.96 }}
              animate={{ y: 12, rotate: -1, opacity: 1, scale: 1 }}
              transition={{ type: 'spring', stiffness: 260, damping: 20 }}
              className="pb-4"
            >
              {paperContent}
              <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
                <button
                  type="button"
                  onClick={handleCopy}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-white border border-[#E9EDE5] hover:border-[#75B64A] text-[#355C36] text-xs font-medium transition shadow-card"
                >
                  {copied ? <Check className="w-3.5 h-3.5 text-[#75B64A]" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copied ? 'Copied' : 'Copy text'}</span>
                </button>
                <button
                  type="button"
                  onClick={handleDownload}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-white border border-[#E9EDE5] hover:border-[#75B64A] text-[#355C36] text-xs font-medium transition shadow-card"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Download .txt</span>
                </button>
                <button
                  type="button"
                  onClick={handleReprint}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[#E9F2E3] hover:bg-[#DCEFD0] text-[#355C36] text-xs font-medium transition"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>Reprint</span>
                </button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
