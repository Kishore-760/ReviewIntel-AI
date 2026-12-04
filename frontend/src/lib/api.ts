import axios from "axios";
import { supabase } from "../auth/supabase";
import type {
  Analysis,
  AnalysisHistory,
  Comparison,
  AnalysisAnalytics,
  AnalysisCreateRequest,
  InsightResults,
  GeneratedReport,
  GeneratedReportList,
  CsvImportResult,
  ReportOptions,
  ReviewFilters,
  ReviewPage,
  SentimentResults,
  SentimentRun,
} from "../types/analysis";

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1",
  timeout: 15_000,
  headers: { "Content-Type": "application/json" },
});

api.interceptors.request.use(async (config) => {
  if (supabase) {
    const { data, error } = await supabase.auth.getSession();
    if (error) throw error;
    if (data.session?.access_token) {
      config.headers.Authorization = `Bearer ${data.session.access_token}`;
    }
  }
  return config;
});

export function getApiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail: unknown = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      const messages = detail
        .map((item) =>
          typeof item === "object" && item !== null && "msg" in item
            ? String(item.msg)
            : "",
        )
        .filter(Boolean);
      if (messages.length) return messages.join(" ");
    }
    if (error.code === "ECONNABORTED") {
      return "The API request timed out. Please try again.";
    }
    if (!error.response) {
      return "Could not reach the ReviewIntel API. Check that the backend is running and try again.";
    }
    return `The API request failed (${error.response.status}). Please try again.`;
  }
  return "An unexpected error occurred. Please try again.";
}

export async function createAnalysis(payload: AnalysisCreateRequest): Promise<Analysis> {
  const response = await api.post<Analysis>("/analyses", payload);
  return response.data;
}

export async function getAnalysis(analysisId: string, signal?: AbortSignal): Promise<Analysis> {
  const response = await api.get<Analysis>(`/analyses/${encodeURIComponent(analysisId)}`, { signal });
  return response.data;
}

export async function startReviewCollection(analysisId: string): Promise<Analysis> {
  const response = await api.post<Analysis>(
    `/analyses/${encodeURIComponent(analysisId)}/reviews/collect`,
  );
  return response.data;
}

export async function getAnalysisHistory(
  options: { page?: number; page_size?: number; search?: string },
  signal?: AbortSignal,
): Promise<AnalysisHistory> {
  const response = await api.get<AnalysisHistory>("/analyses", { params: options, signal });
  return response.data;
}

export async function deleteAnalysis(analysisId: string): Promise<void> {
  await api.delete(`/analyses/${encodeURIComponent(analysisId)}`);
}

export async function compareAnalyses(payload: {
  analysis_a_id: string;
  analysis_b_id: string;
  period_start: string;
  period_end: string;
}): Promise<Comparison> {
  const response = await api.post<Comparison>("/comparisons", payload);
  return response.data;
}

export async function uploadCsvReviews(
  analysisId: string,
  file: File,
): Promise<CsvImportResult> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await api.post<CsvImportResult>(
    `/analyses/${encodeURIComponent(analysisId)}/reviews/import`,
    formData,
    { headers: { "Content-Type": "multipart/form-data" } },
  );
  return response.data;
}

export async function getAnalysisReviews(
  analysisId: string,
  filters: ReviewFilters,
  signal?: AbortSignal,
): Promise<ReviewPage> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  const response = await api.get<ReviewPage>(
    `/analyses/${encodeURIComponent(analysisId)}/reviews`,
    { params, signal },
  );
  return response.data;
}

export async function queueSentimentAnalysis(analysisId: string): Promise<SentimentRun> {
  const response = await api.post<SentimentRun>(
    `/analyses/${encodeURIComponent(analysisId)}/sentiment/analyze`,
  );
  return response.data;
}

export async function getSentimentResults(
  analysisId: string,
  signal?: AbortSignal,
): Promise<SentimentResults> {
  const response = await api.get<SentimentResults>(
    `/analyses/${encodeURIComponent(analysisId)}/sentiment/results`,
    { signal },
  );
  return response.data;
}

export async function getAnalysisAnalytics(
  analysisId: string,
  signal?: AbortSignal,
): Promise<AnalysisAnalytics> {
  const response = await api.get<AnalysisAnalytics>(
    `/analyses/${encodeURIComponent(analysisId)}/analytics`,
    { signal },
  );
  return response.data;
}

export async function getAnalysisInsights(
  analysisId: string,
  signal?: AbortSignal,
): Promise<InsightResults> {
  const response = await api.get<InsightResults>(
    `/analyses/${encodeURIComponent(analysisId)}/insights`,
    { signal },
  );
  return response.data;
}

export async function generateAnalysisInsights(
  analysisId: string,
): Promise<InsightResults> {
  const response = await api.post<InsightResults>(
    `/analyses/${encodeURIComponent(analysisId)}/insights/generate`,
  );
  return response.data;
}

export async function generateAnalysisReport(
  analysisId: string,
  options: ReportOptions,
): Promise<GeneratedReport> {
  const response = await api.post<GeneratedReport>(
    `/analyses/${encodeURIComponent(analysisId)}/reports`,
    options,
    { timeout: 120_000 },
  );
  return response.data;
}

export async function getAnalysisReports(
  analysisId: string,
  signal?: AbortSignal,
): Promise<GeneratedReportList> {
  const response = await api.get<GeneratedReportList>(
    `/analyses/${encodeURIComponent(analysisId)}/reports`,
    { signal },
  );
  return response.data;
}

export async function downloadAnalysisReport(report: GeneratedReport): Promise<void> {
  if (!report.download_url) {
    throw new Error("This report is not ready to download.");
  }
  const response = await api.get<Blob>(report.download_url, { responseType: "blob", timeout: 60_000 });
  const objectUrl = URL.createObjectURL(response.data);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = `reviewintel-${report.analysis_id}.${report.format}`;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(objectUrl);
}
