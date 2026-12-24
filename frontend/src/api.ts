import { CartState, Dish, EvalSummary, GroupCatalogDish, GroupOrderState, GroupSummaryItem, Order, OrderPreview, Restaurant, ToolTraceEntry, User, UserProfile } from './types';

const TOKEN_KEY = 'twiggy_genie_token';
const GUEST_GROUP_KEY_PREFIX = 'twiggy_group_guest_';

export function getGroupGuestToken(inviteToken: string): string | null {
  try {
    return localStorage.getItem(`${GUEST_GROUP_KEY_PREFIX}${inviteToken}`);
  } catch {
    return null;
  }
}

export function setGroupGuestToken(inviteToken: string, token: string | null): void {
  try {
    const key = `${GUEST_GROUP_KEY_PREFIX}${inviteToken}`;
    if (token) localStorage.setItem(key, token);
    else localStorage.removeItem(key);
  } catch {
    // ignore storage errors
  }
}

/**
 * Optional public backend origin (e.g. "https://api.example.com") for production
 * deployments such as Vercel where Vite's local dev proxy is not present.
 * Leave unset in local development to use relative "/api" paths via vite.config.ts.
 */
export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');

export function apiUrl(path: string): string {
  const normalized = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE_URL}${normalized}`;
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  const res = await fetch(apiUrl(path), { ...options, headers });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === 'string') message = body.detail;
      else if (body.detail?.message) message = `${body.detail.code}: ${body.detail.message}`;
      else if (body.error) message = body.error;
    } catch {
      // ignore json parse errors
    }
    throw new Error(message);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  register: (payload: { email: string; password: string; full_name: string; diet: string; allergens: string[]; city: string; default_budget?: number }) =>
    request<{ access_token: string; user: User }>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  me: () => request<User>('/api/auth/me'),
  updateProfile: (payload: Partial<UserProfile>) =>
    request<UserProfile>('/api/profile', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  stats: () =>
    request<{
      total_restaurants: number;
      open_restaurants: number;
      closed_restaurants: number;
      total_dishes: number;
      jain_dishes: number;
      cities: string[];
      cuisines: string[];
    }>('/api/restaurants/stats'),
  restaurants: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '' && v !== null) qs.set(k, String(v));
    });
    return request<{ count: number; restaurants: Restaurant[] }>(`/api/restaurants?${qs.toString()}`);
  },
  menu: (restaurantId: string) =>
    request<{ restaurant: Restaurant; dishes: Dish[]; user_diet: string; user_allergens: string[] }>(
      `/api/restaurants/${restaurantId}/menu`
    ),
  cart: () => request<CartState>('/api/cart'),
  addToCart: (dish_id: string, quantity = 1) =>
    request<CartState>('/api/cart/items', {
      method: 'POST',
      body: JSON.stringify({ dish_id, quantity }),
    }),
  updateCartItem: (dish_id: string, quantity: number) =>
    request<CartState>(`/api/cart/items/${dish_id}`, {
      method: 'PATCH',
      body: JSON.stringify({ quantity }),
    }),
  clearCart: () => request<CartState>('/api/cart', { method: 'DELETE' }),
  previewOrder: () => request<OrderPreview>('/api/orders/preview', { method: 'POST', body: JSON.stringify({}) }),
  placeOrder: (confirmation_id: string, high_value_confirmed = false) =>
    request<Order>('/api/orders', {
      method: 'POST',
      body: JSON.stringify({ confirmation_id, high_value_confirmed }),
    }),
  orders: () => request<Order[]>('/api/orders'),
  cancelOrder: (orderId: string, reason = 'User requested cancellation') =>
    request<Order>(`/api/orders/${orderId}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
  chat: (payload: { message: string; conversation_id?: string | null; confirmation_id?: string | null; high_value_confirmed?: boolean }) =>
    request<{
      conversation_id: string;
      reply: string;
      tool_trace: ToolTraceEntry[];
      metadata: Record<string, unknown>;
      pending_confirmation_id: string | null;
      awaiting_high_value_confirm: boolean;
    }>('/api/agent/chat', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  voiceStatus: () =>
    request<{
      enabled: boolean;
      provider: string | null;
      max_audio_bytes: number;
      supported_mime_types: string[];
      supported_languages: string[];
      reason: string | null;
    }>('/api/agent/voice/status'),
  transcribeAudio: (payload: { audio_base64: string; mime_type: string; language: 'en-IN' | 'hinglish' | 'hi-IN' }) =>
    request<{
      transcript: string;
      language: string;
      provider: string;
      empty: boolean;
    }>('/api/agent/transcribe', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  chatStream: async (
    payload: { message: string; conversation_id?: string | null; confirmation_id?: string | null; high_value_confirmed?: boolean },
    onEvent: (event: Record<string, unknown>) => void,
    signal?: AbortSignal
  ): Promise<void> => {
    const token = getToken();
    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    if (token) headers['Authorization'] = `Bearer ${token}`;
    const res = await fetch(apiUrl('/api/agent/chat/stream'), {
      method: 'POST',
      headers,
      body: JSON.stringify(payload),
      signal,
    });
    if (!res.ok || !res.body) {
      throw new Error(`Streaming request failed (${res.status})`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop() || '';
      for (const chunk of parts) {
        const line = chunk.split('\n').find((l) => l.startsWith('data: '));
        if (!line) continue;
        try {
          onEvent(JSON.parse(line.slice(6)));
        } catch {
          // ignore malformed keepalive
        }
      }
    }
  },
  evalResults: () => request<EvalSummary>('/api/eval/results'),

  // Group ordering (guest-safe headers strictly scoped to /api/groups/{token}/*)
  createGroup: (payload: { title: string; city?: string; budget_limit?: number | null; expires_in_minutes?: number }) =>
    request<GroupOrderState>('/api/groups', { method: 'POST', body: JSON.stringify(payload) }),
  listGroups: () => request<GroupSummaryItem[]>('/api/groups'),
  getGroup: (inviteToken: string) => {
    const gt = getGroupGuestToken(inviteToken);
    return request<GroupOrderState>(`/api/groups/${encodeURIComponent(inviteToken)}`, {
      headers: gt ? { 'X-Group-Guest-Token': gt } : {},
    });
  },
  joinGroup: (inviteToken: string, payload: { display_name: string; diet?: string; allergens?: string[] }) => {
    const gt = getGroupGuestToken(inviteToken);
    return request<{ guest_token: string | null; group: GroupOrderState }>(
      `/api/groups/${encodeURIComponent(inviteToken)}/join`,
      { method: 'POST', body: JSON.stringify(payload), headers: gt ? { 'X-Group-Guest-Token': gt } : {} }
    );
  },
  leaveGroup: (inviteToken: string) => {
    const gt = getGroupGuestToken(inviteToken);
    return request<GroupOrderState>(`/api/groups/${encodeURIComponent(inviteToken)}/leave`, {
      method: 'POST',
      headers: gt ? { 'X-Group-Guest-Token': gt } : {},
    });
  },
  groupCatalog: (inviteToken: string, query?: string) => {
    const gt = getGroupGuestToken(inviteToken);
    const qs = query ? `?query=${encodeURIComponent(query)}` : '';
    return request<{ city: string; viewer_diet: string; viewer_allergens: string[]; dishes: GroupCatalogDish[] }>(
      `/api/groups/${encodeURIComponent(inviteToken)}/catalog${qs}`,
      { headers: gt ? { 'X-Group-Guest-Token': gt } : {} }
    );
  },
  addGroupItem: (inviteToken: string, payload: { dish_id: string; quantity?: number; operation?: 'add' | 'set' | 'remove'; item_id?: string }) => {
    const gt = getGroupGuestToken(inviteToken);
    return request<GroupOrderState>(`/api/groups/${encodeURIComponent(inviteToken)}/items`, {
      method: 'POST',
      body: JSON.stringify(payload),
      headers: gt ? { 'X-Group-Guest-Token': gt } : {},
    });
  },
  removeGroupItem: (inviteToken: string, itemId: string) => {
    const gt = getGroupGuestToken(inviteToken);
    return request<GroupOrderState>(`/api/groups/${encodeURIComponent(inviteToken)}/items/${encodeURIComponent(itemId)}`, {
      method: 'DELETE',
      headers: gt ? { 'X-Group-Guest-Token': gt } : {},
    });
  },
  previewGroup: (inviteToken: string, allow_over_budget = false) =>
    request<OrderPreview>(`/api/groups/${encodeURIComponent(inviteToken)}/preview`, {
      method: 'POST',
      body: JSON.stringify({ allow_over_budget }),
    }),
  placeGroupOrder: (inviteToken: string, confirmation_id: string, high_value_confirmed = false) =>
    request<{ checkout_id: string; group_id: string; status: string; total_amount: number; restaurant_orders: Order[] }>(
      `/api/groups/${encodeURIComponent(inviteToken)}/checkout`,
      { method: 'POST', body: JSON.stringify({ confirmation_id, high_value_confirmed }) }
    ),
};
