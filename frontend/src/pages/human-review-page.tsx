import { useCallback, useEffect, useState } from "react";
import { ArrowRight, Clock3, Image as ImageIcon, Mic2 } from "lucide-react";
import { Link } from "react-router-dom";
import { PageHeader } from "@/components/common/page-header";
import { EmptyState, ErrorPanel, LoadingState } from "@/components/common/feedback";
import { StatusBadge, UrgencyBadge } from "@/components/common/status-badges";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { formatAge, formatDate, titleCase } from "@/lib/utils";
import { listReports } from "@/services/api";
import type { ReportSummary } from "@/types/api";

const reviewTarget: Record<number, number> = { 5: 5, 4: 10, 3: 30, 2: 60, 1: 120 };

export function HumanReviewPage() {
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const load = useCallback(() => {
    setLoading(true); setError("");
    listReports({ page: 1, page_size: 100, status: "pending_review", sort: "urgency_high" })
      .then((result) => setReports(result.items))
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load the review queue."))
      .finally(() => setLoading(false));
  }, []);
  useEffect(() => { load(); }, [load, reload]);

  return (
    <div className="animate-soft-in">
      <PageHeader title="Human review" description="Triage decisions awaiting an operator confirmation. Review the original report, evidence, and cited guidance before recording a decision." action={<Button variant="outline" onClick={() => setReload((value) => value + 1)}>Refresh queue</Button>} />
      {loading && <LoadingState label="Loading review queue" />}
      {error && <ErrorPanel message={error} onRetry={() => setReload((value) => value + 1)} />}
      {!loading && !error && reports.length === 0 && <EmptyState title="Review queue is clear" description="There are no reports currently awaiting human review." />}
      {!loading && !error && reports.length > 0 && <div className="space-y-3">
        {reports.map((report) => {
          const age = Math.max(0, (Date.now() / 1000 - report.ts) / 60);
          const target = reviewTarget[report.urgency] ?? 60;
          const late = age >= target;
          const progress = Math.min(100, (age / target) * 100);
          return (
            <Card key={report.id} className="overflow-hidden transition-shadow hover:shadow-panel">
              <div className={`h-1 ${late ? "bg-red-500" : report.urgency >= 4 ? "bg-orange-400" : "bg-amber-400"}`} />
              <div className="flex flex-col gap-4 p-5 lg:flex-row lg:items-center">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2"><UrgencyBadge urgency={report.urgency} /><StatusBadge status={report.status} /><span className="text-xs font-semibold text-slate-400">#{report.id}</span></div>
                  <h2 className="mt-3 truncate text-base font-semibold text-slate-900">{report.summary || report.raw_text || "Untitled report"}</h2>
                  <p className="mt-1 text-sm text-slate-500">{titleCase(report.hazard)} · {titleCase(report.team)} · Submitted {formatDate(report.submitted_at)}</p>
                  <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                    {report.has_image && <span className="inline-flex items-center gap-1"><ImageIcon className="h-3.5 w-3.5" />Photo attached</span>}
                    {report.has_audio && <span className="inline-flex items-center gap-1"><Mic2 className="h-3.5 w-3.5" />Audio · {report.transcription_status}</span>}
                    <span className={`inline-flex items-center gap-1 font-medium ${late ? "text-red-700" : "text-slate-500"}`}><Clock3 className="h-3.5 w-3.5" />Waiting {formatAge(age)} · target {target} min{late ? " · overdue" : ""}</span>
                  </div>
                  <div className="mt-3 h-1.5 max-w-xl overflow-hidden rounded-full bg-slate-100"><div className={`h-full rounded-full ${late ? "bg-red-500" : "bg-blue-500"}`} style={{ width: `${progress}%` }} /></div>
                </div>
                <Button asChild variant={late ? "destructive" : "default"} className="shrink-0"><Link to={`/incidents/${report.id}`}>Review report <ArrowRight className="h-4 w-4" /></Link></Button>
              </div>
            </Card>
          );
        })}
      </div>}
    </div>
  );
}
