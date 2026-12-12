import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { ProcessReport, SavingsUsd } from '../types';

interface FinOpsChartsProps {
  processes: ProcessReport[];
  savings: SavingsUsd;
}

function shortProcessName(name: string): string {
  const parts = name.split(':');
  const last = parts[parts.length - 1] || name;
  return last.length > 18 ? `${last.slice(0, 16)}…` : last;
}

export function FinOpsCharts({ processes, savings }: FinOpsChartsProps) {
  const ramData = processes.slice(0, 10).map((proc) => ({
    name: shortProcessName(proc.process_name),
    fullName: proc.process_name,
    solicitada: proc.requested_memory_gb,
    picoReal: proc.max_peak_rss_gb,
    recomendada: proc.recommended_memory_gb,
  }));

  const costStrategyData = [
    {
      strategy: 'Actual (On-Demand)',
      costo: Number(savings.current_monthly_usd.toFixed(2)),
      color: '#f43f5e',
    },
    {
      strategy: 'Right-sized (On-Demand)',
      costo: Number(
        (savings.rightsized_ondemand_run_usd * savings.monthly_runs).toFixed(2),
      ),
      color: '#f59e0b',
    },
    {
      strategy: 'Optimizado (Spot + Graviton)',
      costo: Number(savings.optimized_monthly_usd.toFixed(2)),
      color: '#10b981',
    },
  ];

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      {/* RAM Chart */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg">
        <div className="mb-4">
          <h3 className="text-sm font-semibold text-white">
            RAM Solicitada vs. Pico Real (peak_rss) vs. Recomendada (GB)
          </h3>
          <p className="text-xs text-slate-400">
            Detecta desperdicio por sobreaprovisionamiento y procesos al borde de OOM
          </p>
        </div>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={ramData}
              margin={{ top: 10, right: 12, left: -10, bottom: 20 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis
                dataKey="name"
                tick={{ fill: '#94a3b8', fontSize: 11 }}
                angle={-20}
                textAnchor="end"
                height={50}
              />
              <YAxis
                tick={{ fill: '#94a3b8', fontSize: 11 }}
                unit=" GB"
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0f172a',
                  borderColor: '#334155',
                  borderRadius: '0.5rem',
                  fontSize: '12px',
                  color: '#f8fafc',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              <Bar
                dataKey="solicitada"
                name="Solicitada (GB)"
                fill="#64748b"
                radius={[4, 4, 0, 0]}
              />
              <Bar
                dataKey="picoReal"
                name="Pico Real (GB)"
                fill="#38bdf8"
                radius={[4, 4, 0, 0]}
              />
              <Bar
                dataKey="recomendada"
                name="Recomendada (GB)"
                fill="#10b981"
                radius={[4, 4, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Cost Strategy Chart */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg">
        <div className="mb-4">
          <h3 className="text-sm font-semibold text-white">
            Proyección de Costo Mensual por Estrategia AWS ({savings.monthly_runs} corridas)
          </h3>
          <p className="text-xs text-slate-400">
            Impacto combinado de Right-sizing + AWS Graviton (ARM64) + EC2 Spot
          </p>
        </div>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={costStrategyData}
              margin={{ top: 10, right: 20, left: 0, bottom: 10 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis
                dataKey="strategy"
                tick={{ fill: '#94a3b8', fontSize: 11 }}
              />
              <YAxis
                tick={{ fill: '#94a3b8', fontSize: 11 }}
                tickFormatter={(value: number) => `$${value}`}
              />
              <Tooltip
                formatter={(value: number) => [`$${value.toFixed(2)} USD/mes`, 'Costo']}
                contentStyle={{
                  backgroundColor: '#0f172a',
                  borderColor: '#334155',
                  borderRadius: '0.5rem',
                  fontSize: '12px',
                  color: '#f8fafc',
                }}
              />
              <Bar dataKey="costo" name="USD / mes" radius={[6, 6, 0, 0]} barSize={56}>
                {costStrategyData.map((entry, idx) => (
                  <Cell key={`cell-${idx}`} fill={entry.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
