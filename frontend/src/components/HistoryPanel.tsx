import { Clock, ExternalLink, RefreshCw, Trash2 } from 'lucide-react';
import type { HistoryItem } from '../types';

interface HistoryPanelProps {
  items: HistoryItem[];
  loading: boolean;
  loadingId: string | null;
  deletingId: string | null;
  clearing: boolean;
  onRefresh: () => void;
  onSelect: (analysisId: string) => void;
  onDelete: (analysisId: string, generatedAt: string) => void;
  onClear: () => void;
}

export function HistoryPanel({
  items,
  loading,
  loadingId,
  deletingId,
  clearing,
  onRefresh,
  onSelect,
  onDelete,
  onClear,
}: HistoryPanelProps) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 shadow-lg">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <Clock className="h-5 w-5 text-cyan-400" />
          <div>
            <h2 className="text-sm font-semibold text-white">
              Historial de Auditorías (Amazon DynamoDB + S3)
            </h2>
            <p className="text-xs text-slate-400">
              Cada análisis queda indexado en DynamoDB (TTL automático 30 días) y su reporte completo en S3
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading || clearing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Actualizar
          </button>
          {items.length > 0 && (
            <button
              type="button"
              onClick={onClear}
              disabled={clearing || loading}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-xs font-medium text-rose-300 transition hover:bg-rose-500/20 disabled:opacity-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
              {clearing ? 'Limpiando...' : 'Limpiar todo'}
            </button>
          )}
        </div>
      </div>

      {items.length === 0 ? (
        <div className="p-8 text-center text-sm text-slate-400">
          {loading
            ? 'Cargando historial desde DynamoDB...'
            : 'Todavía no hay auditorías registradas.'}
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/60 text-[11px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-3">ID / Fecha</th>
                <th className="px-4 py-3">Pipeline</th>
                <th className="px-4 py-3">Tareas / OOM</th>
                <th className="px-4 py-3">Ahorro Mensual</th>
                <th className="px-4 py-3">Caché</th>
                <th className="px-4 py-3 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {items.map((item) => (
                <tr
                  key={`${item.analysis_id}-${item.generated_at}`}
                  className="transition-colors hover:bg-slate-800/40"
                >
                  <td className="px-4 py-3">
                    <div className="font-mono font-semibold text-cyan-300">
                      {item.analysis_id}
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {new Date(item.generated_at).toLocaleString()}
                    </div>
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-200">
                    {item.pipeline_name}
                  </td>
                  <td className="px-4 py-3">
                    <span className="text-slate-300">{item.total_tasks} tareas</span>
                    {item.oom_failures > 0 && (
                      <span className="ml-2 rounded-full bg-rose-500/15 px-2 py-0.5 text-[10px] font-semibold text-rose-400">
                        {item.oom_failures} OOM
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 font-mono">
                    <span className="font-semibold text-emerald-400">
                      {item.savings_pct.toFixed(1)}%
                    </span>{' '}
                    <span className="text-slate-400">
                      (-${item.monthly_savings_usd.toFixed(2)}/mes)
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        item.cache_status === 'HIT'
                          ? 'bg-emerald-500/15 text-emerald-300'
                          : 'bg-slate-800 text-slate-300'
                      }`}
                    >
                      {item.cache_status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => onSelect(item.analysis_id)}
                        disabled={loadingId === item.analysis_id}
                        className="inline-flex items-center gap-1 rounded-lg bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
                      >
                        <ExternalLink className="h-3 w-3" />
                        {loadingId === item.analysis_id ? 'Cargando...' : 'Abrir'}
                      </button>
                      <button
                        type="button"
                        onClick={() => onDelete(item.analysis_id, item.generated_at)}
                        disabled={deletingId === `${item.analysis_id}#${item.generated_at}`}
                        title="Eliminar del historial"
                        className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/10 px-2 py-1 text-xs font-medium text-rose-300 transition hover:bg-rose-500/20 disabled:opacity-50"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
