import React, { useRef, useState } from 'react';
import {
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock,
  Plus,
  ShieldCheck,
  Sparkles,
  Star,
  Wallet,
} from 'lucide-react';
import {
  EDITORIAL_STORIES,
  FAQ_ITEMS,
  FOOD_CATEGORIES,
  formatPriceBand,
  getDishFallbackImage,
  getDishImage,
  getRestaurantImage,
} from '../lib/media';
import { Dish, EvalSummary, Restaurant, User } from '../types';
import { DietDot, LeafAccent, SprigDivider } from './Botanicals';
import DishImage from './DishImage';
import SpotlightCard from './SpotlightCard';

export interface PopularDishItem {
  dish: Dish;
  restaurant: Restaurant;
}

interface Props {
  user: User;
  stats: {
    total_restaurants: number;
    open_restaurants: number;
    total_dishes: number;
    jain_dishes: number;
  } | null;
  featuredRestaurants: Restaurant[];
  popularDishes: PopularDishItem[];
  evalSummary: EvalSummary | null;
  busy: boolean;
  onSelectCategory: (cuisine: string) => void;
  onOpenRestaurant: (r: Restaurant) => void;
  onAddToCart: (dishId: string) => void;
  onExploreRestaurants: () => void;
  onDiscoverFood: () => void;
  onTalkToGenie: (prompt?: string) => void;
  onOpenView: (view: 'profile' | 'restaurants' | 'chat' | 'eval') => void;
}

const DIET_LABELS: Record<string, string> = {
  veg: 'Vegetarian',
  jain: 'Jain',
  egg: 'Eggetarian',
  nonveg: 'Non-Veg',
};

