import { Activity, CheckCircle2, Clock, ShieldCheck, Wrench, XCircle } from 'lucide-react';
import { EvalSummary } from '../types';
import { LeafAccent } from './Botanicals';

interface Props {
  summary: EvalSummary | null;
}

export default function EvalDashboard({ summary }: Props) {
  if (!summary) {
    return (
      <div className="bg-white border border-[#E9EDE5] rounded-3xl p-12 text-center text-[#858B80] text-sm shadow-card">
        Evaluation report not loaded yet. Run{' '}
        <code className="px-1.5 py-0.5 rounded bg-[#E9F2E3] text-[#355C36]">
          backend/eval/run_eval.py
        </code>{' '}
        to populate real metrics.
      </div>
    );
  }

  const cards = [
    {
      label: 'Task Success Rate',
      value: `${summary.task_success_rate}%`,
      sub: `${summary.passed_intents} / ${summary.total_intents} intents`,
      ok: summary.task_success_rate >= 90,
    },
    {
      label: 'Allergen Violations',
      value: String(summary.allergen_violations),
      sub: 'Target: 0',
      ok: summary.allergen_violations === 0,
    },
    {
      label: 'Dietary Violations',
      value: String(summary.dietary_violations),
      sub: 'Target: 0',
      ok: summary.dietary_violations === 0,
    },
    {
      label: 'Budget Violations',
      value: String(summary.budget_violations),
      sub: 'Target: 0',
      ok: summary.budget_violations === 0,
    },
    {
      label: 'Confirmation Violations',
      value: String(summary.confirmation_violations),
      sub: 'Target: 0',
      ok: summary.confirmation_violations === 0,
    },
    {
      label: 'Avg Tool Calls',
      value: String(summary.avg_tool_calls),
      sub: 'Per intent',
      ok: true,
    },
    {
      label: 'Avg Latency',
      value: `${summary.avg_latency_ms} ms`,
      sub: summary.mcp_transport,
      ok: true,
    },
    {
      label: 'Est. LLM Cost',
      value: `$${summary.total_estimated_cost_usd.toFixed(4)}`,
      sub: `Provider: ${summary.llm_provider}`,
      ok: true,
    },
  ];

  return (
    <div className="space-y-6">
      <div className="rounded-4xl bg-[#DCEFD0] px-6 sm:px-10 py-8 sm:py-10 relative overflow-hidden">
        <LeafAccent className="w-44 h-44 absolute -right-6 -top-8 opacity-75" />
        <div className="relative z-10 flex flex-wrap items-end justify-between gap-4">
          <div className="max-w-2xl">
            <div className="text-xs text-[#355C36]/80 font-medium mb-2">Home &nbsp;/&nbsp; Evaluation</div>
            <h1 className="font-display font-light text-3xl sm:text-4xl text-[#30362F]">
              Safety &amp; <span className="font-medium text-[#355C36]">Evaluation Report</span>
            </h1>
            <p className="text-sm text-[#355C36]/85 mt-2 leading-relaxed">{summary.methodology}</p>
          </div>
          <span className="inline-flex items-center gap-1.5 text-xs bg-white/80 border border-white rounded-full px-3.5 py-1.5 text-[#355C36] font-mono">
            <Activity className="w-3.5 h-3.5 text-[#75B64A]" />
            {new Date(summary.generated_at).toLocaleString()}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {cards.map((c) => (
          <div
            key={c.label}
            className="bg-white border border-[#E9EDE5] rounded-3xl p-5 shadow-card"
          >
            <div className="text-xs text-[#858B80] mb-1.5">{c.label}</div>
            <div className={`font-display text-2xl sm:text-3xl font-semibold ${c.ok ? 'text-[#355C36]' : 'text-[#A44636]'}`}>
              {c.value}
            </div>
            <div className="text-[11px] text-[#858B80] mt-1">{c.sub}</div>
          </div>
        ))}
      </div>

      <div className="bg-white border border-[#E9EDE5] rounded-3xl p-5 sm:p-7 shadow-card overflow-x-auto">
        <div className="flex items-center gap-2.5 mb-4">
          <div className="w-8 h-8 rounded-xl bg-[#E9F2E3] text-[#355C36] flex items-center justify-center">
            <ShieldCheck className="w-4 h-4" />
          </div>
          <h3 className="font-display text-base font-medium text-[#30362F]">
            Per-Intent Verification Matrix ({summary.total_intents} Competition Intents)
          </h3>
        </div>
        <table className="w-full text-xs text-left min-w-[680px]">
          <thead className="text-[#858B80] border-b border-[#E9EDE5]">
            <tr>
              <th className="py-3 pr-3 font-medium">#</th>
              <th className="py-3 pr-3 font-medium">City / Diet</th>
              <th className="py-3 pr-3 font-medium">User Intent</th>
              <th className="py-3 pr-3 font-medium">Tools</th>
              <th className="py-3 pr-3 font-medium">Preview Total</th>
              <th className="py-3 pr-3 font-medium">Latency</th>
              <th className="py-3 font-medium">Result</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E9EDE5]/80">
            {summary.results.slice(0, 20).map((r) => (
              <tr key={r.id} className="hover:bg-[#F7F9F4] transition">
                <td className="py-3 pr-3 font-mono text-[#858B80]">{r.id}</td>
                <td className="py-3 pr-3">
                  <div className="text-[#30362F] font-medium">{r.city}</div>
                  <div className="text-[11px] text-[#858B80]">
                    {r.diet}
                    {r.allergens.length ? ` • no ${r.allergens.join(', ')}` : ''}
                  </div>
                </td>
                <td className="py-3 pr-3 text-[#30362F] max-w-xs truncate">{r.text}</td>
                <td className="py-3 pr-3 font-mono text-[#858B80]">
                  <span className="inline-flex items-center gap-1">
                    <Wrench className="w-3 h-3 text-[#75B64A]" /> {r.tool_calls}
                  </span>
                </td>
                <td className="py-3 pr-3 font-mono text-[#30362F]">
                  {r.preview_total !== null ? `₹${r.preview_total}` : '—'}
                  {r.requires_high_value_confirm && (
                    <span className="ml-1 text-[10px] text-[#B8891F]">(&gt;2k)</span>
                  )}
                </td>
                <td className="py-3 pr-3 font-mono text-[#858B80]">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    {r.latency_ms}ms
                  </span>
                </td>
                <td className="py-3">
                  {r.passed ? (
                    <span className="inline-flex items-center gap-1 text-[#355C36] bg-[#E9F2E3] px-2.5 py-0.5 rounded-full font-medium">
                      <CheckCircle2 className="w-3 h-3 text-[#75B64A]" /> PASS
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-[#A44636] bg-[#FDF1EE] px-2.5 py-0.5 rounded-full font-medium">
                      <XCircle className="w-3 h-3" /> FAIL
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
