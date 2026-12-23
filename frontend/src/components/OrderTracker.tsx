import { Ban, CheckCircle2, Clock, MapPin, Package, Radio } from 'lucide-react';
import { Order } from '../types';
import { LeafAccent } from './Botanicals';

const STAGES = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'] as const;

interface Props {
  orders: Order[];
  sseConnected: boolean;
  busy: boolean;
  onCancelOrder: (orderId: string) => void;
}

export default function OrderTracker({ orders, sseConnected, busy, onCancelOrder }: Props) {
  return (
    <div className="space-y-6">
      {/* Banner */}
      <div className="rounded-4xl bg-[#DCEFD0] px-6 sm:px-10 py-8 sm:py-10 relative overflow-hidden flex flex-wrap items-center justify-between gap-4">
        <LeafAccent className="w-44 h-44 absolute -right-6 -top-8 opacity-75" />
        <div className="relative z-10">
          <div className="text-xs text-[#355C36]/80 font-medium mb-2">Home &nbsp;/&nbsp; Orders</div>
          <h1 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">
            Live <span className="font-medium text-[#355C36]">Order Tracking</span>
          </h1>
          <p className="text-sm text-[#355C36]/85 mt-2">
            Real-time kitchen &amp; delivery updates streamed directly over Server-Sent Events.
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

      {orders.length === 0 ? (
        <div className="bg-white border border-[#E9EDE5] rounded-3xl p-12 text-center shadow-card">
          <div className="w-16 h-16 mx-auto rounded-full bg-[#E9F2E3] text-[#75B64A] flex items-center justify-center mb-4">
            <Package className="w-7 h-7" />
          </div>
          <h3 className="font-display text-lg font-medium text-[#30362F]">No orders yet</h3>
          <p className="text-sm text-[#858B80] mt-1.5 max-w-md mx-auto">
            Place an order through Twiggy Genie or your basket to follow live status transitions here.
          </p>
        </div>
      ) : (
        <div className="space-y-5">
          {orders.map((order) => {
            const isCancelled = order.status === 'CANCELLED';
            const stageIdx = STAGES.indexOf(order.status as (typeof STAGES)[number]);
            return (
              <div
                key={order.id}
                className="bg-white border border-[#E9EDE5] rounded-3xl p-5 sm:p-7 shadow-card"
              >
                <div className="flex flex-wrap items-start justify-between gap-4 mb-5">
                  <div>
                    <div className="flex flex-wrap items-center gap-2.5">
                      <span className="font-mono font-semibold text-[#30362F] text-base">{order.id}</span>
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
                      {order.high_value_confirmed && (
                        <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-[#FBF4DE] border border-[#F4D58B] text-[#6B5016] font-medium">
                          Double-Confirmed
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-[#858B80] mt-2 flex flex-wrap items-center gap-x-4 gap-y-1">
                      <span className="font-medium text-[#30362F]">
                        {order.restaurant_name} ({order.restaurant_city})
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Clock className="w-3.5 h-3.5 text-[#75B64A]" /> ETA {order.eta_minutes} min
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <MapPin className="w-3.5 h-3.5 text-[#75B64A]" /> {order.delivery_address?.line1}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-3">
                    <span className="font-display text-xl font-semibold text-[#355C36]">
                      ₹{order.total_amount}
                    </span>
                    {order.can_cancel && (
                      <button
                        disabled={busy}
                        onClick={() => onCancelOrder(order.id)}
                        className="px-4 py-2 rounded-full bg-[#FDF1EE] hover:bg-[#F9DFD9] border border-[#ECC3B9] text-[#A44636] text-xs font-medium flex items-center gap-1.5 transition"
                      >
                        <Ban className="w-3.5 h-3.5" /> Cancel Order
                      </button>
                    )}
                  </div>
                </div>

                {/* Progress Bar */}
                {!isCancelled && (
                  <div className="grid grid-cols-5 gap-2 mb-6">
                    {STAGES.map((stage, i) => {
                      const done = i <= stageIdx;
                      return (
                        <div key={stage} className="space-y-1.5">
                          <div
                            className={`h-2 rounded-full transition-all ${
                              done ? 'bg-[#75B64A]' : 'bg-[#E9EDE5]'
                            }`}
                          />
                          <div
                            className={`text-[10px] font-medium flex items-center gap-1 ${
                              done ? 'text-[#355C36]' : 'text-[#858B80]'
                            }`}
                          >
                            {done && <CheckCircle2 className="w-3 h-3 text-[#75B64A] shrink-0" />}
                            <span className="truncate">{stage.replace(/_/g, ' ')}</span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                  <div className="bg-[#F7F9F4] border border-[#E9EDE5] rounded-2xl p-4">
                    <div className="text-[#355C36] font-semibold mb-2">Items Ordered</div>
                    <div className="space-y-1.5">
                      {order.items.map((it) => (
                        <div key={it.dish_id} className="flex justify-between text-[#30362F]">
                          <span>{it.quantity}× {it.name}</span>
                          <span className="font-medium">₹{it.line_total}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div className="bg-[#F7F9F4] border border-[#E9EDE5] rounded-2xl p-4">
                    <div className="text-[#355C36] font-semibold mb-2">Status History Audit Trail</div>
                    <div className="space-y-1.5">
                      {order.status_history.map((h, idx) => (
                        <div key={idx} className="flex items-start justify-between gap-2 text-[#30362F]/85">
                          <span>
                            <strong className="text-[#355C36] font-mono">{h.to_status}</strong> — {h.note}
                          </span>
                          <span className="text-[10px] text-[#858B80] font-mono shrink-0">{h.actor}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