export default function HomePage({
  user,
  stats,
  featuredRestaurants,
  popularDishes,
  evalSummary,
  busy,
  onSelectCategory,
  onOpenRestaurant,
  onAddToCart,
  onExploreRestaurants,
  onDiscoverFood,
  onTalkToGenie,
  onOpenView,
}: Props) {
  const carouselRef = useRef<HTMLDivElement>(null);
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  const scrollCarousel = (dir: -1 | 1) => {
    carouselRef.current?.scrollBy({ left: dir * 340, behavior: 'smooth' });
  };

  return (
    <div className="space-y-20 lg:space-y-24">
      {/* 1. HERO BANNER */}
      <section className="rounded-4xl bg-[#DCEFD0] overflow-hidden relative px-6 sm:px-10 lg:px-14 py-12 lg:py-16">
        <LeafAccent className="w-64 h-64 absolute -top-12 -left-10 opacity-75" />
        <LeafAccent className="w-56 h-56 absolute -bottom-14 right-1/3 rotate-90 opacity-50 hidden lg:block" />

        <div className="relative z-10 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-8 items-center">
          <div className="lg:col-span-6 space-y-6">
            <div className="inline-flex items-center gap-2 text-xs font-medium text-[#355C36] bg-white/75 backdrop-blur-sm border border-white px-3.5 py-1.5 rounded-full">
              <Sparkles className="w-3.5 h-3.5 text-[#75B64A]" />
              <span>
                Curated for {user.profile?.preferred_city || 'your city'} •{' '}
                {DIET_LABELS[user.profile?.diet || ''] || 'All Diets'}
              </span>
            </div>

            <h1 className="font-display font-light text-4xl sm:text-5xl lg:text-[56px] leading-[1.08] text-[#30362F]">
              Good Food,
              <br />
              <span className="font-medium text-[#355C36]">Made Personal.</span>
            </h1>

            <p className="text-[15px] sm:text-base text-[#355C36]/85 leading-relaxed max-w-lg">
              Thoughtful AI-powered restaurant discovery that respects your diet, blocks allergens automatically, honours your budget, and always confirms before ordering.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                onClick={onExploreRestaurants}
                className="inline-flex items-center gap-2 px-7 py-3.5 rounded-full bg-[#355C36] hover:bg-[#2B4B2C] text-white text-sm font-medium transition shadow-card"
              >
                <span>Explore Restaurants</span>
                <ArrowRight className="w-4 h-4" />
              </button>
              <button
                onClick={onDiscoverFood}
                className="inline-flex items-center gap-2 px-7 py-3.5 rounded-full bg-white hover:bg-[#F7F9F4] text-[#355C36] border border-white text-sm font-medium transition shadow-card"
              >
                <span>Discover Your Food</span>
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 pt-3 text-xs text-[#355C36]/85">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-[#75B64A]" />
                {stats?.open_restaurants ?? 111} open kitchens
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-[#75B64A]" />
                {stats?.total_dishes ?? 3000} curated dishes
              </span>
              <span className="inline-flex items-center gap-1.5">
                <ShieldCheck className="w-4 h-4 text-[#75B64A]" />
                {evalSummary ? `${evalSummary.task_success_rate}% verified eval` : 'Backend-enforced safety'}
              </span>
            </div>
          </div>

          <div className="lg:col-span-6 relative">
            <div className="rounded-3xl overflow-hidden shadow-lift border-4 border-white/70 bg-[#E9F2E3] aspect-[4/3] animate-float-slow">
              <img
                src="/images/hero-bowl.jpg"
                alt="Freshly arranged bowl of wholesome saffron rice, grilled paneer, microgreens and chutneys"
                className="w-full h-full object-cover"
              />
            </div>

            {/* Subtle editorial floating badge */}
            <div className="hidden sm:flex items-center gap-3 absolute -bottom-4 -left-4 bg-white border border-[#E9EDE5] rounded-2xl px-4 py-3 shadow-soft">
              <div className="w-10 h-10 rounded-xl bg-[#E9F2E3] text-[#355C36] flex items-center justify-center">
                <ShieldCheck className="w-5 h-5 text-[#75B64A]" />
              </div>
              <div>
                <div className="text-xs font-semibold text-[#30362F]">Allergen-Checked Menus</div>
                <div className="text-[11px] text-[#858B80]">
                  {user.profile?.allergens?.length
                    ? `Blocking: ${user.profile.allergens.map((a) => a.replace('_', ' ')).join(', ')}`
                    : 'Ready for your preferences'}
                </div>
              </div>
            </div>

            <div className="hidden sm:flex items-center gap-2 absolute -top-3 right-5 bg-[#F4D58B] text-[#30362F] rounded-full px-3.5 py-1.5 text-xs font-medium shadow-card">
              <Star className="w-3.5 h-3.5 fill-[#355C36] text-[#355C36]" />
              <span>{stats?.jain_dishes ?? 768} Jain-friendly dishes</span>
            </div>
          </div>
        </div>
      </section>

      {/* 2. EXPLORE FOOD CATEGORIES */}
      <section id="section-categories" className="space-y-10">
        <div className="text-center max-w-xl mx-auto space-y-2.5">
          <p className="text-xs uppercase tracking-[0.16em] text-[#75B64A] font-semibold">
            Find something you&apos;ll love
          </p>
          <h2 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">
            Explore Food <span className="font-medium text-[#355C36]">Categories</span>
          </h2>
          <SprigDivider className="pt-1" />
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 sm:gap-5">
          {FOOD_CATEGORIES.map((cat) => (
            <SpotlightCard
              key={cat.cuisine}
              theme="light"
              spotlightColor="#75B64A"
              intensity={0.42}
              spotlightSize={250}
              softness={0.75}
              borderGlow={0.85}
              proximity={90}
              grain={0.04}
              flare
              style={{ '--spotlight-card-border': '#E9EDE5' } as React.CSSProperties}
              className="group rounded-3xl hover:-translate-y-0.5 transition duration-300"
            >
              <button
                onClick={() => onSelectCategory(cat.cuisine)}
                className="w-full h-full p-3 sm:p-4 text-left flex flex-col bg-transparent"
              >
                <div className="rounded-2xl overflow-hidden bg-[#F7F9F4] aspect-square mb-3.5">
                  <img
                    src={cat.image}
                    alt={cat.label}
                    className="w-full h-full object-cover group-hover:scale-105 transition duration-500"
                  />
                </div>
                <div className="flex items-start justify-between gap-2 px-1">
                  <div>
                    <h3 className="font-display text-sm sm:text-base font-medium text-[#30362F] group-hover:text-[#355C36] transition">
                      {cat.label}
                    </h3>
                    <p className="text-[11px] sm:text-xs text-[#858B80] mt-1 line-clamp-2 leading-relaxed">
                      {cat.description}
                    </p>
                  </div>
                  <span className="w-7 h-7 rounded-full bg-[#E9F2E3] text-[#355C36] flex items-center justify-center shrink-0 mt-0.5 group-hover:bg-[#75B64A] group-hover:text-white transition">
                    <ArrowRight className="w-3.5 h-3.5" />
                  </span>
                </div>
              </button>
            </SpotlightCard>
          ))}
        </div>
      </section>

      {/* 3. FEATURED RESTAURANTS */}
      <section className="space-y-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs uppercase tracking-[0.16em] text-[#75B64A] font-semibold mb-1.5">
              Handpicked open kitchens
            </p>
            <h2 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">
              Discover Amazing <span className="font-medium text-[#355C36]">Restaurants</span>
            </h2>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => scrollCarousel(-1)}
              aria-label="Scroll restaurants left"
              className="w-10 h-10 rounded-full bg-white border border-[#E9EDE5] text-[#355C36] hover:bg-[#E9F2E3] flex items-center justify-center transition shadow-card"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              onClick={() => scrollCarousel(1)}
              aria-label="Scroll restaurants right"
              className="w-10 h-10 rounded-full bg-white border border-[#E9EDE5] text-[#355C36] hover:bg-[#E9F2E3] flex items-center justify-center transition shadow-card"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
            <button
              onClick={onExploreRestaurants}
              className="ml-2 hidden sm:inline-flex items-center gap-1.5 px-5 py-2.5 rounded-full bg-[#E9F2E3] hover:bg-[#DCEFD0] text-[#355C36] text-xs font-medium transition"
            >
              View all <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div
          ref={carouselRef}
          className="flex gap-5 overflow-x-auto no-scrollbar pb-3 snap-x snap-mandatory"
        >
          {featuredRestaurants.map((r) => (
            <div key={r.id} className="snap-start shrink-0 w-[280px] sm:w-[305px]">
              <SpotlightCard
                theme="light"
                spotlightColor="#75B64A"
                intensity={0.42}
                spotlightSize={280}
                softness={0.75}
                borderGlow={0.85}
                proximity={90}
                grain={0.04}
                flare
                style={{ '--spotlight-card-border': '#E9EDE5' } as React.CSSProperties}
                className="group h-full rounded-3xl hover:-translate-y-0.5 transition duration-300"
              >
                <button
                  onClick={() => onOpenRestaurant(r)}
                  className="w-full h-full text-left flex flex-col bg-transparent"
                >
              <div className="relative aspect-[4/3] bg-[#F7F9F4] overflow-hidden">
                <DishImage
                  src={getRestaurantImage(r)}
                  alt={r.name}
                  className="w-full h-full object-cover group-hover:scale-105 transition duration-500"
                />
                <span
                  className={`absolute top-3 left-3 text-[11px] font-medium px-2.5 py-1 rounded-full backdrop-blur-sm ${
                    r.is_open
                      ? 'bg-white/90 text-[#355C36]'
                      : 'bg-[#30362F]/80 text-white'
                  }`}
                >
                  {r.is_open ? 'Open now' : 'Closed'}
                </span>
                <span className="absolute top-3 right-3 inline-flex items-center gap-1 text-[11px] font-semibold bg-white/95 text-[#30362F] px-2.5 py-1 rounded-full shadow-sm">
                  <Star className="w-3 h-3 fill-[#75B64A] text-[#75B64A]" />
                  {r.rating.toFixed(1)}
                </span>
              </div>

              <div className="p-5 flex flex-col flex-1">
                <div className="flex items-center justify-between gap-2 text-[11px] text-[#75B64A] font-medium mb-1">
                  <span>{r.cuisine}</span>
                  <span className="text-[#858B80]">{formatPriceBand(r.price_band)}</span>
                </div>
                <h3 className="font-display text-base font-medium text-[#30362F] group-hover:text-[#355C36] transition truncate">
                  {r.name}
                </h3>
                <p className="text-xs text-[#858B80] mt-1 line-clamp-2 leading-relaxed">
                  {r.description}
                </p>

                <div className="mt-auto pt-4 flex items-center justify-between text-xs border-t border-[#E9EDE5]/80 mt-4">
                  <span className="inline-flex items-center gap-1 text-[#858B80]">
                    <Clock className="w-3.5 h-3.5 text-[#75B64A]" />
                    {r.estimated_eta_minutes ? `${r.estimated_eta_minutes} min` : r.open_hours}
                  </span>
                  <span className="text-[#355C36] font-medium">
                    {r.matching_safe_dishes !== undefined
                      ? `${r.matching_safe_dishes} safe dishes`
                      : r.city}
                  </span>
                </div>
              </div>
                </button>
              </SpotlightCard>
            </div>
          ))}
        </div>
      </section>

      {/* 4. POPULAR DISHES */}
      <section className="space-y-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs uppercase tracking-[0.16em] text-[#75B64A] font-semibold mb-1.5">
              Freshly picked for your profile
            </p>
            <h2 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">
              Popular <span className="font-medium text-[#355C36]">Dishes</span>
            </h2>
          </div>
          <button
            onClick={onDiscoverFood}
            className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-full bg-white border border-[#E9EDE5] hover:border-[#75B64A] text-[#355C36] text-xs font-medium transition shadow-card"
          >
            Browse full menus <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-5">
          {popularDishes.slice(0, 8).map(({ dish, restaurant }) => (
            <SpotlightCard
              key={dish.id}
              theme="light"
              spotlightColor="#75B64A"
              intensity={0.42}
              spotlightSize={260}
              softness={0.75}
              borderGlow={0.85}
              proximity={90}
              grain={0.04}
              flare
              style={{ '--spotlight-card-border': '#E9EDE5' } as React.CSSProperties}
              className="group h-full rounded-3xl hover:-translate-y-0.5 transition duration-300"
            >
              <div className="h-full p-3 sm:p-4 flex flex-col">
              <button
                onClick={() => onOpenRestaurant(restaurant)}
                className="relative rounded-2xl overflow-hidden bg-[#F7F9F4] aspect-square mb-3.5 text-left"
              >
                <DishImage
                  src={getDishImage(dish)}
                  fallbackSrc={getDishFallbackImage(dish)}
                  alt={dish.name}
                  className="w-full h-full object-cover group-hover:scale-105 transition duration-500"
                />
                {dish.jain_friendly && (
                  <span className="absolute top-2.5 left-2.5 text-[10px] font-medium px-2.5 py-0.5 rounded-full bg-[#DCEFD0]/95 text-[#355C36]">
                    Jain
                  </span>
                )}
                <span className="absolute top-2.5 right-2.5">
                  <DietDot vegType={dish.veg_type} size="md" />
                </span>
              </button>

              <div className="px-0.5 flex flex-col flex-1">
                <button
                  onClick={() => onOpenRestaurant(restaurant)}
                  className="text-left"
                >
                  <div className="text-[11px] text-[#858B80] truncate">{restaurant.name}</div>
                  <h3 className="font-display text-sm font-medium text-[#30362F] mt-0.5 line-clamp-1 group-hover:text-[#355C36] transition">
                    {dish.name}
                  </h3>
                </button>

                <div className="mt-3 pt-2.5 border-t border-[#E9EDE5]/80 flex items-center justify-between gap-2">
                  <div>
                    <span className="font-display font-semibold text-sm sm:text-base text-[#355C36]">
                      ₹{dish.price}
                    </span>
                    <span className="hidden sm:inline text-[11px] text-[#858B80] ml-1.5">
                      • {dish.prep_minutes}m
                    </span>
                  </div>
                  <button
                    disabled={busy}
                    onClick={() => onAddToCart(dish.id)}
                    aria-label={`Add ${dish.name} to cart`}
                    className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-xs font-medium transition ${
                      dish.safe_for_user
                        ? 'bg-[#E9F2E3] hover:bg-[#75B64A] text-[#355C36] hover:text-white'
                        : 'bg-[#FDF1EE] text-[#A44636] hover:bg-[#F9DFD9]'
                    }`}
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>{dish.safe_for_user ? 'Add' : 'Blocked'}</span>
                  </button>
                </div>
              </div>
              </div>
            </SpotlightCard>
          ))}
        </div>
      </section>

      {/* 5. AI PERSONALISATION SECTION */}
      <section className="rounded-4xl bg-[#E9F2E3] border border-[#DCEFD0] px-6 sm:px-10 lg:px-14 py-12 lg:py-16 relative overflow-hidden">
        <LeafAccent className="w-60 h-60 absolute -right-12 -top-10 opacity-75" />

        <div className="relative z-10 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6 space-y-6">
            <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[#355C36] bg-white px-3.5 py-1.5 rounded-full border border-[#DCEFD0]">
              <Sparkles className="w-3.5 h-3.5 text-[#75B64A]" /> Meet Twiggy Genie AI
            </span>
            <h2 className="font-display font-light text-3xl sm:text-4xl lg:text-[42px] leading-[1.12] text-[#30362F]">
              Your Food, <span className="font-medium text-[#355C36]">Your Way.</span>
            </h2>
            <p className="text-sm sm:text-[15px] text-[#355C36]/85 leading-relaxed max-w-lg">
              Simply describe what you&apos;re craving in natural language. Twiggy Genie searches real kitchens through our authenticated MCP server and enforces every rule before you approve.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {[
                { icon: ShieldCheck, title: 'Dietary Preferences', desc: 'Veg, Jain, Egg & Non-Veg rules enforced strictly.' },
                { icon: CheckCircle2, title: 'Allergy Protection', desc: 'Structured metadata + dish-name contradiction checks.' },
                { icon: Wallet, title: 'Budget Awareness', desc: 'Validates subtotal, delivery fee & 5% tax automatically.' },
                { icon: Clock, title: 'Open Availability', desc: 'Closed restaurants and out-of-area addresses blocked.' },
              ].map((item) => (
                <div key={item.title} className="bg-white/85 border border-[#DCEFD0] rounded-2xl p-4">
                  <div className="flex items-center gap-2 text-[#355C36] font-medium text-sm">
                    <item.icon className="w-4 h-4 text-[#75B64A] shrink-0" />
                    <span>{item.title}</span>
                  </div>
                  <p className="text-xs text-[#858B80] mt-1 leading-relaxed">{item.desc}</p>
                </div>
              ))}
            </div>

            <button
              onClick={() => onTalkToGenie()}
              className="inline-flex items-center gap-2 px-7 py-3.5 rounded-full bg-[#355C36] hover:bg-[#2B4B2C] text-white text-sm font-medium transition shadow-card"
            >
              <Sparkles className="w-4 h-4 text-[#F4D58B]" />
              <span>Talk to Twiggy Genie</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>

          {/* Interactive preview card leading straight into real Gemini assistant */}
          <div className="lg:col-span-6">
            <div className="bg-white border border-[#DCEFD0] rounded-3xl p-5 sm:p-6 shadow-soft space-y-4">
              <div className="flex items-center justify-between pb-3 border-b border-[#E9EDE5]">
                <div className="flex items-center gap-2.5">
                  <div className="w-9 h-9 rounded-2xl bg-[#355C36] text-[#DCEFD0] flex items-center justify-center">
                    <Sparkles className="w-4 h-4" />
                  </div>
                  <div>
                    <div className="font-display text-sm font-semibold text-[#30362F]">Twiggy Genie Assistant</div>
                    <div className="text-[11px] text-[#75B64A]">Connected • Gemini + MCP Tools</div>
                  </div>
                </div>
                <span className="text-[10px] px-2.5 py-1 rounded-full bg-[#E9F2E3] text-[#355C36] font-medium">
                  Live
                </span>
              </div>

              <div className="space-y-3 text-xs">
                <div className="flex justify-end">
                  <div className="bg-[#355C36] text-white px-4 py-2.5 rounded-2xl rounded-br-sm max-w-[85%] leading-relaxed">
                    Find something vegetarian under ₹400 with no peanuts.
                  </div>
                </div>
                <div className="flex justify-start">
                  <div className="bg-[#F7F9F4] border border-[#E9EDE5] text-[#30362F] px-4 py-3 rounded-2xl rounded-bl-sm max-w-[90%] space-y-2 leading-relaxed">
                    <div className="flex flex-wrap gap-1.5 text-[10px] font-mono text-[#355C36]">
                      <span className="px-2 py-0.5 rounded-full bg-[#DCEFD0]">✓ search_restaurants</span>
                      <span className="px-2 py-0.5 rounded-full bg-[#DCEFD0]">✓ get_menu</span>
                    </div>
                    <p>
                      I found open vegetarian kitchens in your city with peanut-free dishes fitting under ₹400 including delivery and tax. Would you like me to preview the order first?
                    </p>
                  </div>
                </div>
              </div>

              <div className="pt-2 space-y-2">
                <div className="text-[11px] text-[#858B80] font-medium">Try a live prompt:</div>
                <div className="flex flex-wrap gap-2">
                  {[
                    'Find vegetarian options under ₹400',
                    'Show me safe South Indian dishes',
                    'Something light and Jain-friendly',
                  ].map((prompt) => (
                    <button
                      key={prompt}
                      onClick={() => onTalkToGenie(prompt)}
                      className="text-[11px] px-3 py-1.5 rounded-full bg-[#F7F9F4] hover:bg-[#DCEFD0] border border-[#E9EDE5] text-[#355C36] transition"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 6. ABOUT / BRAND STORY */}
      <section id="section-about" className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14 items-center">
        <div className="lg:col-span-6 relative">
          <div className="rounded-4xl overflow-hidden shadow-soft border border-[#E9EDE5] aspect-[4/3] bg-[#E9F2E3]">
            <img
              src="/images/about-editorial.jpg"
              alt="Fresh herbs, whole grains, spices and wooden spoons arranged on natural linen"
              className="w-full h-full object-cover"
            />
          </div>
          <LeafAccent className="w-40 h-40 absolute -bottom-10 -left-8 -rotate-45 opacity-70" />
        </div>

        <div className="lg:col-span-6 space-y-5">
          <p className="text-xs uppercase tracking-[0.16em] text-[#75B64A] font-semibold">
            Our Story &amp; Mission
          </p>
          <h2 className="font-display font-light text-3xl sm:text-4xl leading-[1.15] text-[#30362F]">
            Thoughtful Ordering, <span className="font-medium text-[#355C36]">Built on Trust.</span>
          </h2>
          <p className="text-sm sm:text-[15px] text-[#858B80] leading-relaxed">
            Ordering food with dietary preferences, allergies, or a tight budget shouldn&apos;t mean scanning endless menus and hoping nothing was missed. Twiggy Genie was built to make discovery calmer, simpler, and genuinely safer.
          </p>
          <p className="text-sm sm:text-[15px] text-[#858B80] leading-relaxed">
            Every recommendation combines conversational AI flexibility with deterministic backend guardrails — verifying open kitchens, allergen safety, exact bill totals, and explicit confirmation before a single order is placed.
          </p>
          <div className="pt-2 flex flex-wrap gap-3">
            <button
              onClick={() => onOpenView('profile')}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-full bg-[#E9F2E3] hover:bg-[#DCEFD0] text-[#355C36] text-sm font-medium transition"
            >
              <span>Personalise Safety Profile</span>
              <ArrowRight className="w-4 h-4" />
            </button>
            <button
              onClick={() => onOpenView('eval')}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-full bg-white border border-[#E9EDE5] hover:border-[#75B64A] text-[#30362F] text-sm font-medium transition"
            >
              <span>View Evaluation Report</span>
            </button>
          </div>
        </div>
      </section>

      {/* 7. BLOG / FOOD STORIES */}
      <section id="section-blog" className="space-y-9">
        <div className="text-center max-w-xl mx-auto space-y-2.5">
          <p className="text-xs uppercase tracking-[0.16em] text-[#75B64A] font-semibold">
            Journal &amp; Guides
          </p>
          <h2 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">
            Stories From Our <span className="font-medium text-[#355C36]">Food World</span>
          </h2>
          <SprigDivider className="pt-1" />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {EDITORIAL_STORIES.map((story) => (
            <SpotlightCard
              key={story.id}
              theme="light"
              spotlightColor="#75B64A"
              intensity={0.42}
              spotlightSize={300}
              softness={0.75}
              borderGlow={0.85}
              proximity={100}
              grain={0.04}
              flare
              style={{ '--spotlight-card-border': '#E9EDE5' } as React.CSSProperties}
              className="group rounded-3xl hover:-translate-y-0.5 transition duration-300"
            >
              <article className="h-full flex flex-col">
                <div className="aspect-[4/3] overflow-hidden bg-[#F7F9F4]">
                  <img
                    src={story.image}
                    alt={story.title}
                    className="w-full h-full object-cover group-hover:scale-105 transition duration-500"
                  />
                </div>
                <div className="p-6 flex flex-col flex-1">
                  <div className="flex items-center justify-between text-[11px] mb-2.5">
                    <span className="px-2.5 py-0.5 rounded-full bg-[#E9F2E3] text-[#355C36] font-medium">
                      {story.tag}
                    </span>
                    <span className="text-[#858B80]">{story.readTime}</span>
                  </div>
                  <h3 className="font-display text-lg font-medium text-[#30362F] leading-snug group-hover:text-[#355C36] transition">
                    {story.title}
                  </h3>
                  <p className="text-xs sm:text-sm text-[#858B80] mt-2 leading-relaxed line-clamp-3">
                    {story.excerpt}
                  </p>
                  <button
                    onClick={() => onOpenView(story.action)}
                    className="mt-auto pt-4 inline-flex items-center gap-1.5 text-xs font-semibold text-[#355C36] hover:text-[#75B64A] transition"
                  >
                    <span>{story.ctaLabel}</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              </article>
            </SpotlightCard>
          ))}
        </div>
      </section>

      {/* 8. FAQ SECTION */}
      <section id="section-faq" className="max-w-3xl mx-auto space-y-8">
        <div className="text-center space-y-2.5">
          <p className="text-xs uppercase tracking-[0.16em] text-[#75B64A] font-semibold">
            Helpful Answers
          </p>
          <h2 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">
            Frequently Asked <span className="font-medium text-[#355C36]">Questions</span>
          </h2>
        </div>

        <div className="space-y-3">
          {FAQ_ITEMS.map((item, idx) => {
            const isOpen = openFaq === idx;
            return (
              <div
                key={item.q}
                className="bg-white border border-[#E9EDE5] rounded-2xl overflow-hidden shadow-card"
              >
                <button
                  onClick={() => setOpenFaq(isOpen ? null : idx)}
                  className="w-full px-6 py-4 flex items-center justify-between gap-4 text-left"
                >
                  <span className="font-display text-sm sm:text-[15px] font-medium text-[#30362F]">
                    {item.q}
                  </span>
                  <ChevronDown
                    className={`w-4 h-4 text-[#75B64A] shrink-0 transition-transform ${
                      isOpen ? 'rotate-180' : ''
                    }`}
                  />
                </button>
                {isOpen && (
                  <div className="px-6 pb-5 text-xs sm:text-sm text-[#858B80] leading-relaxed border-t border-[#E9EDE5]/60 pt-3">
                    {item.a}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
