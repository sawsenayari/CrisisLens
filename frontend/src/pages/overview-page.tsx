import { useCallback, useEffect, useState } from "react";
import { Activity, ArrowRight, Clock3, FilePlus2, Siren, UsersRound } from "lucide-react";
import { Link } from "react-router-dom";
import { PageHeader } from "@/components/common/page-header";
import { ErrorPanel, LoadingState } from "@/components/common/feedback";
import { IncidentTable } from "@/components/common/incident-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getDashboardSummary } from "@/services/api";
import type { DashboardSummary } from "@/types/api";

function MetricCard({ label, value, detail, icon: Icon, color }: { label: string; value: number | string; detail: string; icon: typeof Activity; color: string }) {
  return (
    <Card className="transition-shadow hover:shadow-panel">
      <CardContent className="flex items-start justify-between p-5">
        <div><p className="text-sm font-medium text-slate-500">{label}</p><p className="mt-2 text-3xl font-bold tracking-tight text-slate-900">{value}</p><p className="mt-2 text-xs text-slate-500">{detail}</p></div>
        <span className={`flex h-10 w-10 items-center justify-center rounded-xl ${color}`}><Icon className="h-5 w-5" /></span>
      </CardContent>
    </Card>
  );
}

function Distribution({ title, items, colors }: { title: string; items: { label: string; value: number }[]; colors: string[] }) {
  const max = Math.max(1, ...items.map((item) => item.value));
  return (
    <Card>
      <CardHeader className="pb-3"><CardTitle className="text-base">{title}</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        {items.length ? items.map((item, index) => (
          <div key={item.label}>
            <div className="mb-1.5 flex items-center justify-between text-xs"><span className="font-medium text-slate-600">{item.label}</span><span className="font-semibold tabular-nums text-slate-800">{item.value}</span></div>
            <div className="h-2 overflow-hidden rounded-full bg-slate-100"><div className={`h-full rounded-full ${colors[index % colors.length]}`} style={{ width: `${Math.max(item.value ? 5 : 0, (item.value / max) * 100)}%` }} /></div>
          </div>
        )) : <p className="py-4 text-sm text-slate-500">No report data yet.</p>}
      </CardContent>
    </Card>
  );
}

export function OverviewPage() {
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const load = useCallback(() => {
    setLoading(true); setError("");
    getDashboardSummary().then(setData).catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load dashboard data.")).finally(() => setLoading(false));
  }, []);
  useEffect(() => { load(); }, [load]);

  return (
    <div className="animate-soft-in">
      <PageHeader title="Operational overview" description="A live view of incoming reports, response priorities, and review workload." action={<Button asChild><Link to="/new"><FilePlus2 className="h-4 w-4" />Create report</Link></Button>} />
      {loading && <LoadingState label="Loading operational data" />}
      {error && <ErrorPanel message={error} onRetry={load} />}
      {data && !loading && <>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <MetricCard label="Total reports" value={data.totals.reports} detail="All reports in the local database" icon={Activity} color="bg-blue-50 text-blue-700" />
          <MetricCard label="Urgency ≥ 4" value={data.totals.critical} detail="High-priority reports (U4–U5)" icon={Siren} color="bg-red-50 text-red-700" />
          <MetricCard label="Awaiting review" value={data.totals.pending_review} detail={`${data.totals.late_reviews} beyond the review target`} icon={UsersRound} color="bg-amber-50 text-amber-700" />
          <MetricCard label="Average processing" value={`${data.totals.avg_latency_s.toFixed(1)}s`} detail={`${data.totals.resolved} triaged or reviewed`} icon={Clock3} color="bg-teal-50 text-teal-800" />
        </div>

        <section className="mt-7 grid gap-5 xl:grid-cols-[minmax(0,1.55fr)_minmax(300px,0.8fr)]">
          <Card className="min-w-0">
            <CardHeader className="flex-row items-center justify-between pb-3">
              <div><CardTitle className="text-base">Recent incidents</CardTitle><p className="mt-1 text-sm text-slate-500">Latest reports excluding detected duplicates.</p></div>
              <Button asChild variant="ghost" size="sm"><Link to="/incidents">View all <ArrowRight className="h-4 w-4" /></Link></Button>
            </CardHeader>
            <CardContent className="px-0 pb-0"><IncidentTable reports={data.recent_reports} /></CardContent>
          </Card>
          <div className="space-y-5">
            <Distribution title="Urgency distribution" items={data.urgency_distribution.map((item) => ({ ...item, label: `U${item.label}` }))} colors={["bg-red-500", "bg-orange-500", "bg-amber-500", "bg-emerald-500", "bg-teal-600"]} />
            <Distribution title="Reports by hazard" items={data.hazard_distribution} colors={["bg-blue-600", "bg-teal-600", "bg-amber-500", "bg-orange-500", "bg-violet-500"]} />
          </div>
        </section>
      </>}
      {!loading && !error && data?.totals.reports === 0 && <div className="mt-6 rounded-xl border border-blue-100 bg-blue-50 p-4 text-sm text-blue-800">No reports have been submitted yet. Create a report to begin monitoring incidents.</div>}
    </div>
  );
}
