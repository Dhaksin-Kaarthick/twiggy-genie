import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronDown,
  Clock,
  Flame,
  Globe,
  IndianRupee,
  Leaf,
  Loader2,
  LogOut,
  Menu,
  Package,
  Search,
  ShieldAlert,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  User as UserIcon,
  Users,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import { api, apiUrl, getToken, setToken } from './api';
import AuthModal from './components/AuthModal';
import { BrandLogo, LeafAccent } from './components/Botanicals';
import CartAndPreview from './components/CartAndPreview';
import ElectricBorder from './components/ElectricBorder';
import EvalDashboard from './components/EvalDashboard';
import FluxLines from './components/FluxLines';
import Footer from './components/Footer';
import GroupOrderPage from './components/GroupOrderPage';
import HomePage, { PopularDishItem } from './components/HomePage';
import LatticeLoader from './components/LatticeLoader';
import OrderTracker from './components/OrderTracker';
import PillNav from './components/PillNav';
import ReceiptPrinter, { buildReceiptFromOrders, ReceiptData } from './components/ReceiptPrinter';
import RestaurantDetailPage from './components/RestaurantDetailPage';
import RestaurantsPage from './components/RestaurantsPage';
import StarBorder from './components/StarBorder';
import ToolTracePanel from './components/ToolTracePanel';
import PromptBar, { PromptBarCommand, PromptBarSource } from './components/PromptBar';
import VoicePill from './components/VoicePill';
import { useVoiceOrdering } from './hooks/useVoiceOrdering';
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

type View =
  | 'home'
  | 'restaurants'
  | 'restaurant'
  | 'chat'
  | 'cart'
  | 'orders'
  | 'groups'
  | 'eval'
  | 'profile';

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
const ALLERGENS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish'];

const QUICK_PROMPTS = [
  'Find vegetarian options under ₹400 with no peanuts',
  'Mujhe spicy veg food chahiye under 300 rupees',
  'Cart dikhao',
  'I want something spicy and Jain-friendly',
  'Order 10 paneer biryanis for the office',
  'Ek aur masala dosa add kar do',
];

const GENIE_SOURCES: PromptBarSource[] = [
  { key: 'budget400', name: 'Under ₹400', description: 'Keep total within ₹400', icon: <IndianRupee className="w-4 h-4" />, insertText: 'under ₹400 ' },
  { key: 'budget600', name: 'Under ₹600', description: 'Keep total within ₹600', icon: <IndianRupee className="w-4 h-4" />, insertText: 'under ₹600 ' },
  { key: 'veg', name: 'Vegetarian', description: 'Pure veg dishes only', icon: <Leaf className="w-4 h-4" />, insertText: 'vegetarian ' },
  { key: 'jain', name: 'Jain safe', description: 'No onion, garlic, or root veg', icon: <ShieldCheck className="w-4 h-4" />, insertText: 'Jain-compatible ' },
  { key: 'spicy', name: 'Spicy', description: 'Bold spice level dishes', icon: <Flame className="w-4 h-4" />, insertText: 'spicy ' },
  { key: 'fast', name: 'Quick delivery', description: 'Under 35 min ETA', icon: <Clock className="w-4 h-4" />, insertText: 'delivery under 35 minutes ' },
];

const GENIE_COMMANDS: PromptBarCommand[] = [
  { key: 'search', name: '/search', description: 'Find open restaurants near me', insertText: 'Find open restaurants near me ' },
  { key: 'veg', name: '/veg', description: 'Vegetarian meals under ₹400', insertText: 'Find vegetarian options under ₹400 ' },
  { key: 'jain', name: '/jain', description: 'Jain-compatible options nearby', insertText: 'Find Jain-compatible meals nearby ' },
  { key: 'cart', name: '/cart', description: 'Show my current basket', insertText: 'Show my current cart' },
  { key: 'preview', name: '/preview', description: 'Preview order with total & ETA', insertText: 'Preview my order' },
  { key: 'orders', name: '/orders', description: 'Track my active orders', insertText: 'Check my active order status' },
];

function extractGroupTokenFromPath(): string | null {
  if (typeof window === 'undefined') return null;
  const m = window.location.pathname.match(/^\/group\/([A-Za-z0-9_-]{8,80})\/?$/);
  return m ? m[1] : null;
}

function makeEmptyCart(prev: CartState): CartState {
  return {
    ...prev,
    restaurant: null,
    restaurants: [],
    restaurant_count: 0,
    is_multi_restaurant: false,
    items: [],
    item_count: 0,
    subtotal: 0,
    delivery_fee: 0,
    tax: 0,
    total_amount: 0,
    eta: null,
    requires_high_value_confirm: false,
    within_user_budget: true,
  };
}

