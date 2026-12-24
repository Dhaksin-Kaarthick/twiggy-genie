import React, { useMemo, useState } from 'react';
import { ArrowRight, Clock, Search, ShieldAlert, Star } from 'lucide-react';
import { formatPriceBand, getRestaurantImage } from '../lib/media';
import { Restaurant } from '../types';
import { LeafAccent } from './Botanicals';
import DishImage from './DishImage';
import SpotlightCard from './SpotlightCard';

interface Props {
  cities: string[];
  cuisines: string[];
  cityFilter: string;
  cuisineFilter: string;
  dietFilter: string;
  searchQuery: string;
  onlyOpen: boolean;
  restaurants: Restaurant[];
  loading?: boolean;
  onChangeCity: (v: string) => void;
  onChangeCuisine: (v: string) => void;
  onChangeDiet: (v: string) => void;
  onChangeSearch: (v: string) => void;
  onChangeOnlyOpen: (v: boolean) => void;
  onOpenRestaurant: (r: Restaurant) => void;
  onGoHome: () => void;
}

type SortKey = 'rating' | 'eta' | 'price_asc';

export default function RestaurantsPage({
  cities,
  cuisines,
  cityFilter,
  cuisineFilter,
  dietFilter,
  searchQuery,
  onlyOpen,
  restaurants,
  loading,
  onChangeCity,
  onChangeCuisine,
  onChangeDiet,
  onChangeSearch,
  onChangeOnlyOpen,
  onOpenRestaurant,
  onGoHome,
}: Props) {
  const [sortBy, setSortBy] = useState<SortKey>('rating');

  const sorted = useMemo(() => {
    const list = [...restaurants];
    if (sortBy === 'rating') list.sort((a, b) => b.rating - a.rating);
    else if (sortBy === 'eta') {
      list.sort(
        (a, b) => (a.estimated_eta_minutes ?? 999) - (b.estimated_eta_minutes ?? 999)
      );
    } else if (sortBy === 'price_asc') {
      list.sort((a, b) => (a.min_dish_price ?? a.price_band * 100) - (b.min_dish_price ?? b.price_band * 100));
    }
    return list;
  }, [restaurants, sortBy]);

  return (
    <div className="space-y-8">
      {/* Editorial Page Banner */}
      <div className="rounded-4xl bg-[#DCEFD0] px-6 sm:px-10 py-10 sm:py-12 relative overflow-hidden">
        <LeafAccent className="w-56 h-56 absolute -right-10 -top-10 opacity-80" />
        <div className="relative z-10 max-w-2xl space-y-2.5">
          <div className="text-xs text-[#355C36]/80 font-medium">
            <button onClick={onGoHome} className="hover:underline">Home</button> &nbsp;/&nbsp; Restaurants
          </div>
          <h1 className="font-display font-light text-3xl sm:text-5xl text-[#30362F]">
            Explore <span className="font-medium text-[#355C36]">Restaurants</span>
          </h1>
          <p className="text-sm sm:text-[15px] text-[#355C36]/85 leading-relaxed">
            Discover curated kitchens across your city with real-time dietary and allergen compatibility counts.
          </p>
        </div>
      </div>

      {/* Filters Bar */}
      <div className="bg-white border border-[#E9EDE5] rounded-3xl p-4 sm:p-5 shadow-card space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <div className="md:col-span-5 relative">
            <Search className="w-4 h-4 text-[#858B80] absolute left-4 top-1/2 -translate-y-1/2" />
            <input
              value={searchQuery}
              onChange={(e) => onChangeSearch(e.target.value)}
              placeholder="Search restaurants, cuisines, or dishes..."
              className="w-full pl-11 pr-4 py-2.5 rounded-full bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F] focus:bg-white focus:border-[#75B64A] focus:ring-2 focus:ring-[#DCEFD0] outline-none transition"
            />
          </div>

          <div className="md:col-span-2">
            <select
              value={cityFilter}
              onChange={(e) => onChangeCity(e.target.value)}
              aria-label="Filter by city"
              className="w-full px-4 py-2.5 rounded-full bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F] focus:border-[#75B64A] outline-none"
            >
              <option value="">All Cities</option>
              {cities.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>

          <div className="md:col-span-2">
            <select
              value={dietFilter}
              onChange={(e) => onChangeDiet(e.target.value)}
              aria-label="Filter by diet"
              className="w-full px-4 py-2.5 rounded-full bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F] focus:border-[#75B64A] outline-none"
            >
              <option value="">Saved Diet</option>
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="egg">Eggetarian</option>
              <option value="nonveg">All Diets</option>
            </select>
          </div>

          <div className="md:col-span-3 flex items-center gap-2">
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as SortKey)}
              aria-label="Sort restaurants"
              className="flex-1 px-4 py-2.5 rounded-full bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F] focus:border-[#75B64A] outline-none"
            >
              <option value="rating">Sort: Top Rated</option>
              <option value="eta">Sort: Fastest Delivery</option>
              <option value="price_asc">Sort: Price Low–High</option>
            </select>
          </div>
        </div>

        {/* Cuisine Pills */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <div className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-1">
            <button
              onClick={() => onChangeCuisine('')}
              className={`shrink-0 px-4 py-1.5 rounded-full text-xs font-medium transition border ${
                !cuisineFilter
                  ? 'bg-[#355C36] border-[#355C36] text-white'
                  : 'bg-[#F7F9F4] border-[#E9EDE5] text-[#30362F] hover:border-[#75B64A]'
              }`}
            >
              All Cuisines
            </button>
            {cuisines.map((c) => (
              <button
                key={c}
                onClick={() => onChangeCuisine(cuisineFilter === c ? '' : c)}
                className={`shrink-0 px-4 py-1.5 rounded-full text-xs font-medium transition border ${
                  cuisineFilter === c
                    ? 'bg-[#355C36] border-[#355C36] text-white'
                    : 'bg-[#F7F9F4] border-[#E9EDE5] text-[#30362F] hover:border-[#75B64A]'
                }`}
              >
                {c}
              </button>
            ))}
          </div>

          <label className="inline-flex items-center gap-2 text-xs text-[#30362F] cursor-pointer shrink-0">
            <input
              type="checkbox"
              checked={onlyOpen}
              onChange={(e) => onChangeOnlyOpen(e.target.checked)}
              className="accent-[#75B64A] w-4 h-4 rounded"
            />
            <span>Open only</span>
          </label>
        </div>
      </div>

      {/* Results Count */}
      <div className="flex items-center justify-between text-xs text-[#858B80]">
        <span>
          Showing <strong className="text-[#30362F]">{sorted.length}</strong> restaurant{sorted.length === 1 ? '' : 's'}
          {cityFilter ? ` in ${cityFilter}` : ''}
          {cuisineFilter ? ` • ${cuisineFilter}` : ''}
        </span>
        {(cuisineFilter || searchQuery || dietFilter) && (
          <button
            onClick={() => {
              onChangeCuisine('');
              onChangeSearch('');
              onChangeDiet('');
            }}
            className="text-[#355C36] font-medium hover:underline"
          >
            Clear filters
          </button>
        )}
      </div>

      {/* Grid */}
      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
          {[1, 2, 3, 4, 5, 6].map((n) => (
            <div key={n} className="h-80 rounded-3xl bg-white border border-[#E9EDE5] animate-pulse" />
          ))}
        </div>
      ) : sorted.length === 0 ? (
        <div className="bg-white border border-[#E9EDE5] rounded-3xl p-12 text-center shadow-card">
          <p className="font-display text-lg font-medium text-[#30362F]">No matching restaurants found</p>
          <p className="text-sm text-[#858B80] mt-1">
            Try clearing a cuisine or diet filter, or switch to another city.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
          {sorted.map((r) => (
            <SpotlightCard
              key={r.id}
              theme="light"
              spotlightColor="#75B64A"
              intensity={0.42}
              spotlightSize={290}
              softness={0.75}
              borderGlow={0.85}
              proximity={95}
              grain={0.04}
              flare
              style={{ '--spotlight-card-border': '#E9EDE5' } as React.CSSProperties}
              className="group h-full rounded-3xl hover:-translate-y-0.5 transition duration-300"
            >
              <button
                onClick={() => onOpenRestaurant(r)}
                className="w-full h-full text-left flex flex-col bg-transparent"
              >
              <div className="relative aspect-[16/10] overflow-hidden bg-[#F7F9F4]">
                <DishImage
                  src={getRestaurantImage(r)}
                  alt={r.name}
                  className="w-full h-full object-cover group-hover:scale-105 transition duration-500"
                />
                <span
                  className={`absolute top-3 left-3 text-[11px] font-medium px-3 py-1 rounded-full ${
                    r.is_open ? 'bg-white/95 text-[#355C36]' : 'bg-[#30362F]/85 text-white'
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
                <div className="flex items-center justify-between text-[11px] mb-1">
                  <span className="text-[#75B64A] font-semibold uppercase tracking-wide">{r.cuisine}</span>
                  <span className="text-[#858B80]">{r.city} • {formatPriceBand(r.price_band)}</span>
                </div>
                <h3 className="font-display text-lg font-medium text-[#30362F] group-hover:text-[#355C36] transition">
                  {r.name}
                </h3>
                <p className="text-xs text-[#858B80] mt-1.5 line-clamp-2 leading-relaxed">
                  {r.description}
                </p>

                {r.data_safety_warning && (
                  <div className="mt-2.5 inline-flex items-center gap-1 text-[10px] px-2.5 py-1 rounded-full bg-[#FBF4DE] border border-[#F4D58B] text-[#6B5016] self-start">
                    <ShieldAlert className="w-3 h-3" /> Untrusted text sanitized
                  </div>
                )}

                <div className="mt-auto pt-4 mt-4 border-t border-[#E9EDE5]/80 flex items-center justify-between text-xs">
                  <span className="inline-flex items-center gap-1 text-[#858B80]">
                    <Clock className="w-3.5 h-3.5 text-[#75B64A]" />
                    {r.estimated_eta_minutes ? `${r.estimated_eta_minutes} min` : r.open_hours}
                  </span>
                  <span className="inline-flex items-center gap-1 font-medium text-[#355C36] group-hover:text-[#75B64A] transition">
                    <span>
                      {r.is_open ? `${r.matching_safe_dishes ?? 25} safe dishes` : 'View menu'}
                    </span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </span>
                </div>
              </div>
              </button>
            </SpotlightCard>
          ))}
        </div>
      )}
    </div>
  );
}
