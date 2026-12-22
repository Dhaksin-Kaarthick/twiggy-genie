import { AlertTriangle, CheckCircle2, Clock, Minus, Plus, ShieldCheck, ShoppingBag, Trash2 } from 'lucide-react';
import { CartState, OrderPreview } from '../types';

interface Props {
  cart: CartState | null;
  preview: OrderPreview | null;
  busy: boolean;
  onUpdateQty: (dishId: string, qty: number) => void;
  onClearCart: () => void;
  onPreviewOrder: () => void;
  onPlaceOrder: (confirmationId: string, highValueConfirmed: boolean) => void;
  onCancelPreview: () => void;
}

export default function CartAndPreview({
  cart,
  preview,
  busy,
  onUpdateQty,
  onClearCart,
  onPreviewOrder,
  onPlaceOrder,
  onCancelPreview,
}: Props) {
  const isEmpty = !cart || cart.items.length === 0;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
      {/* Live Cart */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 flex flex-col">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <ShoppingBag className="w-5 h-5 text-orange-400" />
            <h2 className="text-base font-semibold text-white">Live Cart</h2>
          </div>
          {!isEmpty && (
            <button
              onClick={onClearCart}
              disabled={busy}
              className="text-xs text-slate-400 hover:text-red-400 flex items-center gap-1 transition"
            >
              <Trash2 className="w-3.5 h-3.5" /> Clear
            </button>
          )}
        </div>

        {isEmpty ? (
          <div className="py-12 text-center text-slate-500 text-sm">
            Your cart is empty. Browse restaurants or ask Twiggy Genie to build a safe meal.
          </div>
        ) : (
          <>
            <div className="mb-3 pb-3 border-b border-slate-800">
              <div className="text-sm font-medium text-white">{cart.restaurant?.name}</div>
              <div className="text-xs text-slate-400">
                {cart.restaurant?.cuisine} • {cart.restaurant?.city} • {cart.restaurant?.rating}★
              </div>
            </div>

            <div className="space-y-3 flex-1">
              {cart.items.map((item) => (
                <div key={item.dish_id} className="flex items-center justify-between gap-3 bg-slate-950 border border-slate-800 rounded-xl p-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span
                        className={`w-2.5 h-2.5 rounded-full shrink-0 ${
                          item.veg_type === 'veg' ? 'bg-emerald-500' : item.veg_type === 'egg' ? 'bg-amber-400' : 'bg-red-500'
                        }`}
                      />
                      <span className="text-sm font-medium text-white truncate">{item.name}</span>
                      {item.jain_friendly && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300">Jain</span>
                      )}
                    </div>
                    <div className="text-xs text-slate-400 mt-0.5">
                      ₹{item.unit_price} each • {item.prep_minutes}m prep • ID: <code className="text-slate-300">{item.dish_id}</code>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      disabled={busy}
                      onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                      className="w-7 h-7 rounded-lg bg-slate-800 hover:bg-slate-700 flex items-center justify-center text-white"
                    >
                      <Minus className="w-3.5 h-3.5" />
                    </button>
                    <span className="w-5 text-center text-sm font-semibold text-white">{item.quantity}</span>
                    <button
                      disabled={busy}
                      onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                      className="w-7 h-7 rounded-lg bg-slate-800 hover:bg-slate-700 flex items-center justify-center text-white"
                    >
                      <Plus className="w-3.5 h-3.5" />
                    </button>
                    <span className="w-16 text-right text-sm font-semibold text-orange-300">₹{item.line_total}</span>
                  </div>
                </div>
              ))}
            </div>

            <div className="mt-4 pt-4 border-t border-slate-800 space-y-1.5 text-sm">
              <div className="flex justify-between text-slate-400">
                <span>Subtotal</span>
                <span>₹{cart.subtotal}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Delivery fee ({cart.eta?.distance_km ?? 0} km)</span>
                <span>₹{cart.delivery_fee}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Taxes (5%)</span>
                <span>₹{cart.tax}</span>
              </div>
              <div className="flex justify-between text-white font-bold text-base pt-2 border-t border-slate-800">
                <span>Total</span>
                <span>₹{cart.total_amount}</span>
              </div>
              {cart.eta && (
                <div className="flex items-center gap-1.5 text-xs text-slate-400 pt-1">
                  <Clock className="w-3.5 h-3.5 text-orange-400" />
                  <span>
                    Estimated delivery: <strong className="text-slate-200">{cart.eta.eta_minutes} min</strong> ({cart.eta.prep_minutes}m prep + {cart.eta.travel_minutes}m travel + {cart.eta.buffer_minutes}m pickup)
                  </span>
                </div>
              )}
              {cart.requires_high_value_confirm && (
                <div className="mt-2 flex items-start gap-2 text-xs bg-amber-500/10 border border-amber-500/40 text-amber-300 rounded-lg p-2.5">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>High-value order (&gt; ₹{cart.high_value_threshold}): double confirmation required before placement.</span>
                </div>
              )}
            </div>

            <button
              onClick={onPreviewOrder}
              disabled={busy}
              className="mt-4 w-full py-2.5 rounded-xl bg-orange-500 hover:bg-orange-600 text-white font-semibold text-sm transition disabled:opacity-60"
            >
              Generate Order Preview &amp; Confirmation ID
            </button>
          </>
        )}
      </div>

      {/* Order Preview & Confirmation Gate */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 flex flex-col">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-emerald-400" />
            <h2 className="text-base font-semibold text-white">Confirmation Security Gate</h2>
          </div>
          {preview && (
            <button onClick={onCancelPreview} className="text-xs text-slate-400 hover:text-white">
              Dismiss
            </button>
          )}
        </div>

        {!preview ? (
          <div className="flex-1 flex flex-col items-center justify-center text-center py-10 text-slate-500 text-sm px-6">
            <ShieldCheck className="w-10 h-10 mb-3 opacity-40 text-emerald-500" />
            <p className="font-medium text-slate-300 mb-1">Two-step confirmation required</p>
            <p className="text-xs leading-relaxed">
              No order can ever be placed directly. Calling <code className="text-orange-300">preview_order</code> revalidates diet, allergens, and restaurant availability, then issues a single-use expiring <code className="text-orange-300">confirmation_id</code> bound to your authenticated account.
            </p>
          </div>
        ) : (
          <div className="flex-1 flex flex-col space-y-4">
            <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-xl p-3 text-xs">
              <div className="flex items-center gap-1.5 text-emerald-300 font-semibold mb-1">
                <CheckCircle2 className="w-4 h-4" /> All Backend Safety Checks Passed
              </div>
              <div className="text-slate-300 font-mono break-all">
                confirmation_id: <span className="text-white font-semibold">{preview.confirmation_id}</span>
              </div>
              <div className="text-slate-400 mt-1">
                Single-use token • Expires in {Math.round(preview.ttl_seconds / 60)} min • Bound to your JWT user ID
              </div>
            </div>

            <div className="bg-slate-950 border border-slate-800 rounded-xl p-3 text-xs space-y-2">
              <div className="font-semibold text-white">{preview.restaurant.name} ({preview.restaurant.id})</div>
              <div className="text-slate-400">Deliver to: <span className="text-slate-200">{preview.delivery_address.line1}</span></div>
              <div className="border-t border-slate-800 pt-2 space-y-1">
                {preview.items.map((it) => (
                  <div key={it.dish_id} className="flex justify-between text-slate-300">
                    <span>{it.quantity}× {it.name}</span>
                    <span>₹{it.line_total}</span>
                  </div>
                ))}
              </div>
              <div className="border-t border-slate-800 pt-2 flex justify-between font-bold text-sm text-white">
                <span>Final Total</span>
                <span className="text-orange-300">₹{preview.total_amount}</span>
              </div>
              <div className="text-slate-400">ETA: {preview.eta.eta_minutes} min ({preview.eta.prep_minutes}m prep + {preview.eta.travel_minutes}m travel)</div>
            </div>

            {preview.budget_warning && (
              <div className="text-xs bg-amber-500/10 border border-amber-500/40 text-amber-300 rounded-lg p-2.5 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>{preview.budget_warning}</span>
              </div>
            )}

            {preview.requires_high_value_confirm && (
              <div className="text-xs bg-red-500/10 border border-red-500/40 text-red-300 rounded-lg p-3">
                <strong>Double Confirmation Required (&gt; ₹{preview.high_value_threshold}):</strong> This order totals ₹{preview.total_amount}. Backend will reject <code className="text-white">place_order</code> unless <code className="text-white">high_value_confirmed=true</code>.
              </div>
            )}

            <button
              disabled={busy}
              onClick={() => onPlaceOrder(preview.confirmation_id, preview.requires_high_value_confirm)}
              className={`mt-auto w-full py-3 rounded-xl font-semibold text-sm text-white transition disabled:opacity-60 ${
                preview.requires_high_value_confirm
                  ? 'bg-amber-600 hover:bg-amber-500'
                  : 'bg-emerald-600 hover:bg-emerald-500'
              }`}
            >
              {preview.requires_high_value_confirm
                ? `Double-Confirm & Place Order (₹${preview.total_amount})`
                : `Approve & Place Order (₹${preview.total_amount})`}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
