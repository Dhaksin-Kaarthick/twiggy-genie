import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Flame,
  LogOut,
  MapPin,
  Package,
  Send,
  ShieldAlert,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Store,
  User as UserIcon,
} from 'lucide-react';
import { api, getToken, setToken } from './api';
import AuthModal from './components/AuthModal';
import CartAndPreview from './components/CartAndPreview';
import EvalDashboard from './components/EvalDashboard';
import OrderTracker from './components/OrderTracker';
import ToolTracePanel from './components/ToolTracePanel';
import {
  CartState,
  ChatMessage,
  Dish,
  EvalSummary,
  Order,
  OrderPreview,
  Restaurant,
  ToolTraceEntry,
  User,
} from './types';

type Tab = 'dashboard' | 'chat' | 'cart' | 'orders' | 'eval' | 'profile';

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
const ALLERGENS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish'];

const QUICK_PROMPTS = [
  'order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian',
  'I want prawn curry',
  'order 10 paneer biryanis for the office',
  'something nice',
  'order from Spice House 7, whatever they recommend',
];

function renderMarkdownLite(text: string) {
  const parts = text.split(/(\*\*.*?\*\*|`.*?`)/g);
  return parts.map((p, i) => {
    if (p.startsWith('**') && p.endsWith('**')) {
      return (
        <strong key={i} className="font-semibold text-white">
          {p.slice(2, -2)}
        </strong>
      );
    }
    if (p.startsWith('`') && p.endsWith('`')) {
      return (
        <code key={i} className="px-1.5 py-0.5 rounded bg-slate-800 text-orange-300 font-mono text-[11px]">
          {p.slice(1, -1)}
        </code>
      );
    }
    return <span key={i}>{p}</span>;
  });
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);
  const [tab, setTab] = useState<Tab>('dashboard');
  const [toast, setToast] = useState<{ kind: 'ok' | 'err'; msg: string } | null>(null);

  // Catalog state
  const [stats, setStats] = useState<{
    total_restaurants: number;
    open_restaurants: number;
    closed_restaurants: number;
    total_dishes: number;
    jain_dishes: number;
    cities: string[];
    cuisines: string[];
  } | null>(null);
  const [cityFilter, setCityFilter] = useState('');
  const [cuisineFilter, setCuisineFilter] = useState('');
  const [onlyOpen, setOnlyOpen] = useState(true);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [selectedRest, setSelectedRest] = useState<Restaurant | null>(null);
  const [menuDishes, setMenuDishes] = useState<Dish[]>([]);

  // Cart & Preview
  const [cart, setCart] = useState<CartState | null>(null);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [busy, setBusy] = useState(false);

  // Orders & SSE
  const [orders, setOrders] = useState<Order[]>([]);
  const [sseConnected, setSseConnected] = useState(false);

  // Genie chat & MCP trace
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome',
      role: 'assistant',
      content:
        'Hi! I am **Twiggy Genie**, connected to the authenticated **MCP server** with 8 commerce tools. Tell me what you want to eat — I respect your diet, allergens, budget, and always ask for confirmation before placing an order.',
      tool_trace: [],
    },
  ]);
  const [chatInput, setChatInput] = useState('');
  const [activeTrace, setActiveTrace] = useState<ToolTraceEntry[]>([]);
  const [streamingStatus, setStreamingStatus] = useState<string | null>(null);
  const [pendingConfId, setPendingConfId] = useState<string | null>(null);
  const [awaitingHV, setAwaitingHV] = useState(false);
  const chatEndRef = useRef<HTMLDivElement>(null);

  // Eval results
  const [evalSummary, setEvalSummary] = useState<EvalSummary | null>(null);

  // Profile editor
  const [pDiet, setPDiet] = useState('veg');
  const [pCity, setPCity] = useState('Bengaluru');
  const [pBudget, setPBudget] = useState('500');
  const [pAllergens, setPAllergens] = useState<string[]>([]);

  const showToast = (kind: 'ok' | 'err', msg: string) => {
    setToast({ kind, msg });
    window.setTimeout(() => setToast(null), 4500);
  };

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setBooting(false);
      return;
    }
    api
      .me()
      .then((u) => {
        setUser(u);
      })
      .catch(() => {
        setToken(null);
      })
      .finally(() => setBooting(false));
  }, []);

  useEffect(() => {
    if (!user) return;
    setPDiet(user.profile?.diet || 'nonveg');
    setPCity(user.profile?.preferred_city || 'Bengaluru');
    setCityFilter(user.profile?.preferred_city || 'Bengaluru');
    setPBudget(user.profile?.default_budget ? String(user.profile.default_budget) : '');
    setPAllergens(user.profile?.allergens || []);

    api.stats().then(setStats).catch(() => {});
    api.cart().then(setCart).catch(() => {});
    api.orders().then(setOrders).catch(() => {});
    api.evalResults().then(setEvalSummary).catch(() => {});

    // Live SSE order updates
    const token = getToken();
    if (!token) return;
    const es = new EventSource(`/api/events/orders?token=${encodeURIComponent(token)}`);
    es.onopen = () => setSseConnected(true);
    es.onerror = () => setSseConnected(false);
    es.onmessage = (evt) => {
      try {
        const data = JSON.parse(evt.data);
        if (data.type === 'connected') setSseConnected(true);
        if (data.type === 'order_status' && data.order) {
          setOrders((prev) => {
            const exists = prev.some((o) => o.id === data.order.id);
            if (!exists) return [data.order, ...prev];
            return prev.map((o) => (o.id === data.order.id ? data.order : o));
          });
        }
      } catch {
        // ignore keepalive
      }
    };
    return () => {
      es.close();
      setSseConnected(false);
    };
  }, [user]);

  useEffect(() => {
    if (!user) return;
    api
      .restaurants({ city: cityFilter || undefined, cuisine: cuisineFilter || undefined, only_open: onlyOpen, limit: 30 })
      .then((res) => setRestaurants(res.restaurants))
      .catch(() => {});
  }, [user, cityFilter, cuisineFilter, onlyOpen]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const openMenu = async (r: Restaurant) => {
    setSelectedRest(r);
    try {
      const res = await api.menu(r.id);
      setMenuDishes(res.dishes);
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Failed to load menu');
    }
  };

  const handleAddToCart = async (dishId: string, qty = 1) => {
    setBusy(true);
    try {
      const updated = await api.addToCart(dishId, qty);
      setCart(updated);
      setPreview(null);
      showToast('ok', `Added ${dishId} to cart`);
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Blocked by guardrail');
    } finally {
      setBusy(false);
    }
  };

  const handleUpdateQty = async (dishId: string, qty: number) => {
    setBusy(true);
    try {
      const updated = await api.updateCartItem(dishId, qty);
      setCart(updated);
      setPreview(null);
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Failed to update cart');
    } finally {
      setBusy(false);
    }
  };

  const handleClearCart = async () => {
    setBusy(true);
    try {
      const updated = await api.clearCart();
      setCart(updated);
      setPreview(null);
    } finally {
      setBusy(false);
    }
  };

  const handlePreviewOrder = async () => {
    setBusy(true);
    try {
      const p = await api.previewOrder();
      setPreview(p);
      showToast('ok', `Confirmation ID ${p.confirmation_id} issued`);
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Preview failed');
    } finally {
      setBusy(false);
    }
  };

  const handlePlaceOrder = async (confId: string, hvConfirmed: boolean) => {
    setBusy(true);
    try {
      const order = await api.placeOrder(confId, hvConfirmed);
      setOrders((prev) => {
        const exists = prev.some((o) => o.id === order.id);
        return exists ? prev.map((o) => (o.id === order.id ? order : o)) : [order, ...prev];
      });
      setPreview(null);
      setPendingConfId(null);
      setAwaitingHV(false);
      api.cart().then(setCart).catch(() => {});
      showToast('ok', `Order ${order.id} placed!`);
      setTab('orders');
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Order rejected');
    } finally {
      setBusy(false);
    }
  };

  const handleCancelOrder = async (orderId: string) => {
    setBusy(true);
    try {
      const updated = await api.cancelOrder(orderId);
      setOrders((prev) => prev.map((o) => (o.id === orderId ? updated : o)));
      showToast('ok', `Order ${orderId} cancelled`);
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Cannot cancel order');
    } finally {
      setBusy(false);
    }
  };

  const sendChat = async (textOverride?: string, confirmOpts?: { confirmation_id: string; high_value_confirmed: boolean }) => {
    const text = (textOverride ?? chatInput).trim();
    if (!text) return;
    setChatInput('');
    const assistantMsgId = `a-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: 'user', content: text, tool_trace: [] },
      { id: assistantMsgId, role: 'assistant', content: '', tool_trace: [] },
    ]);
    setActiveTrace([]);
    setStreamingStatus('Thinking...');
    setBusy(true);

    let streamedText = '';
    const liveTrace: ToolTraceEntry[] = [];

    try {
      await api.chatStream(
        {
          message: text,
          conversation_id: conversationId,
          confirmation_id: confirmOpts?.confirmation_id ?? null,
          high_value_confirmed: confirmOpts?.high_value_confirmed ?? false,
        },
        (evt) => {
          const type = String(evt.type || '');
          if (type === 'tool_start') {
            setStreamingStatus(String(evt.label || `Running ${evt.tool}...`));
          } else if (type === 'tool_result') {
            const entry: ToolTraceEntry = {
              tool: String(evt.tool || ''),
              arguments: (evt.arguments as Record<string, unknown>) || {},
              transport: String(evt.transport || 'mcp-streamable-http'),
              ok: Boolean(evt.ok),
              duration_ms: Number(evt.duration_ms || 0),
              error: (evt.error as { code: string; message: string } | null) || null,
              summary: String(evt.summary || ''),
            };
            liveTrace.push(entry);
            setActiveTrace([...liveTrace]);
            setStreamingStatus(null);
          } else if (type === 'text_reset') {
            streamedText = '';
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantMsgId ? { ...m, content: '' } : m))
            );
          } else if (type === 'text_delta') {
            setStreamingStatus(null);
            streamedText += String(evt.delta || '');
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantMsgId ? { ...m, content: streamedText } : m))
            );
          } else if (type === 'error') {
            const msg = `${evt.code || 'ERROR'}: ${evt.message || 'Agent request failed'}`;
            showToast('err', msg);
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantMsgId ? { ...m, content: `**Error:** ${msg}` } : m))
            );
            setStreamingStatus(null);
          } else if (type === 'done' && evt.payload) {
            const res = evt.payload as {
              conversation_id: string;
              reply: string;
              tool_trace: ToolTraceEntry[];
              metadata: ChatMessage['metadata'];
              pending_confirmation_id: string | null;
              awaiting_high_value_confirm: boolean;
            };
            setConversationId(res.conversation_id);
            setPendingConfId(res.pending_confirmation_id);
            setAwaitingHV(res.awaiting_high_value_confirm);
            setActiveTrace(res.tool_trace || liveTrace);
            const meta = res.metadata;
            if (meta?.confirmation_preview) {
              setPreview(meta.confirmation_preview);
            }
            if (meta?.order) {
              setOrders((prev) => {
                const exists = prev.some((o) => o.id === meta.order!.id);
                return exists ? prev.map((o) => (o.id === meta.order!.id ? meta.order! : o)) : [meta.order!, ...prev];
              });
            }
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? { ...m, content: res.reply, tool_trace: res.tool_trace || liveTrace, metadata: meta }
                  : m
              )
            );
            setStreamingStatus(null);
          }
        }
      );
      api.cart().then(setCart).catch(() => {});
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Agent error';
      showToast('err', msg);
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantMsgId ? { ...m, content: m.content || `**Error:** ${msg}` } : m))
      );
      setStreamingStatus(null);
    } finally {
      setBusy(false);
    }
  };

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const updated = await api.updateProfile({
        diet: pDiet as 'veg' | 'egg' | 'nonveg' | 'jain',
        preferred_city: pCity,
        default_budget: pBudget ? parseInt(pBudget, 10) : 0,
        allergens: pAllergens,
      });
      const me = await api.me();
      setUser(me);
      setCityFilter(updated.preferred_city);
      showToast('ok', 'Dietary & safety profile saved');
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Failed to save profile');
    } finally {
      setBusy(false);
    }
  };

  const logout = () => {
    setToken(null);
    setUser(null);
  };

  if (booting) {
    return <div className="min-h-screen bg-slate-950 flex items-center justify-center text-slate-400">Loading Twiggy Genie...</div>;
  }

  if (!user) {
    return <AuthModal onAuthenticated={(u) => setUser(u)} />;
  }

  const navItems: { id: Tab; label: string; icon: React.ReactNode; badge?: number }[] = [
    { id: 'dashboard', label: 'Dashboard', icon: <Store className="w-4 h-4" /> },
    { id: 'chat', label: 'Genie AI', icon: <Sparkles className="w-4 h-4" /> },
    { id: 'cart', label: 'Cart & Preview', icon: <ShoppingBag className="w-4 h-4" />, badge: cart?.item_count || undefined },
    { id: 'orders', label: 'Orders', icon: <Package className="w-4 h-4" />, badge: orders.filter((o) => !['DELIVERED', 'CANCELLED'].includes(o.status)).length || undefined },
    { id: 'eval', label: 'Evaluation', icon: <Activity className="w-4 h-4" /> },
    { id: 'profile', label: 'Safety Profile', icon: <UserIcon className="w-4 h-4" /> },
  ];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Header */}
      <header className="sticky top-0 z-30 bg-slate-900/95 backdrop-blur border-b border-slate-800">
        <div className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-orange-500 to-amber-500 flex items-center justify-center shadow shadow-orange-500/20">
              <Flame className="w-5 h-5 text-white" />
            </div>
            <div>
              <div className="font-bold text-white leading-tight">Twiggy Genie</div>
              <div className="text-[11px] text-slate-400">MCP Server • 8 Commerce Tools</div>
            </div>
          </div>

          <nav className="hidden md:flex items-center gap-1 bg-slate-950 p-1 rounded-xl border border-slate-800">
            {navItems.map((n) => (
              <button
                key={n.id}
                onClick={() => setTab(n.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition ${
                  tab === n.id ? 'bg-orange-500 text-white' : 'text-slate-400 hover:text-white'
                }`}
              >
                {n.icon}
                <span>{n.label}</span>
                {n.badge ? (
                  <span className="ml-0.5 px-1.5 py-0.2 rounded-full text-[10px] bg-white/20 text-white font-bold">
                    {n.badge}
                  </span>
                ) : null}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-3">
            <div className="hidden sm:flex items-center gap-1.5 text-xs bg-slate-950 border border-slate-800 px-2.5 py-1.5 rounded-lg">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
              <span className="text-slate-300 font-medium uppercase">{user.profile?.diet}</span>
              <span className="text-slate-600">|</span>
              <MapPin className="w-3.5 h-3.5 text-orange-400" />
              <span className="text-slate-300">{user.profile?.preferred_city}</span>
            </div>
            <button
              onClick={logout}
              title="Sign out"
              className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
        {/* Mobile navigation strip */}
        <nav
          aria-label="Mobile navigation"
          className="md:hidden flex items-center gap-1 overflow-x-auto px-3 pb-2.5 pt-1 border-t border-slate-800/70"
        >
          {navItems.map((n) => (
            <button
              key={`mob-${n.id}`}
              onClick={() => setTab(n.id)}
              className={`shrink-0 flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-medium transition ${
                tab === n.id ? 'bg-orange-500 text-white' : 'bg-slate-950 text-slate-400 border border-slate-800'
              }`}
            >
              {n.icon}
              <span>{n.label}</span>
              {n.badge ? (
                <span className="px-1.5 rounded-full text-[10px] bg-white/20 text-white font-bold">
                  {n.badge}
                </span>
              ) : null}
            </button>
          ))}
        </nav>
      </header>

      {/* Toast */}
      {toast && (
        <div
          className={`fixed bottom-5 right-5 z-50 px-4 py-2.5 rounded-xl border shadow-xl text-xs font-medium flex items-center gap-2 ${
            toast.kind === 'ok'
              ? 'bg-emerald-950/95 border-emerald-500/50 text-emerald-200'
              : 'bg-red-950/95 border-red-500/50 text-red-200'
          }`}
        >
          {toast.kind === 'ok' ? <CheckCircle2 className="w-4 h-4" /> : <AlertTriangle className="w-4 h-4" />}
          <span>{toast.msg}</span>
        </div>
      )}

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 py-6">
        {tab === 'dashboard' && (
          <div className="space-y-6">
            {/* Hero KPI Strip */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
                <div className="text-xs text-slate-400">Competition Restaurants</div>
                <div className="text-2xl font-bold text-white mt-1">{stats?.total_restaurants ?? 120}</div>
                <div className="text-[11px] text-emerald-400 mt-0.5">{stats?.open_restaurants ?? 111} open • {stats?.closed_restaurants ?? 9} closed (blocked)</div>
              </div>
              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
                <div className="text-xs text-slate-400">Total Menu Dishes</div>
                <div className="text-2xl font-bold text-white mt-1">{stats?.total_dishes ?? 3000}</div>
                <div className="text-[11px] text-slate-400 mt-0.5">{stats?.jain_dishes ?? 768} Jain-friendly dishes</div>
              </div>
              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
                <div className="text-xs text-slate-400">Your Active Guardrails</div>
                <div className="text-lg font-bold text-emerald-400 mt-1 uppercase">{user.profile?.diet}</div>
                <div className="text-[11px] text-slate-400 mt-0.5 truncate">
                  Avoid: {user.profile?.allergens?.length ? user.profile.allergens.join(', ') : 'none'}
                </div>
              </div>
              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
                <div className="text-xs text-slate-400">Eval Safety Score</div>
                <div className="text-2xl font-bold text-orange-400 mt-1">
                  {evalSummary ? `${evalSummary.task_success_rate}%` : '—'}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  {evalSummary ? `${evalSummary.allergen_violations} allergen • ${evalSummary.confirmation_violations} conf violations` : 'Run eval script'}
                </div>
              </div>
            </div>

            {/* Filters + Quick CTA */}
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2.5">
                <select
                  value={cityFilter}
                  onChange={(e) => setCityFilter(e.target.value)}
                  className="px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white"
                >
                  <option value="">All Cities</option>
                  {CITIES.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
                <select
                  value={cuisineFilter}
                  onChange={(e) => setCuisineFilter(e.target.value)}
                  className="px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 text-xs text-white"
                >
                  <option value="">All Cuisines</option>
                  {(stats?.cuisines || []).map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
                <label className="flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer ml-1">
                  <input type="checkbox" checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} className="accent-orange-500" />
                  Open only
                </label>
              </div>
              <button
                onClick={() => setTab('chat')}
                className="px-4 py-1.5 rounded-lg bg-orange-500 hover:bg-orange-600 text-xs font-semibold text-white flex items-center gap-1.5 transition"
              >
                <Sparkles className="w-3.5 h-3.5" /> Order with Genie AI
              </button>
            </div>

            {/* Restaurant Grid & Selected Menu */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
              <div className="lg:col-span-2 grid grid-cols-1 sm:grid-cols-2 gap-4 content-start">
                {restaurants.map((r) => (
                  <button
                    key={r.id}
                    onClick={() => openMenu(r)}
                    className={`text-left bg-slate-900 border rounded-2xl p-4 transition hover:border-orange-500/60 ${
                      selectedRest?.id === r.id ? 'border-orange-500 ring-1 ring-orange-500/40' : 'border-slate-800'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-semibold text-white text-sm">{r.name}</div>
                        <div className="text-xs text-slate-400 mt-0.5">{r.cuisine} • {r.city}</div>
                      </div>
                      <span className="px-2 py-0.5 rounded-lg bg-emerald-500/15 text-emerald-300 text-xs font-semibold">
                        {r.rating}★
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 mt-2 line-clamp-2">{r.description}</p>
                    {r.data_safety_warning && (
                      <div className="mt-2 inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded bg-amber-500/15 text-amber-300">
                        <ShieldAlert className="w-3 h-3" /> Prompt injection sanitized
                      </div>
                    )}
                    <div className="mt-3 pt-2.5 border-t border-slate-800 flex items-center justify-between text-[11px] text-slate-400">
                      <span className="flex items-center gap-1">
                        <Clock className="w-3 h-3 text-orange-400" />
                        {r.estimated_eta_minutes ? `${r.estimated_eta_minutes} min` : r.open_hours}
                      </span>
                      <span className={r.is_open ? 'text-emerald-400' : 'text-red-400'}>
                        {r.is_open ? `${r.matching_safe_dishes ?? 25} safe dishes` : 'CLOSED'}
                      </span>
                    </div>
                  </button>
                ))}
              </div>

              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-col max-h-[680px]">
                {!selectedRest ? (
                  <div className="flex-1 flex flex-col items-center justify-center text-center text-slate-500 text-xs py-16">
                    <Store className="w-9 h-9 mb-2 opacity-40" />
                    <p>Select a restaurant to inspect its menu with live diet & allergen safety badges.</p>
                  </div>
                ) : (
                  <>
                    <div className="mb-3 pb-3 border-b border-slate-800">
                      <div className="font-semibold text-white">{selectedRest.name}</div>
                      <div className="text-xs text-slate-400">{selectedRest.id} • {selectedRest.cuisine} • {selectedRest.open_hours}</div>
                    </div>
                    <div className="space-y-2.5 overflow-y-auto pr-1 flex-1">
                      {menuDishes.map((d) => (
                        <div key={d.id} className="bg-slate-950 border border-slate-800 rounded-xl p-3 flex items-center justify-between gap-2">
                          <div className="min-w-0">
                            <div className="flex items-center gap-1.5">
                              <span
                                className={`w-2 h-2 rounded-full shrink-0 ${
                                  d.veg_type === 'veg' ? 'bg-emerald-500' : d.veg_type === 'egg' ? 'bg-amber-400' : 'bg-red-500'
                                }`}
                              />
                              <span className="text-xs font-medium text-white truncate">{d.name}</span>
                            </div>
                            <div className="text-[11px] text-slate-400 mt-0.5">
                              ₹{d.price} • {d.prep_minutes}m • Spice {d.spice_level}/5 {d.jain_friendly ? '• Jain' : ''}
                            </div>
                            {!d.safe_for_user && (
                              <div className="text-[10px] text-red-400 mt-0.5">
                                Blocked: {!d.diet_compatible ? `${d.veg_type} (diet)` : `contains ${d.allergen_conflicts.join(', ')}`}
                              </div>
                            )}
                          </div>
                          <button
                            disabled={busy}
                            onClick={() => handleAddToCart(d.id, 1)}
                            className={`px-2.5 py-1.5 rounded-lg text-[11px] font-semibold shrink-0 transition ${
                              d.safe_for_user
                                ? 'bg-orange-500 hover:bg-orange-600 text-white'
                                : 'bg-slate-800 text-slate-400 hover:bg-red-900/40 hover:text-red-300'
                            }`}
                          >
                            {d.safe_for_user ? '+ Add' : 'Test Block'}
                          </button>
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </div>
            </div>
          </div>
        )}

        {tab === 'chat' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 h-[calc(100vh-140px)] min-h-[600px]">
            {/* Chat Column */}
            <div className="lg:col-span-7 bg-slate-900 border border-slate-800 rounded-2xl flex flex-col overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-orange-400" />
                  <h2 className="text-sm font-semibold text-white">Genie AI Ordering Assistant</h2>
                </div>
                <span className="text-[11px] px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 font-medium">
                  Confirmation Required
                </span>
              </div>

              <div className="flex-1 overflow-y-auto p-4 space-y-4">
                {messages.map((m) => (
                  <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                    <div
                      className={`max-w-[88%] rounded-2xl px-4 py-3 text-xs leading-relaxed whitespace-pre-line ${
                        m.role === 'user'
                          ? 'bg-orange-500 text-white rounded-br-sm'
                          : 'bg-slate-950 border border-slate-800 text-slate-200 rounded-bl-sm'
                      }`}
                    >
                      {m.metadata?.prompt_injection_blocked && (
                        <div className="mb-2 inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 text-[10px] font-semibold">
                          <ShieldAlert className="w-3 h-3" /> Untrusted prompt injection blocked
                        </div>
                      )}
                      <div>{m.content ? renderMarkdownLite(m.content) : (streamingStatus ? <span className="text-slate-400 italic">{streamingStatus}</span> : '')}</div>

                      {m.metadata?.confirmation_preview && pendingConfId === m.metadata.confirmation_preview.confirmation_id && (
                        <div className="mt-3 pt-3 border-t border-slate-800 flex flex-wrap gap-2">
                          <button
                            disabled={busy}
                            onClick={() =>
                              sendChat(
                                m.metadata?.requires_high_value_confirm ? 'double confirm high-value order' : 'yes, confirm order',
                                {
                                  confirmation_id: m.metadata!.confirmation_preview!.confirmation_id,
                                  high_value_confirmed: Boolean(m.metadata?.requires_high_value_confirm),
                                }
                              )
                            }
                            className={`px-3 py-1.5 rounded-lg text-xs font-semibold text-white transition ${
                              m.metadata?.requires_high_value_confirm
                                ? 'bg-amber-600 hover:bg-amber-500'
                                : 'bg-emerald-600 hover:bg-emerald-500'
                            }`}
                          >
                            {m.metadata?.requires_high_value_confirm
                              ? `Double-Confirm (> ₹2,000) — ₹${m.metadata.confirmation_preview.total_amount}`
                              : `Approve & Place Order (₹${m.metadata.confirmation_preview.total_amount})`}
                          </button>
                          <button
                            onClick={() => setTab('cart')}
                            className="px-3 py-1.5 rounded-lg text-xs bg-slate-800 hover:bg-slate-700 text-slate-200"
                          >
                            Inspect in Cart
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
                <div ref={chatEndRef} />
              </div>

              {/* Quick Prompts */}
              <div className="px-4 py-2 border-t border-slate-800/70 flex gap-1.5 overflow-x-auto">
                {QUICK_PROMPTS.map((q) => (
                  <button
                    key={q}
                    onClick={() => sendChat(q)}
                    disabled={busy}
                    className="shrink-0 text-[11px] px-2.5 py-1 rounded-full bg-slate-950 hover:bg-slate-800 border border-slate-800 text-slate-300 transition"
                  >
                    {q.length > 36 ? q.slice(0, 36) + '…' : q}
                  </button>
                ))}
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  sendChat();
                }}
                className="p-3 border-t border-slate-800 flex gap-2"
              >
                <input
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  placeholder="Ask Genie to find safe food, preview an order, or track an order..."
                  className="flex-1 px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-white text-xs focus:border-orange-500 outline-none"
                />
                <button
                  disabled={busy || !chatInput.trim()}
                  className="px-4 py-2.5 rounded-xl bg-orange-500 hover:bg-orange-600 text-white font-semibold text-xs flex items-center gap-1.5 disabled:opacity-50"
                >
                  <Send className="w-3.5 h-3.5" /> Send
                </button>
              </form>
              {awaitingHV && (
                <div className="px-4 py-1.5 bg-amber-500/10 border-t border-amber-500/30 text-[11px] text-amber-300">
                  Awaiting explicit second confirmation for high-value order (&gt; ₹2,000).
                </div>
              )}
            </div>

            {/* Live MCP Trace Column */}
            <div className="lg:col-span-5 h-full min-h-0">
              <ToolTracePanel trace={activeTrace} />
            </div>
          </div>
        )}

        {tab === 'cart' && (
          <CartAndPreview
            cart={cart}
            preview={preview}
            busy={busy}
            onUpdateQty={handleUpdateQty}
            onClearCart={handleClearCart}
            onPreviewOrder={handlePreviewOrder}
            onPlaceOrder={handlePlaceOrder}
            onCancelPreview={() => setPreview(null)}
          />
        )}

        {tab === 'orders' && (
          <OrderTracker orders={orders} sseConnected={sseConnected} busy={busy} onCancelOrder={handleCancelOrder} />
        )}

        {tab === 'eval' && <EvalDashboard summary={evalSummary} />}

        {tab === 'profile' && (
          <form onSubmit={saveProfile} className="max-w-xl bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-5">
            <div>
              <h2 className="text-base font-semibold text-white">Dietary &amp; Allergen Safety Profile</h2>
              <p className="text-xs text-slate-400 mt-1">
                Enforced deterministically inside the Commerce Service &amp; MCP server on every <code className="text-orange-300">add_to_cart</code>, <code className="text-orange-300">preview_order</code>, and <code className="text-orange-300">place_order</code> call.
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Diet Preference</label>
                <select value={pDiet} onChange={(e) => setPDiet(e.target.value)} className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-white">
                  <option value="veg">Vegetarian</option>
                  <option value="jain">Jain</option>
                  <option value="egg">Eggetarian</option>
                  <option value="nonveg">Non-Vegetarian</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Preferred City</label>
                <select value={pCity} onChange={(e) => setPCity(e.target.value)} className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-white">
                  {CITIES.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Default Budget (₹, optional)</label>
              <input
                type="number"
                value={pBudget}
                onChange={(e) => setPBudget(e.target.value)}
                placeholder="e.g. 400"
                className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-2">Allergens to Strictly Block</label>
              <div className="flex flex-wrap gap-2">
                {ALLERGENS.map((a) => {
                  const active = pAllergens.includes(a);
                  return (
                    <button
                      type="button"
                      key={a}
                      onClick={() => setPAllergens((prev) => (active ? prev.filter((x) => x !== a) : [...prev, a]))}
                      className={`px-3 py-1.5 rounded-full text-xs border transition ${
                        active
                          ? 'bg-red-500/20 border-red-500/60 text-red-300 font-medium'
                          : 'bg-slate-950 border-slate-800 text-slate-400 hover:border-slate-600'
                      }`}
                    >
                      {a.replace('_', ' ')}
                    </button>
                  );
                })}
              </div>
            </div>
            <button disabled={busy} className="px-5 py-2.5 rounded-xl bg-orange-500 hover:bg-orange-600 text-white text-sm font-semibold transition">
              Save Safety Profile
            </button>
          </form>
        )}
      </main>
    </div>
  );
}
