import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  Plus,
  Radio,
  Search,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Users,
} from 'lucide-react';
import { api, apiUrl, getGroupGuestToken, setGroupGuestToken } from '../api';
import { getDishFallbackImage, getDishImage } from '../lib/media';
import { GroupCatalogDish, GroupOrderState, GroupSummaryItem, Order, OrderPreview, User } from '../types';
import { DietDot, LeafAccent } from './Botanicals';
import DishImage from './DishImage';

const ALLERGENS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish'];
const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];

interface Props {
  user: User | null;
  activeInviteToken: string | null;
  onSelectGroupToken: (token: string | null) => void;
  onOrderPlaced?: (orders: Order[]) => void;
  onToast: (kind: 'ok' | 'err', msg: string) => void;
}

export default function GroupOrderPage({
  user,
  activeInviteToken,
  onSelectGroupToken,
  onOrderPlaced,
  onToast,
}: Props) {
  const [myGroups, setMyGroups] = useState<GroupSummaryItem[]>([]);
  const [title, setTitle] = useState('Weekend Team Feast');
  const [city, setCity] = useState(user?.profile?.preferred_city || 'Bengaluru');
  const [budgetLimit, setBudgetLimit] = useState('');

  const [group, setGroup] = useState<GroupOrderState | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sseLive, setSseLive] = useState(false);
  const [busy, setBusy] = useState(false);

  // Join form (safe guest or authenticated friend)
  const [joinName, setJoinName] = useState(user?.full_name || '');
  const [joinDiet, setJoinDiet] = useState<string>(user?.profile?.diet || 'veg');
  const [joinAllergens, setJoinAllergens] = useState<string[]>(user?.profile?.allergens || []);

  // Dish browser inside the group
  const [dishQuery, setDishQuery] = useState('');
  const [catalog, setCatalog] = useState<GroupCatalogDish[]>([]);

  // Owner checkout preview
  const [preview, setPreview] = useState<OrderPreview | null>(null);

  useEffect(() => {
    if (user && !activeInviteToken) {
      api.listGroups().then(setMyGroups).catch(() => {});
    }
  }, [user, activeInviteToken]);

  const loadGroup = useCallback(async (token: string) => {
    setLoading(true);
    setError(null);
    try {
      const g = await api.getGroup(token);
      setGroup(g);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load group order');
    } finally {
      setLoading(false);
    }
  }, []);

  const loadCatalog = useCallback(async (token: string, q?: string) => {
    try {
      const res = await api.groupCatalog(token, q);
      setCatalog(res.dishes);
    } catch {
      // ignore
    }
  }, []);

  // Live SSE updates + reliable 10s polling fallback
  useEffect(() => {
    if (!activeInviteToken) {
      setGroup(null);
      setPreview(null);
      setSseLive(false);
      return;
    }
    loadGroup(activeInviteToken);
    loadCatalog(activeInviteToken);

    const es = new EventSource(apiUrl(`/api/groups/${encodeURIComponent(activeInviteToken)}/events`));
    es.onopen = () => setSseLive(true);
    es.onerror = () => setSseLive(false);
    es.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg.type === 'group_connected') setSseLive(true);
        if (msg.group) {
          // Re-fetch with viewer token so `viewer` and `can_edit` stay accurate
          api.getGroup(activeInviteToken).then(setGroup).catch(() => {});
        }
      } catch {
        // ignore keepalive
      }
    };

    const poll = window.setInterval(() => {
      api.getGroup(activeInviteToken).then(setGroup).catch(() => {});
    }, 10000);

    return () => {
      es.close();
      window.clearInterval(poll);
      setSseLive(false);
    };
  }, [activeInviteToken, loadGroup, loadCatalog]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;
    setBusy(true);
    try {
      const created = await api.createGroup({
        title: title.trim() || 'Group Feast',
        city,
        budget_limit: budgetLimit ? parseInt(budgetLimit, 10) : null,
      });
      onSelectGroupToken(created.invite_token);
      window.history.replaceState({}, '', `/group/${created.invite_token}`);
      onToast('ok', 'Group order link created! Share it with friends.');
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Failed to create group');
    } finally {
      setBusy(false);
    }
  };

  const handleJoin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeInviteToken || !joinName.trim()) return;
    setBusy(true);
    try {
      const res = await api.joinGroup(activeInviteToken, {
        display_name: joinName.trim(),
        diet: joinDiet,
        allergens: joinAllergens,
      });
      if (res.guest_token) setGroupGuestToken(activeInviteToken, res.guest_token);
      setGroup(res.group);
      loadCatalog(activeInviteToken, dishQuery);
      onToast('ok', `Joined "${res.group.title}" with your dietary rules!`);
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Could not join group');
    } finally {
      setBusy(false);
    }
  };

  const handleAddDish = async (dishId: string) => {
    if (!activeInviteToken) return;
    setBusy(true);
    try {
      const updated = await api.addGroupItem(activeInviteToken, { dish_id: dishId, quantity: 1 });
      setGroup(updated);
      setPreview(null);
      onToast('ok', 'Added item to shared group basket');
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Blocked by participant safety check');
    } finally {
      setBusy(false);
    }
  };

  const handleRemoveItem = async (itemId: string) => {
    if (!activeInviteToken) return;
    setBusy(true);
    try {
      const updated = await api.removeGroupItem(activeInviteToken, itemId);
      setGroup(updated);
      setPreview(null);
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Could not remove item');
    } finally {
      setBusy(false);
    }
  };

  const handlePreview = async () => {
    if (!activeInviteToken) return;
    setBusy(true);
    try {
      const p = await api.previewGroup(activeInviteToken);
      setPreview(p);
      onToast('ok', `Group confirmation ID ${p.confirmation_id} ready`);
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Group preview failed');
    } finally {
      setBusy(false);
    }
  };

  const handleCheckout = async () => {
    if (!activeInviteToken || !preview) return;
    setBusy(true);
    try {
      const res = await api.placeGroupOrder(
        activeInviteToken,
        preview.confirmation_id,
        preview.requires_high_value_confirm
      );
      setPreview(null);
      loadGroup(activeInviteToken);
      onToast('ok', `Group checkout ${res.checkout_id} placed (${res.restaurant_orders.length} restaurant orders)!`);
      if (onOrderPlaced) onOrderPlaced(res.restaurant_orders);
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Group checkout failed');
    } finally {
      setBusy(false);
    }
  };

  const copyShareUrl = () => {
    if (!group) return;
    const url = `${window.location.origin}/group/${group.invite_token}`;
    navigator.clipboard?.writeText(url).then(
      () => onToast('ok', 'Share link copied to clipboard!'),
      () => onToast('err', `Copy manually: ${url}`)
    );
  };

  // Landing view: create or open a group
  if (!activeInviteToken) {
    return (
      <div className="space-y-8 max-w-4xl mx-auto">
        <div className="rounded-4xl bg-[#DCEFD0] px-6 sm:px-10 py-8 sm:py-10 relative overflow-hidden">
          <LeafAccent className="w-44 h-44 absolute -right-6 -top-8 opacity-75" />
          <div className="relative z-10 max-w-2xl">
            <div className="text-xs text-[#355C36]/80 font-medium mb-2">Home &nbsp;/&nbsp; Group Ordering</div>
            <h1 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">
              Order Together, <span className="font-medium text-[#355C36]">Stay Safe</span>
            </h1>
            <p className="text-sm text-[#355C36]/85 mt-2 leading-relaxed">
              Share one secure link with friends. Everyone keeps their own dietary and allergen rules, adds dishes across multiple restaurants, and only the host confirms final checkout.
            </p>
          </div>
        </div>

        <form onSubmit={handleCreate} className="bg-white border border-[#E9EDE5] rounded-3xl p-6 sm:p-8 shadow-card space-y-5">
          <h2 className="font-display text-lg font-medium text-[#30362F] flex items-center gap-2">
            <Users className="w-5 h-5 text-[#75B64A]" /> Start a New Group Order
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Group title"
              className="sm:col-span-1 px-4 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F] focus:border-[#75B64A] outline-none"
            />
            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="px-4 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F] focus:border-[#75B64A] outline-none"
            >
              {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <input
              type="number"
              value={budgetLimit}
              onChange={(e) => setBudgetLimit(e.target.value)}
              placeholder="Group budget ₹ (optional)"
              className="px-4 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F] focus:border-[#75B64A] outline-none"
            />
          </div>
          <button
            disabled={busy || !user}
            className="px-7 py-3 rounded-full bg-[#355C36] hover:bg-[#75B64A] text-white text-sm font-medium transition shadow-card disabled:opacity-50"
          >
            Create Shareable Group Link
          </button>
        </form>

        {myGroups.length > 0 && (
          <div className="bg-white border border-[#E9EDE5] rounded-3xl p-6 shadow-card space-y-3">
            <h3 className="font-display text-base font-medium text-[#30362F]">Your Recent Groups</h3>
            <div className="space-y-2.5">
              {myGroups.map((g) => (
                <button
                  key={g.group_id}
                  onClick={() => {
                    onSelectGroupToken(g.invite_token);
                    window.history.replaceState({}, '', `/group/${g.invite_token}`);
                  }}
                  className="w-full p-4 rounded-2xl bg-[#F7F9F4] hover:bg-[#E9F2E3] border border-[#E9EDE5] flex flex-wrap items-center justify-between gap-2 text-left transition"
                >
                  <div>
                    <div className="font-medium text-sm text-[#30362F]">{g.title}</div>
                    <div className="text-xs text-[#858B80]">
                      {g.city} • {g.participant_count} participant{g.participant_count === 1 ? '' : 's'} • {g.item_count} item{g.item_count === 1 ? '' : 's'}
                    </div>
                  </div>
                  <span className="text-xs font-medium px-3 py-1 rounded-full bg-white border border-[#DCEFD0] text-[#355C36]">
                    {g.status}
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }

  if (loading && !group) {
    return (
      <div className="bg-white border border-[#E9EDE5] rounded-3xl p-14 text-center shadow-card">
        <div className="w-12 h-12 mx-auto rounded-full bg-[#E9F2E3] border-2 border-[#75B64A]/30 border-t-[#355C36] animate-spin mb-3" />
        <p className="text-sm text-[#858B80]">Loading shared group order…</p>
      </div>
    );
  }

  if (error || !group) {
    return (
      <div className="bg-[#FDF1EE] border border-[#ECC3B9] rounded-3xl p-10 text-center max-w-lg mx-auto">
        <AlertTriangle className="w-8 h-8 text-[#A44636] mx-auto mb-2" />
        <h2 className="font-display text-lg font-medium text-[#30362F]">Group link unavailable</h2>
        <p className="text-xs text-[#A44636] mt-1">{error || 'Group not found'}</p>
        <button
          onClick={() => {
            onSelectGroupToken(null);
            window.history.replaceState({}, '', '/');
          }}
          className="mt-5 px-5 py-2 rounded-full bg-[#355C36] text-white text-xs font-medium"
        >
          Back to Twiggy Genie
        </button>
      </div>
    );
  }

  const shareUrl = `${window.location.origin}/group/${group.invite_token}`;
  const isOwner = Boolean(group.viewer?.is_owner);
  const needsJoin = !group.viewer && group.status === 'OPEN';
  const hasGuestTok = Boolean(getGroupGuestToken(group.invite_token));

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="rounded-4xl bg-[#DCEFD0] px-6 sm:px-10 py-8 relative overflow-hidden">
        <LeafAccent className="w-44 h-44 absolute -right-6 -top-8 opacity-75" />
        <div className="relative z-10 flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="text-xs text-[#355C36]/80 font-medium mb-1">
              Group Order • {group.city} • {group.status}
              {hasGuestTok && !user ? ' • Guest session (isolated)' : ''}
            </div>
            <h1 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">{group.title}</h1>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button
                onClick={copyShareUrl}
                className="inline-flex items-center gap-1.5 text-xs px-4 py-2 rounded-full bg-white text-[#355C36] font-medium border border-[#C9E1BA] shadow-sm"
              >
                <Copy className="w-3.5 h-3.5 text-[#75B64A]" /> Copy Invite Link
              </button>
              <span className="hidden sm:inline font-mono text-[11px] text-[#355C36]/80 bg-white/60 px-3 py-1.5 rounded-full">
                {shareUrl}
              </span>
            </div>
          </div>

          <span className="inline-flex items-center gap-1.5 text-xs px-3.5 py-1.5 rounded-full bg-white text-[#355C36] font-medium border border-[#C9E1BA]">
            <Radio className={`w-3.5 h-3.5 ${sseLive ? 'text-[#75B64A] animate-pulse' : 'text-[#858B80]'}`} />
            {sseLive ? 'Live SSE' : 'Polling (10s)'}
          </span>
        </div>
      </div>

      {/* Safety Warnings Across Participants */}
      {group.safety_issues.length > 0 && (
        <div className="rounded-2xl bg-[#FDF1EE] border border-[#ECC3B9] p-4 text-xs text-[#A44636] space-y-1">
          <div className="font-semibold flex items-center gap-1.5">
            <ShieldAlert className="w-4 h-4" /> Participant Safety Conflicts Detected
          </div>
          {group.safety_issues.map((s, idx) => (
            <div key={idx}>• <strong>{s.participant_name}</strong> — {s.dish_name}: {s.reason}</div>
          ))}
        </div>
      )}

      {/* Guest / Friend Join Form */}
      {needsJoin && (
        <form onSubmit={handleJoin} className="bg-white border border-[#DCEFD0] rounded-3xl p-6 shadow-card space-y-4">
          <h2 className="font-display text-lg font-medium text-[#30362F]">Join this Group Basket</h2>
          <p className="text-xs text-[#858B80]">
            Your dietary &amp; allergen rules are enforced strictly for every dish you add. Guests never access the host&apos;s account, address, or order history.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <input
              required
              value={joinName}
              onChange={(e) => setJoinName(e.target.value)}
              placeholder="Your display name"
              className="px-4 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F]"
            />
            <select
              value={joinDiet}
              onChange={(e) => setJoinDiet(e.target.value)}
              className="px-4 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-sm text-[#30362F]"
            >
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="egg">Eggetarian</option>
              <option value="nonveg">Non-Vegetarian</option>
            </select>
          </div>
          <div className="flex flex-wrap gap-2">
            {ALLERGENS.map((a) => {
              const active = joinAllergens.includes(a);
              return (
                <button
                  type="button"
                  key={a}
                  onClick={() => setJoinAllergens((p) => (active ? p.filter((x) => x !== a) : [...p, a]))}
                  className={`px-3 py-1 rounded-full text-xs border capitalize ${
                    active ? 'bg-[#FDF1EE] border-[#E0A99C] text-[#A44636] font-medium' : 'bg-[#F7F9F4] border-[#E9EDE5] text-[#858B80]'
                  }`}
                >
                  {a.replace('_', ' ')}
                </button>
              );
            })}
          </div>
          <button disabled={busy} className="px-6 py-2.5 rounded-full bg-[#355C36] text-white text-sm font-medium">
            Join Group Basket
          </button>
        </form>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Dish Browser (scoped to viewer's own diet & allergens) */}
        <div className="lg:col-span-7 bg-white border border-[#E9EDE5] rounded-3xl p-5 sm:p-6 shadow-card space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-lg font-medium text-[#30362F]">Add Dishes ({group.city})</h2>
            {group.viewer && (
              <span className="text-[11px] px-3 py-1 rounded-full bg-[#E9F2E3] text-[#355C36]">
                Rules: {group.viewer.diet}
                {group.viewer.allergens.length ? ` • no ${group.viewer.allergens.join(', ')}` : ''}
              </span>
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              loadCatalog(group.invite_token, dishQuery);
            }}
            className="flex gap-2"
          >
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-[#858B80] absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                value={dishQuery}
                onChange={(e) => setDishQuery(e.target.value)}
                placeholder="Search dishes or restaurants…"
                className="w-full pl-10 pr-4 py-2 rounded-full bg-[#F7F9F4] border border-[#E9EDE5] text-sm"
              />
            </div>
            <button className="px-4 py-2 rounded-full bg-[#355C36] text-white text-xs font-medium">Search</button>
          </form>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-h-[520px] overflow-y-auto pr-1">
            {catalog.map((d) => (
              <div key={d.id} className="p-3 rounded-2xl bg-[#F7F9F4] border border-[#E9EDE5] flex flex-col gap-2">
                <div className="flex items-start gap-2.5">
                  <DishImage
                    src={getDishImage(d)}
                    fallbackSrc={getDishFallbackImage(d)}
                    alt={d.name}
                    className="w-12 h-12 rounded-xl object-cover bg-white border border-[#E9EDE5] shrink-0"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-1.5 min-w-0">
                        <DietDot vegType={d.veg_type} />
                        <span className="text-sm font-medium text-[#30362F] truncate">{d.name}</span>
                      </div>
                      <span className="text-sm font-semibold text-[#355C36] shrink-0">₹{d.price}</span>
                    </div>
                    <div className="text-[11px] text-[#858B80] truncate mt-0.5">{d.restaurant_name} • {d.cuisine}</div>
                  </div>
                </div>
                <div className="flex items-center justify-between">
                  <span className={`text-[10px] ${d.safe_for_user ? 'text-[#5E9A38]' : 'text-[#A44636]'}`}>
                    {d.safe_for_user ? 'Safe for you' : 'Blocked by your rules'}
                  </span>
                  <button
                    disabled={busy || !group.viewer || group.status !== 'OPEN'}
                    onClick={() => handleAddDish(d.id)}
                    className={`px-3 py-1 rounded-full text-xs font-medium inline-flex items-center gap-1 ${
                      d.safe_for_user
                        ? 'bg-[#355C36] text-white hover:bg-[#75B64A]'
                        : 'bg-[#FDF1EE] text-[#A44636] border border-[#ECC3B9]'
                    } disabled:opacity-40`}
                  >
                    <Plus className="w-3 h-3" /> Add
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Shared Basket + Participants + Owner Checkout */}
        <div className="lg:col-span-5 space-y-5">
          <div className="bg-white border border-[#E9EDE5] rounded-3xl p-5 shadow-card space-y-3">
            <h3 className="font-display text-base font-medium text-[#30362F] flex items-center gap-2">
              <Users className="w-4 h-4 text-[#75B64A]" /> Participants ({group.participant_count})
            </h3>
            <div className="space-y-2">
              {group.participants.map((p) => (
                <div key={p.participant_id} className="p-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] flex items-center justify-between text-xs">
                  <div>
                    <div className="font-medium text-[#30362F]">
                      {p.display_name} {p.is_owner ? '(Host)' : p.is_guest ? '(Guest)' : ''}
                    </div>
                    <div className="text-[10px] text-[#858B80]">
                      {p.diet}{p.allergens.length ? ` • no ${p.allergens.join(', ')}` : ''}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="font-semibold text-[#355C36]">₹{p.estimated_total_share}</div>
                    <div className="text-[10px] text-[#858B80]">{p.item_count} item{p.item_count === 1 ? '' : 's'}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white border border-[#E9EDE5] rounded-3xl p-5 shadow-card space-y-4">
            <h3 className="font-display text-base font-medium text-[#30362F]">Shared Multi-Restaurant Basket</h3>
            {group.items.length === 0 ? (
              <p className="text-xs text-[#858B80] py-4 text-center">No items added yet.</p>
            ) : (
              <div className="space-y-3">
                {group.restaurants.map((g) => (
                  <div key={g.restaurant.id} className="p-3 rounded-xl bg-[#F7F9F4] border border-[#DCEFD0] space-y-2 text-xs">
                    <div className="flex justify-between font-semibold text-[#30362F]">
                      <span>{g.restaurant.name}</span>
                      <span className="text-[#355C36]">₹{g.total_amount}</span>
                    </div>
                    {g.items.map((it) => (
                      <div key={it.id} className="flex items-center justify-between gap-2 text-[#30362F]">
                        <div className="flex items-center gap-2 min-w-0">
                          <DishImage
                            src={getDishImage({ name: it.name, veg_type: it.veg_type as 'veg' | 'egg' | 'nonveg' })}
                            fallbackSrc={getDishFallbackImage({ name: it.name, veg_type: it.veg_type as 'veg' | 'egg' | 'nonveg' })}
                            alt={it.name}
                            className="w-8 h-8 rounded-lg object-cover bg-white border border-[#E9EDE5] shrink-0"
                          />
                          <div className="min-w-0">
                            <div className="truncate">{it.quantity}× {it.name}</div>
                            <div className="text-[10px] text-[#858B80]">Added by {it.participant_name}</div>
                          </div>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <span>₹{it.line_total}</span>
                          {it.can_edit && group.status === 'OPEN' && (
                            <button onClick={() => handleRemoveItem(it.id)} aria-label="Remove item" className="text-[#858B80] hover:text-[#A44636]">
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                ))}

                <div className="p-3 rounded-xl bg-[#E9F2E3] text-xs space-y-1">
                  <div className="flex justify-between"><span>Subtotal</span><span>₹{group.subtotal}</span></div>
                  <div className="flex justify-between"><span>Delivery + Tax</span><span>₹{group.delivery_fee + group.tax}</span></div>
                  <div className="flex justify-between font-semibold text-sm text-[#355C36] pt-1 border-t border-[#DCEFD0]">
                    <span>Group Total</span><span>₹{group.total_amount}</span>
                  </div>
                </div>
              </div>
            )}

            {isOwner && group.status === 'OPEN' && group.items.length > 0 && (
              <div className="space-y-3 pt-2 border-t border-[#E9EDE5]">
                {!preview ? (
                  <button
                    disabled={busy}
                    onClick={handlePreview}
                    className="w-full py-3 rounded-full bg-[#355C36] text-white text-xs font-medium inline-flex items-center justify-center gap-1.5"
                  >
                    <ShieldCheck className="w-4 h-4" /> Preview Group Checkout
                  </button>
                ) : (
                  <div className="space-y-2 text-xs">
                    <div className="p-3 rounded-xl bg-[#E9F2E3] border border-[#C9E1BA] text-[#355C36]">
                      <div className="font-semibold flex items-center gap-1">
                        <CheckCircle2 className="w-3.5 h-3.5" /> All participant rules passed
                      </div>
                      <div className="font-mono text-[10px] mt-1 break-all">{preview.confirmation_id}</div>
                    </div>
                    <button
                      disabled={busy}
                      onClick={handleCheckout}
                      className={`w-full py-3 rounded-full text-white text-xs font-medium ${
                        preview.requires_high_value_confirm ? 'bg-[#B8891F]' : 'bg-[#75B64A]'
                      }`}
                    >
                      {preview.requires_high_value_confirm
                        ? `Double-Confirm & Place Group Order (₹${preview.total_amount})`
                        : `Approve & Place Group Order (₹${preview.total_amount})`}
                    </button>
                  </div>
                )}
              </div>
            )}
            {!isOwner && group.status === 'OPEN' && (
              <p className="text-[11px] text-[#858B80] text-center">
                Only the group host can preview and place the final checkout.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
