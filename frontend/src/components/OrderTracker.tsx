import { Ban, CheckCircle2, Clock, MapPin, Package, Radio } from 'lucide-react';
import { Order } from '../types';

const STAGES = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'] as const;

interface Props {
  orders: Order[];
  sseConnected: boolean;
  busy: boolean;
  onCancelOrder: (orderId: string) => void;
}

export default function OrderTracker({ orders, sseConnected, busy, onCancelOrder }: Props) {
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Package className="w-5 h-5 text-orange-400" />
          <h2 className="text-base font-semibold text-white">Live Order Tracking</h2>
        </div>
        <span
          className={`inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full border ${
            sseConnected
              ? 'bg-emerald-500/10 border-emerald-500/40 text-emerald-300'
              : 'bg-slate-800 border-slate-700 text-slate-400'
          }`}
        >
          <Radio className={`w-3.5 h-3.5 ${sseConnected ? 'animate-pulse' : ''}`} />
          {sseConnected ? 'SSE Live Connected' : 'Connecting SSE...'}
        </span>
      </div>

      {orders.length === 0 ? (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-12 text-center text-slate-500 text-sm">
          No orders yet. Place an order via Twiggy Genie or the Cart tab to watch live simulator transitions over SSE.
        </div>
      ) : (
        <div className="space-y-4">
          {orders.map((order) => {
            const isCancelled = order.status === 'CANCELLED';
            const stageIdx = STAGES.indexOf(order.status as (typeof STAGES)[number]);
            return (
              <div key={order.id} className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
                <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
                  <div>
                    <div className="flex items-center gap-2.5">
                      <span className="font-mono font-bold text-white text-base">{order.id}</span>
                      <span
                        className={`text-xs font-semibold px-2.5 py-0.5 rounded-full ${
                          isCancelled
                            ? 'bg-red-500/20 text-red-300'
                            : order.status === 'DELIVERED'
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : 'bg-orange-500/20 text-orange-300'
                        }`}
                      >
                        {order.status.replace(/_/g, ' ')}
                      </span>
                      {order.high_value_confirmed && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300">
                          Double-Confirmed
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-400 mt-1 flex flex-wrap items-center gap-3">
                      <span>{order.restaurant_name} ({order.restaurant_city})</span>
                      <span className="flex items-center gap-1">
                        <Clock className="w-3.5 h-3.5 text-orange-400" /> ETA {order.eta_minutes} min
                      </span>
                      <span className="flex items-center gap-1">
                        <MapPin className="w-3.5 h-3.5" /> {order.delivery_address?.line1}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-lg font-bold text-white">₹{order.total_amount}</span>
                    {order.can_cancel && (
                      <button
                        disabled={busy}
                        onClick={() => onCancelOrder(order.id)}
                        className="px-3 py-1.5 rounded-lg bg-red-500/15 hover:bg-red-500/25 border border-red-500/40 text-red-300 text-xs font-medium flex items-center gap-1 transition"
                      >
                        <Ban className="w-3.5 h-3.5" /> Cancel Order
                      </button>
                    )}
                  </div>
                </div>

                {/* Progress Bar */}
                {!isCancelled && (
                  <div className="grid grid-cols-5 gap-2 mb-4">
                    {STAGES.map((stage, i) => {
                      const done = i <= stageIdx;
                      return (
                        <div key={stage} className="space-y-1.5">
                          <div className={`h-2 rounded-full transition-all ${done ? 'bg-orange-500' : 'bg-slate-800'}`} />
                          <div className={`text-[10px] font-medium flex items-center gap-1 ${done ? 'text-orange-300' : 'text-slate-500'}`}>
                            {done && <CheckCircle2 className="w-3 h-3 shrink-0" />}
                            <span className="truncate">{stage.replace(/_/g, ' ')}</span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                  <div className="bg-slate-950 border border-slate-800 rounded-xl p-3">
                    <div className="text-slate-400 font-medium mb-1.5">Items Ordered</div>
                    <div className="space-y-1">
                      {order.items.map((it) => (
                        <div key={it.dish_id} className="flex justify-between text-slate-200">
                          <span>{it.quantity}× {it.name}</span>
                          <span>₹{it.line_total}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div className="bg-slate-950 border border-slate-800 rounded-xl p-3">
                    <div className="text-slate-400 font-medium mb-1.5">Status History Audit Trail</div>
                    <div className="space-y-1">
                      {order.status_history.map((h, idx) => (
                        <div key={idx} className="flex items-center justify-between gap-2 text-slate-300">
                          <span>
                            <strong className="text-orange-300 font-mono">{h.to_status}</strong> — {h.note}
                          </span>
                          <span className="text-[10px] text-slate-500 font-mono shrink-0">{h.actor}</span>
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
