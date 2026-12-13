import type { ProcessReport } from '../types';

interface ProcessTableProps {
  processes: ProcessReport[];
}

function StatusBadge({ status }: { status: string }) {
  switch (status) {
    case 'OOM_FAILED':
      return (
        <span className="inline-flex items-center rounded-full bg-rose-500/15 px-2.5 py-0.5 text-xs font-semibold text-rose-400 ring-1 ring-inset ring-rose-500/30">
          OOM_FAILED (137)
        </span>
      );
    case 'TIMEOUT':
    case 'TIMEOUT_FAILED':
      return (
        <span className="inline-flex items-center rounded-full bg-orange-500/15 px-2.5 py-0.5 text-xs font-semibold text-orange-400 ring-1 ring-inset ring-orange-500/30">
          TIMEOUT (140)
        </span>
      );
    case 'OVERPROVISIONED':
      return (
        <span className="inline-flex items-center rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs font-semibold text-amber-300 ring-1 ring-inset ring-amber-500/30">
          OVERPROVISIONED
        </span>
      );
    case 'SPOT_CANDIDATE':
      return (
        <span className="inline-flex items-center rounded-full bg-cyan-500/15 px-2.5 py-0.5 text-xs font-semibold text-cyan-300 ring-1 ring-inset ring-cyan-500/30">
          SPOT_CANDIDATE
        </span>
      );
    default:
      return (
        <span className="inline-flex items-center rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-400 ring-1 ring-inset ring-emerald-500/30">
          {status || 'OK'}
        </span>
      );
  }
}

export function ProcessTable({ processes }: ProcessTableProps) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 shadow-lg">
      <div className="border-b border-slate-800 px-5 py-4">
        <h3 className="text-sm font-semibold text-white">
          Detalle por Proceso Nextflow ({processes.length})
        </h3>
        <p className="text-xs text-slate-400">
          Comparación de recursos solicitados, pico real y recomendación de instancia AWS
        </p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-950/60 text-[11px] uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-4 py-3">Proceso</th>
              <th className="px-4 py-3">Estado</th>
              <th className="px-4 py-3">RAM Solicitada → Pico</th>
              <th className="px-4 py-3">RAM Recomendada</th>
              <th className="px-4 py-3">Eficiencia</th>
              <th className="px-4 py-3">Instancia AWS Sugerida</th>
              <th className="px-4 py-3 text-right">Costo / Corrida</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/80">
            {processes.map((proc) => (
              <tr
                key={proc.process_name}
                className="transition-colors hover:bg-slate-800/40"
              >
                <td className="px-4 py-3">
                  <div className="font-mono font-semibold text-slate-100">
                    {proc.process_name}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {proc.task_count} tarea(s) · {proc.requested_cpus} vCPU →{' '}
                    <span className="text-emerald-400">
                      {proc.recommended_cpus} vCPU
                    </span>
                  </div>
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={proc.status} />
                </td>
                <td className="px-4 py-3 font-mono text-slate-300">
                  {proc.requested_memory_gb} GB →{' '}
                  <span className="text-cyan-300">{proc.max_peak_rss_gb} GB</span>
                </td>
                <td className="px-4 py-3 font-mono font-semibold text-emerald-400">
                  {proc.recommended_memory_gb} GB
                </td>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-800">
                      <div
                        className={`h-full rounded-full ${
                          proc.ram_efficiency_pct < 35
                            ? 'bg-amber-400'
                            : proc.ram_efficiency_pct > 90
                              ? 'bg-rose-400'
                              : 'bg-emerald-400'
                        }`}
                        style={{
                          width: `${Math.min(100, Math.max(4, proc.ram_efficiency_pct))}%`,
                        }}
                      />
                    </div>
                    <span className="text-slate-300">
                      {proc.ram_efficiency_pct.toFixed(0)}% RAM
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500">
                    CPU: {proc.cpu_efficiency_pct.toFixed(0)}%
                  </div>
                </td>
                <td className="px-4 py-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono font-semibold text-slate-200">
                      {proc.recommended_instance.instance_type}
                    </span>
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                      {proc.recommended_instance.arch}
                    </span>
                    {proc.recommended_instance.spot_enabled && (
                      <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 text-[10px] font-medium text-cyan-300">
                        Spot
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-slate-500">
                    vs {proc.current_instance}
                  </div>
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  <div className="text-slate-400 line-through">
                    ${proc.current_cost_usd.toFixed(4)}
                  </div>
                  <div className="font-semibold text-emerald-400">
                    ${proc.optimized_cost_usd.toFixed(4)}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
