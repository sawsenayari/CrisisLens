import { useCallback, useEffect, useState } from "react";
import { Bell, CheckCircle2, Clock3, ExternalLink, Mail, RefreshCw, ShieldAlert, Trash2, TrendingUp } from "lucide-react";
import { ErrorPanel, EmptyState, LoadingState } from "@/components/common/feedback";
import { PageHeader } from "@/components/common/page-header";
import { UrgencyBadge } from "@/components/common/status-badges";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { getAlert, getAlerts, getPendingReports, getRecentStats, getSystemStatus, runAutomation, clearAlerts } from "@/services/api";
import type { AlertMessage, PendingReport, RecentStats, SystemStatus } from "@/types/api";
import { formatAge, formatDate, titleCase } from "@/lib/utils";

const alertTypes = ["All alert types", "Team pre-alert", "Serious alert", "Review required", "Suspicious report", "Overdue review", "Activity surge", "Other"];

function classifyAlert(subject: string) {
  if (subject.includes("Pré-alerte équipe")) return "Team pre-alert";
  if (subject.includes("Alerte grave")) return "Serious alert";
  if (subject.includes("Validation requise")) return "Review required";
  if (subject.includes("Signalement douteux")) return "Suspicious report";
  if (subject.includes("Validation en retard")) return "Overdue review";
  if (subject.includes("Pic d'activité")) return "Activity surge";
  return "Other";
}

