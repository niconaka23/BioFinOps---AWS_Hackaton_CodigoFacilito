export interface HealthResponse {
  status: string;
  service: string;
  schema_version: string;
  region: string;
  bedrock_model_id: string;
}

export interface SampleInfo {
  id: string;
  pipeline_name: string;
  description: string;
  highlight: string;
}

export interface AnalysisParameters {
  safety_margin_pct: number;
  monthly_runs: number;
  prefer_spot: boolean;
  prefer_graviton: boolean;
}

export interface AnalysisMetrics {
  total_tasks: number;
  total_processes: number;
  completed_tasks: number;
  failed_tasks: number;
  oom_failures: number;
  timeout_failures: number;
  overprovisioned_processes: number;
  total_runtime_hours: number;
  ram_utilization_pct: number;
  cpu_utilization_pct: number;
}

export interface OomAlert {
  process_name: string;
  task_id: string;
  tag: string;
  exit_code: number;
  requested_memory_gb: number;
  peak_rss_gb: number;
  recommended_memory_gb: number;
  severity: string;
  message: string;
}

export interface SavingsUsd {
  current_run_usd: number;
  rightsized_ondemand_run_usd: number;
  optimized_run_usd: number;
  savings_per_run_usd: number;
  savings_pct: number;
  monthly_runs: number;
  current_monthly_usd: number;
  optimized_monthly_usd: number;
  monthly_savings_usd: number;
  annual_savings_usd: number;
}

export interface RecommendedInstance {
  instance_type: string;
  arch: string;
  vcpus: number;
  memory_gb: number;
  spot_enabled: boolean;
  hourly_usd: number;
}

export interface ProcessReport {
  process_name: string;
  task_count: number;
  completed_count: number;
  failed_count: number;
  oom_count: number;
  timeout_count: number;
  status: 'OOM_FAILED' | 'TIMEOUT' | 'OVERPROVISIONED' | 'OK' | string;
  requested_cpus: number;
  requested_memory_gb: number;
  max_peak_rss_gb: number;
  avg_peak_rss_gb: number;
  max_cpu_pct: number;
  avg_cpu_pct: number;
  ram_efficiency_pct: number;
  cpu_efficiency_pct: number;
  recommended_cpus: number;
  recommended_memory_gb: number;
  total_runtime_sec: number;
  current_cost_usd: number;
  rightsized_ondemand_usd: number;
  optimized_cost_usd: number;
  current_instance: string;
  recommended_instance: RecommendedInstance;
}

export interface OptimizedConfig {
  filename: string;
  process_rules_count: number;
  content: string;
}

export interface AiDiagnosis {
  executive_summary: string;
  root_causes: string[];
  recommendations: string[];
  graviton_notes?: string;
  spot_risk_assessment?: string;
  fallback_reason?: string;
}

export interface FinOpsTransparency {
  cache_status: 'HIT' | 'MISS' | string;
  bedrock_status: 'LIVE' | 'CACHED' | 'FALLBACK' | string;
  model_id: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  bedrock_cost_usd: number;
  saved_bedrock_cost_usd?: number;
  cached_from_analysis_id?: string;
}

export interface FullAnalysisReport {
  schema_version: string;
  analysis_id: string;
  content_hash: string;
  generated_at: string;
  pipeline_name: string;
  region: string;
  parameters: AnalysisParameters;
  metrics: AnalysisMetrics;
  oom_alerts: OomAlert[];
  savings_usd: SavingsUsd;
  processes: ProcessReport[];
  optimized_config: OptimizedConfig;
  ai_diagnosis: AiDiagnosis;
  finops_transparency: FinOpsTransparency;
  storage?: {
    report_key: string;
    trace_key: string;
    config_key: string;
  };
}

export interface HistoryItem {
  analysis_id: string;
  content_hash: string;
  pipeline_name: string;
  region: string;
  generated_at: string;
  total_tasks: number;
  oom_failures: number;
  savings_pct: number;
  current_monthly_usd: number;
  optimized_monthly_usd: number;
  monthly_savings_usd: number;
  cache_status: string;
}

export interface AnalyzePayload {
  sample_id?: string;
  trace_content?: string;
  config_content?: string;
  log_content?: string;
  pipeline_name?: string;
  safety_margin_pct: number;
  monthly_runs: number;
  prefer_spot: boolean;
  prefer_graviton: boolean;
  bypass_cache?: boolean;
}
