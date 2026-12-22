import { AlertTriangle, CheckCircle2, Clock, Wrench, XCircle } from 'lucide-react';
import { ToolTraceEntry } from '../types';

interface Props {
  trace: ToolTraceEntry[];
}

export default function ToolTracePanel({ trace }: Props) {
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-col h-full">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <Wrench className="w-4 h-4 text-orange-400" />
          <h3 className="text-sm font-semibold text-white">MCP Tool Execution Trace</h3>
        </div>
        <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 font-mono">
          {trace.length} call{trace.length === 1 ? '' : 's'}
        </span>
      </div>

      {trace.length === 0 ? (
        <div className="flex-1 flex flex-col items-center justify-center text-center text-slate-500 text-xs px-4">
          <Wrench className="w-8 h-8 mb-2 opacity-40" />
          <p>Every tool call Genie makes through the authenticated MCP server appears here with arguments, transport, latency, and result status.</p>
        </div>
      ) : (
        <div className="space-y-2.5 overflow-y-auto pr-1 flex-1">
          {trace.map((step, idx) => (
            <div
              key={`${step.tool}-${idx}`}
              className={`rounded-xl border p-3 text-xs ${
                step.ok
                  ? 'bg-slate-950/80 border-slate-800'
                  : 'bg-red-950/20 border-red-500/40'
              }`}
            >
              <div className="flex items-center justify-between gap-2 mb-1.5">
                <div className="flex items-center gap-1.5 min-w-0">
                  {step.ok ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                  ) : (
                    <XCircle className="w-3.5 h-3.5 text-red-400 shrink-0" />
                  )}
                  <span className="font-mono font-semibold text-orange-300 truncate">{step.tool}</span>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 font-mono">
                    {step.transport}
                  </span>
                  <span className="flex items-center gap-0.5 text-[10px] text-slate-400 font-mono">
                    <Clock className="w-3 h-3" />
                    {step.duration_ms}ms
                  </span>
                </div>
              </div>

              <p className={`mb-2 leading-relaxed ${step.ok ? 'text-slate-300' : 'text-red-300'}`}>
                {step.summary}
              </p>

              {Object.keys(step.arguments || {}).length > 0 && (
                <pre className="bg-slate-900/90 border border-slate-800/80 rounded-lg p-2 text-[10px] text-slate-400 font-mono overflow-x-auto">
                  {JSON.stringify(step.arguments, null, 2)}
                </pre>
              )}

              {!step.ok && step.error && (
                <div className="mt-1.5 flex items-center gap-1 text-[10px] text-amber-300">
                  <AlertTriangle className="w-3 h-3 shrink-0" />
                  <span className="font-mono">{step.error.code}</span>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
