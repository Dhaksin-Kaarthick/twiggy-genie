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

/**
 * Strips portion/menu variant suffixes like "(Combo)", "(Large)", "(Regular)",
 * "(Special)", "(Spicy)" while preserving dish-defining qualifiers like "(Coastal)".
 */
export function normalizeDishBaseName(name: string): string {
  const cleaned = (name || '')
    .trim()
    .replace(/\s*\((?!coastal\))[^)]+\)\s*$/i, '')
    .replace(/\s+/g, ' ')
    .toLowerCase();
  return cleaned;
}

/**
 * Explicit 1-to-1 mapping from every normalized dataset base dish name
 * (plus generic "dosa") to its own distinct, authentic local food photograph.
 * Vegetarian dishes are never mapped to meat photography.
 */
export const DISH_IMAGE_MAP: Record<string, string> = {
  // South Indian — distinct photos for dosa varieties, idli, vada, upma, rice, thali, chicken
  'plain dosa': '/images/dishes/plain-dosa.jpg',
  dosa: '/images/dishes/plain-dosa.jpg',
  'masala dosa': '/images/dish-dosa.jpg',
  'mysore masala dosa': '/images/dishes/mysore-masala-dosa.jpg',
  'idli sambar': '/images/dishes/idli-sambar.jpg',
  'medu vada': '/images/dishes/medu-vada.jpg',
  'rava upma': '/images/dishes/rava-upma.jpg',
  'lemon rice': '/images/dishes/lemon-rice.jpg',
  'veg thali (coastal)': '/images/dishes/veg-thali-coastal.jpg',
  'chettinad chicken': '/images/dishes/chettinad-chicken.jpg',

  // Biryani & Rice — distinct photos for every biryani and rice variety
  'paneer biryani': '/images/dishes/paneer-biryani.jpg',
  'veg dum biryani': '/images/dishes/veg-dum-biryani.jpg',
  'egg biryani': '/images/dishes/egg-biryani.jpg',
  'hyderabadi chicken biryani': '/images/dishes/chicken-biryani.jpg',
  'mutton biryani': '/images/dishes/mutton-biryani.jpg',
  'jeera rice': '/images/dishes/jeera-rice.jpg',

  // North Indian — distinct photos for every curry, dal, bread, roll, and thali
  'butter chicken': '/images/dishes/butter-chicken.jpg',
  'rogan josh': '/images/dishes/rogan-josh.jpg',
  'chicken kathi roll': '/images/dishes/chicken-kathi-roll.jpg',
  'dal makhani': '/images/dishes/dal-makhani.jpg',
  'chole bhature': '/images/dishes/chole-bhature.jpg',
  'aloo paratha': '/images/dishes/aloo-paratha.jpg',
  'paneer butter masala': '/images/dishes/paneer-butter-masala.jpg',
  'kadai paneer': '/images/dishes/kadai-paneer.jpg',
  'veg thali': '/images/dishes/veg-thali.jpg',

  // Chinese
  'veg hakka noodles': '/images/dishes/veg-hakka-noodles.jpg',
  'veg manchurian': '/images/dishes/veg-manchurian.jpg',
  'egg fried rice': '/images/dishes/egg-fried-rice.jpg',
  'schezwan fried rice': '/images/dishes/schezwan-fried-rice.jpg',
  'chilli paneer': '/images/dishes/chilli-paneer.jpg',
  'kung pao chicken': '/images/dishes/kung-pao-chicken.jpg',

  // Coastal & Seafood
  'prawn curry': '/images/dishes/prawn-curry.jpg',
  'crab masala': '/images/dishes/crab-masala.jpg',
  'fish fry': '/images/dishes/fish-fry.jpg',

  // Healthy & Bowls
  'quinoa salad': '/images/dishes/quinoa-salad.jpg',
  'sprouts chaat': '/images/dishes/sprouts-chaat.jpg',
  'paneer tikka salad': '/images/dishes/paneer-tikka-salad.jpg',
  'millet khichdi': '/images/dishes/millet-khichdi.jpg',
  'grilled chicken bowl': '/images/dishes/grilled-chicken-bowl.jpg',

  // Desserts
  'chocolate brownie': '/images/dish-brownie.jpg',
  rasmalai: '/images/dishes/rasmalai.jpg',
  'gulab jamun': '/images/dishes/gulab-jamun.jpg',
  'fruit custard': '/images/dishes/fruit-custard.jpg',
  'peanut chikki': '/images/dishes/peanut-chikki.jpg',

  // Street Food & Chaat
  'pani puri': '/images/dishes/pani-puri.jpg',
  'bhel puri': '/images/dishes/bhel-puri.jpg',
  dabeli: '/images/dishes/dabeli.jpg',
  'pav bhaji': '/images/dishes/pav-bhaji.jpg',
  'vada pav': '/images/dishes/vada-pav.jpg',
};

export function getDishFallbackImage(d: Pick<Dish, 'name' | 'veg_type'>): string {
  const n = (d.name || '').toLowerCase();
  if (n.includes('brownie') || n.includes('rasmalai') || n.includes('gulab') || n.includes('custard') || n.includes('chikki')) {
    return '/images/cat-desserts.jpg';
  }
  if (n.includes('prawn') || n.includes('crab') || n.includes('fish')) return '/images/cat-seafood.jpg';
  if (n.includes('noodle') || n.includes('manchurian') || n.includes('fried rice') || n.includes('kung pao') || n.includes('chilli paneer')) {
    return '/images/cat-chinese.jpg';
  }
  if (n.includes('biryani')) return '/images/cat-biryani.jpg';
  if (n.includes('dosa') || n.includes('idli') || n.includes('vada') || n.includes('upma') || n.includes('lemon rice') || n.includes('coastal')) {
    return '/images/cat-south-indian.jpg';
  }
  if (n.includes('puri') || n.includes('chaat') || n.includes('dabeli') || n.includes('pav')) {
    return '/images/cat-street-food.jpg';
  }
  if (n.includes('salad') || n.includes('quinoa') || n.includes('khichdi') || n.includes('bowl')) {
    return '/images/hero-bowl.jpg';
  }
  return '/images/cat-north-indian.jpg';
}

