import { AlertTriangle, CheckCircle2, Clock, Wrench, XCircle } from 'lucide-react';
import { ToolTraceEntry } from '../types';

interface Props {
  trace: ToolTraceEntry[];
}

export default function ToolTracePanel({ trace }: Props) {
  return (
    <div className="bg-white border border-[#E9EDE5] rounded-3xl p-5 flex flex-col h-full shadow-card">
      <div className="flex items-center justify-between mb-4 pb-3 border-b border-[#E9EDE5]">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-xl bg-[#E9F2E3] text-[#355C36] flex items-center justify-center">
            <Wrench className="w-4 h-4" />
          </div>
          <div>
            <h3 className="font-display text-sm font-semibold text-[#30362F]">MCP Tool Execution Trace</h3>
            <p className="text-[11px] text-[#858B80]">Live authenticated calls</p>
          </div>
        </div>
        <span className="text-[11px] px-2.5 py-1 rounded-full bg-[#E9F2E3] text-[#355C36] font-mono font-medium">
          {trace.length} call{trace.length === 1 ? '' : 's'}
        </span>
      </div>

      {trace.length === 0 ? (
        <div className="flex-1 flex flex-col items-center justify-center text-center text-[#858B80] text-xs px-5 py-12 rounded-2xl bg-[#F7F9F4] border border-dashed border-[#D5DEC9]">
          <Wrench className="w-8 h-8 mb-3 text-[#75B64A] opacity-60" />
          <p className="leading-relaxed">
            Every tool call Genie makes through the authenticated MCP server appears here with real arguments, transport, latency, and result status.
          </p>
        </div>
      ) : (
        <div className="space-y-3 overflow-y-auto pr-1 flex-1">
          {trace.map((step, idx) => (
            <div
              key={`${step.tool}-${idx}`}
              className={`rounded-2xl border p-3.5 text-xs ${
                step.ok
                  ? 'bg-[#F7F9F4] border-[#E9EDE5]'
                  : 'bg-[#FDF1EE] border-[#ECC3B9]'
              }`}
            >
              <div className="flex items-center justify-between gap-2 mb-1.5">
                <div className="flex items-center gap-1.5 min-w-0">
                  {step.ok ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-[#75B64A] shrink-0" />
                  ) : (
                    <XCircle className="w-3.5 h-3.5 text-[#A44636] shrink-0" />
                  )}
                  <span className="font-mono font-semibold text-[#355C36] truncate">{step.tool}</span>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <span className="text-[10px] px-2 py-0.5 rounded-full bg-white border border-[#E9EDE5] text-[#858B80] font-mono">
                    {step.transport}
                  </span>
                  <span className="flex items-center gap-0.5 text-[10px] text-[#858B80] font-mono">
                    <Clock className="w-3 h-3" />
                    {step.duration_ms}ms
                  </span>
                </div>
              </div>

              <p className={`mb-2 leading-relaxed ${step.ok ? 'text-[#30362F]/85' : 'text-[#A44636]'}`}>
                {step.summary}
              </p>

              {Object.keys(step.arguments || {}).length > 0 && (
                <pre className="bg-white border border-[#E9EDE5] rounded-xl p-2.5 text-[10px] text-[#355C36] font-mono overflow-x-auto">
                  {JSON.stringify(step.arguments, null, 2)}
                </pre>
              )}

              {!step.ok && step.error && (
                <div className="mt-2 flex items-center gap-1 text-[10px] text-[#A44636] font-medium">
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
