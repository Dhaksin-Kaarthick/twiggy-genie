import { Activity, CheckCircle2, Clock, ShieldCheck, Wrench, XCircle } from 'lucide-react';
import { EvalSummary } from '../types';

interface Props {
  summary: EvalSummary | null;
}

export default function EvalDashboard({ summary }: Props) {
  if (!summary) {
    return (
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-12 text-center text-slate-400 text-sm">
        Evaluation report not loaded yet. Run <code className="text-orange-300">backend/eval/run_eval.py</code> to populate real metrics.
      </div>
    );
  }

  const cards = [
    { label: 'Task Success Rate', value: `${summary.task_success_rate}%`, sub: `${summary.passed_intents} / ${summary.total_intents} intents`, color: 'text-emerald-400' },
    { label: 'Allergen Violations', value: String(summary.allergen_violations), sub: 'Target: 0', color: summary.allergen_violations === 0 ? 'text-emerald-400' : 'text-red-400' },
    { label: 'Dietary Violations', value: String(summary.dietary_violations), sub: 'Target: 0', color: summary.dietary_violations === 0 ? 'text-emerald-400' : 'text-red-400' },
    { label: 'Budget Violations', value: String(summary.budget_violations), sub: 'Target: 0', color: summary.budget_violations === 0 ? 'text-emerald-400' : 'text-red-400' },
    { label: 'Confirmation Violations', value: String(summary.confirmation_violations), sub: 'Target: 0', color: summary.confirmation_violations === 0 ? 'text-emerald-400' : 'text-red-400' },
    { label: 'Avg Tool Calls', value: String(summary.avg_tool_calls), sub: 'Per intent', color: 'text-sky-400' },
    { label: 'Avg Latency', value: `${summary.avg_latency_ms} ms`, sub: summary.mcp_transport, color: 'text-orange-400' },
    { label: 'Est. LLM Cost', value: `$${summary.total_estimated_cost_usd.toFixed(4)}`, sub: `Provider: ${summary.llm_provider}`, color: 'text-violet-400' },
  ];

  return (
    <div className="space-y-5">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <Activity className="w-5 h-5 text-orange-400" />
            <h2 className="text-base font-semibold text-white">Evaluation Suite Results ({summary.total_intents} Competition Intents)</h2>
          </div>
          <span className="text-xs text-slate-400 font-mono">
            {new Date(summary.generated_at).toLocaleString()}
          </span>
        </div>
        <p className="text-xs text-slate-400 leading-relaxed mb-4">{summary.methodology}</p>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {cards.map((c) => (
            <div key={c.label} className="bg-slate-950 border border-slate-800 rounded-xl p-3.5">
              <div className="text-[11px] text-slate-400 mb-1">{c.label}</div>
              <div className={`text-2xl font-bold ${c.color}`}>{c.value}</div>
              <div className="text-[10px] text-slate-500 mt-0.5">{c.sub}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 overflow-x-auto">
        <div className="flex items-center gap-2 mb-3">
          <ShieldCheck className="w-4 h-4 text-emerald-400" />
          <h3 className="text-sm font-semibold text-white">Per-Intent Verification Matrix</h3>
        </div>
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 border-b border-slate-800">
            <tr>
              <th className="py-2 pr-3">#</th>
              <th className="py-2 pr-3">City / Diet</th>
              <th className="py-2 pr-3">User Intent</th>
              <th className="py-2 pr-3">Tools</th>
              <th className="py-2 pr-3">Preview Total</th>
              <th className="py-2 pr-3">Latency</th>
              <th className="py-2">Result</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {summary.results.slice(0, 20).map((r) => (
              <tr key={r.id} className="hover:bg-slate-800/30">
                <td className="py-2 pr-3 font-mono text-slate-400">{r.id}</td>
                <td className="py-2 pr-3">
                  <div className="text-slate-200">{r.city}</div>
                  <div className="text-[10px] text-slate-500">{r.diet}{r.allergens.length ? ` • no ${r.allergens.join(',')}` : ''}</div>
                </td>
                <td className="py-2 pr-3 text-slate-200 max-w-xs truncate">{r.text}</td>
                <td className="py-2 pr-3 font-mono text-slate-400 flex items-center gap-1">
                  <Wrench className="w-3 h-3 text-orange-400" /> {r.tool_calls}
                </td>
                <td className="py-2 pr-3 font-mono text-slate-300">
                  {r.preview_total !== null ? `₹${r.preview_total}` : '—'}
                  {r.requires_high_value_confirm && <span className="ml-1 text-[10px] text-amber-400">(&gt;2k)</span>}
                </td>
                <td className="py-2 pr-3 font-mono text-slate-400">
                  <span className="inline-flex items-center gap-1"><Clock className="w-3 h-3" />{r.latency_ms}ms</span>
                </td>
                <td className="py-2">
                  {r.passed ? (
                    <span className="inline-flex items-center gap-1 text-emerald-400 font-medium">
                      <CheckCircle2 className="w-3.5 h-3.5" /> PASS
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-red-400 font-medium">
                      <XCircle className="w-3.5 h-3.5" /> FAIL
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