function renderMarkdownLite(text: string) {
  const parts = text.split(/(\*\*.*?\*\*|`.*?`)/g);
  return parts.map((p, i) => {
    if (p.startsWith('**') && p.endsWith('**')) {
      return (
        <strong key={i} className="font-semibold text-[#30362F]">
          {p.slice(2, -2)}
        </strong>
      );
    }
    if (p.startsWith('`') && p.endsWith('`')) {
      return (
        <code
          key={i}
          className="px-1.5 py-0.5 rounded bg-[#E9F2E3] text-[#355C36] font-mono text-[11px]"
        >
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
  const [groupInviteToken, setGroupInviteToken] = useState<string | null>(() => extractGroupTokenFromPath());
  const [view, setView] = useState<View>(() => (extractGroupTokenFromPath() ? 'groups' : 'home'));
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [headerSearchOpen, setHeaderSearchOpen] = useState(false);
  const [toast, setToast] = useState<{ kind: 'ok' | 'err'; msg: string } | null>(null);

  // Catalog state (100% live from backend API)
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
  const [dietFilter, setDietFilter] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [onlyOpen, setOnlyOpen] = useState(true);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [featuredRestaurants, setFeaturedRestaurants] = useState<Restaurant[]>([]);
  const [popularDishes, setPopularDishes] = useState<PopularDishItem[]>([]);
  const [loadingRestaurants, setLoadingRestaurants] = useState(false);
  const [selectedRest, setSelectedRest] = useState<Restaurant | null>(null);
  const [menuDishes, setMenuDishes] = useState<Dish[]>([]);

  // Cart & Preview
  const [cart, setCart] = useState<CartState | null>(null);
  const [cartLoading, setCartLoading] = useState(false);
  const [cartError, setCartError] = useState<string | null>(null);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const addingDishIdsRef = useRef<Set<string>>(new Set());
  const placingOrderRef = useRef(false);
  const previewingOrderRef = useRef(false);
  const cartReqSeqRef = useRef(0);

  // Orders & SSE
  const [orders, setOrders] = useState<Order[]>([]);
  const [sseConnected, setSseConnected] = useState(false);
  const [autoReceipt, setAutoReceipt] = useState<ReceiptData | null>(null);

  // Genie chat & MCP trace
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome',
      role: 'assistant',
      content:
        'Hello! I am **Twiggy Genie**, connected to the authenticated **MCP server** with 8 commerce tools. Tell me what you feel like eating — I honour your diet, allergens, and budget, and always ask for approval before placing an order.',
      tool_trace: [],
    },
  ]);
  const [chatInput, setChatInput] = useState('');
  const [langMenuOpen, setLangMenuOpen] = useState(false);
  const langMenuRef = useRef<HTMLDivElement>(null);
  const chatInputRef = useRef<HTMLTextAreaElement>(null);
  const chatAbortRef = useRef<AbortController | null>(null);
  const [activeAssistantId, setActiveAssistantId] = useState<string | null>(null);
  const [liveThoughtSteps, setLiveThoughtSteps] = useState<string[]>([]);
  const voice = useVoiceOrdering({
    isAuthenticated: Boolean(user),
    onTranscriptReady: (text) => {
      setChatInput(text);
      window.setTimeout(() => chatInputRef.current?.focus(), 0);
    },
  });

  useEffect(() => {
    if (!langMenuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (langMenuRef.current && !langMenuRef.current.contains(e.target as Node)) {
        setLangMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setLangMenuOpen(false);
    };
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [langMenuOpen]);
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

  const showToast = useCallback((kind: 'ok' | 'err', msg: string) => {
    setToast({ kind, msg });
    window.setTimeout(() => setToast(null), 4500);
  }, []);

  const refreshCart = useCallback(async (opts?: { silent?: boolean }) => {
    const seq = ++cartReqSeqRef.current;
    if (!opts?.silent) setCartLoading(true);
    try {
      const latest = await api.cart();
      if (cartReqSeqRef.current === seq) {
        setCart(latest);
        setCartError(null);
      }
      return latest;
    } catch (err) {
      if (cartReqSeqRef.current === seq) {
        setCartError(err instanceof Error ? err.message : 'Unable to load your basket');
      }
      return null;
    } finally {
      if (cartReqSeqRef.current === seq && !opts?.silent) {
        setCartLoading(false);
      }
    }
  }, []);

  // Boot auth session
  useEffect(() => {
    const token = getToken();
    if (!token) {
      setBooting(false);
      return;
    }
    api
      .me()
      .then((u) => setUser(u))
      .catch(() => setToken(null))
      .finally(() => setBooting(false));
  }, []);

  // Sync user data + SSE stream
  useEffect(() => {
    if (!user) return;
    const prefCity = user.profile?.preferred_city || 'Bengaluru';
    setPDiet(user.profile?.diet || 'nonveg');
    setPCity(prefCity);
    setCityFilter(prefCity);
    setPBudget(user.profile?.default_budget ? String(user.profile.default_budget) : '');
    setPAllergens(user.profile?.allergens || []);

    api.stats().then(setStats).catch(() => {});
    refreshCart();
    api.orders().then(setOrders).catch(() => {});
    api.evalResults().then(setEvalSummary).catch(() => {});

    // Load featured open restaurants + real popular dishes from the backend
    api
      .restaurants({ city: prefCity, only_open: true, limit: 12 })
      .then(async (res) => {
        setFeaturedRestaurants(res.restaurants);
        // Load featured open restaurants + diverse real popular dishes (1 per kitchen across up to 8 kitchens)
        const picks = res.restaurants.slice(0, 8);
        const collected: PopularDishItem[] = [];
        await Promise.all(
          picks.map(async (r) => {
            try {
              const menu = await api.menu(r.id);
              const sorted = [...menu.dishes].sort((a, b) => {
                if (a.safe_for_user !== b.safe_for_user) return a.safe_for_user ? -1 : 1;
                return b.rating - a.rating;
              });
              if (sorted[0]) {
                collected.push({ dish: sorted[0], restaurant: r });
              }
            } catch {
              // ignore individual menu fetch error
            }
          })
        );
        // Preserve visual variety by placing distinct dish images next to each other
        setPopularDishes(collected);
      })
      .catch(() => {});

    const token = getToken();
    if (!token) return;
    const es = new EventSource(apiUrl(`/api/events/orders?token=${encodeURIComponent(token)}`));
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

  // Filtered restaurant listing
  useEffect(() => {
    if (!user) return;
    let active = true;
    setLoadingRestaurants(true);
    api
      .restaurants({
        city: cityFilter || undefined,
        cuisine: cuisineFilter || undefined,
        diet: dietFilter || undefined,
        query: searchQuery.trim() || undefined,
        only_open: onlyOpen,
        limit: 48,
      })
      .then((res) => {
        if (active) setRestaurants(res.restaurants);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLoadingRestaurants(false);
      });
    return () => {
      active = false;
    };
  }, [user, cityFilter, cuisineFilter, dietFilter, searchQuery, onlyOpen]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const navigate = (
    target:
      | 'home'
      | 'restaurants'
      | 'explore'
      | 'about'
      | 'blog'
      | 'faq'
      | 'chat'
      | 'cart'
      | 'orders'
      | 'groups'
      | 'eval'
      | 'profile'
  ) => {
    setMobileMenuOpen(false);
    if (target !== 'groups' && window.location.pathname.startsWith('/group/')) {
      window.history.replaceState({}, '', '/');
      setGroupInviteToken(null);
    }
    if (target === 'explore' || target === 'about' || target === 'blog' || target === 'faq') {
      const sectionMap = {
        explore: 'section-categories',
        about: 'section-about',
        blog: 'section-blog',
        faq: 'section-faq',
      };
      setView('home');
      window.setTimeout(() => {
        document.getElementById(sectionMap[target])?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }, 60);
      return;
    }
    setView(target);
    if (target === 'cart') {
      refreshCart();
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const openMenu = async (r: Restaurant) => {
    setSelectedRest(r);
    setView('restaurant');
    window.scrollTo({ top: 0, behavior: 'smooth' });
    try {
      const res = await api.menu(r.id);
      setMenuDishes(res.dishes);
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Failed to load menu');
    }
  };

  const handleSelectCuisine = (cuisine: string) => {
    setCuisineFilter(cuisine);
    setView('restaurants');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleAddToCart = async (dishId: string, qty = 1) => {
    // Prevent duplicate rapid clicks for the same dish while keeping other actions snappy
    if (addingDishIdsRef.current.has(dishId)) return;
    addingDishIdsRef.current.add(dishId);

    const prevCart = cart;
    const mutationSeq = ++cartReqSeqRef.current;
    // Safe optimistic badge/quantity bump only if item is already in the active cart
    if (cart && cart.items.some((i) => i.dish_id === dishId)) {
      const nextItems = cart.items.map((i) =>
        i.dish_id === dishId
          ? { ...i, quantity: i.quantity + qty, line_total: (i.quantity + qty) * i.unit_price }
          : i
      );
      const nextSubtotal = nextItems.reduce((sum, i) => sum + i.line_total, 0);
      const nextTax = Math.round(nextSubtotal * 0.05);
      const nextTotal = nextSubtotal + cart.delivery_fee + nextTax;
      setCart({
        ...cart,
        items: nextItems,
        item_count: nextItems.reduce((sum, i) => sum + i.quantity, 0),
        subtotal: nextSubtotal,
        tax: nextTax,
        total_amount: nextTotal,
        within_user_budget: !cart.user_budget || nextTotal <= cart.user_budget,
      });
    }

    try {
      const updated = await api.addToCart(dishId, qty);
      if (cartReqSeqRef.current === mutationSeq) {
        setCart(updated);
        setCartError(null);
      }
      setPreview(null);
      showToast('ok', `Added ${dishId} to your basket`);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Blocked by guardrail';
      if (cartReqSeqRef.current === mutationSeq) {
        setCart(prevCart);
      }
      showToast('err', message);
      // Re-sync with authoritative server cart on restaurant conflict so hidden/stale
      // items become immediately visible for the user to review or clear.
      if (message.includes('DIFFERENT_RESTAURANT')) {
        refreshCart({ silent: true });
      }
    } finally {
      addingDishIdsRef.current.delete(dishId);
    }
  };

  const handleUpdateQty = async (dishId: string, qty: number) => {
    const prevCart = cart;
    const mutationSeq = ++cartReqSeqRef.current;
    if (cart) {
      const nextItems =
        qty <= 0
          ? cart.items.filter((i) => i.dish_id !== dishId)
          : cart.items.map((i) =>
              i.dish_id === dishId
                ? { ...i, quantity: qty, line_total: qty * i.unit_price }
                : i
            );
      if (nextItems.length === 0) {
        setCart(makeEmptyCart(cart));
      } else {
        const nextSubtotal = nextItems.reduce((sum, i) => sum + i.line_total, 0);
        const nextTax = Math.round(nextSubtotal * 0.05);
        const nextTotal = nextSubtotal + cart.delivery_fee + nextTax;
        setCart({
          ...cart,
          items: nextItems,
          item_count: nextItems.reduce((sum, i) => sum + i.quantity, 0),
          subtotal: nextSubtotal,
          tax: nextTax,
          total_amount: nextTotal,
          requires_high_value_confirm: nextTotal > cart.high_value_threshold,
          within_user_budget: !cart.user_budget || nextTotal <= cart.user_budget,
        });
      }
      setPreview(null);
    }

    try {
      const updated = await api.updateCartItem(dishId, qty);
      if (cartReqSeqRef.current === mutationSeq) {
        setCart(updated);
        setCartError(null);
      }
    } catch (err) {
      if (cartReqSeqRef.current === mutationSeq) {
        setCart(prevCart);
      }
      showToast('err', err instanceof Error ? err.message : 'Failed to update cart');
      refreshCart({ silent: true });
    }
  };

  const handleClearCart = async () => {
    const prevCart = cart;
    const mutationSeq = ++cartReqSeqRef.current;
    if (cart) {
      setCart(makeEmptyCart(cart));
    }
    setPreview(null);
    try {
      const updated = await api.clearCart();
      if (cartReqSeqRef.current === mutationSeq) {
        setCart(updated);
        setCartError(null);
      }
      showToast('ok', 'Basket cleared');
    } catch (err) {
      if (cartReqSeqRef.current === mutationSeq) {
        setCart(prevCart);
      }
      showToast('err', err instanceof Error ? err.message : 'Failed to clear basket');
      refreshCart({ silent: true });
    }
  };

  const handlePreviewOrder = async () => {
    if (previewingOrderRef.current) return;
    previewingOrderRef.current = true;
    setBusy(true);
    try {
      const p = await api.previewOrder();
      setPreview(p);
      showToast('ok', `Confirmation ID ${p.confirmation_id} issued`);
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Preview failed');
    } finally {
      previewingOrderRef.current = false;
      setBusy(false);
    }
  };

  const handlePlaceOrder = async (confId: string, hvConfirmed: boolean) => {
    if (placingOrderRef.current) return;
    placingOrderRef.current = true;
    setBusy(true);
    try {
      const order = await api.placeOrder(confId, hvConfirmed);
      const placedOrders =
        order.restaurant_orders && order.restaurant_orders.length > 0
          ? order.restaurant_orders
          : [order];
      setOrders((prev) => {
        const byId = new Map(prev.map((o) => [o.id, o]));
        for (const o of placedOrders) byId.set(o.id, o);
        const freshIds = new Set(placedOrders.map((o) => o.id));
        const rest = prev.filter((o) => !freshIds.has(o.id)).map((o) => byId.get(o.id)!);
        return [...placedOrders, ...rest];
      });
      setPreview(null);
      setPendingConfId(null);
      setAwaitingHV(false);
      // Clear local cart state immediately (place_order atomically empties the cart — saves 1 HTTP call!)
      ++cartReqSeqRef.current;
      setCartError(null);
      setCart((prev) => (prev ? makeEmptyCart(prev) : prev));
      showToast(
        'ok',
        placedOrders.length > 1
          ? `Checkout ${order.checkout_id || order.id} placed (${placedOrders.length} restaurant orders)!`
          : `Order ${order.id} placed!`
      );
      setAutoReceipt(buildReceiptFromOrders(placedOrders, order.checkout_id));
      setView('orders');
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Order rejected');
    } finally {
      placingOrderRef.current = false;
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

  const sendChat = async (
    textOverride?: string,
    confirmOpts?: { confirmation_id: string; high_value_confirmed: boolean }
  ) => {
    const text = (textOverride ?? chatInput).trim();
    if (!text) return;
    chatAbortRef.current?.abort();
    const controller = new AbortController();
    chatAbortRef.current = controller;
    setChatInput('');
    const assistantMsgId = `a-${Date.now()}`;
    setActiveAssistantId(assistantMsgId);
    setLiveThoughtSteps(['Understanding your request']);
    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: 'user', content: text, tool_trace: [] },
      { id: assistantMsgId, role: 'assistant', content: '', tool_trace: [] },
    ]);
    setActiveTrace([]);
    setStreamingStatus('Thinking…');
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
            const stepLabel = String(evt.label || `Running ${evt.tool}…`);
            setStreamingStatus(stepLabel);
            setLiveThoughtSteps((prev) => (prev[prev.length - 1] === stepLabel ? prev : [...prev, stepLabel]));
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
            if (entry.summary) {
              setLiveThoughtSteps((prev) => [...prev.slice(0, -1), entry.summary]);
            }
            setStreamingStatus('Drafting reply…');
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
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, content: `**Error:** ${msg}` } : m
              )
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
            if (meta?.confirmation_preview) setPreview(meta.confirmation_preview);
            if (meta?.order) {
              const placed =
                meta.order.restaurant_orders && meta.order.restaurant_orders.length > 0
                  ? meta.order.restaurant_orders
                  : [meta.order];
              setOrders((prev) => {
                const byId = new Map(prev.map((o) => [o.id, o]));
                for (const o of placed) byId.set(o.id, o);
                const freshIds = new Set(placed.map((o) => o.id));
                const rest = prev.filter((o) => !freshIds.has(o.id)).map((o) => byId.get(o.id)!);
                return [...placed, ...rest];
              });
              setAutoReceipt(buildReceiptFromOrders(placed, meta.order.checkout_id));
            }
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      content: res.reply,
                      tool_trace: res.tool_trace || liveTrace,
                      metadata: meta,
                    }
                  : m
              )
            );
            setStreamingStatus(null);
            voice.speak(res.reply);
          }
        },
        controller.signal
      );
      refreshCart({ silent: true });
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId ? { ...m, content: m.content || '_Stopped by user._' } : m
          )
        );
        setStreamingStatus(null);
        return;
      }
      const msg = err instanceof Error ? err.message : 'Agent error';
      showToast('err', msg);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId ? { ...m, content: m.content || `**Error:** ${msg}` } : m
        )
      );
      setStreamingStatus(null);
    } finally {
      if (chatAbortRef.current === controller) chatAbortRef.current = null;
      setActiveAssistantId((prev) => (prev === assistantMsgId ? null : prev));
      setBusy(false);
    }
  };

  const handleTalkToGenie = (prompt?: string) => {
    setView('chat');
    window.scrollTo({ top: 0, behavior: 'smooth' });
    if (prompt) {
      window.setTimeout(() => sendChat(prompt), 120);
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

  const [justSignedOut, setJustSignedOut] = useState(false);
  const logout = () => {
    ++cartReqSeqRef.current;
    setToken(null);
    setUser(null);
    setJustSignedOut(true);
    setCart(null);
    setCartLoading(false);
    setCartError(null);
    setPreview(null);
    setOrders([]);
    setAutoReceipt(null);
    setSelectedRest(null);
    setMenuDishes([]);
    setConversationId(null);
    setPendingConfId(null);
    setAwaitingHV(false);
    setActiveTrace([]);
    setSseConnected(false);
    setMessages([
      {
        id: 'welcome',
        role: 'assistant',
        content:
          'Hello! I am **Twiggy Genie**, connected to the authenticated **MCP server** with 8 commerce tools. Tell me what you feel like eating — I honour your diet, allergens, and budget, and always ask for approval before placing an order.',
        tool_trace: [],
      },
    ]);
  };

  const activeOrderCount = useMemo(
    () => orders.filter((o) => !['DELIVERED', 'CANCELLED'].includes(o.status)).length,
    [orders]
  );

  if (booting) {
    return (
      <div className="min-h-screen bg-[#F7F9F4] flex flex-col items-center justify-center gap-3 text-[#355C36]">
        <BrandLogo size={46} />
        <p className="font-display text-sm text-[#858B80]">Preparing Twiggy Genie…</p>
      </div>
    );
  }

  if (!user && groupInviteToken) {
    return (
      <div className="relative min-h-screen bg-[#F7F9F4] text-[#30362F] flex flex-col">
        <div className="fixed inset-0 z-0 pointer-events-none" aria-hidden="true">
          <FluxLines
            colors={['#75B64A', '#355C36', '#A7CE8B']}
            lightMode
            transparent
            opacity={0.18}
            speed={0.35}
            scale={1.8}
            turbulence={0.85}
            fluidity={0.18}
            rimWidth={0.22}
            lineWidth={0.9}
            glow={1.4}
            flowDirection="down"
            mouseInteraction
            clickSwirl
          />
        </div>
        <header className="sticky top-0 z-40 bg-white/95 backdrop-blur-md border-b border-[#DCEFD0]">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <BrandLogo size={34} />
              <div>
                <div className="font-display font-semibold text-sm text-[#30362F]">Twiggy Genie</div>
                <div className="text-[11px] text-[#75B64A]">Shared Group Order</div>
              </div>
            </div>
            <button
              onClick={() => {
                setGroupInviteToken(null);
                window.history.replaceState({}, '', '/');
              }}
              className="px-4 py-2 rounded-full bg-[#E9F2E3] text-[#355C36] text-xs font-medium"
            >
              Sign in to full app
            </button>
          </div>
        </header>
        {toast && (
          <div
            className={`fixed bottom-5 right-5 z-50 px-4 py-3 rounded-2xl border shadow-lift text-xs font-medium flex items-center gap-2.5 max-w-sm ${
              toast.kind === 'ok'
                ? 'bg-white border-[#C9E1BA] text-[#355C36]'
                : 'bg-[#FDF1EE] border-[#ECC3B9] text-[#A44636]'
            }`}
          >
            <span>{toast.msg}</span>
          </div>
        )}
        <main className="relative z-10 flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <GroupOrderPage
            user={null}
            activeInviteToken={groupInviteToken}
            onSelectGroupToken={(t) => {
              setGroupInviteToken(t);
              if (!t) window.history.replaceState({}, '', '/');
            }}
            onToast={showToast}
          />
        </main>
      </div>
    );
  }

  if (!user) {
    return (
      <AuthModal
        signedOut={justSignedOut}
        onAuthenticated={(u) => {
          setJustSignedOut(false);
          setUser(u);
        }}
      />
    );
  }

  const primaryLinks: { id: 'home' | 'restaurants' | 'explore' | 'about' | 'blog' | 'faq'; label: string }[] = [
    { id: 'home', label: 'Home' },
    { id: 'restaurants', label: 'Restaurants' },
    { id: 'explore', label: 'Explore Food' },
    { id: 'about', label: 'About Us' },
    { id: 'blog', label: 'Blog' },
    { id: 'faq', label: 'FAQ' },
  ];

  return (
    <div className="relative min-h-screen bg-[#F7F9F4] text-[#30362F] flex flex-col">
      <div className="fixed inset-0 z-0 pointer-events-none" aria-hidden="true">
        <FluxLines
          colors={['#75B64A', '#355C36', '#A7CE8B']}
          lightMode
          transparent
          opacity={0.18}
          speed={0.35}
          scale={1.8}
          turbulence={0.85}
          fluidity={0.18}
          rimWidth={0.22}
          lineWidth={0.9}
          glow={1.4}
          flowDirection="down"
          mouseInteraction
          clickSwirl
        />
      </div>
      {/* Sticky Clean Ecommerce Navigation */}
      <header className="sticky top-0 z-40 bg-white/95 backdrop-blur-md border-b border-[#DCEFD0]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-20 flex items-center justify-between gap-4">
          {/* Left: Brand */}
          <button
            onClick={() => navigate('home')}
            className="flex items-center gap-2.5 text-left shrink-0"
          >
            <BrandLogo size={36} />
            <div>
              <div className="font-display font-semibold text-[#30362F] text-[15px] sm:text-[17px] leading-tight">
                Twiggy Genie
              </div>
              <div className="hidden sm:block text-[11px] text-[#75B64A] font-medium">
                Good Food, Made Personal
              </div>
            </div>
          </button>

          {/* Middle: Desktop PillNav */}
          <div className="hidden lg:flex flex-1 justify-center min-w-0">
            <PillNav
              items={primaryLinks.map((link) => ({
                label: link.label,
                href: `#${link.id}`,
                ariaLabel: link.label,
              }))}
              activeHref={
                view === 'restaurants' || view === 'restaurant'
                  ? '#restaurants'
                  : view === 'home'
                  ? '#home'
                  : undefined
              }
              onItemClick={(item, _idx, e) => {
                e.preventDefault();
                const id = (item.href || '').replace('#', '') as typeof primaryLinks[number]['id'];
                if (id) navigate(id);
              }}
              theme="light"
              layout="joined"
              itemStyle="pill"
              hoverEffect="fill"
              indicator="dot"
              surface="glass"
              size="sm"
              highlightColor="#355C36"
              highlightTextColor="#FFFFFF"
              barColor="rgba(233, 242, 227, 0.78)"
              textColor="#355C36"
              collapse="never"
              ariaLabel="Primary navigation"
            />
          </div>

          {/* Right: Actions */}
          <div className="flex items-center gap-1.5 sm:gap-2">
            {/* Quick Search */}
            <button
              onClick={() => {
                setHeaderSearchOpen((v) => !v);
              }}
              aria-label="Search restaurants"
              className="w-10 h-10 rounded-full hover:bg-[#E9F2E3] text-[#30362F] hover:text-[#355C36] flex items-center justify-center transition"
            >
              <Search className="w-[18px] h-[18px]" />
            </button>

            {/* Group Orders Pill */}
            <div className="hidden md:inline-flex shrink-0">
              <StarBorder
                onClick={() => navigate('groups')}
                aria-label="Group orders"
                color={view === 'groups' ? '#FFFFFF' : '#18181b'}
                trailColor={view === 'groups' ? '#DCEFD0' : '#18181b'}
                backgroundColor={view === 'groups' ? '#355C36' : '#F7F9F4'}
                textColor={view === 'groups' ? '#FFFFFF' : '#355C36'}
                borderColor={view === 'groups' ? 'rgba(220, 239, 208, 0.25)' : 'rgba(24, 24, 27, 0.12)'}
                duration={4}
                direction="clockwise"
                stars={1}
                trailLength={0.3}
                thickness={1}
                radius={999}
                glow={0.6}
                hover="lap"
                sparkle={false}
                clickPulse
                theme={view === 'groups' ? 'dark' : 'light'}
                className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium"
              >
                <Users className={`w-3.5 h-3.5 ${view === 'groups' ? 'text-[#DCEFD0]' : 'text-[#75B64A]'}`} />
                <span>Group</span>
              </StarBorder>
            </div>

            {/* Talk to Genie Pill */}
            <div className="hidden sm:inline-flex shrink-0">
              <StarBorder
                onClick={() => navigate('chat')}
                theme={view === 'chat' ? 'dark' : 'light'}
                backgroundColor={view === 'chat' ? '#355C36' : '#E9F2E3'}
                textColor={view === 'chat' ? '#FFFFFF' : '#355C36'}
                borderColor={view === 'chat' ? 'rgba(220, 239, 208, 0.28)' : 'rgba(117, 182, 74, 0.35)'}
                color={view === 'chat' ? '#DCEFD0' : '#355C36'}
                trailColor="#75B64A"
                duration={4.5}
                direction="clockwise"
                stars={2}
                trailLength={0.28}
                thickness={1.5}
                radius={999}
                glow={view === 'chat' ? 0.85 : 0.65}
                hover="brighten"
                sparkle
                clickPulse
                className="items-center gap-1.5 px-3.5 py-2 text-xs font-medium"
              >
                <Sparkles className={`w-3.5 h-3.5 ${view === 'chat' ? 'text-[#DCEFD0]' : 'text-[#75B64A]'}`} />
                <span>Genie AI</span>
              </StarBorder>
            </div>

            {/* Orders */}
            <button
              onClick={() => navigate('orders')}
              aria-label="Orders"
              className={`relative w-10 h-10 rounded-full flex items-center justify-center transition ${
                view === 'orders'
                  ? 'bg-[#E9F2E3] text-[#355C36]'
                  : 'hover:bg-[#E9F2E3] text-[#30362F] hover:text-[#355C36]'
              }`}
            >
              <Package className="w-[18px] h-[18px]" />
              {activeOrderCount > 0 && (
                <span className="absolute top-1 right-1 w-4 h-4 rounded-full bg-[#355C36] text-white text-[10px] font-bold flex items-center justify-center">
                  {activeOrderCount}
                </span>
              )}
            </button>

            {/* Cart */}
            <button
              onClick={() => navigate('cart')}
              aria-label="Shopping basket"
              className={`relative w-10 h-10 rounded-full flex items-center justify-center transition ${
                view === 'cart'
                  ? 'bg-[#E9F2E3] text-[#355C36]'
                  : 'hover:bg-[#E9F2E3] text-[#30362F] hover:text-[#355C36]'
              }`}
            >
              <ShoppingBag className="w-[18px] h-[18px]" />
              {cart?.item_count ? (
                <span className="absolute top-1 right-1 min-w-[16px] h-4 px-1 rounded-full bg-[#75B64A] text-white text-[10px] font-bold flex items-center justify-center">
                  {cart.item_count}
                </span>
              ) : null}
            </button>

            {/* Profile */}
            <button
              onClick={() => navigate('profile')}
              aria-label="Account and safety profile"
              className={`hidden sm:inline-flex items-center gap-2 pl-2 pr-3 py-1.5 rounded-full border text-xs font-medium transition ${
                view === 'profile'
                  ? 'bg-[#E9F2E3] border-[#75B64A] text-[#355C36]'
                  : 'bg-[#F7F9F4] border-[#E9EDE5] text-[#30362F] hover:border-[#75B64A]'
              }`}
            >
              <span className="w-6 h-6 rounded-full bg-[#355C36] text-[#DCEFD0] flex items-center justify-center">
                <UserIcon className="w-3.5 h-3.5" />
              </span>
              <span className="hidden xl:inline max-w-[90px] truncate">{user.full_name.split(' ')[0]}</span>
            </button>

            <button
              onClick={logout}
              title="Sign out"
              aria-label="Sign out"
              className="hidden sm:flex w-9 h-9 rounded-full hover:bg-[#FDF1EE] text-[#858B80] hover:text-[#A44636] items-center justify-center transition"
            >
              <LogOut className="w-4 h-4" />
            </button>

            {/* Mobile Drawer Toggle */}
            <button
              onClick={() => setMobileMenuOpen((v) => !v)}
              aria-label="Toggle menu"
              className="lg:hidden w-10 h-10 rounded-full hover:bg-[#E9F2E3] text-[#30362F] flex items-center justify-center"
            >
              {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>
          </div>
        </div>

        {/* Expandable Search Bar */}
        {headerSearchOpen && (
          <div className="border-t border-[#E9EDE5] bg-[#F7F9F4] px-4 py-3">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setView('restaurants');
                setHeaderSearchOpen(false);
              }}
              className="max-w-2xl mx-auto relative flex items-center gap-2"
            >
              <Search className="w-4 h-4 text-[#858B80] absolute left-4" />
              <input
                autoFocus
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search restaurants, dosa, biryani, paneer…"
                className="flex-1 pl-11 pr-4 py-2.5 rounded-full bg-white border border-[#E9EDE5] text-sm text-[#30362F] focus:border-[#75B64A] focus:ring-2 focus:ring-[#DCEFD0] outline-none"
              />
              <button
                type="submit"
                className="px-5 py-2.5 rounded-full bg-[#355C36] text-white text-xs font-medium shrink-0"
              >
                Search
              </button>
            </form>
          </div>
        )}

        {/* Mobile Menu Drawer */}
        {mobileMenuOpen && (
          <div className="lg:hidden border-t border-[#E9EDE5] bg-white px-4 py-4 space-y-2 shadow-soft">
            <div className="grid grid-cols-2 gap-1.5 pb-3 border-b border-[#E9EDE5]">
              {primaryLinks.map((l) => (
                <button
                  key={`m-${l.id}`}
                  onClick={() => navigate(l.id)}
                  className="text-left px-3 py-2.5 rounded-xl text-sm font-medium text-[#30362F] hover:bg-[#E9F2E3] hover:text-[#355C36] transition"
                >
                  {l.label}
                </button>
              ))}
            </div>
            <div className="grid grid-cols-2 gap-1.5 pt-1">
              <StarBorder
                onClick={() => navigate('chat')}
                theme="light"
                backgroundColor="#E9F2E3"
                textColor="#355C36"
                borderColor="rgba(117, 182, 74, 0.35)"
                color="#355C36"
                trailColor="#75B64A"
                duration={4.5}
                stars={2}
                trailLength={0.28}
                thickness={1.5}
                radius={12}
                glow={0.6}
                hover="brighten"
                sparkle
                clickPulse
                className="flex items-center justify-start gap-2 px-3 py-2.5 text-sm font-medium w-full"
              >
                <Sparkles className="w-4 h-4 text-[#75B64A]" /> Genie AI
              </StarBorder>
              <button
                onClick={() => navigate('cart')}
                className="flex items-center gap-2 px-3 py-2.5 rounded-xl text-sm font-medium bg-[#F7F9F4] text-[#30362F]"
              >
                <ShoppingBag className="w-4 h-4 text-[#75B64A]" /> Basket ({cart?.item_count ?? 0})
              </button>
              <button
                onClick={() => navigate('orders')}
                className="flex items-center gap-2 px-3 py-2.5 rounded-xl text-sm font-medium bg-[#F7F9F4] text-[#30362F]"
              >
                <Package className="w-4 h-4 text-[#75B64A]" /> Orders
              </button>
              <StarBorder
                onClick={() => navigate('groups')}
                color="#18181b"
                trailColor="#18181b"
                backgroundColor="#F7F9F4"
                textColor="#30362F"
                borderColor="rgba(24, 24, 27, 0.12)"
                duration={4}
                direction="clockwise"
                stars={1}
                trailLength={0.3}
                thickness={1}
                radius={12}
                glow={0.6}
                hover="lap"
                sparkle={false}
                clickPulse
                theme="light"
                className="flex items-center justify-start gap-2 px-3 py-2.5 text-sm font-medium w-full"
              >
                <Users className="w-4 h-4 text-[#75B64A]" /> Group Order
              </StarBorder>
              <button
                onClick={() => navigate('profile')}
                className="flex items-center gap-2 px-3 py-2.5 rounded-xl text-sm font-medium bg-[#F7F9F4] text-[#30362F]"
              >
                <UserIcon className="w-4 h-4 text-[#75B64A]" /> Safety Profile
              </button>
              <button
                onClick={() => navigate('eval')}
                className="flex items-center gap-2 px-3 py-2.5 rounded-xl text-sm font-medium bg-[#F7F9F4] text-[#30362F]"
              >
                <ShieldCheck className="w-4 h-4 text-[#75B64A]" /> Evaluation
              </button>
              <button
                onClick={logout}
                className="flex items-center gap-2 px-3 py-2.5 rounded-xl text-sm font-medium bg-[#FDF1EE] text-[#A44636]"
              >
                <LogOut className="w-4 h-4" /> Sign Out
              </button>
            </div>
          </div>
        )}
      </header>

      {/* Toast */}
      {toast && (
        <div
          className={`fixed bottom-5 right-5 z-50 px-4 py-3 rounded-2xl border shadow-lift text-xs font-medium flex items-center gap-2.5 max-w-sm ${
            toast.kind === 'ok'
              ? 'bg-white border-[#C9E1BA] text-[#355C36]'
              : 'bg-[#FDF1EE] border-[#ECC3B9] text-[#A44636]'
          }`}
        >
          {toast.kind === 'ok' ? (
            <CheckCircle2 className="w-4 h-4 text-[#75B64A] shrink-0" />
          ) : (
            <AlertTriangle className="w-4 h-4 shrink-0" />
          )}
          <span>{toast.msg}</span>
        </div>
      )}

      {/* Main Content */}
      <main className="relative z-10 flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 pt-8 sm:pt-10 pb-6">
        {view === 'home' && (
          <HomePage
            user={user}
            stats={stats}
            featuredRestaurants={featuredRestaurants}
            popularDishes={popularDishes}
            evalSummary={evalSummary}
            busy={busy}
            onSelectCategory={handleSelectCuisine}
            onOpenRestaurant={openMenu}
            onAddToCart={(dishId) => handleAddToCart(dishId, 1)}
            onExploreRestaurants={() => navigate('restaurants')}
            onDiscoverFood={() => navigate('explore')}
            onTalkToGenie={handleTalkToGenie}
            onOpenView={(v) => navigate(v)}
          />
        )}

        {view === 'restaurants' && (
          <RestaurantsPage
            cities={CITIES}
            cuisines={stats?.cuisines || []}
            cityFilter={cityFilter}
            cuisineFilter={cuisineFilter}
            dietFilter={dietFilter}
            searchQuery={searchQuery}
            onlyOpen={onlyOpen}
            restaurants={restaurants}
            loading={loadingRestaurants}
            onChangeCity={setCityFilter}
            onChangeCuisine={setCuisineFilter}
            onChangeDiet={setDietFilter}
            onChangeSearch={setSearchQuery}
            onChangeOnlyOpen={setOnlyOpen}
            onOpenRestaurant={openMenu}
            onGoHome={() => navigate('home')}
          />
        )}

        {view === 'restaurant' && selectedRest && (
          <RestaurantDetailPage
            restaurant={selectedRest}
            dishes={menuDishes}
            busy={busy}
            onBack={() => navigate('restaurants')}
            onGoHome={() => navigate('home')}
            onAddToCart={(dishId) => handleAddToCart(dishId, 1)}
          />
        )}

        {view === 'chat' && (
          <div className="space-y-6">
            <div className="rounded-4xl bg-[#DCEFD0] px-6 sm:px-10 py-7 sm:py-8 relative overflow-hidden">
              <LeafAccent className="w-40 h-40 absolute -right-6 -top-8 opacity-75" />
              <div className="relative z-10 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-xs text-[#355C36]/80 font-medium mb-1.5">
                    Home &nbsp;/&nbsp; Twiggy Genie AI
                  </div>
                  <h1 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">
                    Your Personal <span className="font-medium text-[#355C36]">Food Assistant</span>
                  </h1>
                </div>
                <span className="inline-flex items-center gap-1.5 text-xs px-3.5 py-1.5 rounded-full bg-white text-[#355C36] font-medium border border-[#C9E1BA]">
                  <ShieldCheck className="w-3.5 h-3.5 text-[#75B64A]" /> Confirmation Required
                </span>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:h-[680px]">
              {/* Chat Panel */}
              <div className="lg:col-span-7 bg-white border border-[#E9EDE5] rounded-3xl shadow-card flex flex-col min-h-[520px]">
                <div className="px-5 py-4 border-b border-[#E9EDE5] rounded-t-3xl bg-white flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-[#355C36] text-[#DCEFD0] flex items-center justify-center">
                      <Sparkles className="w-4 h-4" />
                    </div>
                    <div>
                      <h2 className="font-display text-sm font-semibold text-[#30362F]">Genie AI Chat</h2>
                      <p className="text-[11px] text-[#858B80]">
                        Diet: {user.profile?.diet} • City: {user.profile?.preferred_city}
                      </p>
                    </div>
                  </div>
                  <span className="text-[11px] px-2.5 py-1 rounded-full bg-[#E9F2E3] text-[#355C36] font-medium">
                    Streamable HTTP /mcp
                  </span>
                </div>

                <div className="flex-1 overflow-y-auto p-5 space-y-4 bg-[#F7F9F4]/55">
                  {messages.map((m) => (
                    <div
                      key={m.id}
                      className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
                    >
                      <div
                        className={`max-w-[88%] rounded-2xl px-4 py-3 text-xs sm:text-[13px] leading-relaxed whitespace-pre-line shadow-sm ${
                          m.role === 'user'
                            ? 'bg-[#355C36] text-white rounded-br-sm'
                            : 'bg-white border border-[#E9EDE5] text-[#30362F] rounded-bl-sm'
                        }`}
                      >
                        {m.metadata?.prompt_injection_blocked && (
                          <div className="mb-2 inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-[#FBF4DE] border border-[#F4D58B] text-[#6B5016] text-[10px] font-semibold">
                            <ShieldAlert className="w-3 h-3" /> Untrusted prompt injection blocked
                          </div>
                        )}
                        {m.role === 'assistant' && busy && activeAssistantId === m.id && (
                          <div className={m.content ? 'mb-2.5 pb-2 border-b border-[#E9EDE5]' : ''}>
                            <LatticeLoader
                              status="working"
                              label={streamingStatus || 'Thinking'}
                              doneLabel="Done in"
                              errorLabel="Failed after"
                              pattern="orbit"
                              grid={3}
                              shape="round"
                              color="#355C36"
                              doneColor="#75B64A"
                              errorColor="#C25B4A"
                              cellSize={5}
                              gap={2}
                              fontSize={13}
                              step={90}
                              idleOpacity={0.16}
                              showTimer
                            />
                            {liveThoughtSteps.length > 0 && (
                              <div className="mt-2 pl-6 space-y-1 text-[11px] text-[#5B6858]">
                                {liveThoughtSteps.map((st, idx) => (
                                  <div key={`${idx}-${st}`} className="flex items-center gap-1.5">
                                    <span
                                      className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                                        idx < liveThoughtSteps.length - 1 ? 'bg-[#75B64A]' : 'bg-[#355C36] animate-pulse'
                                      }`}
                                    />
                                    <span>{st}</span>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                        {m.role === 'assistant' &&
                          !(busy && activeAssistantId === m.id) &&
                          (m.tool_trace.length > 0 || m.content.startsWith('**Error:**')) && (
                            <div className="mb-2.5 pb-2 border-b border-[#E9EDE5]">
                              <LatticeLoader
                                status={m.content.startsWith('**Error:**') ? 'error' : 'done'}
                                label="Thinking"
                                doneLabel={`Done · ${m.tool_trace.length} tool${m.tool_trace.length === 1 ? '' : 's'} in`}
                                errorLabel="Failed after"
                                pattern="orbit"
                                grid={3}
                                shape="round"
                                color="#5B6858"
                                doneColor="#75B64A"
                                errorColor="#C25B4A"
                                cellSize={5}
                                gap={2}
                                fontSize={12}
                                showTimer={m.tool_trace.length > 0}
                                elapsed={
                                  m.tool_trace.length > 0
                                    ? m.tool_trace.reduce((acc, t) => acc + (Number(t.duration_ms) || 0), 0) / 1000
                                    : undefined
                                }
                              />
                            </div>
                          )}
                        <div>{m.content ? renderMarkdownLite(m.content) : null}</div>

                        {m.metadata?.confirmation_preview &&
                          pendingConfId === m.metadata.confirmation_preview.confirmation_id && (
                            <div className="mt-3 pt-3 border-t border-[#E9EDE5] flex flex-wrap gap-2">
                              <button
                                disabled={busy}
                                onClick={() =>
                                  sendChat(
                                    m.metadata?.requires_high_value_confirm
                                      ? 'double confirm high-value order'
                                      : 'yes, confirm order',
                                    {
                                      confirmation_id:
                                        m.metadata!.confirmation_preview!.confirmation_id,
                                      high_value_confirmed: Boolean(
                                        m.metadata?.requires_high_value_confirm
                                      ),
                                    }
                                  )
                                }
                                className={`px-4 py-2 rounded-full text-xs font-medium text-white transition ${
                                  m.metadata?.requires_high_value_confirm
                                    ? 'bg-[#B8891F] hover:bg-[#9C7317]'
                                    : 'bg-[#75B64A] hover:bg-[#5E9A38]'
                                }`}
                              >
                                {m.metadata?.requires_high_value_confirm
                                  ? `Double-Confirm (> ₹2,000) — ₹${m.metadata.confirmation_preview.total_amount}`
                                  : `Approve & Place Order (₹${m.metadata.confirmation_preview.total_amount})`}
                              </button>
                              <button
                                onClick={() => navigate('cart')}
                                className="px-4 py-2 rounded-full text-xs bg-[#E9F2E3] hover:bg-[#DCEFD0] text-[#355C36] font-medium"
                              >
                                Inspect in Basket
                              </button>
                            </div>
                          )}
                      </div>
                    </div>
                  ))}
                  <div ref={chatEndRef} />
                </div>

                {/* Quick Prompts */}
                <div className="px-4 py-2.5 border-t border-[#E9EDE5] bg-white flex gap-2 overflow-x-auto no-scrollbar">
                  {QUICK_PROMPTS.map((q) => (
                    <button
                      key={q}
                      onClick={() => sendChat(q)}
                      disabled={busy}
                      className="shrink-0 text-[11px] px-3 py-1.5 rounded-full bg-[#F7F9F4] hover:bg-[#DCEFD0] border border-[#E9EDE5] text-[#355C36] transition"
                    >
                      {q.length > 36 ? q.slice(0, 36) + '…' : q}
                    </button>
                  ))}
                </div>

                {/* Voice language dropdown bar (below recommended prompts, opens cleanly downward) */}
                <div className="relative z-20 px-4 py-2 border-t border-[#E9EDE5] bg-[#F7F9F4]/60 flex items-center justify-between gap-2">
                  <div ref={langMenuRef} className="relative flex items-center gap-2">
                    <span className="inline-flex items-center gap-1.5 text-[11px] text-[#858B80]">
                      <Globe className="w-3.5 h-3.5 text-[#75B64A]" />
                      Voice language
                    </span>
                    <button
                      type="button"
                      disabled={voice.listening || voice.transcribing}
                      onClick={() => setLangMenuOpen((open) => !open)}
                      aria-haspopup="listbox"
                      aria-expanded={langMenuOpen}
                      aria-label="Select voice language"
                      className={`h-8 pl-3 pr-2.5 rounded-full border text-[11px] font-semibold inline-flex items-center gap-1.5 transition disabled:opacity-50 ${
                        langMenuOpen
                          ? 'bg-white border-[#75B64A] text-[#355C36] ring-2 ring-[#DCEFD0]'
                          : 'bg-white hover:bg-[#E9F2E3] border-[#DCEFD0] text-[#355C36]'
                      }`}
                    >
                      <span>
                        {voice.locale === 'hi-IN'
                          ? 'Hindi'
                          : voice.locale === 'hinglish'
                            ? 'Hinglish'
                            : 'English'}
                      </span>
                      <ChevronDown
                        className={`w-3.5 h-3.5 text-[#75B64A] transition-transform duration-150 ${
                          langMenuOpen ? 'rotate-180' : ''
                        }`}
                      />
                    </button>
                    {langMenuOpen && (
                      <div
                        role="listbox"
                        aria-label="Voice language options"
                        className="absolute left-0 top-full mt-2 w-56 rounded-2xl bg-white border border-[#DCEFD0] shadow-lift p-1.5 z-30"
                      >
                        {(
                          [
                            { value: 'en-IN', label: 'English', sub: 'Indian English · en-IN' },
                            { value: 'hinglish', label: 'Hinglish', sub: 'Hindi + English mix' },
                            { value: 'hi-IN', label: 'Hindi', sub: 'हिंदी · Devanagari' },
                          ] as const
                        ).map((opt) => {
                          const active = voice.locale === opt.value;
                          return (
                            <button
                              key={opt.value}
                              type="button"
                              role="option"
                              aria-selected={active}
                              onClick={() => {
                                voice.setLocale(opt.value);
                                setLangMenuOpen(false);
                              }}
                              className={`w-full px-3 py-2 rounded-xl flex items-center justify-between text-left transition ${
                                active
                                  ? 'bg-[#E9F2E3] text-[#355C36]'
                                  : 'hover:bg-[#F7F9F4] text-[#30362F]'
                              }`}
                            >
                              <span className="flex flex-col">
                                <span className="text-xs font-semibold">{opt.label}</span>
                                <span className="text-[10px] text-[#858B80]">{opt.sub}</span>
                              </span>
                              {active && <Check className="w-3.5 h-3.5 text-[#355C36] shrink-0" />}
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                  {voice.ttsEnabled && (
                    <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-[#DCEFD0] text-[#355C36]">
                      Auto-read on
                    </span>
                  )}
                </div>

                {/* Voice recording / transcription status & errors (always populates existing input — never auto-places!) */}
                {(voice.listening || voice.transcribing || voice.fallbackNotice || voice.voiceError || voice.ttsError) && (
                  <div className="px-4 py-2.5 border-t border-[#DCEFD0] bg-[#E9F2E3]/70 space-y-1.5 text-xs">
                    {voice.listening && (
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[#355C36] font-medium">
                        <span className="inline-flex items-center gap-2">
                          <span className="w-2.5 h-2.5 rounded-full bg-[#A44636] animate-pulse" />
                          {voice.activeMode === 'fallback' ? 'Recording' : 'Listening'} (
                          {voice.locale === 'hi-IN'
                            ? 'Hindi'
                            : voice.locale === 'hinglish'
                              ? 'Hinglish'
                              : 'English'}
                          ) · {`${Math.floor(voice.recordingSeconds / 60)}:${String(voice.recordingSeconds % 60).padStart(2, '0')}`}
                        </span>
                        <span className="inline-flex items-center gap-3">
                          <button
                            type="button"
                            onClick={voice.stopListening}
                            className="px-2.5 py-0.5 rounded-full bg-[#355C36] text-white text-[11px] hover:bg-[#75B64A] transition"
                          >
                            {voice.activeMode === 'fallback' ? 'Stop & Transcribe' : 'Stop'}
                          </button>
                          <button
                            type="button"
                            onClick={voice.cancelListening}
                            className="underline text-[#858B80] hover:text-[#30362F] text-[11px]"
                          >
                            Cancel
                          </button>
                        </span>
                      </div>
                    )}
                    {voice.listening && voice.activeMode === 'fallback' && !voice.fallbackNotice && (
                      <div className="text-[11px] text-[#5B6858]">
                        Using server transcription. Audio isn&apos;t stored.
                      </div>
                    )}
                    {voice.fallbackNotice && (
                      <div className="text-[11px] text-[#5B6858]">
                        {voice.fallbackNotice}
                      </div>
                    )}
                    {voice.transcribing && (
                      <div className="flex items-center justify-between text-[#355C36] font-medium">
                        <span className="inline-flex items-center gap-2">
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          Transcribing your voice message…
                        </span>
                        <button
                          type="button"
                          onClick={voice.cancelListening}
                          className="underline text-[#858B80] hover:text-[#30362F] text-[11px]"
                        >
                          Cancel
                        </button>
                      </div>
                    )}
                    {voice.voiceError && (
                      <div className="flex items-start justify-between gap-2 text-[#A44636]">
                        <span>{voice.voiceError}</span>
                        <button
                          type="button"
                          onClick={voice.clearError}
                          aria-label="Dismiss voice error"
                          className="shrink-0 underline text-[11px]"
                        >
                          Dismiss
                        </button>
                      </div>
                    )}
                    {voice.ttsError && (
                      <div className="flex items-start justify-between gap-2 text-[#A44636]">
                        <span>{voice.ttsError}</span>
                        <button
                          type="button"
                          onClick={voice.clearError}
                          aria-label="Dismiss text-to-speech error"
                          className="shrink-0 underline text-[11px]"
                        >
                          Dismiss
                        </button>
                      </div>
                    )}
                  </div>
                )}

                <div
                  className={`p-3 border-t border-[#E9EDE5] bg-white ${
                    awaitingHV ? '' : 'rounded-b-3xl'
                  }`}
                >
                  <ElectricBorder
                    color="#75B64A"
                    glowColor="#A7CE8B"
                    theme="light"
                    speed={0.85}
                    chaos={0.35}
                    spread={0.45}
                    thickness={1.4}
                    strands={3}
                    glow={0.5}
                    intensity={0.75}
                    arcs={0.6}
                    flicker={0.35}
                    borderRadius={20}
                    offset={0}
                    active
                    intro
                    interactive
                    cursorRadius={85}
                  >
                    <PromptBar
                    value={chatInput}
                    onChangeValue={setChatInput}
                    inputRef={chatInputRef}
                    placeholder="Ask Genie in English, Hinglish, or Hindi… (try / or @)"
                    sources={GENIE_SOURCES}
                    commands={GENIE_COMMANDS}
                    busy={busy}
                    background="#F7F9F4"
                    color="#30362F"
                    menuBackground="#FFFFFF"
                    sparkColor="#75B64A"
                    radius={20}
                    maxRows={4}
                    onSend={(text) => {
                      if (voice.listening) voice.stopListening();
                      void sendChat(text);
                    }}
                    onStop={() => {
                      chatAbortRef.current?.abort();
                    }}
                    leftControls={
                      <button
                        type="button"
                        onClick={voice.toggleTts}
                        title={
                          !voice.ttsSupported
                            ? 'Text-to-speech unavailable in this browser'
                            : voice.ttsEnabled
                              ? 'Mute spoken responses'
                              : 'Read Genie responses aloud'
                        }
                        aria-label={voice.ttsEnabled ? 'Mute spoken responses' : 'Enable spoken responses'}
                        className={`w-9 h-9 rounded-full flex items-center justify-center shrink-0 transition border ${
                          voice.ttsEnabled
                            ? 'bg-[#DCEFD0] border-[#75B64A] text-[#355C36]'
                            : 'bg-white border-[#E9EDE5] text-[#858B80] hover:text-[#355C36] hover:bg-[#E9F2E3]'
                        }`}
                      >
                        {voice.ttsEnabled ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4" />}
                      </button>
                    }
                    rightControls={
                      <VoicePill
                        accentColor="#DCEFD0"
                        iconColor="#DCEFD0"
                        background="#355C36"
                        size={38}
                        shape="pill"
                        reach={8}
                        showTime
                        waveform
                        slideToCancel
                        cancelDistance={64}
                        attack={40}
                        release={240}
                        sensitivity={1.1}
                        floor={0.12}
                        openDuration={220}
                        pressScale={0.95}
                        mode="auto"
                        holdAfter={300}
                        reactive={voice.mediaStream ? 'mic' : 'simulated'}
                        externalStream={voice.mediaStream}
                        active={voice.listening}
                        resetSignal={voice.voiceError}
                        disabled={voice.transcribing}
                        ariaLabel={voice.listening ? 'Stop voice recording' : 'Start voice dictation'}
                        title={
                          voice.listening
                            ? 'Tap to stop (or slide left to cancel)'
                            : voice.sttMode === 'native'
                              ? 'Tap to dictate or hold to record'
                              : voice.sttMode === 'fallback'
                                ? 'Tap to record (server transcription) or hold & slide to cancel'
                                : 'Voice input unavailable in this browser'
                        }
                        onStart={() => {
                          void voice.startListening();
                        }}
                        onStop={({ reason }) => {
                          if (
                            reason === 'cancel' ||
                            reason === 'escape' ||
                            reason === 'blur' ||
                            reason === 'mic-denied'
                          ) {
                            voice.cancelListening();
                          } else {
                            voice.stopListening();
                          }
                        }}
                      />
                    }
                  />
                  </ElectricBorder>
                </div>

                {awaitingHV && (
                  <div className="px-5 py-2 bg-[#FBF4DE] border-t border-[#F4D58B] rounded-b-3xl text-[11px] text-[#6B5016]">
                    Awaiting explicit second confirmation for high-value order (&gt; ₹2,000).
                  </div>
                )}
              </div>

              {/* Trace Panel */}
              <div className="lg:col-span-5 h-full min-h-[360px]">
                <ToolTracePanel trace={activeTrace} />
              </div>
            </div>
          </div>
        )}

        {view === 'cart' && (
          <CartAndPreview
            cart={cart}
            loading={cartLoading}
            error={cartError}
            preview={preview}
            busy={busy}
            onRetry={() => refreshCart()}
            onUpdateQty={handleUpdateQty}
            onClearCart={handleClearCart}
            onPreviewOrder={handlePreviewOrder}
            onPlaceOrder={handlePlaceOrder}
            onCancelPreview={() => setPreview(null)}
            onBrowseRestaurants={() => navigate('restaurants')}
          />
        )}

        {view === 'orders' && (
          <OrderTracker
            orders={orders}
            sseConnected={sseConnected}
            busy={busy}
            onCancelOrder={handleCancelOrder}
          />
        )}

        {view === 'groups' && (
          <GroupOrderPage
            user={user}
            activeInviteToken={groupInviteToken}
            onSelectGroupToken={setGroupInviteToken}
            onOrderPlaced={(newOrders) => {
              setOrders((prev) => {
                const seen = new Set(prev.map((o) => o.id));
                return [...newOrders.filter((o) => !seen.has(o.id)), ...prev];
              });
              setGroupInviteToken(null);
              window.history.replaceState({}, '', '/');
              if (newOrders.length > 0) {
                setAutoReceipt(buildReceiptFromOrders(newOrders, newOrders[0]?.checkout_id));
              }
              setView('orders');
              window.scrollTo({ top: 0, behavior: 'smooth' });
            }}
            onToast={showToast}
          />
        )}

        {view === 'eval' && <EvalDashboard summary={evalSummary} />}

        {view === 'profile' && (
          <div className="space-y-6 max-w-3xl mx-auto">
            <div className="rounded-4xl bg-[#DCEFD0] px-6 sm:px-10 py-8 relative overflow-hidden">
              <LeafAccent className="w-40 h-40 absolute -right-6 -top-8 opacity-75" />
              <div className="relative z-10">
                <div className="text-xs text-[#355C36]/80 font-medium mb-1.5">
                  Home &nbsp;/&nbsp; Safety Profile
                </div>
                <h1 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">
                  Your <span className="font-medium text-[#355C36]">Dietary &amp; Safety</span> Profile
                </h1>
                <p className="text-sm text-[#355C36]/85 mt-2">
                  Preferences set here are enforced deterministically on every search, menu, cart, preview, and order.
                </p>
              </div>
            </div>

            <form
              onSubmit={saveProfile}
              className="bg-white border border-[#E9EDE5] rounded-3xl p-6 sm:p-8 shadow-card space-y-6"
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
                <div>
                  <label className="block text-xs font-medium text-[#30362F] mb-1.5">
                    Diet Preference
                  </label>
                  <select
                    value={pDiet}
                    onChange={(e) => setPDiet(e.target.value)}
                    className="w-full px-4 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F] focus:border-[#75B64A] outline-none"
                  >
                    <option value="veg">Vegetarian</option>
                    <option value="jain">Jain</option>
                    <option value="egg">Eggetarian</option>
                    <option value="nonveg">Non-Vegetarian</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#30362F] mb-1.5">
                    Preferred City
                  </label>
                  <select
                    value={pCity}
                    onChange={(e) => setPCity(e.target.value)}
                    className="w-full px-4 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F] focus:border-[#75B64A] outline-none"
                  >
                    {CITIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-[#30362F] mb-1.5">
                  Default Order Budget (₹, optional)
                </label>
                <input
                  type="number"
                  value={pBudget}
                  onChange={(e) => setPBudget(e.target.value)}
                  placeholder="e.g. 500"
                  className="w-full px-4 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F] focus:border-[#75B64A] outline-none"
                />
                <p className="text-[11px] text-[#858B80] mt-1.5">
                  Enforced automatically on checkout including delivery fee and 5% tax.
                </p>
              </div>

              <div>
                <label className="block text-xs font-medium text-[#30362F] mb-2.5">
                  Allergens to Strictly Block
                </label>
                <div className="flex flex-wrap gap-2">
                  {ALLERGENS.map((a) => {
                    const active = pAllergens.includes(a);
                    return (
                      <button
                        type="button"
                        key={a}
                        onClick={() =>
                          setPAllergens((prev) =>
                            active ? prev.filter((x) => x !== a) : [...prev, a]
                          )
                        }
                        className={`px-3.5 py-1.5 rounded-full text-xs border transition capitalize ${
                          active
                            ? 'bg-[#FDF1EE] border-[#E0A99C] text-[#A44636] font-medium'
                            : 'bg-[#F7F9F4] border-[#E9EDE5] text-[#858B80] hover:border-[#75B64A]'
                        }`}
                      >
                        {a.replace('_', ' ')}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="pt-2 flex flex-wrap items-center justify-between gap-3 border-t border-[#E9EDE5]">
                <span className="text-xs text-[#858B80]">
                  Signed in as <strong className="text-[#30362F]">{user.email}</strong>
                </span>
                <button
                  disabled={busy}
                  className="px-7 py-3 rounded-full bg-[#355C36] hover:bg-[#75B64A] text-white text-sm font-medium transition shadow-card"
                >
                  Save Safety Profile
                </button>
              </div>
            </form>
          </div>
        )}
      </main>

      {/* Sticky mobile cart access when cart has items */}
      {cart && cart.item_count > 0 && view !== 'cart' && (
        <div className="lg:hidden sticky bottom-4 px-4 z-30">
          <button
            onClick={() => navigate('cart')}
            className="w-full py-3 px-5 rounded-full bg-[#355C36] text-white shadow-lift flex items-center justify-between text-sm font-medium"
          >
            <span className="inline-flex items-center gap-2">
              <ShoppingBag className="w-4 h-4 text-[#DCEFD0]" />
              {cart.item_count} item{cart.item_count === 1 ? '' : 's'} in basket
            </span>
            <span className="font-semibold">₹{cart.total_amount} →</span>
          </button>
        </div>
      )}

      {/* Spacious Sage-Green Footer */}
      <div className="relative z-10">
        <Footer onNavigate={navigate} onSelectCuisine={handleSelectCuisine} />
      </div>

      {/* Automatic Thermal Receipt Printer after placing an order */}
      {autoReceipt && (
        <div
          className="fixed inset-0 z-50 bg-[#1F271E]/55 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto"
          onClick={() => setAutoReceipt(null)}
        >
          <div
            className="w-full max-w-md my-auto max-h-[92vh] overflow-y-auto px-2 py-4 rounded-3xl"
            onClick={(e) => e.stopPropagation()}
          >
            <ReceiptPrinter data={autoReceipt} onClose={() => setAutoReceipt(null)} />
          </div>
        </div>
      )}
    </div>
  );
}
