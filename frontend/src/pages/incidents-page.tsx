import { useEffect, useState } from "react";
import { Filter, Search, SlidersHorizontal } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { ErrorPanel, LoadingState } from "@/components/common/feedback";
import { IncidentTable } from "@/components/common/incident-table";
import { PageHeader } from "@/components/common/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { listReports, type ReportFilters } from "@/services/api";
import type { PageOfReports } from "@/types/api";

const selectClass = "h-10 rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-700 outline-none transition focus:border-blue-400 focus:ring-2 focus:ring-blue-100";

export function IncidentsPage() {
  const [searchParams] = useSearchParams();
  const [query, setQuery] = useState(searchParams.get("q") ?? "");
  const [status, setStatus] = useState("");
  const [urgency, setUrgency] = useState("");
  const [hazard, setHazard] = useState("");
  const [team, setTeam] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [sort, setSort] = useState<ReportFilters["sort"]>("newest");
  const [includeDuplicates, setIncludeDuplicates] = useState(false);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<PageOfReports | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(searchParams.get("q") ?? ""), 0);
    return () => window.clearTimeout(timer);
  }, [searchParams]);

  useEffect(() => {
    let active = true;
    setLoading(true); setError("");
    const filters: ReportFilters = {
      page, page_size: 20, q: query.trim() || undefined, status: status || undefined,
      urgency: urgency ? Number(urgency) : undefined, hazard: hazard || undefined, team: team || undefined,
      from_ts: fromDate ? Date.parse(`${fromDate}T00:00:00`) / 1000 : undefined,
      to_ts: toDate ? Date.parse(`${toDate}T23:59:59`) / 1000 : undefined,
      sort, include_duplicates: includeDuplicates,
    };
    listReports(filters).then((value) => active && setData(value))
      .catch((err: unknown) => active && setError(err instanceof Error ? err.message : "Could not load incidents."))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [page, query, status, urgency, hazard, team, fromDate, toDate, sort, includeDuplicates]);

  function resetFilters() {
    setStatus(""); setUrgency(""); setHazard(""); setTeam(""); setFromDate(""); setToDate(""); setSort("newest"); setIncludeDuplicates(false); setPage(1);
  }

  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / 20));

  return (
    <div className="animate-soft-in">
      <PageHeader title="Incident management" description="Search, prioritize, and open incident records from the local CrisisLens database." />
      <Card className="mb-5">
        <CardContent className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-8">
          <label className="relative sm:col-span-2 xl:col-span-2"><span className="sr-only">Search reports</span><Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" /><Input value={query} onChange={(event) => { setQuery(event.target.value); setPage(1); }} placeholder="Search report text…" className="pl-9" /></label>
          <label className="sr-only" htmlFor="status-filter">Status</label>
          <select id="status-filter" className={selectClass} value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }}>
            <option value="">All statuses</option><option value="pending_review">Awaiting review</option><option value="auto">Triaged</option><option value="rejected">Rejected</option><option value="duplicate">Duplicate</option>
          </select>
          <label className="sr-only" htmlFor="urgency-filter">Urgency</label>
          <select id="urgency-filter" className={selectClass} value={urgency} onChange={(event) => { setUrgency(event.target.value); setPage(1); }}>
            <option value="">All severities</option><option value="5">U5 · Critical</option><option value="4">U4 · High</option><option value="3">U3 · Serious</option><option value="2">U2 · Moderate</option><option value="1">U1 · Information</option>
          </select>
          <label className="sr-only" htmlFor="hazard-filter">Hazard</label>
          <select id="hazard-filter" className={selectClass} value={hazard} onChange={(event) => { setHazard(event.target.value); setPage(1); }}>
            <option value="">All hazards</option><option value="flood">Flood</option><option value="fire">Fire</option><option value="earthquake">Earthquake</option><option value="storm">Storm</option><option value="other">Other</option><option value="unknown">Unknown</option>
          </select>
          <label className="sr-only" htmlFor="team-filter">Response team</label>
          <select id="team-filter" className={selectClass} value={team} onChange={(event) => { setTeam(event.target.value); setPage(1); }}>
            <option value="">All teams</option><option value="medical">Medical</option><option value="fire">Fire</option><option value="shelter">Shelter</option><option value="logistics">Logistics</option><option value="none">None</option>
          </select>
          <label className="sr-only" htmlFor="sort-filter">Sort reports</label>
          <select id="sort-filter" className={selectClass} value={sort} onChange={(event) => { setSort(event.target.value as ReportFilters["sort"]); setPage(1); }}>
            <option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="urgency_high">Highest urgency</option><option value="urgency_low">Lowest urgency</option>
          </select>
          <div className="flex items-center gap-3 sm:col-span-2 xl:col-span-2">
            <label className="flex min-w-0 flex-1 items-center gap-2 text-xs text-slate-500">From <Input type="date" value={fromDate} onChange={(event) => setFromDate(event.target.value)} className="min-w-0 px-2" /></label>
            <label className="flex min-w-0 flex-1 items-center gap-2 text-xs text-slate-500">To <Input type="date" value={toDate} onChange={(event) => setToDate(event.target.value)} className="min-w-0 px-2" /></label>
          </div>
          <label className="flex items-center gap-2 whitespace-nowrap text-sm text-slate-600 xl:col-span-2"><input type="checkbox" className="h-4 w-4 rounded border-slate-300 accent-blue-600" checked={includeDuplicates} onChange={(event) => { setIncludeDuplicates(event.target.checked); setPage(1); }} /> Include duplicates</label>
          <Button variant="ghost" className="justify-start text-slate-600" onClick={resetFilters}><Filter className="h-4 w-4" />Reset filters</Button>
        </CardContent>
      </Card>

      <div className="mb-3 flex items-center justify-between text-sm text-slate-500"><span>{data?.total ?? 0} reports</span><span className="hidden items-center gap-1 sm:flex"><SlidersHorizontal className="h-3.5 w-3.5" />Filters are applied to stored reports</span></div>
      {loading && <LoadingState label="Loading incident records" />}
      {error && <ErrorPanel message={error} onRetry={() => setPage((current) => current)} />}
      {data && !loading && <>
        <IncidentTable reports={data.items} />
        {pages > 1 && <div className="mt-4 flex items-center justify-between rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm">
          <span className="text-slate-500">Page {page} of {pages}</span>
          <div className="flex gap-2"><Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((value) => Math.max(1, value - 1))}>Previous</Button><Button variant="outline" size="sm" disabled={page >= pages} onClick={() => setPage((value) => Math.min(pages, value + 1))}>Next</Button></div>
        </div>}
      </>}
    </div>
  );
}
