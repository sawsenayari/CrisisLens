import { Badge } from "@/components/ui/badge";

export function UrgencyBadge({ urgency, compact = false }: { urgency: number; compact?: boolean }) {
  const detail: Record<number, { label: string; variant: "danger" | "warning" | "orange" | "success" | "teal" }> = {
    5: { label: "Critical", variant: "danger" },
    4: { label: "High", variant: "orange" },
    3: { label: "Serious", variant: "warning" },
    2: { label: "Moderate", variant: "success" },
    1: { label: "Information", variant: "teal" },
  };
  const item = detail[urgency] ?? { label: "Unrated", variant: "secondary" as const };
  return <Badge variant={item.variant}>{compact ? `U${urgency}` : `U${urgency} · ${item.label}`}</Badge>;
}

export function StatusBadge({ status }: { status: string }) {
  const labels: Record<string, { label: string; variant: "default" | "secondary" | "success" | "warning" | "danger" | "teal" }> = {
    pending_review: { label: "Awaiting review", variant: "warning" },
    auto: { label: "Triaged", variant: "success" },
    rejected: { label: "Rejected", variant: "secondary" },
    duplicate: { label: "Duplicate", variant: "secondary" },
    approved: { label: "Approved", variant: "success" },
  };
  const item = labels[status] ?? { label: status.replaceAll("_", " "), variant: "secondary" as const };
  return <Badge variant={item.variant}>{item.label}</Badge>;
}
