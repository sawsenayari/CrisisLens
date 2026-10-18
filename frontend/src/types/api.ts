export type ReportStatus = "pending_review" | "auto" | "rejected" | "duplicate" | string;

export interface ReviewRecord {
  decision: string | null;
  human_urgency: number | null;
  comment: string | null;
  reviewed_at: string | null;
  ai_urgency: number | null;
}

export interface ReportSummary {
  id: number;
  ts: number;
  submitted_at: string;
  raw_text: string;
  summary: string;
  hazard: string;
  urgency: number;
  team: string;
  status: ReportStatus;
  duplicate: boolean;
  latency_s: number;
  has_image: boolean;
  has_audio: boolean;
  audio_name: string | null;
  transcription_status: string;
  transcription_error: string | null;
  needs_human_review: boolean;
  review: ReviewRecord | null;
}

export interface ProtocolAction {
  step_fr: string;
  source_id: string;
}

export interface ReportDetail extends ReportSummary {
  intake: {
    hazard_type?: string;
    needs?: string[];
    damage_severity?: string;
    people_at_risk?: string;
    visible_hazards?: string[];
    location_text?: string | null;
    summary_fr?: string;
    confidence?: number;
    [key: string]: unknown;
  };
  verification: {
    credibility?: number;
    image_text_consistent?: boolean | null;
    flags?: string[];
    reasoning_fr?: string;
    [key: string]: unknown;
  };
  protocol: { actions?: ProtocolAction[]; no_protocol_found?: boolean; [key: string]: unknown };
  dispatch: {
    urgency?: number;
    team?: string;
    reasoning_fr?: string;
    agreement?: number;
    needs_human_review?: boolean;
    [key: string]: unknown;
  };
  image_url: string | null;
  audio_url: string | null;
}

export interface ReportResult {
  id: number;
  transcript: string;
  status: ReportStatus;
  duplicate: boolean;
  transcription_status: string;
  transcription_error: string | null;
  intake: ReportDetail["intake"];
  verification: ReportDetail["verification"];
  protocol: ReportDetail["protocol"];
  dispatch: ReportDetail["dispatch"];
  rag_verdict: string;
  latency_s: number;
}

export interface PageOfReports {
  items: ReportSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface DashboardSummary {
  totals: {
    reports: number;
    critical: number;
    pending_review: number;
    resolved: number;
    duplicates: number;
    late_reviews: number;
    avg_latency_s: number;
  };
  urgency_distribution: { label: string; value: number }[];
  hazard_distribution: { label: string; value: number }[];
  team_distribution: { label: string; value: number }[];
  urgency_team_distribution: { team: string; urgency: number; value: number }[];
  recent_reports: ReportSummary[];
}

export interface PendingReport {
  id: number;
  age_min: number;
  urgency: number;
  team: string;
  hazard: string;
  summary: string;
}

export interface RecentStats {
  minutes: number;
  by_hazard: Record<string, { total: number; urgent: number; duplicates: number; max_urgency: number }>;
  pending: number;
}

export interface SystemStatus {
  services: { api: boolean; ollama: boolean; n8n: boolean; mailpit: boolean | null };
}

export interface AlertMessage {
  ID: string;
  Subject: string;
  From?: { Address?: string; Name?: string };
  To?: { Address: string; Name?: string }[];
  Created?: string;
  [key: string]: unknown;
}

export interface AlertsResponse {
  enabled: boolean;
  messages: AlertMessage[];
}

export interface FeedbackMetrics {
  n: number;
  accord: number;
  erreur_abs_moyenne: number;
  sous_triage: number;
  sur_triage: number;
}
