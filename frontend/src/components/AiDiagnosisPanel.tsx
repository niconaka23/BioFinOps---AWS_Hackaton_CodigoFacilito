import { Bot, Cpu, Database, ShieldAlert, Sparkles } from 'lucide-react';
import type { AiDiagnosis, FinOpsTransparency } from '../types';

interface AiDiagnosisPanelProps {
  diagnosis: AiDiagnosis;
  transparency: FinOpsTransparency;
}

export function AiDiagnosisPanel({
  diagnosis,
  transparency,
}: AiDiagnosisPanelProps) {
  const isCacheHit = transparency.cache_status === 'HIT';
  const isLive = transparency.bedrock_status === 'LIVE';

  return (
    <div className="rounded-xl border border-indigo-500/30 bg-gradient-to-br from-slate-900 via-slate-900 to-indigo-950/25 p-5 shadow-lg">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-4">
        <div className="flex items-center gap-2.5">
          <div className="rounded-lg bg-indigo-500/20 p-2 text-indigo-400">
            <Bot className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-white">
              Diagnóstico IA FinOps (Amazon Bedrock)
            </h3>
            <p className="text-xs text-slate-400">
              Modelo: <span className="font-mono text-slate-300">{transparency.model_id}</span>
            </p>
          </div>
        </div>

        {/* FinOps Transparency Badge */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span
            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 font-medium ring-1 ring-inset ${
              isCacheHit
                ? 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/30'
                : 'bg-slate-800 text-slate-300 ring-slate-700'
            }`}
          >
            <Database className="h-3 w-3" />
            Caché SHA-256: {transparency.cache_status}
          </span>

          <span
            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 font-medium ring-1 ring-inset ${
              isLive
                ? 'bg-indigo-500/15 text-indigo-300 ring-indigo-500/30'
                : isCacheHit
                  ? 'bg-cyan-500/15 text-cyan-300 ring-cyan-500/30'
                  : 'bg-amber-500/15 text-amber-300 ring-amber-500/30'
            }`}
          >
            <Sparkles className="h-3 w-3" />
            Bedrock: {transparency.bedrock_status}
          </span>

          <span className="rounded-full bg-slate-800/90 px-2.5 py-1 font-mono text-slate-300 ring-1 ring-inset ring-slate-700">
            {transparency.total_tokens} tokens · $
            {transparency.bedrock_cost_usd.toFixed(6)} USD
          </span>
        </div>
      </div>

      {/* Executive Summary */}
      <div className="mt-4 rounded-lg border border-slate-800/80 bg-slate-950/60 p-4 text-sm leading-relaxed text-slate-200">
        {diagnosis.executive_summary}
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
        <div>
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-rose-300">
            Causas Raíz Detectadas
          </h4>
          <ul className="space-y-2 text-xs text-slate-300">
            {diagnosis.root_causes.map((cause, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2 rounded-lg bg-slate-950/40 p-2.5"
              >
                <span className="mt-0.5 h-1.5 w-1.5 shrink-0 rounded-full bg-rose-400" />
                <span>{cause}</span>
              </li>
            ))}
          </ul>
        </div>

        <div>
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-emerald-300">
            Acciones Recomendadas
          </h4>
          <ul className="space-y-2 text-xs text-slate-300">
            {diagnosis.recommendations.map((rec, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2 rounded-lg bg-slate-950/40 p-2.5"
              >
                <span className="mt-0.5 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-400" />
                <span>{rec}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      {(diagnosis.graviton_notes || diagnosis.spot_risk_assessment) && (
        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
          {diagnosis.graviton_notes && (
            <div className="flex items-start gap-2.5 rounded-lg border border-slate-800 bg-slate-950/50 p-3 text-xs text-slate-300">
              <Cpu className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
              <div>
                <span className="font-semibold text-cyan-300">
                  Compatibilidad Graviton (ARM64):{' '}
                </span>
                {diagnosis.graviton_notes}
              </div>
            </div>
          )}
          {diagnosis.spot_risk_assessment && (
            <div className="flex items-start gap-2.5 rounded-lg border border-slate-800 bg-slate-950/50 p-3 text-xs text-slate-300">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              <div>
                <span className="font-semibold text-amber-300">
                  Estrategia Spot & Reintentos:{' '}
                </span>
                {diagnosis.spot_risk_assessment}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
