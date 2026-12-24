import React, { useEffect, useState } from 'react';
import { ArrowRight, CheckCircle2, ShieldCheck, Sparkles } from 'lucide-react';
import { api, setToken } from '../api';
import { User } from '../types';
import { BrandLogo, LeafAccent } from './Botanicals';
import Lightfall from './Lightfall';
import ReflectiveCard from './ReflectiveCard';

interface Props {
  onAuthenticated: (user: User) => void;
  signedOut?: boolean;
}

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
const ALLERGENS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish'];

export default function AuthModal({ onAuthenticated, signedOut = false }: Props) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [diet, setDiet] = useState('veg');
  const [city, setCity] = useState('Bengaluru');
  const [allergens, setAllergens] = useState<string[]>(['peanut']);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setError('');
  }, [mode]);

  const toggleAllergen = (a: string) =>
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res =
        mode === 'login'
          ? await api.login(email, password)
          : await api.register({
              email,
              password,
              full_name: fullName || 'Food Lover',
              diet,
              allergens,
              city,
            });
      setToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="relative min-h-screen bg-[#F7F9F4] flex items-center justify-center p-4 sm:p-6">
      <div className="fixed inset-0 z-0 pointer-events-none" aria-hidden="true">
        <Lightfall
          colors={['#75B64A', '#355C36', '#5E9A38']}
          backgroundColor="#F7F9F4"
          speed={0.3}
          streakCount={2}
          streakWidth={0.8}
          twinkle={0.3}
          backgroundGlow={0}
          headGlow={0.6}
          bloom={0.35}
          opacity={0.75}
          mouseInteraction
          holdToWarp
          intro
          lightMode
        />
      </div>
      <div className="relative z-10 w-full max-w-5xl">
        <ReflectiveCard
          engine="webgl"
          flush
          theme="light"
          tint="#f4faf0"
          metalness={0.85}
          roughness={0.28}
          blurStrength={6}
          shine={0.95}
          bevel={3}
          glare={0.45}
          enableTilt
          tiltStrength={4}
          width="100%"
          height="auto"
          radius={32}
        >
        <div className="w-full border border-[#E9EDE5]/80 rounded-4xl overflow-hidden grid grid-cols-1 lg:grid-cols-12">
        {/* Left Botanical Editorial Panel */}
        <div className="hidden lg:flex lg:col-span-6 bg-[#DCEFD0]/85 backdrop-blur-sm p-10 flex-col justify-between relative overflow-hidden">
          <LeafAccent className="w-56 h-56 absolute -top-8 -right-8 opacity-90" />
          <LeafAccent className="w-44 h-44 absolute -bottom-10 -left-10 rotate-180 opacity-70" />

          <div className="relative z-10 flex items-center gap-3">
            <BrandLogo size={42} />
            <div>
              <div className="font-display font-semibold text-[#30362F] text-lg leading-tight">
                Twiggy Genie
              </div>
              <div className="text-xs text-[#355C36]/80">Personalised food ordering</div>
            </div>
          </div>

          <div className="relative z-10 my-8">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-widest text-[#355C36] bg-white/65 px-3 py-1 rounded-full mb-4">
              <Sparkles className="w-3.5 h-3.5 text-[#75B64A]" /> Thoughtful Ordering
            </span>
            <h1 className="font-display font-light text-4xl leading-[1.15] text-[#30362F]">
              Good Food,
              <br />
              <span className="font-medium text-[#355C36]">Made Personal.</span>
            </h1>
            <p className="text-sm text-[#355C36]/85 mt-4 leading-relaxed max-w-sm">
              Discover open restaurants curated around your diet, allergies, and budget — with every safeguard verified before checkout.
            </p>

            <div className="mt-7 rounded-3xl overflow-hidden border border-white/70 shadow-card bg-[#E9F2E3] aspect-[4/3]">
              <img
                src="/images/hero-bowl.jpg"
                alt="Fresh wholesome food bowl"
                className="w-full h-full object-cover"
              />
            </div>
          </div>

          <div className="relative z-10 flex items-center gap-4 text-xs text-[#355C36]">
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-[#75B64A]" /> 120 Restaurants
            </span>
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-[#75B64A]" /> 3,000 Dishes
            </span>
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-[#75B64A]" /> Verified Safety
            </span>
          </div>
        </div>

        {/* Right Form Panel */}
        <div className="lg:col-span-6 p-7 sm:p-10 flex flex-col justify-center bg-white/85 backdrop-blur-sm">
          {signedOut && mode === 'login' && (
            <div className="mb-5 flex items-center gap-2 rounded-2xl bg-[#E9F2E3] border border-[#DCEFD0] px-4 py-2.5 text-xs font-medium text-[#355C36]">
              <CheckCircle2 className="w-4 h-4 text-[#75B64A] shrink-0" />
              <span>You have been signed out safely. Sign back in anytime.</span>
            </div>
          )}
          <div className="lg:hidden flex items-center gap-3 mb-6">
            <BrandLogo size={38} />
            <div>
              <div className="font-display font-semibold text-[#30362F] text-lg leading-tight">Twiggy Genie</div>
              <div className="text-xs text-[#858B80]">Good Food, Made Personal</div>
            </div>
          </div>

          <h2 className="font-display text-2xl sm:text-3xl font-light text-[#30362F]">
            {mode === 'login' ? (
              <>Welcome <span className="font-medium text-[#355C36]">back</span></>
            ) : (
              <>Create your <span className="font-medium text-[#355C36]">account</span></>
            )}
          </h2>
          <p className="text-sm text-[#858B80] mt-1.5">
            {mode === 'login'
              ? 'Sign in to explore personalised menus and your saved safety profile.'
              : 'Set your dietary preferences and allergies once — enforced on every order.'}
          </p>

          <div className="flex gap-1.5 p-1 bg-[#F7F9F4] border border-[#E9EDE5] rounded-2xl mt-6 mb-6">
            <button
              type="button"
              onClick={() => setMode('login')}
              className={`flex-1 py-2 text-sm font-medium rounded-xl transition ${
                mode === 'login'
                  ? 'bg-white text-[#355C36] shadow-card border border-[#E9EDE5]'
                  : 'text-[#858B80] hover:text-[#30362F]'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setMode('register')}
              className={`flex-1 py-2 text-sm font-medium rounded-xl transition ${
                mode === 'register'
                  ? 'bg-white text-[#355C36] shadow-card border border-[#E9EDE5]'
                  : 'text-[#858B80] hover:text-[#30362F]'
              }`}
            >
              Create Account
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <div>
                <label className="block text-xs font-medium text-[#30362F] mb-1.5">Full Name</label>
                <input
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                  placeholder="Priya Nair"
                  className="w-full px-4 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-[#30362F] text-sm focus:bg-white focus:border-[#75B64A] focus:ring-2 focus:ring-[#DCEFD0] outline-none transition"
                />
              </div>
            )}
            <div>
              <label className="block text-xs font-medium text-[#30362F] mb-1.5">Email Address</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                className="w-full px-4 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-[#30362F] text-sm focus:bg-white focus:border-[#75B64A] focus:ring-2 focus:ring-[#DCEFD0] outline-none transition"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#30362F] mb-1.5">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="w-full px-4 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-[#30362F] text-sm focus:bg-white focus:border-[#75B64A] focus:ring-2 focus:ring-[#DCEFD0] outline-none transition"
              />
            </div>

            {mode === 'register' && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-[#30362F] mb-1.5">Diet Preference</label>
                    <select
                      value={diet}
                      onChange={(e) => setDiet(e.target.value)}
                      className="w-full px-3.5 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-[#30362F] text-sm focus:bg-white focus:border-[#75B64A] outline-none"
                    >
                      <option value="veg">Vegetarian</option>
                      <option value="jain">Jain</option>
                      <option value="egg">Eggetarian</option>
                      <option value="nonveg">Non-Veg</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-[#30362F] mb-1.5">City</label>
                    <select
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="w-full px-3.5 py-2.5 rounded-xl bg-[#F7F9F4] border border-[#E9EDE5] text-[#30362F] text-sm focus:bg-white focus:border-[#75B64A] outline-none"
                    >
                      {CITIES.map((c) => (
                        <option key={c} value={c}>{c}</option>
                      ))}
                    </select>
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#30362F] mb-2">Allergens to Avoid</label>
                  <div className="flex flex-wrap gap-1.5">
                    {ALLERGENS.map((a) => (
                      <button
                        type="button"
                        key={a}
                        onClick={() => toggleAllergen(a)}
                        className={`px-3 py-1 rounded-full text-xs border transition capitalize ${
                          allergens.includes(a)
                            ? 'bg-[#FDF1EE] border-[#E0A99C] text-[#A44636] font-medium'
                            : 'bg-[#F7F9F4] border-[#E9EDE5] text-[#858B80] hover:border-[#75B64A]/50'
                        }`}
                      >
                        {a.replace('_', ' ')}
                      </button>
                    ))}
                  </div>
                </div>
              </>
            )}

            {error && (
              <div className="text-xs text-[#A44636] bg-[#FDF1EE] border border-[#ECC3B9] rounded-xl px-3.5 py-2.5">
                {error}
              </div>
            )}

            <button
              disabled={loading}
              className="w-full py-3 rounded-full bg-[#355C36] hover:bg-[#2B4B2C] text-white font-medium text-sm flex items-center justify-center gap-2 transition shadow-card disabled:opacity-60"
            >
              <span>{loading ? 'Please wait...' : mode === 'login' ? 'Sign In to Twiggy Genie' : 'Create Account'}</span>
              {!loading && <ArrowRight className="w-4 h-4" />}
            </button>
          </form>

          <div className="mt-6 p-4 rounded-2xl bg-[#E9F2E3]/70 border border-[#DCEFD0] text-xs text-[#355C36] space-y-2">
            <div className="flex items-center gap-2 font-medium">
              <ShieldCheck className="w-4 h-4 text-[#75B64A] shrink-0" />
              <span>New to Twiggy Genie?</span>
            </div>
            <p className="text-[11px] text-[#355C36]/85 pl-6 leading-relaxed">
              No hardcoded credentials are shipped in production.{' '}
              <button
                type="button"
                onClick={() => setMode('register')}
                className="font-semibold underline hover:text-[#264227]"
              >
                Create your account
              </button>{' '}
              in seconds to save your diet, allergens, and budget — enforced deterministically on every order.
            </p>
          </div>
        </div>
        </div>
        </ReflectiveCard>
      </div>
    </div>
  );
}
