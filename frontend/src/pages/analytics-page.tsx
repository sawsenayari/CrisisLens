import { useEffect, useState } from "react";
import { Download, FileText, RefreshCw } from "lucide-react";
import { ErrorPanel, LoadingState } from "@/components/common/feedback";
import { PageHeader } from "@/components/common/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { downloadFeedbackPairs, getDashboardSummary, getFeedbackMetrics, getSituationReport } from "@/services/api";
import type { DashboardSummary, FeedbackMetrics } from "@/types/api";
import { getErrorMessage } from "@/lib/utils";

const urgencyLegend = [
  { value: 5, label: "U5 Critical", color: "bg-red-500" },
  { value: 4, label: "U4 High", color: "bg-orange-500" },
  { value: 3, label: "U3 Serious", color: "bg-amber-500" },
  { value: 2, label: "U2 Moderate", color: "bg-emerald-500" },
  { value: 1, label: "U1 Information", color: "bg-teal-600" },
];

function DistributionChart({ title, items, color }: { title: string; items: { label: string; value: number }[]; color: string }) {
  const max = Math.max(1, ...items.map((item) => item.value));
  return <Card><CardHeader><CardTitle className="text-base">{title}</CardTitle></CardHeader><CardContent className="space-y-4">{items.length ? items.map((item) => <div key={item.label}><div className="mb-1.5 flex justify-between text-sm"><span className="text-slate-600">{item.label}</span><strong className="text-slate-800">{item.value}</strong></div><div className="h-2.5 rounded-full bg-slate-100"><div className={`h-2.5 rounded-full ${color}`} style={{ width: `${Math.max(item.value ? 4 : 0, item.value / max * 100)}%` }} /></div></div>) : <p className="text-sm text-slate-500">No reports to chart.</p>}</CardContent></Card>;
}

function TeamUrgencyChart({ data }: { data: DashboardSummary["urgency_team_distribution"] }) {
  const teams = [...new Set(data.map((item) => item.team))];
  const max = Math.max(1, ...teams.map((team) => data.filter((item) => item.team === team).reduce((sum, item) => sum + item.value, 0)));
  return <Card className="mt-5"><CardHeader><CardTitle className="text-base">Urgency by response team</CardTitle><p className="text-sm text-slate-500">Stored dispatch assignments; duplicates remain included in historical counts.</p></CardHeader><CardContent className="space-y-4">
    {teams.length ? teams.map((team) => {
      const rows = data.filter((item) => item.team === team);
      const total = rows.reduce((sum, item) => sum + item.value, 0);
      return <div key={team}><div className="mb-1.5 flex justify-between text-xs"><span className="font-semibold capitalize text-slate-700">{team}</span><span className="text-slate-500">{total}</span></div><div className="flex h-3 overflow-hidden rounded-full bg-slate-100" aria-label={`${team}: ${total} reports`}>{urgencyLegend.map((level) => { const value = rows.find((item) => item.urgency === level.value)?.value ?? 0; return value ? <span key={level.value} title={`${level.label}: ${value}`} className={level.color} style={{ width: `${(value / max) * 100}%` }} /> : null; })}</div></div>;
    }) : <p className="text-sm text-slate-500">No team assignments to chart.</p>}
    <div className="flex flex-wrap gap-x-4 gap-y-2 border-t border-slate-100 pt-4">{urgencyLegend.map((item) => <span key={item.value} className="inline-flex items-center gap-1.5 text-xs text-slate-500"><span className={`h-2.5 w-2.5 rounded-sm ${item.color}`} />{item.label}</span>)}</div>
  </CardContent></Card>;
}

export function AnalyticsPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [feedback, setFeedback] = useState<FeedbackMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [situation, setSituation] = useState("");
  const [sitrepLoading, setSitrepLoading] = useState(false);
  const [sitrepError, setSitrepError] = useState("");
  const [exportError, setExportError] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([getDashboardSummary(), getFeedbackMetrics()]).then(([summaryResult, feedbackResult]) => {
      if (active) { setSummary(summaryResult); setFeedback(feedbackResult.metrics); }
    }).catch((err: unknown) => active && setError(getErrorMessage(err))).finally(() => active && setLoading(false));
    return () => { active = false; };
  }, []);

  async function createSitrep() {
    setSitrepLoading(true); setSitrepError(""); setSituation("");
    try { const result = await getSituationReport(6); setSituation(result.report); }
    catch (err) { setSitrepError(getErrorMessage(err)); }
    finally { setSitrepLoading(false); }
  }

  async function exportPairs() {
    setExportError("");
    try { await downloadFeedbackPairs(); }
    catch (err) { setExportError(getErrorMessage(err)); }
  }

  return (
    <div className="animate-soft-in">
      <PageHeader title="Analytics & situation" description="Trends and human-feedback measurements calculated from stored reports." action={<Button variant="outline" onClick={() => window.location.reload()}><RefreshCw className="h-4 w-4" />Refresh</Button>} />
      {loading && <LoadingState label="Loading analytics" />}
      {error && <ErrorPanel message={error} />}
      {summary && !loading && <>
        <div className="grid gap-5 lg:grid-cols-2">
          <DistributionChart title="Reports by urgency" items={summary.urgency_distribution.map((item) => ({ ...item, label: `U${item.label}` }))} color="bg-blue-600" />
          <DistributionChart title="Reports by hazard" items={summary.hazard_distribution} color="bg-teal-700" />
        </div>
        <TeamUrgencyChart data={summary.urgency_team_distribution} />
        <Card className="mt-5">
          <CardHeader className="flex-row items-center justify-between"><div><CardTitle className="flex items-center gap-2 text-base"><FileText className="h-4 w-4 text-blue-600" />Situation report</CardTitle><p className="text-sm text-slate-500">Generate a six-hour summary using stored, non-duplicate reports.</p></div><Button onClick={createSitrep} disabled={sitrepLoading}>{sitrepLoading ? "Generating…" : "Generate sitrep"}</Button></CardHeader>
          <CardContent>{sitrepError && <p className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">{sitrepError}</p>}{situation ? <article className="whitespace-pre-wrap rounded-xl border border-slate-100 bg-slate-50 p-5 text-sm leading-7 text-slate-700">{situation}</article> : <p className="text-sm text-slate-500">No situation report generated in this session.</p>}</CardContent>
        </Card>
        <Card className="mt-5">
          <CardHeader className="flex-row items-center justify-between"><div><CardTitle className="text-base">Human feedback</CardTitle><p className="text-sm text-slate-500">Agreement between recorded human and AI urgency assessments.</p></div><Button variant="outline" onClick={exportPairs}><Download className="h-4 w-4" />Export preference pairs</Button></CardHeader>
          <CardContent>{exportError && <p role="alert" className="mb-3 text-sm text-red-700">{exportError}</p>}{feedback ? <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4"><Metric label="Reviewed reports" value={feedback.n} /><Metric label="Exact agreement" value={`${Math.round(feedback.accord * 100)}%`} /><Metric label="Mean absolute error" value={feedback.erreur_abs_moyenne.toFixed(2)} /><Metric label="Under-triage / Over-triage" value={`${Math.round(feedback.sous_triage * 100)}% / ${Math.round(feedback.sur_triage * 100)}%`} /></div> : <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500">No human/AI urgency feedback has been recorded yet.</p>}</CardContent>
        </Card>
      </>}
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return <div className="rounded-xl border border-slate-100 bg-slate-50 p-4"><p className="text-xs font-medium text-slate-500">{label}</p><p className="mt-1 text-xl font-bold text-slate-900">{value}</p></div>;
}
