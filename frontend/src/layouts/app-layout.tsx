import { useEffect, useState, type FormEvent } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  Activity, Bell, ChartNoAxesCombined, ChevronRight, ClipboardList, Command,
  LayoutDashboard, Menu, Plus, Search, ShieldCheck, Siren, X,
} from "lucide-react";
import { getSystemStatus } from "@/services/api";
import type { SystemStatus } from "@/types/api";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

const navItems = [
  { label: "Overview", path: "/", icon: LayoutDashboard, end: true },
  { label: "Incidents", path: "/incidents", icon: ClipboardList },
  { label: "Human review", path: "/review", icon: ShieldCheck },
  { label: "New report", path: "/new", icon: Plus },
  { label: "Alerts & automation", path: "/alerts", icon: Siren },
  { label: "Analytics", path: "/analytics", icon: ChartNoAxesCombined },
];

function Connectivity({ status }: { status: SystemStatus | null }) {
  if (!status) return <span className="flex items-center gap-2 text-xs text-slate-500"><span className="h-2 w-2 rounded-full bg-slate-300" />Checking services</span>;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1" aria-label="Service status">
      {(["api", "ollama", "n8n"] as const).map((name) => {
        const isUp = status.services[name];
        const labels = { api: "API", ollama: "Ollama", n8n: "n8n" };
        return <span key={name} className="flex items-center gap-1.5 text-xs text-slate-500"><span className={cn("h-1.5 w-1.5 rounded-full", isUp ? "bg-emerald-500" : "bg-slate-300")} />{labels[name]}</span>;
      })}
    </div>
  );
}

export function AppLayout() {
  const [mobileNav, setMobileNav] = useState(false);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [search, setSearch] = useState("");
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    let mounted = true;
    const refresh = () => getSystemStatus().then((value) => mounted && setStatus(value)).catch(() => mounted && setStatus(null));
    refresh();
    const timer = window.setInterval(refresh, 20_000);
    return () => { mounted = false; window.clearInterval(timer); };
  }, []);

  useEffect(() => setMobileNav(false), [location.pathname]);

  function submitSearch(event: FormEvent) {
    event.preventDefault();
    navigate(`/incidents?q=${encodeURIComponent(search.trim())}`);
  }

  return (
    <div className="min-h-screen bg-[#f5f7fa] text-slate-800">
      <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-md focus:bg-white focus:px-4 focus:py-2 focus:shadow-lg">Skip to content</a>
      <aside className={cn("fixed inset-y-0 left-0 z-40 flex w-[258px] flex-col border-r border-slate-200 bg-white transition-transform duration-200 lg:translate-x-0", mobileNav ? "translate-x-0" : "-translate-x-full")}>
        <div className="flex h-[76px] items-center gap-3 border-b border-slate-100 px-5">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-navy-700 text-white shadow-sm"><ShieldCheck className="h-5 w-5" /></span>
          <div><p className="text-[15px] font-extrabold tracking-tight text-navy-700">CrisisLens</p><p className="mt-0.5 text-[10px] font-semibold uppercase tracking-[0.17em] text-slate-400">Response operations</p></div>
          <button className="ml-auto rounded-md p-2 text-slate-500 hover:bg-slate-100 lg:hidden" onClick={() => setMobileNav(false)} aria-label="Close navigation"><X className="h-5 w-5" /></button>
        </div>
        <div className="px-4 pt-6">
          <p className="px-3 pb-2 text-[10px] font-bold uppercase tracking-[0.16em] text-slate-400">Workspace</p>
          <nav className="space-y-1" aria-label="Main navigation">
            {navItems.map(({ label, path, icon: Icon, end }) => (
              <NavLink key={path} to={path} end={end} className={({ isActive }) => cn(
                "group flex h-10 items-center gap-3 rounded-lg px-3 text-sm font-medium transition-colors",
                isActive ? "bg-blue-50 text-blue-700" : "text-slate-600 hover:bg-slate-50 hover:text-slate-900",
              )}>
                {({ isActive }) => <><Icon className={cn("h-[17px] w-[17px]", isActive ? "text-blue-600" : "text-slate-400 group-hover:text-slate-600")} /><span>{label}</span>{isActive && <ChevronRight className="ml-auto h-4 w-4 text-blue-400" />}</>}
              </NavLink>
            ))}
          </nav>
        </div>
        <div className="mt-auto border-t border-slate-100 p-4">
          <div className="rounded-xl bg-slate-50 p-3.5">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-700"><Activity className="h-4 w-4 text-teal-700" /> Local AI services</div>
            <div className="mt-3 space-y-2"><Connectivity status={status} /></div>
            <p className="mt-3 text-[11px] leading-5 text-slate-500">Reports and evidence stay on this CrisisLens installation.</p>
          </div>
          <p className="mt-4 px-1 text-[10px] text-slate-400">CrisisLens · Local response platform</p>
        </div>
      </aside>

      {mobileNav && <button aria-label="Close navigation overlay" className="fixed inset-0 z-30 bg-slate-900/25 lg:hidden" onClick={() => setMobileNav(false)} />}

      <div className="min-h-screen lg:pl-[258px]">
        <header className="sticky top-0 z-20 flex h-[76px] items-center justify-between gap-4 border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-7">
          <div className="flex min-w-0 items-center gap-3">
            <button className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden" onClick={() => setMobileNav(true)} aria-label="Open navigation"><Menu className="h-5 w-5" /></button>
            <div className="hidden min-w-0 items-center gap-2 text-xs text-slate-400 sm:flex"><span>Operations</span><ChevronRight className="h-3.5 w-3.5" /><span className="truncate font-semibold text-slate-700">{navItems.find((item) => item.path === location.pathname)?.label ?? (location.pathname.startsWith("/incidents/") ? "Incident details" : "CrisisLens")}</span></div>
            <div className="flex items-center gap-2 sm:hidden"><Command className="h-4 w-4 text-blue-600" /><span className="text-sm font-bold text-navy-700">CrisisLens</span></div>
          </div>
          <form onSubmit={submitSearch} className="hidden w-full max-w-md sm:block">
            <label className="relative block"><span className="sr-only">Search reports</span><Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" /><Input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search reports, locations…" className="h-10 border-slate-200 bg-slate-50 pl-9" /></label>
          </form>
          <div className="flex shrink-0 items-center gap-3">
            <div className="hidden xl:block"><Connectivity status={status} /></div>
            <button onClick={() => navigate("/alerts")} aria-label="Open alerts" className="relative rounded-lg border border-slate-200 p-2 text-slate-500 hover:bg-slate-50"><Bell className="h-4 w-4" /></button>
            <span className="hidden h-9 w-9 items-center justify-center rounded-full bg-teal-50 text-xs font-bold text-teal-800 sm:flex" title="Local operator">CL</span>
          </div>
        </header>
        <main id="main-content" className="mx-auto w-full max-w-[1600px] p-4 sm:p-7 lg:p-8"><Outlet /></main>
      </div>
    </div>
  );
}
