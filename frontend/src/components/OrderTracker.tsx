import { useState } from 'react';
import { Ban, CheckCircle2, Clock, Layers, MapPin, Package, Radio, Receipt } from 'lucide-react';
import { getDishFallbackImage, getDishImage } from '../lib/media';
import { Order } from '../types';
import { LeafAccent } from './Botanicals';
import DishImage from './DishImage';
import ReceiptPrinter, { buildReceiptFromOrders, ReceiptData } from './ReceiptPrinter';

const STAGES = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'] as const;

interface Props {
  orders: Order[];
  sseConnected: boolean;
  busy: boolean;
  onCancelOrder: (orderId: string) => void;
}

function OrderCard({
  order,
  busy,
  onCancelOrder,
  onOpenReceipt,
  nested = false,
}: {
  order: Order;
  busy: boolean;
  onCancelOrder: (orderId: string) => void;
  onOpenReceipt?: (orders: Order[], checkoutId?: string | null) => void;
  nested?: boolean;
}) {
  const isCancelled = order.status === 'CANCELLED';
  const stageIdx = STAGES.indexOf(order.status as (typeof STAGES)[number]);

  return (
    <div
      className={
        nested
          ? 'bg-[#F7F9F4]/70 border border-[#DCEFD0] rounded-2xl p-4 sm:p-5'
          : 'bg-white border border-[#E9EDE5] rounded-3xl p-5 sm:p-7 shadow-card'
      }
    >
      <div className="flex flex-wrap items-start justify-between gap-4 mb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="font-mono font-semibold text-[#30362F] text-sm sm:text-base">{order.id}</span>
            <span
              className={`text-xs font-medium px-3 py-1 rounded-full ${
                isCancelled
                  ? 'bg-[#FDF1EE] text-[#A44636]'
                  : order.status === 'DELIVERED'
                  ? 'bg-[#DCEFD0] text-[#355C36]'
                  : 'bg-[#E9F2E3] text-[#355C36]'
              }`}
            >
              {order.status.replace(/_/g, ' ')}
            </span>
            {order.high_value_confirmed && !nested && (
              <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-[#FBF4DE] border border-[#F4D58B] text-[#6B5016] font-medium">
                Double-Confirmed
              </span>
            )}
          </div>
          <div className="text-xs text-[#858B80] mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1">
            <span className="font-medium text-[#30362F]">
              {order.restaurant_name} ({order.restaurant_city})
            </span>
            <span className="inline-flex items-center gap-1">
              <Clock className="w-3.5 h-3.5 text-[#75B64A]" /> ETA {order.eta_minutes} min
            </span>
            {!nested && (
              <span className="inline-flex items-center gap-1">
                <MapPin className="w-3.5 h-3.5 text-[#75B64A]" /> {order.delivery_address?.line1}
              </span>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-end gap-2.5">
          <div className="text-right">
            <div className="font-display font-semibold text-base sm:text-lg text-[#355C36]">
              ₹{order.total_amount}
            </div>
            <div className="text-[10px] text-[#858B80]">
              Sub ₹{order.subtotal} • Deliv ₹{order.delivery_fee} • Tax ₹{order.tax}
            </div>
          </div>
          {onOpenReceipt && (
            <button
              type="button"
              onClick={() => onOpenReceipt([order], null)}
              className="px-3.5 py-2 rounded-full bg-[#E9F2E3] hover:bg-[#DCEFD0] border border-[#DCEFD0] text-[#355C36] text-xs font-medium inline-flex items-center gap-1.5 transition"
            >
              <Receipt className="w-3.5 h-3.5" /> Receipt
            </button>
          )}
          {order.can_cancel && (
            <button
              disabled={busy}
              onClick={() => onCancelOrder(order.id)}
              className="px-3.5 py-2 rounded-full bg-[#FDF1EE] hover:bg-[#F9DFD9] border border-[#ECC3B9] text-[#A44636] text-xs font-medium inline-flex items-center gap-1.5 transition"
            >
              <Ban className="w-3.5 h-3.5" /> Cancel
            </button>
          )}
        </div>
      </div>

      {!isCancelled && (
        <div className="grid grid-cols-5 gap-2 mb-4">
          {STAGES.map((stage, i) => {
            const done = i <= stageIdx;
            const current = i === stageIdx;
            return (
              <div key={stage} className="space-y-1.5">
                <div
                  className={`h-2 rounded-full transition-all duration-500 ${
                    done ? (current ? 'bg-[#75B64A]' : 'bg-[#355C36]') : 'bg-[#E9EDE5]'
                  }`}
                />
                <div
                  className={`text-[9px] sm:text-[10px] flex items-center gap-1 ${
                    done ? 'text-[#355C36] font-medium' : 'text-[#858B80]'
                  }`}
                >
                  {done && <CheckCircle2 className="w-3 h-3 text-[#75B64A] shrink-0 hidden sm:inline" />}
                  <span className="truncate">{stage.replace(/_/g, ' ')}</span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs pt-3 border-t border-[#E9EDE5]">
        <div className="space-y-1.5">
          <div className="text-[11px] font-medium text-[#858B80] mb-1">Items</div>
          {order.items.map((it) => (
            <div key={it.dish_id} className="flex items-center justify-between gap-2 text-[#30362F]">
              <div className="flex items-center gap-2 min-w-0">
                <DishImage
                  src={getDishImage({ name: it.name, veg_type: it.veg_type as 'veg' | 'egg' | 'nonveg' })}
                  fallbackSrc={getDishFallbackImage({ name: it.name, veg_type: it.veg_type as 'veg' | 'egg' | 'nonveg' })}
                  alt={it.name}
                  className="w-8 h-8 rounded-lg object-cover bg-[#F7F9F4] border border-[#E9EDE5] shrink-0"
                />
                <span className="truncate">{it.quantity}× {it.name}</span>
              </div>
              <span className="font-medium shrink-0">₹{it.line_total}</span>
            </div>
          ))}
        </div>
        <div className="space-y-1">
          <div className="text-[11px] font-medium text-[#858B80] mb-1">Status History</div>
          {order.status_history.slice(-3).map((h, idx) => (
            <div key={idx} className="text-[#858B80]">
              <span className="text-[#355C36] font-medium">{h.to_status}</span> — {h.note}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function OrderTracker({ orders, sseConnected, busy, onCancelOrder }: Props) {
  const [activeReceipt, setActiveReceipt] = useState<ReceiptData | null>(null);

  const openReceipt = (targetOrders: Order[], checkoutId?: string | null) => {
    setActiveReceipt(buildReceiptFromOrders(targetOrders, checkoutId));
  };

  // Group multi-restaurant orders sharing a parent checkout_id while keeping standalone orders clean
  const sections: { key: string; checkoutId: string | null; orders: Order[] }[] = [];
  const byCheckout = new Map<string, Order[]>();

  for (const ord of orders) {
    if (ord.checkout_id) {
      const existing = byCheckout.get(ord.checkout_id);
      if (existing) {
        existing.push(ord);
      } else {
        const group = [ord];
        byCheckout.set(ord.checkout_id, group);
        sections.push({ key: ord.checkout_id, checkoutId: ord.checkout_id, orders: group });
      }
    } else {
      sections.push({ key: ord.id, checkoutId: null, orders: [ord] });
    }
  }

  return (
    <div className="space-y-6">
      <div className="rounded-4xl bg-[#DCEFD0] px-6 sm:px-10 py-8 sm:py-10 relative overflow-hidden flex flex-wrap items-center justify-between gap-4">
        <LeafAccent className="w-44 h-44 absolute -right-6 -top-8 opacity-75" />
        <div className="relative z-10">
          <div className="text-xs text-[#355C36]/80 font-medium mb-2">Home &nbsp;/&nbsp; Orders</div>
          <h1 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">
            Live <span className="font-medium text-[#355C36]">Order Tracking</span>
          </h1>
          <p className="text-sm text-[#355C36]/85 mt-2">
            Real-time per-restaurant kitchen &amp; delivery updates streamed over Server-Sent Events.
          </p>
        </div>

        <span
          className={`relative z-10 inline-flex items-center gap-2 text-xs font-medium px-4 py-2 rounded-full border ${
            sseConnected
              ? 'bg-white border-[#C9E1BA] text-[#355C36] shadow-card'
              : 'bg-white/70 border-[#E9EDE5] text-[#858B80]'
          }`}
        >
          <Radio className={`w-3.5 h-3.5 ${sseConnected ? 'text-[#75B64A] animate-pulse' : ''}`} />
          {sseConnected ? 'SSE Live Connected' : 'Connecting SSE...'}
        </span>
      </div>

      {sections.length === 0 ? (
        <div className="bg-white border border-[#E9EDE5] rounded-3xl p-12 text-center shadow-card">
          <div className="w-16 h-16 mx-auto rounded-full bg-[#E9F2E3] text-[#75B64A] flex items-center justify-center mb-4">
            <Package className="w-7 h-7" />
          </div>
          <h3 className="font-display text-lg font-medium text-[#30362F]">No orders yet</h3>
          <p className="text-sm text-[#858B80] mt-1.5 max-w-md mx-auto">
            Place a single or multi-restaurant order through Twiggy Genie or your basket to follow live status transitions here.
          </p>
        </div>
      ) : (
        <div className="space-y-5">
          {sections.map((sec) => {
            if (sec.orders.length === 1) {
              return (
                <OrderCard
                  key={sec.key}
                  order={sec.orders[0]}
                  busy={busy}
                  onCancelOrder={onCancelOrder}
                  onOpenReceipt={openReceipt}
                />
              );
            }
            const total = sec.orders.reduce((s, o) => s + o.total_amount, 0);
            const allCancelled = sec.orders.every((o) => o.status === 'CANCELLED');
            const someCancelled = sec.orders.some((o) => o.status === 'CANCELLED');
            const anyHvConfirmed = sec.orders.some((o) => o.high_value_confirmed);
            return (
              <div
                key={sec.key}
                className="bg-white border border-[#DCEFD0] rounded-3xl p-5 sm:p-7 shadow-card space-y-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#E9EDE5]">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Layers className="w-4 h-4 text-[#75B64A]" />
                      <span className="font-mono text-sm font-semibold text-[#30362F]">{sec.checkoutId}</span>
                      <span className="text-xs px-2.5 py-0.5 rounded-full bg-[#E9F2E3] text-[#355C36] font-medium">
                        {sec.orders.length} restaurant orders
                      </span>
                      {anyHvConfirmed && (
                        <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-[#FBF4DE] border border-[#F4D58B] text-[#6B5016] font-medium">
                          Double-Confirmed
                        </span>
                      )}
                      {someCancelled && (
                        <span className="text-xs px-2.5 py-0.5 rounded-full bg-[#FDF1EE] text-[#A44636] font-medium">
                          {allCancelled ? 'ALL CANCELLED' : 'PARTIAL CANCELLED'}
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-[#858B80] mt-1 inline-flex items-center gap-1">
                      <MapPin className="w-3.5 h-3.5 text-[#75B64A]" />
                      {sec.orders[0]?.delivery_address?.line1}
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    <div className="text-right">
                      <div className="text-[11px] text-[#858B80]">Consolidated Total</div>
                      <div className="font-display font-semibold text-xl text-[#355C36]">₹{total}</div>
                    </div>
                    <button
                      type="button"
                      onClick={() => openReceipt(sec.orders, sec.checkoutId)}
                      className="px-3.5 py-2 rounded-full bg-[#E9F2E3] hover:bg-[#DCEFD0] border border-[#DCEFD0] text-[#355C36] text-xs font-medium inline-flex items-center gap-1.5 transition"
                    >
                      <Receipt className="w-3.5 h-3.5" /> Receipt
                    </button>
                  </div>
                </div>

                <div className="space-y-3">
                  {sec.orders.map((ord) => (
                    <OrderCard
                      key={ord.id}
                      order={ord}
                      busy={busy}
                      onCancelOrder={onCancelOrder}
                      onOpenReceipt={openReceipt}
                      nested
                    />
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Thermal Receipt Printer Modal */}
      {activeReceipt && (
        <div
          className="fixed inset-0 z-50 bg-[#1F271E]/55 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto"
          onClick={() => setActiveReceipt(null)}
        >
          <div
            className="w-full max-w-md my-auto max-h-[92vh] overflow-y-auto px-2 py-4 rounded-3xl"
            onClick={(e) => e.stopPropagation()}
          >
            <ReceiptPrinter data={activeReceipt} onClose={() => setActiveReceipt(null)} />
          </div>
        </div>
      )}
    </div>
  );
}
