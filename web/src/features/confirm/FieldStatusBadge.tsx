import { CircleAlert, CircleHelp } from "lucide-react";
import type { FieldStatus } from "@/lib/api/client";
import { cn } from "@/lib/utils";

const LOOK: Record<
  Exclude<FieldStatus, "ok">,
  { label: string; className: string; icon: typeof CircleAlert }
> = {
  inferred: { label: "Check this", className: "bg-caution/10 text-caution", icon: CircleHelp },
  ambiguous: { label: "Unclear", className: "bg-caution/10 text-caution", icon: CircleHelp },
  missing: { label: "Missing", className: "bg-danger/10 text-danger", icon: CircleAlert },
};

/**
 * Confirm-card state tag: amber means check this, red means missing. Always a word and an
 * icon, never colour alone. Confirmed values ("ok") carry no tag, so the eye goes to the rest.
 */
export function FieldStatusBadge({ status, label }: { status: FieldStatus; label?: string }) {
  if (status === "ok") return null;
  const { label: fallback, className, icon: Icon } = LOOK[status];
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-[13px] leading-none font-medium",
        className,
      )}
    >
      <Icon aria-hidden="true" className="size-3.5" strokeWidth={2.2} />
      {label ?? fallback}
    </span>
  );
}
