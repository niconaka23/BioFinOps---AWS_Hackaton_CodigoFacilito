import type {
  AnalyzePayload,
  FullAnalysisReport,
  HealthResponse,
  HistoryItem,
  SampleInfo,
} from './types';

export const API_BASE_URL = (
  import.meta.env.VITE_API_URL ||
  'https://zdtkfbdle5.execute-api.us-east-2.amazonaws.com'
).replace(/\/+$/, '');

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message =
      typeof data?.error === 'string'
        ? data.error
        : `Error HTTP ${response.status} al consultar ${path}`;
    throw new Error(message);
  }
  return data as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>('/health');
}

export async function fetchSamples(): Promise<SampleInfo[]> {
  const res = await requestJson<{ samples: SampleInfo[] }>('/samples');
  return res.samples || [];
}

export function analyzePipeline(payload: AnalyzePayload): Promise<FullAnalysisReport> {
  return requestJson<FullAnalysisReport>('/analyze', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchHistory(limit = 20): Promise<HistoryItem[]> {
  const res = await requestJson<{ items: HistoryItem[]; count: number }>(
    `/history?limit=${limit}`,
  );
  return res.items || [];
}

export function fetchHistoryDetail(analysisId: string): Promise<FullAnalysisReport> {
  return requestJson<FullAnalysisReport>(
    `/history/${encodeURIComponent(analysisId)}`,
  );
}

export function deleteHistoryItem(
  analysisId: string,
  generatedAt?: string,
): Promise<{ deleted: boolean; analysis_id: string }> {
  const qs = generatedAt
    ? `?generated_at=${encodeURIComponent(generatedAt)}`
    : '';
  return requestJson<{ deleted: boolean; analysis_id: string }>(
    `/history/${encodeURIComponent(analysisId)}${qs}`,
    { method: 'DELETE' },
  );
}

export function clearHistory(): Promise<{ deleted: number }> {
  return requestJson<{ deleted: number }>('/history', {
    method: 'DELETE',
  });
}
