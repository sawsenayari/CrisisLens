import { ArrowUpRight, Image as ImageIcon, Mic2 } from "lucide-react";
import { Link } from "react-router-dom";
import type { ReportSummary } from "@/types/api";
import { formatDate, titleCase } from "@/lib/utils";
import { StatusBadge, UrgencyBadge } from "@/components/common/status-badges";
import { EmptyState } from "@/components/common/feedback";

export function IncidentTable({ reports }: { reports: ReportSummary[] }) {
  if (!reports.length) {
    return <EmptyState title="No incidents found" description="Try changing the filters or submit a new report to begin tracking incidents." />;
  }
  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-soft">
      <div className="overflow-x-auto app-scrollbar">
        <table className="w-full min-w-[780px] border-collapse text-left">
          <thead>
            <tr className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-bold uppercase tracking-[0.12em] text-slate-500">
              <th className="px-5 py-3.5">Incident</th><th className="px-4 py-3.5">Severity</th>
              <th className="px-4 py-3.5">Status</th><th className="px-4 py-3.5">Team</th>
              <th className="px-4 py-3.5">Evidence</th><th className="px-5 py-3.5">Submitted</th><th className="w-10 px-3 py-3.5" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {reports.map((report) => (
              <tr key={report.id} className="group transition-colors hover:bg-slate-50/80">
                <td className="max-w-[390px] px-5 py-4">
                  <Link to={`/incidents/${report.id}`} className="block focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600">
                    <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-teal-700">#{report.id}<span className="text-slate-300">·</span>{titleCase(report.hazard)}</span>
                    <span className="mt-1.5 block truncate text-sm font-semibold text-slate-900">{report.summary || report.raw_text || "Untitled report"}</span>
                  </Link>
                </td>
                <td className="px-4 py-4"><UrgencyBadge urgency={report.urgency} /></td>
                <td className="px-4 py-4"><StatusBadge status={report.status} /></td>
                <td className="px-4 py-4 text-sm font-medium text-slate-700">{titleCase(report.team)}</td>
                <td className="px-4 py-4">
                  <div className="flex items-center gap-2 text-slate-500">
                    {report.has_image && <span title="Photo attached"><ImageIcon className="h-4 w-4" /></span>}
                    {report.has_audio && <span title={`Audio attached: ${report.transcription_status}`}><Mic2 className="h-4 w-4" /></span>}
                    {!report.has_image && !report.has_audio && <span className="text-xs">Text only</span>}
                    {report.duplicate && <span className="text-xs font-semibold text-slate-500">Duplicate</span>}
                  </div>
                </td>
                <td className="whitespace-nowrap px-5 py-4 text-sm text-slate-500">{formatDate(report.submitted_at)}</td>
                <td className="px-3 py-4 text-slate-400 transition group-hover:text-blue-600"><Link aria-label={`Open incident ${report.id}`} to={`/incidents/${report.id}`}><ArrowUpRight className="h-4 w-4" /></Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
