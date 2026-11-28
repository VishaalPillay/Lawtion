import type { FieldStatus } from "@/lib/api/client";
import { cn } from "@/lib/utils";

const styles: Record<FieldStatus, string> = {
  ok: "bg-teal-100 text-teal-600",
  inferred: "bg-amber-100 text-amber-600",
  ambiguous: "bg-amber-100 text-amber-600",
  missing: "bg-danger-100 text-danger-600",
};

/** Confirm-card colour language: amber = check this, red = missing. */
export function FieldStatusBadge({ status }: { status: FieldStatus }) {
  return (
    <span className={cn("rounded-full px-2 py-0.5 text-xs font-medium", styles[status])}>
      {status}
    </span>
  );
}
