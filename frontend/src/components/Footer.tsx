import { ArrowUpRight, ShieldCheck } from 'lucide-react';
import { BrandLogo, LeafAccent } from './Botanicals';

interface Props {
  onNavigate: (view: 'home' | 'restaurants' | 'explore' | 'about' | 'blog' | 'faq' | 'chat' | 'cart' | 'orders' | 'eval' | 'profile') => void;
  onSelectCuisine: (cuisine: string) => void;
}

export default function Footer({ onNavigate, onSelectCuisine }: Props) {
  return (
    <footer className="mt-20 bg-[#E9F2E3] border-t border-[#DCEFD0] relative overflow-hidden">
      <LeafAccent className="w-56 h-56 absolute -right-12 -bottom-12 opacity-60" />

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-14 lg:py-16 relative z-10">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-10 lg:gap-8">
          {/* Brand Column */}
          <div className="lg:col-span-4 space-y-4">
            <button
              onClick={() => onNavigate('home')}
              className="flex items-center gap-3 text-left group"
            >
              <BrandLogo size={40} />
              <div>
                <div className="font-display font-semibold text-[#30362F] text-lg leading-tight group-hover:text-[#355C36] transition">
                  Twiggy Genie
                </div>
                <div className="text-xs text-[#355C36]/75">Good Food, Made Personal</div>
              </div>
            </button>
            <p className="text-sm text-[#355C36]/80 leading-relaxed max-w-xs">
              AI-powered restaurant discovery and personalised food ordering with deterministic dietary, allergen, budget, and confirmation safeguards built into every order.
            </p>
            <div className="inline-flex items-center gap-2 text-xs text-[#355C36] bg-white/75 border border-[#DCEFD0] px-3.5 py-2 rounded-full">
              <ShieldCheck className="w-4 h-4 text-[#75B64A]" />
              <span>MCP Server • 8 Authenticated Tools</span>
            </div>
          </div>

          {/* Navigation */}
          <div className="lg:col-span-2 space-y-3">
            <h4 className="font-display text-sm font-semibold text-[#30362F]">Navigation</h4>
            <ul className="space-y-2.5 text-sm text-[#355C36]/80">
              <li><button onClick={() => onNavigate('home')} className="hover:text-[#355C36] transition">Home</button></li>
              <li><button onClick={() => onNavigate('restaurants')} className="hover:text-[#355C36] transition">Restaurants</button></li>
              <li><button onClick={() => onNavigate('explore')} className="hover:text-[#355C36] transition">Explore Food</button></li>
              <li><button onClick={() => onNavigate('about')} className="hover:text-[#355C36] transition">About Us</button></li>
              <li><button onClick={() => onNavigate('blog')} className="hover:text-[#355C36] transition">Food Stories</button></li>
              <li><button onClick={() => onNavigate('faq')} className="hover:text-[#355C36] transition">FAQ</button></li>
            </ul>
          </div>

          {/* Discover Cuisines */}
          <div className="lg:col-span-3 space-y-3">
            <h4 className="font-display text-sm font-semibold text-[#30362F]">Discover Cuisines</h4>
            <ul className="grid grid-cols-2 gap-y-2.5 gap-x-4 text-sm text-[#355C36]/80">
              {['South Indian', 'North Indian', 'Chinese', 'Biryani', 'Healthy', 'Desserts', 'Street Food', 'Seafood'].map((c) => (
                <li key={c}>
                  <button
                    onClick={() => onSelectCuisine(c)}
                    className="hover:text-[#355C36] transition text-left"
                  >
                    {c}
                  </button>
                </li>
              ))}
            </ul>
          </div>

          {/* Support & Platform */}
          <div className="lg:col-span-3 space-y-3">
            <h4 className="font-display text-sm font-semibold text-[#30362F]">Your Account &amp; Tools</h4>
            <ul className="space-y-2.5 text-sm text-[#355C36]/80">
              <li>
                <button onClick={() => onNavigate('chat')} className="hover:text-[#355C36] transition inline-flex items-center gap-1">
                  Talk to Twiggy Genie <ArrowUpRight className="w-3.5 h-3.5 text-[#75B64A]" />
                </button>
              </li>
              <li><button onClick={() => onNavigate('cart')} className="hover:text-[#355C36] transition">Cart &amp; Checkout</button></li>
              <li><button onClick={() => onNavigate('orders')} className="hover:text-[#355C36] transition">Live Order Tracking</button></li>
              <li><button onClick={() => onNavigate('profile')} className="hover:text-[#355C36] transition">Dietary &amp; Safety Profile</button></li>
              <li><button onClick={() => onNavigate('eval')} className="hover:text-[#355C36] transition">Safety Evaluation Report</button></li>
            </ul>
            <p className="text-xs text-[#355C36]/70 pt-2">
              Serving Bengaluru, Mumbai, Delhi, Hyderabad, Chennai &amp; Pune.
            </p>
          </div>
        </div>

        <div className="mt-12 pt-6 border-t border-[#DCEFD0] flex flex-wrap items-center justify-between gap-4 text-xs text-[#355C36]/75">
          <span>© {new Date().getFullYear()} Twiggy Genie. Thoughtfully crafted for safe, personalised food ordering.</span>
          <span className="font-mono text-[11px] bg-white/60 border border-[#DCEFD0] px-2.5 py-1 rounded-full">
            FastAPI • Streamable HTTP /mcp • Gemini AI
          </span>
        </div>
      </div>
    </footer>
  );
}
