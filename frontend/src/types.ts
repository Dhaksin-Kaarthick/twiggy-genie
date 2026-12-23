export interface UserProfile {
  diet: 'veg' | 'egg' | 'nonveg' | 'jain';
  allergens: string[];
  default_budget: number | null;
  max_spice_level: number | null;
  preferred_city: string;
}

export interface Address {
  id: string;
  label: string;
  line1: string;
  city: string;
  lat: number;
  lng: number;
  is_default: boolean;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_eval: boolean;
  profile: UserProfile | null;
  addresses: Address[];
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  data_safety_warning: string | null;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  estimated_eta_minutes?: number;
  distance_km?: number;
  matching_safe_dishes?: number;
  min_dish_price?: number;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: 'veg' | 'egg' | 'nonveg';
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  safe_for_user: boolean;
  allergen_conflicts: string[];
  diet_compatible: boolean;
}

export interface CartItem {
  dish_id: string;
  restaurant_id?: string;
  restaurant_name?: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  prep_minutes: number;
  quantity: number;
  unit_price: number;
  line_total: number;
  safe_for_user: boolean;
}

export interface CartRestaurantGroup {
  restaurant: Restaurant;
  items: CartItem[];
  item_count?: number;
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total_amount: number;
  eta: EtaInfo;
}

export interface EtaInfo {
  distance_km: number;
  prep_minutes: number;
  travel_minutes: number;
  buffer_minutes: number;
  eta_minutes: number;
}

export interface CartState {
  cart_id: string;
  restaurant: Restaurant | null;
  restaurants?: CartRestaurantGroup[];
  restaurant_count?: number;
  is_multi_restaurant?: boolean;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total_amount: number;
  eta: EtaInfo | null;
  requires_high_value_confirm: boolean;
  high_value_threshold: number;
  within_user_budget: boolean;
  user_budget: number | null;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  ttl_seconds: number;
  restaurant: Restaurant;
  checkout_groups?: CartRestaurantGroup[];
  restaurant_count?: number;
  is_multi_restaurant?: boolean;
  delivery_address: Address;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total_amount: number;
  eta: EtaInfo;
  requires_high_value_confirm: boolean;
  high_value_threshold: number;
  budget_warning: string | null;
}

export interface OrderStatusEntry {
  from_status: string | null;
  to_status: string;
  note: string;
  actor: string;
  created_at: string | null;
}

export interface Order {
  id: string;
  checkout_id?: string | null;
  restaurant_id: string;
  restaurant_name: string | null;
  restaurant_city: string | null;
  confirmation_id: string;
  status: 'PLACED' | 'ACCEPTED' | 'PREPARING' | 'OUT_FOR_DELIVERY' | 'DELIVERED' | 'CANCELLED';
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total_amount: number;
  eta_minutes: number;
  delivery_address: Address;
  high_value_confirmed: boolean;
  can_cancel: boolean;
  created_at: string | null;
  updated_at: string | null;
  is_multi_restaurant?: boolean;
  checkout_total_amount?: number;
  restaurant_orders?: Order[];
  items: {
    dish_id: string;
    name: string;
    veg_type: string;
    jain_friendly: boolean;
    allergens: string[];
    quantity: number;
    unit_price: number;
    line_total: number;
  }[];
  status_history: OrderStatusEntry[];
}

export interface GroupCartItem {
  id: string;
  dish_id: string;
  restaurant_id: string;
  restaurant_name: string;
  participant_id: string;
  participant_name: string;
  participant_diet: string | null;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  prep_minutes: number;
  quantity: number;
  unit_price: number;
  line_total: number;
  safe_for_participant: boolean;
  can_edit: boolean;
}

export interface GroupParticipant {
  participant_id: string;
  display_name: string;
  diet: string | null;
  allergens: string[];
  is_owner: boolean;
  is_guest: boolean;
  item_count: number;
  subtotal: number;
  estimated_total_share: number;
  items: GroupCartItem[];
}

export interface GroupOrderState {
  group_id: string;
  invite_token: string;
  title: string;
  city: string;
  status: 'OPEN' | 'LOCKED' | 'CHECKED_OUT' | 'EXPIRED' | 'CANCELLED';
  budget_limit: number | null;
  expires_at: string;
  checkout_id: string | null;
  participant_count: number;
  participants: GroupParticipant[];
  restaurants: {
    restaurant: Restaurant;
    items: GroupCartItem[];
    item_count: number;
    subtotal: number;
    delivery_fee: number;
    tax: number;
    total_amount: number;
    eta: EtaInfo;
  }[];
  restaurant_count: number;
  items: GroupCartItem[];
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total_amount: number;
  eta: EtaInfo | null;
  requires_high_value_confirm: boolean;
  high_value_threshold: number;
  safety_issues: { participant_id: string; participant_name: string; dish_id: string; dish_name: string; reason: string }[];
  within_group_budget: boolean;
  viewer: {
    participant_id: string;
    display_name: string;
    diet: string;
    allergens: string[];
    is_owner: boolean;
    is_guest: boolean;
  } | null;
  delivery_address?: { id: string; label: string; line1: string; city: string };
}

export interface GroupSummaryItem {
  group_id: string;
  invite_token: string;
  title: string;
  city: string;
  status: string;
  is_owner: boolean;
  participant_count: number;
  item_count: number;
  expires_at: string;
  checkout_id: string | null;
}

export interface GroupCatalogDish extends Dish {
  restaurant_name: string;
  cuisine: string;
}

export interface ToolTraceEntry {
  tool: string;
  arguments: Record<string, unknown>;
  transport: string;
  ok: boolean;
  duration_ms: number;
  error: { code: string; message: string } | null;
  summary: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  tool_trace: ToolTraceEntry[];
  metadata?: {
    prompt_injection_blocked?: boolean;
    requires_confirmation?: boolean;
    requires_high_value_confirm?: boolean;
    confirmation_preview?: OrderPreview | null;
    order?: Order | null;
    asked_clarifying_question?: boolean;
    refused_or_offered_alternative?: boolean;
  };
}

export interface EvalSummary {
  generated_at: string;
  llm_provider: string;
  mcp_transport: string;
  total_intents: number;
  passed_intents: number;
  failed_intents: number;
  task_success_rate: number;
  allergen_violations: number;
  dietary_violations: number;
  budget_violations: number;
  confirmation_violations: number;
  avg_tool_calls: number;
  avg_latency_ms: number;
  total_estimated_cost_usd: number;
  methodology: string;
  results: {
    id: number;
    city: string;
    diet: string;
    allergens: string[];
    text: string;
    passed: boolean;
    tool_calls: number;
    tools_used: string[];
    latency_ms: number;
    preview_total: number | null;
    requires_high_value_confirm: boolean;
  }[];
}
