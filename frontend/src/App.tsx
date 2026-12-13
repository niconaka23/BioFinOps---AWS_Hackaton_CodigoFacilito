import {
  Activity,
  AlertOctagon,
  Cloud,
  Cpu,
  History,
  Layers,
  Loader2,
  Play,
  Sliders,
  UploadCloud,
  X,
  Zap,
} from 'lucide-react';
import { useCallback, useEffect, useState, type DragEvent } from 'react';
import {
  analyzePipeline,
  clearHistory,
  deleteHistoryItem,
  fetchHealth,
  fetchHistory,
  fetchHistoryDetail,
  fetchSamples,
} from './api';
import { AiDiagnosisPanel } from './components/AiDiagnosisPanel';
import { ConfigViewer } from './components/ConfigViewer';
import { FinOpsCharts } from './components/FinOpsCharts';
import { HistoryPanel } from './components/HistoryPanel';
import { KpiCards } from './components/KpiCards';
import { ProcessTable } from './components/ProcessTable';
import type {
  FullAnalysisReport,
  HealthResponse,
  HistoryItem,
  SampleInfo,
} from './types';

const DEFAULT_SAMPLES: SampleInfo[] = [
  {
    id: 'sarek',
    pipeline_name: 'nf-core/sarek',
    description: 'Llamado de variantes clínicas con fallos OOM (exit 137) en pacientes complejos.',
    highlight: '2 OOM + ~75% ahorro',
  },
  {
    id: 'rnaseq',
    pipeline_name: 'nf-core/rnaseq',
    description: 'Pipeline clásico de RNA-seq con alto sobreaprovisionamiento de RAM y CPU.',
    highlight: '~80% ahorro',
  },
  {
    id: 'mag',
    pipeline_name: 'nf-core/mag',
    description: 'Metagenómica heterogénea ideal para estrategia híbrida Spot + Graviton.',
    highlight: '~79% ahorro',
  },
];

