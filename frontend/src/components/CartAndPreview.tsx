import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Minus,
  Plus,
  Receipt,
  ShieldCheck,
  ShoppingBag,
  Trash2,
} from 'lucide-react';
import { getDishFallbackImage, getDishImage } from '../lib/media';
import { CartState, OrderPreview } from '../types';
import { DietDot, LeafAccent } from './Botanicals';
import DishImage from './DishImage';
import ReceiptPrinter, { buildReceiptFromPreview } from './ReceiptPrinter';

interface Props {
  cart: CartState | null;
  loading?: boolean;
  error?: string | null;
  preview: OrderPreview | null;
  busy: boolean;
  onRetry?: () => void;
  onUpdateQty: (dishId: string, qty: number) => void;
  onClearCart: () => void;
  onPreviewOrder: () => void;
  onPlaceOrder: (confirmationId: string, highValueConfirmed: boolean) => void;
  onCancelPreview: () => void;
  onBrowseRestaurants?: () => void;
}

export default function CartAndPreview({
  cart,
  loading = false,
  error = null,
  preview,
  busy,
  onRetry,
  onUpdateQty,
  onClearCart,
  onPreviewOrder,
  onPlaceOrder,
  onCancelPreview,
  onBrowseRestaurants,
}: Props) {
  const [showPreviewReceipt, setShowPreviewReceipt] = useState(false);

  useEffect(() => {
    setShowPreviewReceipt(false);
  }, [preview?.confirmation_id]);

  const isUnloaded = cart === null;
  const isEmpty = cart !== null && cart.items.length === 0;

  return (
    <div className="space-y-8">
      {/* Editorial Banner */}
      <div className="rounded-4xl bg-[#DCEFD0] px-6 sm:px-10 py-8 sm:py-10 relative overflow-hidden">
        <LeafAccent className="w-48 h-48 absolute -right-8 -top-8 opacity-80" />
        <div className="relative z-10 max-w-xl">
          <div className="text-xs text-[#355C36]/80 font-medium mb-2">Home &nbsp;/&nbsp; Cart &amp; Checkout</div>
          <h1 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">
            Your <span className="font-medium text-[#355C36]">Basket</span> &amp; Order Review
          </h1>
          <p className="text-sm text-[#355C36]/85 mt-2 leading-relaxed">
            Every item is revalidated for dietary rules, allergen safety, restaurant availability, and budget before an order can be confirmed.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Live Cart */}
        <div className="lg:col-span-7 bg-white border border-[#E9EDE5] rounded-3xl p-5 sm:p-7 shadow-card">
          <div className="flex items-center justify-between mb-5">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-2xl bg-[#E9F2E3] text-[#355C36] flex items-center justify-center">
                <ShoppingBag className="w-4 h-4" />
              </div>
            <div>
                <h2 className="font-display text-lg font-medium text-[#30362F]">Live Cart</h2>
                {!isUnloaded && !isEmpty && (
                  <p className="text-xs text-[#858B80]">
                    {cart.item_count} item{cart.item_count === 1 ? '' : 's'}
                    {cart.is_multi_restaurant
                      ? ` across ${cart.restaurant_count || cart.restaurants?.length || 2} restaurants`
                      : cart.restaurant?.name
                      ? ` from ${cart.restaurant.name}`
                      : ''}
                  </p>
                )}
              </div>
            </div>
            {!isUnloaded && !isEmpty && (
              <button
                onClick={onClearCart}
                disabled={busy}
                className="text-xs font-medium text-[#858B80] hover:text-[#A44636] flex items-center gap-1.5 px-3 py-1.5 rounded-full hover:bg-[#FDF1EE] transition"
              >
                <Trash2 className="w-3.5 h-3.5" /> Clear cart
              </button>
            )}
          </div>

          {error && !isUnloaded && (
            <div className="mb-4 flex items-center justify-between gap-3 text-xs bg-[#FDF1EE] border border-[#ECC3B9] text-[#A44636] rounded-2xl px-4 py-3">
              <span className="inline-flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                Could not refresh basket: {error}
              </span>
              {onRetry && (
                <button
                  onClick={onRetry}
                  disabled={loading}
                  className="font-semibold underline shrink-0"
                >
                  Retry
                </button>
              )}
            </div>
          )}

          {isUnloaded && loading ? (
            <div className="py-14 text-center">
              <div className="w-12 h-12 mx-auto rounded-full bg-[#E9F2E3] border-2 border-[#75B64A]/30 border-t-[#355C36] animate-spin mb-4" />
              <h3 className="font-display text-base font-medium text-[#30362F]">Loading your basket…</h3>
              <p className="text-xs text-[#858B80] mt-1">Fetching your latest cart from the server.</p>
            </div>
          ) : isUnloaded && error ? (
            <div className="py-12 px-4 text-center rounded-2xl bg-[#FDF1EE] border border-[#ECC3B9]">
              <div className="w-14 h-14 mx-auto rounded-full bg-white text-[#A44636] flex items-center justify-center mb-3">
                <AlertTriangle className="w-6 h-6" />
              </div>
              <h3 className="font-display text-lg font-medium text-[#30362F]">Unable to load your basket</h3>
              <p className="text-xs text-[#A44636] mt-1.5 max-w-sm mx-auto">{error}</p>
              {onRetry && (
                <button
                  onClick={onRetry}
                  disabled={loading}
                  className="mt-5 inline-flex items-center gap-2 px-6 py-2.5 rounded-full bg-[#355C36] hover:bg-[#2B4B2C] text-white text-sm font-medium transition shadow-card"
                >
                  Retry loading basket
                </button>
              )}
            </div>
          ) : isUnloaded ? (
            <div className="py-14 text-center">
              <div className="w-12 h-12 mx-auto rounded-full bg-[#E9F2E3] border-2 border-[#75B64A]/30 border-t-[#355C36] animate-spin mb-4" />
              <h3 className="font-display text-base font-medium text-[#30362F]">Syncing your basket…</h3>
            </div>
          ) : isEmpty ? (
            <div className="py-14 text-center">
              <div className="w-16 h-16 mx-auto rounded-full bg-[#E9F2E3] text-[#75B64A] flex items-center justify-center mb-4">
                <ShoppingBag className="w-7 h-7" />
              </div>
              <h3 className="font-display text-lg font-medium text-[#30362F]">Your basket is empty</h3>
              <p className="text-sm text-[#858B80] mt-1.5 max-w-sm mx-auto">
                Explore curated restaurants or ask Twiggy Genie to build a personalised, allergen-safe meal for you.
              </p>
              {onBrowseRestaurants && (
                <button
                  onClick={onBrowseRestaurants}
                  className="mt-6 inline-flex items-center gap-2 px-6 py-2.5 rounded-full bg-[#355C36] hover:bg-[#2B4B2C] text-white text-sm font-medium transition shadow-card"
                >
                  <span>Explore Restaurants</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              )}
            </div>
          ) : (
            <>
              <div className="mb-5 pb-4 border-b border-[#E9EDE5] flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-display font-medium text-[#30362F]">
                    {cart.is_multi_restaurant
                      ? `Multi-Restaurant Basket (${cart.restaurant_count || cart.restaurants?.length} kitchens)`
                      : cart.restaurant?.name}
                  </div>
                  <div className="text-xs text-[#858B80] mt-0.5">
                    {cart.is_multi_restaurant
                      ? 'Separate restaurant orders created atomically in one consolidated checkout.'
                      : `${cart.restaurant?.cuisine} • ${cart.restaurant?.city} • ${cart.restaurant?.rating} ★`}
                  </div>
                </div>
                {cart.user_budget ? (
                  <span
                    className={`text-xs px-3 py-1 rounded-full font-medium ${
                      cart.within_user_budget
                        ? 'bg-[#E9F2E3] text-[#355C36]'
                        : 'bg-[#FDF1EE] text-[#A44636]'
                    }`}
                  >
                    {cart.within_user_budget
                      ? `Within ₹${cart.user_budget} budget`
                      : `Over ₹${cart.user_budget} budget`}
                  </span>
                ) : null}
              </div>

              <div className="space-y-5">
                {(cart.restaurants && cart.restaurants.length > 0
                  ? cart.restaurants
                  : [
                      {
                        restaurant: cart.restaurant!,
                        items: cart.items,
                        subtotal: cart.subtotal,
                        delivery_fee: cart.delivery_fee,
                        tax: cart.tax,
                        total_amount: cart.total_amount,
                        eta: cart.eta!,
                      },
                    ]
                ).map((group) => (
                  <div
                    key={group.restaurant?.id || 'single'}
                    className="rounded-2xl border border-[#DCEFD0] bg-[#F7F9F4]/60 p-3.5 sm:p-4 space-y-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-[#E9EDE5]">
                      <div>
                        <div className="font-display text-sm font-semibold text-[#30362F] flex items-center gap-2">
                          <span>{group.restaurant?.name}</span>
                          <span
                            className={`text-[10px] px-2 py-0.5 rounded-full font-medium ${
                              group.restaurant?.is_open
                                ? 'bg-[#DCEFD0] text-[#355C36]'
                                : 'bg-[#FDF1EE] text-[#A44636]'
                            }`}
                          >
                            {group.restaurant?.is_open ? 'Open' : 'Closed'}
                          </span>
                        </div>
                        <div className="text-[11px] text-[#858B80]">
                          {group.restaurant?.cuisine} • {group.restaurant?.city}
                          {group.eta ? ` • ETA ${group.eta.eta_minutes} min` : ''}
                        </div>
                      </div>
                      <div className="text-right text-[11px] text-[#858B80]">
                        <div>Sub ₹{group.subtotal} • Deliv ₹{group.delivery_fee} • Tax ₹{group.tax}</div>
                        <div className="font-semibold text-[#355C36]">Kitchen Total: ₹{group.total_amount}</div>
                      </div>
                    </div>

                    <div className="space-y-2.5">
                      {group.items.map((item) => (
                        <div
                          key={item.dish_id}
                          className="flex items-center gap-3.5 p-2.5 rounded-xl bg-white border border-[#E9EDE5]"
                        >
                          <DishImage
                            src={getDishImage({ name: item.name, veg_type: item.veg_type as 'veg' | 'egg' | 'nonveg' })}
                            fallbackSrc={getDishFallbackImage({ name: item.name, veg_type: item.veg_type as 'veg' | 'egg' | 'nonveg' })}
                            alt={item.name}
                            className="w-14 h-14 sm:w-16 sm:h-16 rounded-xl object-cover bg-[#F7F9F4] border border-[#E9EDE5] shrink-0"
                          />
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2">
                              <DietDot vegType={item.veg_type} />
                              <span className="text-sm font-medium text-[#30362F] truncate">{item.name}</span>
                              {item.jain_friendly && (
                                <span className="hidden sm:inline text-[10px] px-2 py-0.5 rounded-full bg-[#DCEFD0] text-[#355C36] font-medium">
                                  Jain
                                </span>
                              )}
                            </div>
                            <div className="text-xs text-[#858B80] mt-0.5">
                              ₹{item.unit_price} each • {item.prep_minutes}m prep
                            </div>
                            {item.allergens.length > 0 && (
                              <div className="text-[11px] text-[#858B80] mt-0.5 capitalize">
                                Allergens: {item.allergens.map((a) => a.replace('_', ' ')).join(', ')}
                              </div>
                            )}
                          </div>

                          <div className="flex flex-col sm:flex-row items-end sm:items-center gap-2 sm:gap-3 shrink-0">
                            <div className="flex items-center gap-1.5 bg-[#F7F9F4] border border-[#E9EDE5] rounded-full px-1.5 py-1">
                              <button
                                disabled={busy}
                                onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                                aria-label={`Decrease quantity of ${item.name}`}
                                className="w-7 h-7 rounded-full hover:bg-[#E9F2E3] text-[#355C36] flex items-center justify-center transition"
                              >
                                <Minus className="w-3.5 h-3.5" />
                              </button>
                              <span className="w-5 text-center text-sm font-medium text-[#30362F]">{item.quantity}</span>
                              <button
                                disabled={busy}
                                onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                                aria-label={`Increase quantity of ${item.name}`}
                                className="w-7 h-7 rounded-full hover:bg-[#E9F2E3] text-[#355C36] flex items-center justify-center transition"
                              >
                                <Plus className="w-3.5 h-3.5" />
                              </button>
                            </div>
                            <span className="w-14 text-right text-sm font-semibold text-[#355C36]">₹{item.line_total}</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>

              {/* Price Breakdown */}
              <div className="mt-6 p-5 rounded-2xl bg-[#E9F2E3]/70 border border-[#DCEFD0] space-y-2 text-sm">
                <div className="flex justify-between text-[#30362F]/80">
                  <span>Subtotal</span>
                  <span>₹{cart.subtotal}</span>
                </div>
                <div className="flex justify-between text-[#30362F]/80">
                  <span>
                    {cart.is_multi_restaurant
                      ? `Delivery fees (${cart.restaurant_count || cart.restaurants?.length} kitchens)`
                      : `Delivery fee (${cart.eta?.distance_km ?? 0} km)`}
                  </span>
                  <span>₹{cart.delivery_fee}</span>
                </div>
                <div className="flex justify-between text-[#30362F]/80">
                  <span>Taxes (5%)</span>
                  <span>₹{cart.tax}</span>
                </div>
                <div className="flex justify-between text-[#30362F] font-semibold text-base pt-3 mt-1 border-t border-[#DCEFD0]">
                  <span>Total</span>
                  <span className="text-[#355C36]">₹{cart.total_amount}</span>
                </div>
                {cart.eta && (
                  <div className="flex items-center gap-1.5 text-xs text-[#355C36] pt-1">
                    <Clock className="w-3.5 h-3.5 text-[#75B64A]" />
                    <span>
                      Estimated delivery: <strong>{cart.eta.eta_minutes} min</strong> ({cart.eta.prep_minutes}m prep + {cart.eta.travel_minutes}m travel + {cart.eta.buffer_minutes}m pickup)
                    </span>
                  </div>
                )}
              </div>

              {cart.requires_high_value_confirm && (
                <div className="mt-4 flex items-start gap-2.5 text-xs bg-[#FBF4DE] border border-[#F4D58B] text-[#6B5016] rounded-2xl p-3.5">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[#B8891F]" />
                  <span>
                    <strong>High-value order (&gt; ₹{cart.high_value_threshold}):</strong> an explicit second confirmation is required before placement.
                  </span>
                </div>
              )}

              <button
                onClick={onPreviewOrder}
                disabled={busy}
                className="mt-5 w-full py-3.5 rounded-full bg-[#355C36] hover:bg-[#2B4B2C] text-white font-medium text-sm transition shadow-card disabled:opacity-60"
              >
                Generate Order Preview &amp; Confirmation ID
              </button>
            </>
          )}
        </div>

        {/* Confirmation Security Gate */}
        <div className="lg:col-span-5 bg-white border border-[#E9EDE5] rounded-3xl p-5 sm:p-7 shadow-card">
          <div className="flex items-center justify-between mb-5">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-2xl bg-[#E9F2E3] text-[#75B64A] flex items-center justify-center">
                <ShieldCheck className="w-4 h-4" />
              </div>
              <h2 className="font-display text-lg font-medium text-[#30362F]">Confirmation Security Gate</h2>
            </div>
            {preview && (
              <button
                onClick={onCancelPreview}
                className="text-xs font-medium text-[#858B80] hover:text-[#30362F]"
              >
                Dismiss
              </button>
            )}
          </div>

          {!preview ? (
            <div className="py-10 px-4 text-center rounded-2xl bg-[#F7F9F4] border border-dashed border-[#D5DEC9]">
              <div className="w-14 h-14 mx-auto rounded-full bg-[#E9F2E3] text-[#355C36] flex items-center justify-center mb-3">
                <ShieldCheck className="w-7 h-7" />
              </div>
              <p className="font-display font-medium text-[#30362F] text-sm mb-1.5">
                Two-step confirmation required
              </p>
              <p className="text-xs text-[#858B80] leading-relaxed">
                No order can ever be placed directly. Calling{' '}
                <code className="px-1.5 py-0.5 rounded bg-white border border-[#E9EDE5] text-[#355C36]">
                  preview_order
                </code>{' '}
                revalidates diet, allergens, budget, and restaurant availability, then issues a single-use expiring{' '}
                <code className="px-1.5 py-0.5 rounded bg-white border border-[#E9EDE5] text-[#355C36]">
                  confirmation_id
                </code>{' '}
                bound to your account.
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="bg-[#E9F2E3] border border-[#C9E1BA] rounded-2xl p-4 text-xs">
                <div className="flex items-center gap-1.5 text-[#355C36] font-semibold mb-1.5">
                  <CheckCircle2 className="w-4 h-4 text-[#75B64A]" /> All Backend Safety Checks Passed
                </div>
                <div className="text-[#30362F] font-mono break-all text-[11px] bg-white/80 rounded-lg px-2.5 py-1.5 border border-[#DCEFD0]">
                  confirmation_id: <strong>{preview.confirmation_id}</strong>
                </div>
                <div className="text-[#355C36]/80 mt-2">
                  Single-use token • Expires in {Math.round(preview.ttl_seconds / 60)} min • Bound to your JWT user ID
                </div>
              </div>

              <div className="bg-[#F7F9F4] border border-[#E9EDE5] rounded-2xl p-4 text-xs space-y-2.5">
                <div className="font-display font-medium text-sm text-[#30362F]">
                  {preview.is_multi_restaurant
                    ? `Consolidated Checkout (${preview.restaurant_count} restaurants)`
                    : `${preview.restaurant.name} (${preview.restaurant.id})`}
                </div>
                <div className="text-[#858B80]">
                  Deliver to: <span className="text-[#30362F] font-medium">{preview.delivery_address.line1}</span>
                </div>
                {preview.checkout_groups && preview.checkout_groups.length > 1 ? (
                  <div className="border-t border-[#E9EDE5] pt-2.5 space-y-2">
                    {preview.checkout_groups.map((grp) => (
                      <div key={grp.restaurant.id} className="bg-white border border-[#E9EDE5] rounded-xl p-2.5 space-y-1">
                        <div className="flex justify-between font-semibold text-[#30362F]">
                          <span>{grp.restaurant.name}</span>
                          <span className="text-[#355C36]">₹{grp.total_amount}</span>
                        </div>
                        {grp.items.map((it) => (
                          <div key={it.dish_id} className="flex items-center justify-between gap-2 text-[#858B80]">
                            <div className="flex items-center gap-2 min-w-0">
                              <DishImage
                                src={getDishImage({ name: it.name, veg_type: it.veg_type as 'veg' | 'egg' | 'nonveg' })}
                                fallbackSrc={getDishFallbackImage({ name: it.name, veg_type: it.veg_type as 'veg' | 'egg' | 'nonveg' })}
                                alt={it.name}
                                className="w-7 h-7 rounded-md object-cover bg-[#F7F9F4] border border-[#E9EDE5] shrink-0"
                              />
                              <span className="truncate">{it.quantity}× {it.name}</span>
                            </div>
                            <span className="shrink-0">₹{it.line_total}</span>
                          </div>
                        ))}
                        <div className="text-[10px] text-[#858B80]">
                          Delivery ₹{grp.delivery_fee} • Tax ₹{grp.tax} • ETA {grp.eta.eta_minutes} min
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="border-t border-[#E9EDE5] pt-2.5 space-y-1.5">
                    {preview.items.map((it) => (
                      <div key={it.dish_id} className="flex items-center justify-between gap-2 text-[#30362F]">
                        <div className="flex items-center gap-2 min-w-0">
                          <DishImage
                            src={getDishImage({ name: it.name, veg_type: it.veg_type as 'veg' | 'egg' | 'nonveg' })}
                            fallbackSrc={getDishFallbackImage({ name: it.name, veg_type: it.veg_type as 'veg' | 'egg' | 'nonveg' })}
                            alt={it.name}
                            className="w-7 h-7 rounded-md object-cover bg-white border border-[#E9EDE5] shrink-0"
                          />
                          <span className="truncate">{it.quantity}× {it.name}</span>
                        </div>
                        <span className="font-medium shrink-0">₹{it.line_total}</span>
                      </div>
                    ))}
                  </div>
                )}
                <div className="border-t border-[#E9EDE5] pt-2.5 flex justify-between font-semibold text-sm text-[#30362F]">
                  <span>Grand Total</span>
                  <span className="text-[#355C36]">₹{preview.total_amount}</span>
                </div>
                <div className="text-[#858B80]">
                  {preview.is_multi_restaurant
                    ? `Max ETA: ${preview.eta.eta_minutes} min (separate deliveries per kitchen)`
                    : `ETA: ${preview.eta.eta_minutes} min (${preview.eta.prep_minutes}m prep + ${preview.eta.travel_minutes}m travel)`}
                </div>
              </div>

              {preview.budget_warning && (
                <div className="text-xs bg-[#FBF4DE] border border-[#F4D58B] text-[#6B5016] rounded-xl p-3 flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0 text-[#B8891F]" />
                  <span>{preview.budget_warning}</span>
                </div>
              )}

              {preview.requires_high_value_confirm && (
                <div className="text-xs bg-[#FDF1EE] border border-[#ECC3B9] text-[#A44636] rounded-xl p-3.5 leading-relaxed">
                  <strong>Double Confirmation Required (&gt; ₹{preview.high_value_threshold}):</strong> This order totals ₹{preview.total_amount}. Backend rejects{' '}
                  <code className="px-1 rounded bg-white">place_order</code> unless{' '}
                  <code className="px-1 rounded bg-white">high_value_confirmed=true</code>.
                </div>
              )}

              <button
                disabled={busy}
                onClick={() => onPlaceOrder(preview.confirmation_id, preview.requires_high_value_confirm)}
                className={`w-full py-3.5 rounded-full font-medium text-sm text-white transition shadow-card disabled:opacity-60 ${
                  preview.requires_high_value_confirm
                    ? 'bg-[#B8891F] hover:bg-[#9C7317]'
                    : 'bg-[#75B64A] hover:bg-[#5E9A38]'
                }`}
              >
                {preview.requires_high_value_confirm
                  ? `Double-Confirm & Place Order (₹${preview.total_amount})`
                  : `Approve & Place Order (₹${preview.total_amount})`}
              </button>

              <button
                type="button"
                onClick={() => setShowPreviewReceipt((v) => !v)}
                className="w-full py-2.5 rounded-full bg-[#F7F9F4] hover:bg-[#E9F2E3] border border-[#E9EDE5] text-[#355C36] text-xs font-medium inline-flex items-center justify-center gap-1.5 transition"
              >
                <Receipt className="w-3.5 h-3.5" />
                <span>{showPreviewReceipt ? 'Hide Thermal Receipt' : 'Print Thermal Preview Receipt'}</span>
              </button>

              {showPreviewReceipt && (
                <div className="pt-2">
                  <ReceiptPrinter
                    compact
                    data={buildReceiptFromPreview(preview)}
                    onClose={() => setShowPreviewReceipt(false)}
                  />
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
