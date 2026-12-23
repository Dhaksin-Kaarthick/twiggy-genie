import { Dish, Restaurant } from '../types';

export interface CategoryMeta {
  cuisine: string;
  label: string;
  description: string;
  image: string;
}

export const FOOD_CATEGORIES: CategoryMeta[] = [
  {
    cuisine: 'South Indian',
    label: 'South Indian',
    description: 'Crisp dosas, soft idlis & coastal chutneys.',
    image: '/images/cat-south-indian.jpg',
  },
  {
    cuisine: 'North Indian',
    label: 'North Indian',
    description: 'Velvety curries, slow-simmered dals & naan.',
    image: '/images/cat-north-indian.jpg',
  },
  {
    cuisine: 'Chinese',
    label: 'Chinese',
    description: 'Wok-tossed noodles, crisp veggies & bowls.',
    image: '/images/cat-chinese.jpg',
  },
  {
    cuisine: 'Biryani',
    label: 'Biryani',
    description: 'Fragrant saffron basmati layered with herbs.',
    image: '/images/cat-biryani.jpg',
  },
  {
    cuisine: 'Healthy',
    label: 'Healthy Food',
    description: 'Sprouts, millet bowls & fresh greens.',
    image: '/images/hero-bowl.jpg',
  },
  {
    cuisine: 'Desserts',
    label: 'Desserts',
    description: 'Saffron rasmalai, warm brownies & sweets.',
    image: '/images/cat-desserts.jpg',
  },
  {
    cuisine: 'Street Food',
    label: 'Snacks & Chaat',
    description: 'Bright chutneys, crisp puri & small bites.',
    image: '/images/cat-street-food.jpg',
  },
  {
    cuisine: 'Seafood',
    label: 'Coastal & Seafood',
    description: 'Coconut curries & herb-roasted plates.',
    image: '/images/cat-seafood.jpg',
  },
];

const CUISINE_IMAGE_MAP: Record<string, string> = {
  'south indian': '/images/cat-south-indian.jpg',
  'north indian': '/images/cat-north-indian.jpg',
  chinese: '/images/cat-chinese.jpg',
  biryani: '/images/cat-biryani.jpg',
  healthy: '/images/hero-bowl.jpg',
  desserts: '/images/cat-desserts.jpg',
  'street food': '/images/cat-street-food.jpg',
  seafood: '/images/cat-seafood.jpg',
};

export function getRestaurantImage(r: Pick<Restaurant, 'cuisine' | 'id'>): string {
  return CUISINE_IMAGE_MAP[(r.cuisine || '').toLowerCase()] || '/images/hero-bowl.jpg';
}

export function getDishImage(d: Pick<Dish, 'name' | 'veg_type'>): string {
  const n = (d.name || '').toLowerCase();
  if (n.includes('dosa')) return '/images/dish-dosa.jpg';
  if (n.includes('brownie') || n.includes('chocolate')) return '/images/dish-brownie.jpg';
  if (n.includes('idli') || n.includes('upma') || n.includes('vada')) return '/images/cat-south-indian.jpg';
  if (n.includes('rasmalai') || n.includes('gulab') || n.includes('custard') || n.includes('chikki')) {
    return '/images/cat-desserts.jpg';
  }
  if (n.includes('biryani') || n.includes('rice')) return '/images/cat-biryani.jpg';
  if (n.includes('noodle') || n.includes('manchurian') || n.includes('fried rice') || n.includes('kung pao')) {
    return '/images/cat-chinese.jpg';
  }
  if (n.includes('prawn') || n.includes('crab') || n.includes('fish')) return '/images/cat-seafood.jpg';
  if (n.includes('salad') || n.includes('sprout') || n.includes('quinoa') || n.includes('khichdi')) {
    return '/images/hero-bowl.jpg';
  }
  if (n.includes('puri') || n.includes('chaat') || n.includes('dabeli') || n.includes('pav')) {
    return '/images/cat-street-food.jpg';
  }
  return '/images/cat-north-indian.jpg';
}

export function formatPriceBand(band: number): string {
  const n = Math.max(1, Math.min(4, band || 2));
  return '₹'.repeat(n);
}

export const EDITORIAL_STORIES = [
  {
    id: 'allergen-safety',
    tag: 'Safety & Trust',
    title: 'How Deterministic Guardrails Protect Every Order',
    excerpt:
      'Behind every recommendation, Twiggy Genie checks dietary compatibility, structured allergen metadata, and dish-name contradictions in backend code before anything enters your cart.',
    image: '/images/story-safety.jpg',
    readTime: '4 min read',
    action: 'profile' as const,
    ctaLabel: 'Configure Safety Profile',
  },
  {
    id: 'thoughtful-table',
    tag: 'Mindful Ordering',
    title: 'Eating Well Without Stretching Your Budget',
    excerpt:
      'Compare real totals — subtotal, delivery fee, and taxes included — before previewing your order. Your saved budget is enforced automatically on every checkout.',
    image: '/images/story-guide.jpg',
    readTime: '3 min read',
    action: 'restaurants' as const,
    ctaLabel: 'Explore Restaurants',
  },
  {
    id: 'fresh-ingredients',
    tag: 'Inside Genie AI',
    title: 'From Natural Language to Verified Kitchen Orders',
    excerpt:
      'Describe dinner in plain English. Twiggy Genie discovers open kitchens, verifies menus via MCP tools, streams live updates over SSE, and always asks before placing an order.',
    image: '/images/dish-dosa.jpg',
    readTime: '5 min read',
    action: 'chat' as const,
    ctaLabel: 'Talk to Twiggy Genie',
  },
];

export const FAQ_ITEMS = [
  {
    q: 'How does Twiggy Genie keep my dietary and allergen preferences safe?',
    a: 'Every rule in your Safety Profile — Vegetarian, Jain, Eggetarian, Non-Veg, and avoided allergens — is enforced deterministically on the backend across search, menus, cart updates, order previews, and placement. It never relies on AI prompts alone.',
  },
  {
    q: 'Can Twiggy Genie place an order without my explicit approval?',
    a: 'No. Every order requires a two-step confirmation flow: preview_order revalidates all safety rules and issues a single-use expiring confirmation_id, and place_order executes only after your explicit approval. Orders above ₹2,000 require a second confirmation.',
  },
  {
    q: 'Are delivery fees and taxes included in budget checks?',
    a: 'Yes. Your saved profile budget is enforced automatically against the complete projected order total (item subtotal + distance-based delivery fee + 5% tax). Over-budget previews return a clear breakdown with safer alternatives.',
  },
  {
    q: 'Can external AI assistants connect to Twiggy Genie?',
    a: 'Yes. Twiggy Genie exposes an authenticated Streamable HTTP MCP server at /mcp with 8 commerce tools: search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order, and cancel_order.',
  },
  {
    q: 'When can I cancel an order?',
    a: 'Orders can be cancelled while in PLACED or ACCEPTED status from the Order Tracking page or by asking Twiggy Genie. Status transitions stream live over Server-Sent Events (SSE).',
  },
];
