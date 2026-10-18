import type {
  AlertsResponse,
  DashboardSummary,
  FeedbackMetrics,
  PageOfReports,
  PendingReport,
  RecentStats,
  ReportDetail,
  ReportResult,
  SystemStatus,
} from "@/types/api";

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, init);
  } catch {
    throw new ApiError("CrisisLens API is unreachable. Check that the backend is running on port 8000.", 0);
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: unknown; message?: string };
      if (typeof body.detail === "string") message = body.detail;
      else if (typeof body.message === "string") message = body.message;
      else if (body.detail) message = JSON.stringify(body.detail);
    } catch {
      // Keep the status-based message when the response isn't JSON.
    }
    throw new ApiError(message, response.status);
  }
  return response.json() as Promise<T>;
}

export interface ReportFilters {
  page?: number;
  page_size?: number;
  q?: string;
  status?: string;
  urgency?: number;
  team?: string;
  hazard?: string;
  from_ts?: number;
  to_ts?: number;
  include_duplicates?: boolean;
  sort?: "newest" | "oldest" | "urgency_high" | "urgency_low";
}

export function getDashboardSummary() {
  return request<DashboardSummary>("/dashboard/summary");
}

export function listReports(filters: ReportFilters = {}) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  return request<PageOfReports>(`/reports?${params.toString()}`);
}

export function getReport(id: number) {
  return request<ReportDetail>(`/reports/${id}`);
}

export function getPendingReports() {
  return request<{ pending: PendingReport[] }>("/pending?minutes=0");
}

export function getRecentStats(minutes = 30) {
  return request<RecentStats>(`/stats?minutes=${minutes}`);
}

export function getSystemStatus() {
  return request<SystemStatus>("/system/status");
}

export function getAlerts() {
  return request<AlertsResponse>("/alerts?limit=500");
}

export function getAlert(id: string) {
  return request<Record<string, unknown>>(`/alerts/${encodeURIComponent(id)}`);
}

export function clearAlerts() {
  return request<{ ok: boolean }>("/alerts", { method: "DELETE" });
}

export function runAutomation(kind: "sla" | "surge", demo: boolean) {
  const form = new FormData();
  form.set("demo", String(demo));
  return request<Record<string, unknown>>(`/automation/${kind}`, { method: "POST", body: form });
}

export function reviewReport(id: number, decision: "approved" | "rejected", urgency: number, comment: string) {
  const form = new FormData();
  form.set("decision", decision);
  form.set("human_urgency", String(urgency));
  form.set("comment", comment);
  return request<{ ok: boolean }>(`/review/${id}`, { method: "POST", body: form });
}

export function getSituationReport(hours = 6) {
  return request<{ report: string; n: number }>(`/sitrep?hours=${hours}`);
}

export function getFeedbackMetrics() {
  return request<{ metrics: FeedbackMetrics | null }>("/feedback/metrics");
}

export async function downloadFeedbackPairs() {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/feedback/export`);
  } catch {
    throw new ApiError("CrisisLens API is unreachable.", 0);
  }
  if (!response.ok) throw new ApiError(`Export failed (${response.status})`, response.status);
  const blob = await response.blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "preferences.jsonl";
  link.click();
  URL.revokeObjectURL(link.href);
}

export interface SubmitReportInput {
  text: string;
  image?: File | null;
  audio?: File | null;
  viaN8n: boolean;
  onProgress?: (progress: number) => void;
}

export function submitReport({ text, image, audio, viaN8n, onProgress }: SubmitReportInput): Promise<ReportResult> {
  const form = new FormData();
  form.set("text", text);
  form.set("chat_id", "react-frontend");
  if (image) form.set("image", image, image.name);
  if (audio) form.set("audio", audio, audio.name);
  const path = viaN8n ? "/report_n8n" : "/report";

  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE_URL}${path}`);
    xhr.timeout = 1_200_000;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(Math.round((event.loaded / event.total) * 100));
    };
    xhr.onerror = () => reject(new ApiError("Unable to reach the report service.", 0));
    xhr.ontimeout = () => reject(new ApiError("Report processing timed out. Check the API and n8n execution logs.", 0));
    xhr.onload = () => {
      let body: unknown;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        body = { detail: xhr.responseText };
      }
      if (xhr.status < 200 || xhr.status >= 300) {
        const detail = (body as { detail?: unknown })?.detail;
        reject(new ApiError(typeof detail === "string" ? detail : `Report failed (${xhr.status})`, xhr.status));
        return;
      }
      onProgress?.(100);
      resolve(body as ReportResult);
    };
    xhr.send(form);
  });
}
