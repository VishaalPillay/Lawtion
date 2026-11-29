import { X } from "lucide-react";
import { useAppUpdate } from "@/lib/pwa/register";

/** "A new version is ready": the lawyer chooses when, so a recording is never cut off. */
export function UpdateToast() {
  const { ready, apply, dismiss } = useAppUpdate();
  if (!ready || !apply) return null;
  return (
    <div
      role="status"
      className="fixed inset-x-6 top-[calc(env(safe-area-inset-top)+12px)] z-30 mx-auto flex max-w-[calc(28rem-48px)] items-center gap-2 rounded-full bg-ink py-1.5 pr-1.5 pl-[18px] text-on-accent"
    >
      <p className="min-w-0 flex-1 truncate text-[15px] font-medium">A new version is ready.</p>
      <button
        type="button"
        onClick={apply}
        className="min-h-11 shrink-0 rounded-full bg-on-accent px-4 text-sm font-semibold text-ink"
      >
        Update
      </button>
      <button
        type="button"
        onClick={dismiss}
        aria-label="Not now"
        className="flex size-11 shrink-0 items-center justify-center rounded-full"
      >
        <X aria-hidden="true" className="size-5" />
      </button>
    </div>
  );
}
