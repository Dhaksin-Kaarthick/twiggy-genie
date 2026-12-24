import React, { useMemo, useState } from 'react';
import {
  ArrowLeft,
  Clock,
  Flame,
  Plus,
  Search,
  ShieldAlert,
  ShieldCheck,
  Star,
} from 'lucide-react';
import { formatPriceBand, getDishFallbackImage, getDishImage, getRestaurantImage } from '../lib/media';
import { Dish, Restaurant } from '../types';
import { DietDot, LeafAccent } from './Botanicals';
import DishImage from './DishImage';
import ReflectiveCard from './ReflectiveCard';
import SpotlightCard from './SpotlightCard';

interface Props {
  restaurant: Restaurant;
  dishes: Dish[];
  busy: boolean;
  onBack: () => void;
  onGoHome: () => void;
  onAddToCart: (dishId: string) => void;
}

export default function RestaurantDetailPage({
  restaurant,
  dishes,
  busy,
  onBack,
  onGoHome,
  onAddToCart,
}: Props) {
  const [menuSearch, setMenuSearch] = useState('');
  const [onlySafe, setOnlySafe] = useState(false);
  const [vegFilter, setVegFilter] = useState<'all' | 'veg' | 'jain' | 'egg' | 'nonveg'>('all');

  const filtered = useMemo(() => {
    return dishes.filter((d) => {
      if (onlySafe && !d.safe_for_user) return false;
      if (vegFilter === 'veg' && d.veg_type !== 'veg') return false;
      if (vegFilter === 'jain' && !d.jain_friendly) return false;
      if (vegFilter === 'egg' && d.veg_type !== 'egg') return false;
      if (vegFilter === 'nonveg' && d.veg_type !== 'nonveg') return false;
      if (menuSearch.trim() && !d.name.toLowerCase().includes(menuSearch.trim().toLowerCase())) {
        return false;
      }
      return true;
    });
  }, [dishes, menuSearch, onlySafe, vegFilter]);

  const safeCount = dishes.filter((d) => d.safe_for_user).length;

  return (
    <div className="space-y-8">
      {/* Breadcrumb + Back */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-xs text-[#858B80]">
          <button onClick={onGoHome} className="hover:text-[#355C36]">Home</button>
          {' / '}
          <button onClick={onBack} className="hover:text-[#355C36]">Restaurants</button>
          {' / '}
          <span className="text-[#30362F] font-medium">{restaurant.name}</span>
        </div>
        <button
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#355C36] hover:text-[#75B64A] transition"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to restaurants
        </button>
      </div>

      {/* Large Restaurant Banner */}
      <ReflectiveCard
        engine="webgl"
        flush
        theme="light"
        tint="#ebf4e4"
        metalness={0.85}
        roughness={0.3}
        blurStrength={6}
        shine={0.9}
        bevel={3}
        glare={0.4}
        enableTilt
        tiltStrength={3}
        width="100%"
        height="auto"
        radius={32}
      >
        <div className="rounded-4xl bg-[#E9F2E3]/80 backdrop-blur-sm border border-[#DCEFD0] overflow-hidden relative">
        <LeafAccent className="w-52 h-52 absolute -left-8 -bottom-10 opacity-60" />
        <div className="grid grid-cols-1 lg:grid-cols-12 items-center">
          <div className="lg:col-span-7 p-6 sm:p-10 space-y-4 relative z-10">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider px-3 py-1 rounded-full bg-white text-[#355C36]">
                {restaurant.cuisine}
              </span>
              <span
                className={`text-[11px] font-medium px-3 py-1 rounded-full ${
                  restaurant.is_open ? 'bg-[#DCEFD0] text-[#355C36]' : 'bg-[#30362F] text-white'
                }`}
              >
                {restaurant.is_open ? 'Open now' : 'Currently Closed'}
              </span>
              <span className="text-[11px] text-[#858B80] font-mono">{restaurant.id}</span>
            </div>

            <h1 className="font-display font-light text-3xl sm:text-4xl lg:text-5xl text-[#30362F]">
              {restaurant.name}
            </h1>
            <p className="text-sm sm:text-[15px] text-[#355C36]/85 leading-relaxed max-w-xl">
              {restaurant.description}
            </p>

            {restaurant.data_safety_warning && (
              <div className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full bg-[#FBF4DE] border border-[#F4D58B] text-[#6B5016]">
                <ShieldAlert className="w-3.5 h-3.5" /> {restaurant.data_safety_warning}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 pt-2 text-xs sm:text-sm text-[#355C36]">
              <span className="inline-flex items-center gap-1.5 font-semibold">
                <Star className="w-4 h-4 fill-[#75B64A] text-[#75B64A]" /> {restaurant.rating.toFixed(1)} rating
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Clock className="w-4 h-4 text-[#75B64A]" />
                {restaurant.estimated_eta_minutes
                  ? `${restaurant.estimated_eta_minutes} min ETA`
                  : restaurant.open_hours}
              </span>
              <span>{formatPriceBand(restaurant.price_band)} • {restaurant.city}</span>
              <span className="inline-flex items-center gap-1.5 font-medium">
                <ShieldCheck className="w-4 h-4 text-[#75B64A]" /> {safeCount} of {dishes.length} safe for you
              </span>
            </div>
          </div>

          <div className="lg:col-span-5 h-64 lg:h-full min-h-[260px] p-4 lg:p-6">
            <div className="w-full h-full rounded-3xl overflow-hidden shadow-card border-2 border-white/70 bg-white">
              <DishImage
                src={getRestaurantImage(restaurant)}
                alt={restaurant.name}
                eager
                className="w-full h-full object-cover"
              />
            </div>
          </div>
        </div>
        </div>
      </ReflectiveCard>

      {/* Menu Controls */}
      <div className="bg-white border border-[#E9EDE5] rounded-3xl p-4 sm:p-5 shadow-card flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-[#858B80] absolute left-4 top-1/2 -translate-y-1/2" />
          <input
            value={menuSearch}
            onChange={(e) => setMenuSearch(e.target.value)}
            placeholder="Search within this menu..."
            className="w-full pl-11 pr-4 py-2.5 rounded-full bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F] focus:bg-white focus:border-[#75B64A] outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {([
            ['all', 'All'],
            ['veg', 'Veg'],
            ['jain', 'Jain'],
            ['egg', 'Egg'],
            ['nonveg', 'Non-Veg'],
          ] as const).map(([key, label]) => (
            <button
              key={key}
              onClick={() => setVegFilter(key)}
              className={`px-3.5 py-1.5 rounded-full text-xs font-medium border transition ${
                vegFilter === key
                  ? 'bg-[#355C36] border-[#355C36] text-white'
                  : 'bg-[#F7F9F4] border-[#E9EDE5] text-[#30362F] hover:border-[#75B64A]'
              }`}
            >
              {label}
            </button>
          ))}
          <label className="ml-2 inline-flex items-center gap-2 text-xs text-[#30362F] cursor-pointer">
            <input
              type="checkbox"
              checked={onlySafe}
              onChange={(e) => setOnlySafe(e.target.checked)}
              className="accent-[#75B64A] w-4 h-4 rounded"
            />
            <span>Safe for me only</span>
          </label>
        </div>
      </div>

      {/* Dish Cards */}
      {filtered.length === 0 ? (
        <div className="bg-white border border-[#E9EDE5] rounded-3xl p-12 text-center shadow-card">
          <p className="font-display text-lg font-medium text-[#30362F]">No dishes match your filters</p>
          <p className="text-sm text-[#858B80] mt-1">Adjust your menu search or dietary filter above.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {filtered.map((d) => (
            <SpotlightCard
              key={d.id}
              theme="light"
              spotlightColor="#75B64A"
              intensity={0.42}
              spotlightSize={270}
              softness={0.75}
              borderGlow={0.85}
              proximity={90}
              grain={0.04}
              flare
              style={{ '--spotlight-card-border': '#E9EDE5' } as React.CSSProperties}
              className="group h-full rounded-3xl hover:-translate-y-0.5 transition duration-300"
            >
              <div className="h-full p-4 flex flex-col">
              <div className="relative rounded-2xl overflow-hidden bg-[#F7F9F4] aspect-[4/3] mb-3.5">
                <DishImage
                  src={getDishImage(d)}
                  fallbackSrc={getDishFallbackImage(d)}
                  alt={d.name}
                  className="w-full h-full object-cover"
                />
                <div className="absolute top-2.5 left-2.5 flex items-center gap-1.5">
                  <DietDot vegType={d.veg_type} size="md" />
                  {d.jain_friendly && (
                    <span className="text-[10px] font-medium px-2.5 py-0.5 rounded-full bg-[#DCEFD0]/95 text-[#355C36]">
                      Jain
                    </span>
                  )}
                </div>
                <span className="absolute top-2.5 right-2.5 inline-flex items-center gap-1 text-[11px] font-semibold bg-white/95 text-[#30362F] px-2 py-0.5 rounded-full">
                  <Star className="w-3 h-3 fill-[#75B64A] text-[#75B64A]" /> {d.rating.toFixed(1)}
                </span>
              </div>

              <div className="flex-1 flex flex-col">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-display text-base font-medium text-[#30362F]">{d.name}</h3>
                  <span className="font-display font-semibold text-base text-[#355C36] shrink-0">
                    ₹{d.price}
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[#858B80] mt-1.5">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3 h-3 text-[#75B64A]" /> {d.prep_minutes} min
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Flame className="w-3 h-3 text-[#B8891F]" /> Spice {d.spice_level}/5
                  </span>
                  <span className="font-mono text-[10px]">{d.id}</span>
                </div>

                {d.allergens.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {d.allergens.map((al) => (
                      <span
                        key={al}
                        className="text-[10px] px-2 py-0.5 rounded-full bg-[#F7F9F4] border border-[#E9EDE5] text-[#858B80] capitalize"
                      >
                        {al.replace('_', ' ')}
                      </span>
                    ))}
                  </div>
                )}

                {!d.safe_for_user && (
                  <div className="mt-2.5 text-[11px] text-[#A44636] bg-[#FDF1EE] border border-[#ECC3B9] rounded-xl px-3 py-1.5">
                    Blocked: {!d.diet_compatible ? `${d.veg_type} (diet)` : `contains ${d.allergen_conflicts.join(', ')}`}
                  </div>
                )}

                <div className="mt-auto pt-4">
                  <button
                    disabled={busy}
                    onClick={() => onAddToCart(d.id)}
                    className={`w-full py-2.5 rounded-full text-xs font-medium inline-flex items-center justify-center gap-1.5 transition ${
                      d.safe_for_user
                        ? 'bg-[#355C36] hover:bg-[#75B64A] text-white'
                        : 'bg-[#FDF1EE] hover:bg-[#F9DFD9] border border-[#ECC3B9] text-[#A44636]'
                    }`}
                  >
                    {d.safe_for_user ? (
                      <>
                        <Plus className="w-3.5 h-3.5" /> Add to Basket
                      </>
                    ) : (
                      'Test Block'
                    )}
                  </button>
                </div>
              </div>
              </div>
            </SpotlightCard>
          ))}
        </div>
      )}
    </div>
  );
}