export function AlertsPage() {
  const [services, setServices] = useState<SystemStatus | null>(null);
  const [pending, setPending] = useState<PendingReport[]>([]);
  const [stats, setStats] = useState<RecentStats | null>(null);
  const [alerts, setAlerts] = useState<AlertMessage[]>([]);
  const [alertType, setAlertType] = useState("All alert types");
  const [alertSearch, setAlertSearch] = useState("");
  const [alertPage, setAlertPage] = useState(1);
  const [mailEnabled, setMailEnabled] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [demo, setDemo] = useState(false);
  const [running, setRunning] = useState<"sla" | "surge" | null>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [selectedAlert, setSelectedAlert] = useState<Record<string, unknown> | null>(null);
  const [alertError, setAlertError] = useState("");
  const [clearing, setClearing] = useState(false);
  const [clearOpen, setClearOpen] = useState(false);

  const load = useCallback(() => {
    setLoading(true); setError("");
    Promise.all([getSystemStatus(), getPendingReports(), getRecentStats(30), getAlerts()])
      .then(([serviceData, pendingData, statsData, alertData]) => {
        setServices(serviceData); setPending(pendingData.pending); setStats(statsData); setAlerts(alertData.messages); setMailEnabled(alertData.enabled);
      }).catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load alert data."))
      .finally(() => setLoading(false));
  }, []);
  useEffect(() => { load(); }, [load]);

  async function trigger(kind: "sla" | "surge") {
    setRunning(kind); setActionMessage(""); setError("");
    try {
      await runAutomation(kind, demo);
      setActionMessage(`${kind === "sla" ? "SLA review check" : "Surge check"} completed. Any resulting alerts depend on current report thresholds.`);
      load();
    } catch (err) { setError(err instanceof Error ? err.message : "Workflow could not be triggered."); }
    finally { setRunning(null); }
  }

  async function openAlert(id: string) {
    setAlertError(""); setSelectedAlert(null);
    try { setSelectedAlert(await getAlert(id)); }
    catch (err) { setAlertError(err instanceof Error ? err.message : "Could not load this email."); }
  }

  async function doClear() {
    setClearing(true); setError("");
    try { await clearAlerts(); setClearOpen(false); load(); }
    catch (err) { setError(err instanceof Error ? err.message : "Could not clear the demo inbox."); }
    finally { setClearing(false); }
  }

  const hazardRows = Object.entries(stats?.by_hazard ?? {}).sort((a, b) => b[1].total - a[1].total);
  const filteredAlerts = alerts.filter((message) => {
    const subject = message.Subject || "";
    const recipients = message.To?.map((recipient) => recipient.Address).join(" ") || "";
    return (alertType === "All alert types" || classifyAlert(subject) === alertType)
      && `${subject} ${recipients}`.toLowerCase().includes(alertSearch.toLowerCase());
  });
  const alertPageSize = 20;
  const alertPages = Math.max(1, Math.ceil(filteredAlerts.length / alertPageSize));
  const visibleAlerts = filteredAlerts.slice((alertPage - 1) * alertPageSize, alertPage * alertPageSize);

  return (
    <div className="animate-soft-in">
      <PageHeader title="Alerts & automation" description="Monitor connected local services, review deadlines, activity surges, and email alerts." action={<Button variant="outline" onClick={load}><RefreshCw className="h-4 w-4" />Refresh</Button>} />
      {error && <div className="mb-5"><ErrorPanel message={error} onRetry={load} /></div>}
      {actionMessage && <div role="status" className="mb-5 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"><CheckCircle2 className="h-4 w-4" />{actionMessage}</div>}
      {loading ? <LoadingState label="Checking services and alerts" /> : <>
        <Card>
          <CardHeader className="flex-row items-center justify-between"><div><CardTitle className="text-base">Service status</CardTitle><p className="text-sm text-slate-500">Local services used by report processing and alert delivery.</p></div><div className="rounded-lg bg-slate-50 p-2 text-teal-700"><ActivityIcon /></div></CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{([
            ["FastAPI", services?.services.api], ["Ollama", services?.services.ollama], ["n8n", services?.services.n8n], ["Mailpit", services?.services.mailpit],
          ] as [string, boolean | null | undefined][]).map(([name, online]) => <div key={name} className="flex items-center justify-between rounded-xl border border-slate-100 px-4 py-3"><span className="text-sm font-medium text-slate-700">{name}</span>{online === null ? <span className="text-xs text-slate-400">Disabled</span> : <span className={`flex items-center gap-1.5 text-xs font-semibold ${online ? "text-emerald-700" : "text-red-700"}`}><span className={`h-1.5 w-1.5 rounded-full ${online ? "bg-emerald-500" : "bg-red-500"}`} />{online ? "Online" : "Offline"}</span>}</div>)}</CardContent>
        </Card>

        <div className="mt-5 grid gap-5 xl:grid-cols-2">
          <Card>
            <CardHeader className="flex-row items-center justify-between"><div><CardTitle className="flex items-center gap-2 text-base"><Clock3 className="h-4 w-4 text-amber-600" />Human-review deadlines</CardTitle><p className="text-sm text-slate-500">{pending.length} report(s) currently awaiting review.</p></div><Button size="sm" variant="outline" disabled={running !== null} onClick={() => trigger("sla")}>{running === "sla" ? "Checking…" : "Check now"}</Button></CardHeader>
            <CardContent className="space-y-3">{pending.length ? pending.slice(0, 6).map((item) => <div key={item.id} className="flex items-start justify-between gap-3 rounded-xl border border-slate-100 p-3"><div className="min-w-0"><p className="truncate text-sm font-semibold text-slate-800">#{item.id} · {item.summary}</p><p className="mt-1 text-xs text-slate-500">{titleCase(item.hazard)} · {titleCase(item.team)} · waiting {formatAge(item.age_min)}</p></div><UrgencyBadge urgency={item.urgency} compact /></div>) : <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-500">No reports are currently awaiting review.</p>}</CardContent>
          </Card>
          <Card>
            <CardHeader className="flex-row items-center justify-between"><div><CardTitle className="flex items-center gap-2 text-base"><TrendingUp className="h-4 w-4 text-blue-600" />Activity surge monitoring</CardTitle><p className="text-sm text-slate-500">Stored activity during the last {stats?.minutes ?? 30} minutes.</p></div><Button size="sm" variant="outline" disabled={running !== null} onClick={() => trigger("surge")}>{running === "surge" ? "Checking…" : "Check now"}</Button></CardHeader>
            <CardContent className="space-y-3">{hazardRows.length ? hazardRows.map(([hazard, row]) => <div key={hazard} className="flex items-center justify-between rounded-xl border border-slate-100 px-4 py-3"><div><p className="text-sm font-semibold text-slate-800">{titleCase(hazard)}</p><p className="mt-1 text-xs text-slate-500">{row.total} reports · {row.urgent} urgent · {row.duplicates} duplicates</p></div><span className="text-xs text-slate-400">Max U{row.max_urgency}</span></div>) : <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-500">No recent activity.</p>}</CardContent>
          </Card>
        </div>

        <label className="mt-5 inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600"><input type="checkbox" className="h-4 w-4 accent-blue-600" checked={demo} onChange={(event) => setDemo(event.target.checked)} />Demonstration mode <span className="text-xs text-slate-400">(passes the existing demo flag to n8n)</span></label>

        <Card className="mt-5">
          <CardHeader className="flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div><CardTitle className="flex items-center gap-2 text-base"><Mail className="h-4 w-4 text-teal-700" />Email alert log</CardTitle><p className="text-sm text-slate-500">{mailEnabled ? `${alerts.length} captured or sent message(s)` : "Mailpit inbox integration is disabled."}</p></div>
            {mailEnabled && <div className="flex flex-wrap items-center gap-2"><label className="sr-only" htmlFor="alert-type">Alert type</label><select id="alert-type" value={alertType} onChange={(event) => { setAlertPage(1); setAlertType(event.target.value); }} className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-xs text-slate-700">{alertTypes.map((type) => <option key={type}>{type}</option>)}</select><Input aria-label="Search email alerts" value={alertSearch} onChange={(event) => { setAlertPage(1); setAlertSearch(event.target.value); }} placeholder="Filter emails…" className="h-9 w-36 text-xs" /><Dialog open={clearOpen} onOpenChange={setClearOpen}><DialogTrigger asChild><Button variant="outline" size="sm" disabled={!alerts.length}><Trash2 className="h-4 w-4" />Clear test inbox</Button></DialogTrigger><DialogContent><DialogHeader><DialogTitle>Clear Mailpit test inbox?</DialogTitle><DialogDescription>This removes messages from the local Mailpit demo inbox. It does not modify CrisisLens reports or the report database.</DialogDescription></DialogHeader><div className="mt-6 flex justify-end gap-2"><DialogClose asChild><Button variant="outline">Cancel</Button></DialogClose><Button variant="destructive" disabled={clearing} onClick={doClear}>{clearing ? "Clearing…" : "Clear inbox"}</Button></div></DialogContent></Dialog></div>}
          </CardHeader>
          <CardContent>
            {alertError && <p className="mb-3 text-sm text-red-700">{alertError}</p>}
            {mailEnabled && filteredAlerts.length > 0 ? <>
              <div className="divide-y divide-slate-100">{visibleAlerts.map((message) => <button key={message.ID} onClick={() => openAlert(message.ID)} className="flex w-full items-center gap-3 py-3 text-left hover:bg-slate-50"><span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-700"><Bell className="h-4 w-4" /></span><span className="min-w-0 flex-1"><span className="block truncate text-sm font-semibold text-slate-800">{message.Subject || "CrisisLens alert"}</span><span className="mt-0.5 block truncate text-xs text-slate-500">{message.To?.map((recipient) => recipient.Address).join(", ") || "No recipient listed"}</span></span><span className="hidden whitespace-nowrap text-xs text-slate-400 sm:block">{message.Created ? formatDate(message.Created) : ""}</span><ExternalLink className="h-4 w-4 shrink-0 text-slate-400" /></button>)}</div>
              {alertPages > 1 && <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-sm"><span className="text-slate-500">Page {alertPage} of {alertPages} · {filteredAlerts.length} messages</span><div className="flex gap-2"><Button size="sm" variant="outline" disabled={alertPage <= 1} onClick={() => setAlertPage((page) => Math.max(1, page - 1))}>Previous</Button><Button size="sm" variant="outline" disabled={alertPage >= alertPages} onClick={() => setAlertPage((page) => Math.min(alertPages, page + 1))}>Next</Button></div></div>}
            </> : <EmptyState title={mailEnabled ? "No matching alert emails" : "Email log not connected"} description={mailEnabled ? "Alerts appear when workflow thresholds are met. Adjust the type or search filters to broaden results." : "Enable MAILPIT_ENABLED in the backend environment to view the local test inbox."} />}
          </CardContent>
        </Card>
      </>}

      <Dialog open={Boolean(selectedAlert)} onOpenChange={(open) => { if (!open) setSelectedAlert(null); }}><DialogContent className="max-h-[80vh] overflow-y-auto"><DialogHeader><DialogTitle>{String(selectedAlert?.Subject ?? "Alert email")}</DialogTitle><DialogDescription>{String(selectedAlert?.Text ?? selectedAlert?.Snippet ?? "Captured alert details")}</DialogDescription></DialogHeader>{typeof selectedAlert?.HTML === "string" && <div className="mt-4 rounded-lg border border-slate-200 bg-white p-3"><iframe title="Email preview" sandbox="" className="h-[360px] w-full" srcDoc={selectedAlert.HTML} /></div>}</DialogContent></Dialog>
    </div>
  );
}

function ActivityIcon() {
  return <ShieldAlert className="h-5 w-5" />;
}