export function getDishImage(d: Pick<Dish, 'name' | 'veg_type'>): string {
  const base = normalizeDishBaseName(d.name);
  if (DISH_IMAGE_MAP[base]) return DISH_IMAGE_MAP[base];

  // Ordered specific-to-generic keyword rules for non-exact names
  if (base.includes('mysore') && base.includes('dosa')) return '/images/dishes/mysore-masala-dosa.jpg';
  if (base.includes('plain') && base.includes('dosa')) return '/images/dishes/plain-dosa.jpg';
  if (base.includes('masala') && base.includes('dosa')) return '/images/dish-dosa.jpg';
  if (base.includes('dosa')) return '/images/dishes/plain-dosa.jpg';
  if (base.includes('idli')) return '/images/dishes/idli-sambar.jpg';
  if (base.includes('medu vada')) return '/images/dishes/medu-vada.jpg';
  if (base.includes('vada pav')) return '/images/dishes/vada-pav.jpg';
  if (base.includes('pav bhaji')) return '/images/dishes/pav-bhaji.jpg';
  if (base.includes('dabeli')) return '/images/dishes/dabeli.jpg';
  if (base.includes('pani puri')) return '/images/dishes/pani-puri.jpg';
  if (base.includes('bhel puri')) return '/images/dishes/bhel-puri.jpg';
  if (base.includes('upma')) return '/images/dishes/rava-upma.jpg';
  if (base.includes('lemon rice')) return '/images/dishes/lemon-rice.jpg';
  if (base.includes('jeera rice')) return '/images/dishes/jeera-rice.jpg';
  if (base.includes('paneer') && base.includes('biryani')) return '/images/dishes/paneer-biryani.jpg';
  if (base.includes('veg') && base.includes('biryani')) return '/images/dishes/veg-dum-biryani.jpg';
  if (base.includes('egg') && base.includes('biryani')) return '/images/dishes/egg-biryani.jpg';
  if (base.includes('mutton') && base.includes('biryani')) return '/images/dishes/mutton-biryani.jpg';
  if (base.includes('chicken') && base.includes('biryani')) return '/images/dishes/chicken-biryani.jpg';
  if (base.includes('chettinad')) return '/images/dishes/chettinad-chicken.jpg';
  if (base.includes('kathi roll')) return '/images/dishes/chicken-kathi-roll.jpg';
  if (base.includes('rogan josh')) return '/images/dishes/rogan-josh.jpg';
  if (base.includes('butter chicken')) return '/images/dishes/butter-chicken.jpg';
  if (base.includes('paneer butter')) return '/images/dishes/paneer-butter-masala.jpg';
  if (base.includes('kadai paneer')) return '/images/dishes/kadai-paneer.jpg';
  if (base.includes('chilli paneer')) return '/images/dishes/chilli-paneer.jpg';
  if (base.includes('paneer tikka') && base.includes('salad')) return '/images/dishes/paneer-tikka-salad.jpg';
  if (base.includes('dal makhani')) return '/images/dishes/dal-makhani.jpg';
  if (base.includes('chole') || base.includes('bhature')) return '/images/dishes/chole-bhature.jpg';
  if (base.includes('paratha')) return '/images/dishes/aloo-paratha.jpg';
  if (base.includes('coastal') && base.includes('thali')) return '/images/dishes/veg-thali-coastal.jpg';
  if (base.includes('thali')) return '/images/dishes/veg-thali.jpg';
  if (base.includes('hakka') || base.includes('noodle')) return '/images/dishes/veg-hakka-noodles.jpg';
  if (base.includes('manchurian')) return '/images/dishes/veg-manchurian.jpg';
  if (base.includes('schezwan') && base.includes('rice')) return '/images/dishes/schezwan-fried-rice.jpg';
  if (base.includes('egg') && base.includes('fried rice')) return '/images/dishes/egg-fried-rice.jpg';
  if (base.includes('kung pao')) return '/images/dishes/kung-pao-chicken.jpg';
  if (base.includes('prawn')) return '/images/dishes/prawn-curry.jpg';
  if (base.includes('crab')) return '/images/dishes/crab-masala.jpg';
  if (base.includes('fish')) return '/images/dishes/fish-fry.jpg';
  if (base.includes('quinoa')) return '/images/dishes/quinoa-salad.jpg';
  if (base.includes('sprout')) return '/images/dishes/sprouts-chaat.jpg';
  if (base.includes('khichdi')) return '/images/dishes/millet-khichdi.jpg';
  if (base.includes('grilled chicken')) return '/images/dishes/grilled-chicken-bowl.jpg';
  if (base.includes('brownie') || base.includes('chocolate')) return '/images/dish-brownie.jpg';
  if (base.includes('rasmalai')) return '/images/dishes/rasmalai.jpg';
  if (base.includes('gulab jamun')) return '/images/dishes/gulab-jamun.jpg';
  if (base.includes('custard')) return '/images/dishes/fruit-custard.jpg';
  if (base.includes('chikki')) return '/images/dishes/peanut-chikki.jpg';

  return getDishFallbackImage(d);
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
