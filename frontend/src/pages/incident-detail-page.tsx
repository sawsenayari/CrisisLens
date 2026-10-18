import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Check, FileText, MapPin, Mic2, ShieldAlert, X } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { PageHeader } from "@/components/common/page-header";
import { ErrorPanel, LoadingState } from "@/components/common/feedback";
import { StatusBadge, UrgencyBadge } from "@/components/common/status-badges";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { API_BASE_URL, getReport, reviewReport } from "@/services/api";
import type { ReportDetail } from "@/types/api";
import { formatDate, titleCase } from "@/lib/utils";

function DetailList({ items }: { items: [string, string][] }) {
  return <dl className="grid gap-x-5 gap-y-3 sm:grid-cols-2">{items.map(([label, value]) => <div key={label}><dt className="text-xs font-semibold uppercase tracking-wide text-slate-400">{label}</dt><dd className="mt-1 break-words text-sm font-medium text-slate-700">{value || "—"}</dd></div>)}</dl>;
}

export function IncidentDetailPage() {
  const { id } = useParams();
  const reportId = Number(id);
  const navigate = useNavigate();
  const [report, setReport] = useState<ReportDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reviewUrgency, setReviewUrgency] = useState("3");
  const [comment, setComment] = useState("");
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");

  const load = useCallback(() => {
    if (!Number.isInteger(reportId) || reportId <= 0) { setError("Invalid report ID."); setLoading(false); return; }
    setLoading(true); setError("");
    getReport(reportId).then((data) => {
      setReport(data);
      setReviewUrgency(String(data.review?.human_urgency || data.urgency));
      setComment(data.review?.comment || "");
    }).catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load this report."))
      .finally(() => setLoading(false));
  }, [reportId]);
  useEffect(() => { load(); }, [load]);

  async function submitReview(decision: "approved" | "rejected") {
    if (!report) return;
    setSaving(true); setNotice(""); setError("");
    try {
      await reviewReport(report.id, decision, Number(reviewUrgency), comment);
      setNotice(decision === "approved" ? "Review saved and report approved." : "Review saved and report rejected.");
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the review.");
    } finally { setSaving(false); }
  }

  if (loading) return <LoadingState label="Loading incident" />;
  if (error && !report) return <div className="space-y-4"><Button variant="ghost" onClick={() => navigate(-1)}><ArrowLeft className="h-4 w-4" />Back</Button><ErrorPanel message={error} onRetry={load} /></div>;
  if (!report) return null;

  const protocolActions = report.protocol.actions ?? [];
  const flags = report.verification.flags ?? [];

  return (
    <div className="animate-soft-in">
      <Button variant="ghost" className="mb-4 -ml-3" onClick={() => navigate(-1)}><ArrowLeft className="h-4 w-4" />Back to incidents</Button>
      <PageHeader title={`Incident #${report.id}`} description={report.intake.summary_fr || report.summary} action={<div className="flex flex-wrap items-center gap-2"><UrgencyBadge urgency={report.urgency} /><StatusBadge status={report.status} /></div>} />
      {error && <div className="mb-5"><ErrorPanel message={error} /></div>}
      {notice && <div role="status" className="mb-5 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800">{notice}</div>}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.55fr)_minmax(320px,0.8fr)]">
        <div className="space-y-5">
          <Card>
            <CardHeader><CardTitle className="flex items-center gap-2 text-base"><FileText className="h-4 w-4 text-blue-600" />Citizen report</CardTitle></CardHeader>
            <CardContent>
              <blockquote className="whitespace-pre-wrap rounded-xl border border-slate-100 bg-slate-50 p-4 text-sm leading-7 text-slate-700">{report.raw_text || "No citizen text was provided."}</blockquote>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <DetailList items={[["Submitted", formatDate(report.submitted_at)], ["Location", report.intake.location_text || "Not provided"], ["Hazard", titleCase(report.intake.hazard_type)], ["Processing time", `${Number(report.latency_s || 0).toFixed(1)} seconds`]]} />
              </div>
            </CardContent>
          </Card>

          {(report.has_image || report.has_audio) && <Card>
            <CardHeader><CardTitle className="text-base">Original evidence</CardTitle></CardHeader>
            <CardContent className="grid gap-5 md:grid-cols-2">
              {report.image_url && <div><p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Photo evidence</p><img src={`${API_BASE_URL}${report.image_url}`} alt={`Original evidence for incident ${report.id}`} className="max-h-[420px] w-full rounded-xl border border-slate-200 bg-slate-50 object-contain" /></div>}
              {report.audio_url && <div><p className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-400"><Mic2 className="h-4 w-4" />{report.audio_name || "Audio evidence"}</p><audio controls preload="metadata" className="w-full" src={`${API_BASE_URL}${report.audio_url}`}>Audio playback is not supported in this browser.</audio>
                <div className="mt-3 rounded-xl bg-slate-50 p-3 text-sm"><p className="font-semibold text-slate-700">Transcription: {titleCase(report.transcription_status)}</p>{report.transcription_error && <p className="mt-1 text-red-700">{report.transcription_error}</p>}</div>
              </div>}
            </CardContent>
          </Card>}

          <Card>
            <CardHeader><CardTitle className="text-base">Protocol actions & sources</CardTitle><p className="text-sm text-slate-500">Actions are AI-generated from retrieved RAG excerpts. Each stored source ID is shown for verification.</p></CardHeader>
            <CardContent>
              {report.protocol.no_protocol_found || protocolActions.length === 0 ? <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><p className="font-semibold">No sufficiently reliable protocol was retrieved.</p><p className="mt-1">Use operator judgment; no guidance or citations are inferred here.</p></div> : <div className="space-y-3">{protocolActions.map((action, index) => <div key={`${action.source_id}-${index}`} className="rounded-xl border border-slate-200 p-4"><div className="flex items-start gap-3"><span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-blue-50 text-xs font-bold text-blue-700">{index + 1}</span><div><p className="text-sm leading-6 text-slate-800">{action.step_fr}</p><p className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-teal-700"><MapPin className="h-3.5 w-3.5" />Source: {action.source_id}</p></div></div></div>)}</div>}
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle className="text-base">Triage assessment</CardTitle></CardHeader>
            <CardContent className="space-y-5">
              <section><h3 className="mb-3 text-xs font-bold uppercase tracking-wide text-slate-400">Intake</h3><DetailList items={[["Damage severity", titleCase(report.intake.damage_severity)], ["People at risk", titleCase(report.intake.people_at_risk)], ["Needs", (report.intake.needs ?? []).map(titleCase).join(", ")], ["Model confidence", report.intake.confidence == null ? "—" : `${Math.round(report.intake.confidence * 100)}%`]]} />
                {!!report.intake.visible_hazards?.length && <div className="mt-3 flex flex-wrap gap-2">{report.intake.visible_hazards.map((hazard) => <span key={hazard} className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">{hazard}</span>)}</div>}
              </section>
              <section className="border-t border-slate-100 pt-4"><h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-400">Verification</h3><p className="text-sm leading-6 text-slate-700">{report.verification.reasoning_fr || "No verification explanation recorded."}</p><p className="mt-2 text-xs text-slate-500">Credibility: {report.verification.credibility == null ? "—" : `${Math.round(report.verification.credibility * 100)}%`}</p>{flags.length > 0 && <div className="mt-2 flex flex-wrap gap-2">{flags.map((flag) => <span key={flag} className="rounded-full bg-amber-50 px-2.5 py-1 text-xs text-amber-800">{flag}</span>)}</div>}</section>
              <section className="border-t border-slate-100 pt-4"><h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-400">Dispatch rationale</h3><div className="flex items-start gap-2 text-sm leading-6 text-slate-700"><ShieldAlert className="mt-1 h-4 w-4 shrink-0 text-teal-700" />{report.dispatch.reasoning_fr || "No dispatch rationale recorded."}</div><p className="mt-2 text-xs text-slate-500">Team: {titleCase(report.dispatch.team)} · Vote agreement: {report.dispatch.agreement == null ? "—" : `${Math.round(report.dispatch.agreement * 100)}%`}</p></section>
            </CardContent>
          </Card>
        </div>

        <aside className="space-y-5">
          <Card><CardHeader><CardTitle className="text-base">Incident summary</CardTitle></CardHeader><CardContent className="space-y-4"><div><p className="text-xs font-semibold uppercase tracking-wide text-slate-400">Urgency</p><div className="mt-2"><UrgencyBadge urgency={report.urgency} /></div></div><div><p className="text-xs font-semibold uppercase tracking-wide text-slate-400">Response team</p><p className="mt-1 text-sm font-semibold text-slate-800">{titleCase(report.team)}</p></div><div><p className="text-xs font-semibold uppercase tracking-wide text-slate-400">Duplicate detection</p><p className="mt-1 text-sm text-slate-700">{report.duplicate ? "Duplicate report" : "No duplicate detected"}</p>{flags.filter((flag) => flag.includes("doublon")).map((flag) => <p key={flag} className="mt-1 text-xs text-amber-800">{flag}</p>)}</div></CardContent></Card>

          {report.review && <Card><CardHeader><CardTitle className="text-base">Recorded human review</CardTitle></CardHeader><CardContent><DetailList items={[["Decision", titleCase(report.review.decision)], ["Human urgency", report.review.human_urgency ? `U${report.review.human_urgency}` : "—"], ["AI urgency", report.review.ai_urgency ? `U${report.review.ai_urgency}` : "—"], ["Reviewed at", formatDate(report.review.reviewed_at)]]} />{report.review.comment && <p className="mt-3 rounded-lg bg-slate-50 p-3 text-sm text-slate-600">{report.review.comment}</p>}</CardContent></Card>}

          {report.status === "pending_review" && <Card className="border-blue-100"><CardHeader><CardTitle className="text-base">Operator decision</CardTitle><p className="text-sm text-slate-500">Save a human urgency and decision to the existing review record.</p></CardHeader><CardContent className="space-y-3">
            <label className="block text-sm font-medium text-slate-700" htmlFor="human-urgency">Human-assessed urgency</label>
            <select id="human-urgency" className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm" value={reviewUrgency} onChange={(event) => setReviewUrgency(event.target.value)}>{[5, 4, 3, 2, 1].map((value) => <option key={value} value={value}>U{value} · {(["", "Information", "Moderate", "Serious", "High", "Critical"] as string[])[value]}</option>)}</select>
            <label className="block text-sm font-medium text-slate-700" htmlFor="review-comment">Operator note</label><Textarea id="review-comment" value={comment} onChange={(event) => setComment(event.target.value)} placeholder="Add a concise review note…" />
            <div className="flex flex-wrap gap-2 pt-1"><Button className="flex-1" disabled={saving} onClick={() => submitReview("approved")}><Check className="h-4 w-4" />Approve</Button><Button className="flex-1" variant="outline" disabled={saving} onClick={() => submitReview("rejected")}><X className="h-4 w-4" />Reject</Button></div>
          </CardContent></Card>}
        </aside>
      </div>
    </div>
  );
}
