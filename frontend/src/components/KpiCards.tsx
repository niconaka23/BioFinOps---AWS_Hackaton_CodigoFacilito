import {
  AlertTriangle,
  ArrowDownRight,
  Cpu,
  DollarSign,
  TrendingDown,
} from 'lucide-react';
import type { AnalysisMetrics, SavingsUsd } from '../types';

interface KpiCardsProps {
  metrics: AnalysisMetrics;
  savings: SavingsUsd;
}

export function KpiCards({ metrics, savings }: KpiCardsProps) {
  const hasOom = metrics.oom_failures > 0;

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {/* Current Cost */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
            Costo Actual Estimado
          </span>
          <span className="rounded-lg bg-slate-800 p-2 text-slate-300">
            <DollarSign className="h-4 w-4" />
          </span>
        </div>
        <div className="mt-3 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-white">
            ${savings.current_monthly_usd.toFixed(2)}
          </span>
          <span className="text-xs text-slate-400">/ mes</span>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          ${savings.current_run_usd.toFixed(4)} por corrida ·{' '}
          {savings.monthly_runs} corridas/mes
        </p>
      </div>

      {/* Optimized Cost */}
      <div className="rounded-xl border border-emerald-500/30 bg-slate-900/70 p-5 shadow-lg">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wider text-emerald-300/90">
            Costo Optimizado AWS
          </span>
          <span className="rounded-lg bg-emerald-500/15 p-2 text-emerald-400">
            <TrendingDown className="h-4 w-4" />
          </span>
        </div>
        <div className="mt-3 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-emerald-400">
            ${savings.optimized_monthly_usd.toFixed(2)}
          </span>
          <span className="text-xs text-slate-400">/ mes</span>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          ${savings.optimized_run_usd.toFixed(4)} por corrida (Right-sized + Spot/Graviton)
        </p>
      </div>

      {/* Total Savings */}
      <div className="rounded-xl border border-cyan-500/30 bg-gradient-to-br from-slate-900 via-slate-900 to-cyan-950/30 p-5 shadow-lg">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wider text-cyan-300">
            Ahorro Proyectado
          </span>
          <span className="rounded-lg bg-cyan-500/15 p-2 text-cyan-400">
            <ArrowDownRight className="h-4 w-4" />
          </span>
        </div>
        <div className="mt-3 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-cyan-300">
            {savings.savings_pct.toFixed(1)}%
          </span>
          <span className="text-sm font-semibold text-emerald-400">
            (-${savings.monthly_savings_usd.toFixed(2)}/mes)
          </span>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Ahorro anual estimado: <strong className="text-slate-200">${savings.annual_savings_usd.toFixed(2)}</strong>
        </p>
      </div>

      {/* OOM & Efficiency */}
      <div
        className={`rounded-xl border p-5 shadow-lg ${
          hasOom
            ? 'border-rose-500/40 bg-rose-950/20'
            : 'border-slate-800 bg-slate-900/70'
        }`}
      >
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
            Salud & Eficiencia
          </span>
          <span
            className={`rounded-lg p-2 ${
              hasOom
                ? 'bg-rose-500/20 text-rose-400'
                : 'bg-amber-500/15 text-amber-400'
            }`}
          >
            {hasOom ? (
              <AlertTriangle className="h-4 w-4" />
            ) : (
              <Cpu className="h-4 w-4" />
            )}
          </span>
        </div>
        <div className="mt-3 flex items-baseline gap-3">
          <span
            className={`text-2xl font-bold ${
              hasOom ? 'text-rose-400' : 'text-white'
            }`}
          >
            {metrics.oom_failures} OOM
          </span>
          <span className="text-xs text-amber-300">
            {metrics.overprovisioned_processes} sobreaprovisionados
          </span>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Uso RAM: <strong className="text-slate-200">{metrics.ram_utilization_pct}%</strong> · CPU:{' '}
          <strong className="text-slate-200">{metrics.cpu_utilization_pct}%</strong>
        </p>
      </div>
    </div>
  );
}
