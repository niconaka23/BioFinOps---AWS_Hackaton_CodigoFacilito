import { Check, Copy, Download, FileCode2, FileJson, FileText } from 'lucide-react';
import { useState } from 'react';
import type { FullAnalysisReport } from '../types';

interface ConfigViewerProps {
  report: FullAnalysisReport;
}

function triggerDownload(filename: string, content: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function buildMarkdownReport(report: FullAnalysisReport): string {
  const lines: string[] = [
    `# BioOps FinOps — Reporte de Auditoría (${report.pipeline_name})`,
    '',
    `- **Analysis ID:** \`${report.analysis_id}\``,
    `- **Región AWS:** \`${report.region}\``,
    `- **Fecha:** ${report.generated_at}`,
    `- **Margen de seguridad:** +${report.parameters.safety_margin_pct}% | **Corridas/mes:** ${report.parameters.monthly_runs}`,
    '',
    '## Resumen de Costos y Ahorro',
    `- **Costo actual / mes:** $${report.savings_usd.current_monthly_usd.toFixed(2)} USD ($${report.savings_usd.current_run_usd.toFixed(4)} / corrida)`,
    `- **Costo optimizado / mes:** $${report.savings_usd.optimized_monthly_usd.toFixed(2)} USD ($${report.savings_usd.optimized_run_usd.toFixed(4)} / corrida)`,
    `- **Ahorro estimado:** **${report.savings_usd.savings_pct.toFixed(1)}%** (-$${report.savings_usd.monthly_savings_usd.toFixed(2)} / mes · -$${report.savings_usd.annual_savings_usd.toFixed(2)} / año)`,
    '',
    '## Diagnóstico IA (Amazon Bedrock)',
    report.ai_diagnosis.executive_summary,
    '',
    '### Causas Raíz',
    ...report.ai_diagnosis.root_causes.map((c) => `- ${c}`),
    '',
    '### Recomendaciones',
    ...report.ai_diagnosis.recommendations.map((r) => `- ${r}`),
    '',
    '## nextflow.config Optimizado',
    '```groovy',
    report.optimized_config.content,
    '```',
  ];
  return lines.join('\n');
}

export function ConfigViewer({ report }: ConfigViewerProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(report.optimized_config.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 shadow-lg">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <FileCode2 className="h-5 w-5 text-emerald-400" />
          <div>
            <h3 className="text-sm font-semibold text-white">
              {report.optimized_config.filename} Optimizado (
              {report.optimized_config.process_rules_count} reglas de proceso)
            </h3>
            <p className="text-xs text-slate-400">
              Listo para usar con Nextflow sin cambiar de orquestador (zero lock-in)
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
          >
            {copied ? (
              <>
                <Check className="h-3.5 w-3.5 text-emerald-400" />
                Copiado
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5" />
                Copiar
              </>
            )}
          </button>

          <button
            type="button"
            onClick={() =>
              triggerDownload(
                'nextflow.config',
                report.optimized_config.content,
                'text/plain;charset=utf-8',
              )
            }
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-500"
          >
            <Download className="h-3.5 w-3.5" />
            Descargar .config
          </button>

          <button
            type="button"
            onClick={() =>
              triggerDownload(
                `${report.analysis_id}.json`,
                JSON.stringify(report, null, 2),
                'application/json;charset=utf-8',
              )
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
          >
            <FileJson className="h-3.5 w-3.5 text-cyan-400" />
            JSON
          </button>

          <button
            type="button"
            onClick={() =>
              triggerDownload(
                `${report.analysis_id}.md`,
                buildMarkdownReport(report),
                'text/markdown;charset=utf-8',
              )
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
          >
            <FileText className="h-3.5 w-3.5 text-indigo-400" />
            Markdown
          </button>
        </div>
      </div>

      <pre className="max-h-96 overflow-auto bg-slate-950/90 p-4 text-xs leading-relaxed text-emerald-200">
        <code>{report.optimized_config.content}</code>
      </pre>
    </div>
  );
}