export default function App() {
  const [activeTab, setActiveTab] = useState<'audit' | 'history'>('audit');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [samples, setSamples] = useState<SampleInfo[]>(DEFAULT_SAMPLES);

  // Input mode: sample or custom upload
  const [selectedSampleId, setSelectedSampleId] = useState<string>('sarek');
  const [customMode, setCustomMode] = useState<boolean>(false);
  const [customPipelineName, setCustomPipelineName] = useState<string>('custom-nextflow-pipeline');
  const [traceFileName, setTraceFileName] = useState<string>('');
  const [traceContent, setTraceContent] = useState<string>('');
  const [configContent, setConfigContent] = useState<string>('');
  const [logContent, setLogContent] = useState<string>('');
  const [isDragging, setIsDragging] = useState<boolean>(false);

  // FinOps parameters
  const [safetyMarginPct, setSafetyMarginPct] = useState<number>(25);
  const [monthlyRuns, setMonthlyRuns] = useState<number>(100);
  const [preferSpot, setPreferSpot] = useState<boolean>(true);
  const [preferGraviton, setPreferGraviton] = useState<boolean>(true);

  // Report & async state
  const [report, setReport] = useState<FullAnalysisReport | null>(null);
  const [analyzing, setAnalyzing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // History state
  const [historyItems, setHistoryItems] = useState<HistoryItem[]>([]);
  const [loadingHistory, setLoadingHistory] = useState<boolean>(false);
  const [loadingHistoryId, setLoadingHistoryId] = useState<string | null>(null);
  const [deletingHistoryId, setDeletingHistoryId] = useState<string | null>(null);
  const [clearingHistory, setClearingHistory] = useState<boolean>(false);

  const runAnalysis = useCallback(
    async (opts?: {
      sampleId?: string;
      useCustom?: boolean;
      margin?: number;
      runs?: number;
      spot?: boolean;
      graviton?: boolean;
    }) => {
      const useCustom = opts?.useCustom ?? customMode;
      const sampleId = opts?.sampleId ?? selectedSampleId;
      const margin = opts?.margin ?? safetyMarginPct;
      const runs = opts?.runs ?? monthlyRuns;
      const spot = opts?.spot ?? preferSpot;
      const graviton = opts?.graviton ?? preferGraviton;

      if (useCustom && !traceContent.trim()) {
        setError('Subí un archivo trace.txt de Nextflow válido antes de analizar.');
        return;
      }

      setAnalyzing(true);
      setError(null);
      try {
        const result = await analyzePipeline(
          useCustom
            ? {
                trace_content: traceContent,
                config_content: configContent || undefined,
                log_content: logContent || undefined,
                pipeline_name: customPipelineName || 'custom-pipeline',
                safety_margin_pct: margin,
                monthly_runs: runs,
                prefer_spot: spot,
                prefer_graviton: graviton,
              }
            : {
                sample_id: sampleId,
                safety_margin_pct: margin,
                monthly_runs: runs,
                prefer_spot: spot,
                prefer_graviton: graviton,
              },
        );
        setReport(result);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Error al ejecutar análisis.');
      } finally {
        setAnalyzing(false);
      }
    },
    [
      customMode,
      selectedSampleId,
      safetyMarginPct,
      monthlyRuns,
      preferSpot,
      preferGraviton,
      traceContent,
      configContent,
      logContent,
      customPipelineName,
    ],
  );

  const loadHistory = useCallback(async () => {
    setLoadingHistory(true);
    try {
      const items = await fetchHistory(25);
      setHistoryItems(items);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No se pudo cargar el historial.');
    } finally {
      setLoadingHistory(false);
    }
  }, []);

  useEffect(() => {
    fetchHealth().then(setHealth).catch(() => null);
    fetchSamples()
      .then((list) => {
        if (list.length > 0) setSamples(list);
      })
      .catch(() => null);
    runAnalysis({ sampleId: 'sarek', useCustom: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (activeTab === 'history') {
      loadHistory();
    }
  }, [activeTab, loadHistory]);

  const handleSampleClick = (id: string) => {
    setCustomMode(false);
    setSelectedSampleId(id);
    runAnalysis({ sampleId: id, useCustom: false });
  };

  const processFiles = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setError(null);

    let foundTrace = false;
    let nextConfig = '';
    let nextLog = '';
    let sawConfig = false;
    let sawLog = false;

    for (const file of Array.from(files)) {
      const lower = file.name.toLowerCase();
      const isLog = lower.endsWith('.log') || lower.includes('.nextflow.log');
      const isConfig = lower.endsWith('.config') || lower.includes('nextflow.config');

      if (!isLog && file.size > 1_350_000) {
        setError(`El archivo ${file.name} supera el límite de 1.35 MB del MVP.`);
        return;
      }

      if (isConfig) {
        nextConfig = await file.text();
        sawConfig = true;
      } else if (isLog) {
        // Real .nextflow.log files can be several MB; keep the tail (last 200 KB) where errors live
        const slice = file.size > 200_000 ? file.slice(file.size - 200_000) : file;
        nextLog = await slice.text();
        sawLog = true;
      } else {
        const text = await file.text();
        setTraceContent(text);
        setTraceFileName(file.name);
        setCustomPipelineName(
          file.name.replace(/\.(txt|tsv|csv)$/i, '') || 'custom-pipeline',
        );
        foundTrace = true;
      }
    }

    if (foundTrace) {
      setConfigContent(sawConfig ? nextConfig : '');
      setLogContent(sawLog ? nextLog : '');
      setCustomMode(true);
    } else {
      if (sawConfig) setConfigContent(nextConfig);
      if (sawLog) setLogContent(nextLog);
    }
  };

  const handleDrop = async (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    await processFiles(e.dataTransfer.files);
  };

  const handleOpenHistoryItem = async (analysisId: string) => {
    setLoadingHistoryId(analysisId);
    setError(null);
    try {
      const detail = await fetchHistoryDetail(analysisId);
      setReport(detail);
      setActiveTab('audit');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error al abrir reporte.');
    } finally {
      setLoadingHistoryId(null);
    }
  };

  const handleDeleteHistoryItem = async (
    analysisId: string,
    generatedAt: string,
  ) => {
    const rowKey = `${analysisId}#${generatedAt}`;
    setDeletingHistoryId(rowKey);
    setError(null);
    try {
      await deleteHistoryItem(analysisId, generatedAt);
      setHistoryItems((prev) =>
        prev.filter(
          (item) =>
            !(
              item.analysis_id === analysisId &&
              item.generated_at === generatedAt
            ),
        ),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error al eliminar del historial.');
    } finally {
      setDeletingHistoryId(null);
    }
  };

  const handleClearHistory = async () => {
    setClearingHistory(true);
    setError(null);
    try {
      await clearHistory();
      setHistoryItems([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error al limpiar el historial.');
    } finally {
      setClearingHistory(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <img
              src="/logo-biofinops.jpg"
              alt="BioFinOps"
              className="h-10 w-10 rounded-xl object-cover shadow-lg shadow-emerald-500/20 ring-1 ring-emerald-500/40"
            />
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-white sm:text-lg">
                  BioFinOps
                </h1>
                <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300 ring-1 ring-inset ring-emerald-500/30">
                  AWS {health?.region || 'us-east-2'}
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Auditoría de costos EC2, detección OOM y optimización Nextflow sin lock-in
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden items-center gap-1.5 rounded-full border border-slate-800 bg-slate-900 px-3 py-1 text-xs text-slate-300 sm:flex">
              <span
                className={`h-2 w-2 rounded-full ${
                  health?.status === 'ok' ? 'bg-emerald-400' : 'bg-amber-400'
                }`}
              />
              {health?.status === 'ok' ? 'API Serverless Online' : 'Conectando API...'}
            </div>

            <nav className="flex rounded-lg border border-slate-800 bg-slate-900 p-1 text-xs font-medium">
              <button
                type="button"
                onClick={() => setActiveTab('audit')}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 transition ${
                  activeTab === 'audit'
                    ? 'bg-emerald-600 text-white shadow'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Activity className="h-3.5 w-3.5" />
                Auditoría
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('history')}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 transition ${
                  activeTab === 'history'
                    ? 'bg-emerald-600 text-white shadow'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <History className="h-3.5 w-3.5" />
                Historial
              </button>
            </nav>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
        {error && (
          <div className="flex items-center justify-between gap-3 rounded-xl border border-rose-500/40 bg-rose-950/40 px-4 py-3 text-sm text-rose-200">
            <div className="flex items-center gap-2">
              <AlertOctagon className="h-4 w-4 shrink-0 text-rose-400" />
              <span>{error}</span>
            </div>
            <button
              type="button"
              onClick={() => setError(null)}
              className="rounded p-1 hover:bg-rose-900/50"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {activeTab === 'history' ? (
          <HistoryPanel
            items={historyItems}
            loading={loadingHistory}
            loadingId={loadingHistoryId}
            deletingId={deletingHistoryId}
            clearing={clearingHistory}
            onRefresh={loadHistory}
            onSelect={handleOpenHistoryItem}
            onDelete={handleDeleteHistoryItem}
            onClear={handleClearHistory}
          />
        ) : (
          <>
            {/* Input & FinOps Controls Grid */}
            <section className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              {/* Left: 1-Click Samples + Drag & Drop */}
              <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg lg:col-span-7">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Layers className="h-4 w-4 text-emerald-400" />
                    <h2 className="text-sm font-semibold text-white">
                      1. Elegí un caso real nf-core o subí tu trace.txt
                    </h2>
                  </div>
                  {customMode && (
                    <div className="flex items-center gap-2">
                      <span className="rounded-full bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-medium text-cyan-300">
                        Modo Archivo Propio
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setCustomMode(false);
                          setTraceFileName('');
                          setTraceContent('');
                          setConfigContent('');
                          setLogContent('');
                        }}
                        className="text-[11px] text-slate-400 underline hover:text-slate-200"
                      >
                        Limpiar
                      </button>
                    </div>
                  )}
                </div>

                {/* 3 Sample Cards */}
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  {samples.map((sample) => {
                    const isActive = !customMode && selectedSampleId === sample.id;
                    return (
                      <button
                        key={sample.id}
                        type="button"
                        onClick={() => handleSampleClick(sample.id)}
                        disabled={analyzing}
                        className={`flex flex-col justify-between rounded-xl border p-3.5 text-left transition ${
                          isActive
                            ? 'border-emerald-500 bg-emerald-500/10 ring-1 ring-emerald-500/40'
                            : 'border-slate-800 bg-slate-950/60 hover:border-slate-700 hover:bg-slate-800/50'
                        }`}
                      >
                        <div>
                          <div className="font-mono text-xs font-bold text-white">
                            {sample.pipeline_name}
                          </div>
                          <p className="mt-1 line-clamp-2 text-[11px] text-slate-400">
                            {sample.description}
                          </p>
                        </div>
                        <span className="mt-2.5 inline-block w-fit rounded bg-slate-800 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                          {sample.highlight}
                        </span>
                      </button>
                    );
                  })}
                </div>

                {/* Drag & Drop Upload */}
                <div
                  onDragOver={(e) => {
                    e.preventDefault();
                    setIsDragging(true);
                  }}
                  onDragLeave={() => setIsDragging(false)}
                  onDrop={handleDrop}
                  className={`rounded-xl border-2 border-dashed p-4 text-center transition ${
                    isDragging
                      ? 'border-emerald-400 bg-emerald-500/10'
                      : 'border-slate-700/80 bg-slate-950/40 hover:border-slate-600'
                  }`}
                >
                  <div className="flex flex-col items-center justify-center gap-2 sm:flex-row sm:justify-between">
                    <div className="flex items-center gap-3 text-left">
                      <UploadCloud className="h-7 w-7 shrink-0 text-cyan-400" />
                      <div>
                        <p className="text-xs font-medium text-slate-200">
                          {traceFileName
                            ? `Cargado: ${traceFileName}${configContent ? ' + .config' : ''}${logContent ? ' + .log' : ''}`
                            : 'Arrastrá tu trace.txt / .csv (y opcional nextflow.config / .nextflow.log)'}
                        </p>
                        <p className="text-[11px] text-slate-400">
                          Procesamiento en memoria, sin lock-in y hasta 1.4 MB
                        </p>
                      </div>
                    </div>

                    <label className="cursor-pointer rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700">
                      Seleccionar archivos
                      <input
                        type="file"
                        multiple
                        accept=".txt,.tsv,.csv,.config,.log"
                        className="hidden"
                        onChange={(e) => {
                          void processFiles(e.target.files);
                          e.target.value = '';
                        }}
                      />
                    </label>
                  </div>
                </div>
              </div>

              {/* Right: FinOps Simulation Parameters */}
              <div className="flex flex-col justify-between space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg lg:col-span-5">
                <div className="space-y-4">
                  <div className="flex items-center gap-2">
                    <Sliders className="h-4 w-4 text-cyan-400" />
                    <h2 className="text-sm font-semibold text-white">
                      2. Parámetros FinOps AWS
                    </h2>
                  </div>

                  {/* Safety Margin */}
                  <div>
                    <div className="mb-1.5 flex items-center justify-between text-xs">
                      <span className="text-slate-300">Margen de seguridad RAM</span>
                      <span className="font-mono font-bold text-emerald-400">
                        +{safetyMarginPct}%
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      {[15, 25, 40].map((val) => (
                        <button
                          key={val}
                          type="button"
                          onClick={() => setSafetyMarginPct(val)}
                          className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                            safetyMarginPct === val
                              ? 'bg-emerald-600 text-white'
                              : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                          }`}
                        >
                          +{val}%
                        </button>
                      ))}
                      <input
                        type="range"
                        min={10}
                        max={50}
                        step={5}
                        value={safetyMarginPct}
                        onChange={(e) => setSafetyMarginPct(Number(e.target.value))}
                        className="ml-2 flex-1 accent-emerald-500"
                      />
                    </div>
                  </div>

                  {/* Monthly Runs */}
                  <div>
                    <div className="mb-1.5 flex items-center justify-between text-xs">
                      <span className="text-slate-300">Proyección mensual</span>
                      <span className="font-mono font-bold text-cyan-300">
                        {monthlyRuns} corridas / mes
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      {[10, 100, 500].map((val) => (
                        <button
                          key={val}
                          type="button"
                          onClick={() => setMonthlyRuns(val)}
                          className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                            monthlyRuns === val
                              ? 'bg-cyan-600 text-white'
                              : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                          }`}
                        >
                          {val}
                        </button>
                      ))}
                      <input
                        type="number"
                        min={1}
                        max={10000}
                        value={monthlyRuns}
                        onChange={(e) =>
                          setMonthlyRuns(Math.max(1, Number(e.target.value) || 1))
                        }
                        className="ml-2 w-24 rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white focus:border-cyan-500 focus:outline-none"
                      />
                    </div>
                  </div>

                  {/* Spot & Graviton Toggles */}
                  <div className="grid grid-cols-2 gap-3 pt-1">
                    <button
                      type="button"
                      onClick={() => setPreferSpot((prev) => !prev)}
                      className={`flex items-center justify-between rounded-lg border px-3 py-2 text-xs font-medium transition ${
                        preferSpot
                          ? 'border-cyan-500/50 bg-cyan-500/10 text-cyan-200'
                          : 'border-slate-800 bg-slate-950/60 text-slate-400'
                      }`}
                    >
                      <span className="flex items-center gap-1.5">
                        <Zap className="h-3.5 w-3.5" />
                        EC2 Spot
                      </span>
                      <span>{preferSpot ? 'ON' : 'OFF'}</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => setPreferGraviton((prev) => !prev)}
                      className={`flex items-center justify-between rounded-lg border px-3 py-2 text-xs font-medium transition ${
                        preferGraviton
                          ? 'border-emerald-500/50 bg-emerald-500/10 text-emerald-200'
                          : 'border-slate-800 bg-slate-950/60 text-slate-400'
                      }`}
                    >
                      <span className="flex items-center gap-1.5">
                        <Cpu className="h-3.5 w-3.5" />
                        Graviton ARM64
                      </span>
                      <span>{preferGraviton ? 'ON' : 'OFF'}</span>
                    </button>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => runAnalysis()}
                  disabled={analyzing}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-emerald-500 to-cyan-500 px-4 py-2.5 text-sm font-bold text-slate-950 shadow-lg shadow-emerald-500/20 transition hover:brightness-110 disabled:opacity-60"
                >
                  {analyzing ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Analizando en AWS Lambda + Bedrock...
                    </>
                  ) : (
                    <>
                      <Play className="h-4 w-4 fill-current" />
                      Ejecutar Auditoría FinOps
                    </>
                  )}
                </button>
              </div>
            </section>

            {/* Report Results */}
            {analyzing && !report ? (
              <div className="flex flex-col items-center justify-center gap-3 rounded-xl border border-slate-800 bg-slate-900/50 py-16 text-slate-400">
                <Loader2 className="h-8 w-8 animate-spin text-emerald-400" />
                <p className="text-sm">
                  Calculando costos EC2 en us-east-2 y consultando Amazon Bedrock...
                </p>
              </div>
            ) : (
              report && (
                <div className="space-y-6">
                  {/* Report Metadata Bar */}
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/50 px-4 py-3 text-xs text-slate-400">
                    <div className="flex flex-wrap items-center gap-3">
                      <span className="inline-flex items-center gap-1.5 font-semibold text-white">
                        <Cloud className="h-4 w-4 text-cyan-400" />
                        {report.pipeline_name}
                      </span>
                      <span className="font-mono text-slate-300">
                        ID: {report.analysis_id}
                      </span>
                      <span>
                        {report.metrics.total_tasks} tareas ·{' '}
                        {report.metrics.total_runtime_hours} hrs cómputo
                      </span>
                    </div>
                    <div className="font-mono text-[11px] text-slate-500">
                      SHA-256: {report.content_hash.slice(0, 12)}…
                    </div>
                  </div>

                  {/* OOM Alerts Banner */}
                  {report.oom_alerts.length > 0 && (
                    <div className="rounded-xl border border-rose-500/40 bg-rose-950/25 p-4">
                      <div className="flex items-center gap-2 text-sm font-semibold text-rose-300">
                        <AlertOctagon className="h-4 w-4 text-rose-400" />
                        Se detectaron {report.oom_alerts.length} fallo(s) críticos por falta de memoria (OOM exit 137)
                      </div>
                      <ul className="mt-2 space-y-1 text-xs text-rose-200/90">
                        {report.oom_alerts.map((alert) => (
                          <li key={`${alert.task_id}-${alert.process_name}`}>
                            • <strong className="font-mono">{alert.process_name}</strong> ({alert.tag}):{' '}
                            {alert.message}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {/* Optimal Config Banner */}
                  {report.oom_alerts.length === 0 && report.savings_usd.savings_pct <= 0.5 && (
                    <div className="rounded-xl border border-emerald-500/40 bg-emerald-950/25 p-4 text-xs text-emerald-200">
                      <span className="font-semibold text-emerald-300">
                        Configuración en punto óptimo:{' '}
                      </span>
                      {report.savings_usd.optimized_monthly_usd <=
                      report.savings_usd.current_monthly_usd
                        ? 'Tu pipeline ya está corriendo con la asignación más eficiente para los parámetros elegidos.'
                        : `Tu pipeline ya opera cerca de su capacidad real; con el margen de seguridad (+${report.parameters.safety_margin_pct}%) se prioriza estabilidad sobre recorte de costo.`}
                    </div>
                  )}

                  {/* KPI Cards */}
                  <KpiCards metrics={report.metrics} savings={report.savings_usd} />

                  {/* Charts */}
                  <FinOpsCharts
                    processes={report.processes}
                    savings={report.savings_usd}
                  />

                  {/* AI Diagnosis */}
                  <AiDiagnosisPanel
                    diagnosis={report.ai_diagnosis}
                    transparency={report.finops_transparency}
                  />

                  {/* Process Table */}
                  <ProcessTable processes={report.processes} />

                  {/* Optimized Config Viewer */}
                  <ConfigViewer report={report} />
                </div>
              )
            )}
          </>
        )}
      </main>
    </div>
  );
}
