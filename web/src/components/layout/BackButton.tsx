import { useCanGoBack, useNavigate, useRouter } from "@tanstack/react-router";
import { ChevronLeft } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * One step back, to wherever the lawyer came from. Opened straight onto a screen (a push tap,
 * a reload) there is nothing behind it, so `fallback` is where it goes instead of out of the app.
 */
export function useBack(fallback: "/" | "/cases" = "/") {
  const router = useRouter();
  const navigate = useNavigate();
  const canGoBack = useCanGoBack();
  return () => {
    if (canGoBack) router.history.back();
    else void navigate({ to: fallback, replace: true });
  };
}

/** The back pill at the top left of every screen but Today. */
export function BackButton({
  fallback,
  className,
}: {
  fallback?: "/" | "/cases";
  className?: string;
}) {
  const back = useBack(fallback);
  return (
    <button
      type="button"
      onClick={back}
      className={cn(
        "inline-flex h-12 shrink-0 items-center gap-1 rounded-full border border-pill-line bg-pill pr-[18px] pl-3 text-[15px] font-medium text-ink backdrop-blur-[18px] transition-transform duration-300 ease-spring active:scale-95",
        className,
      )}
    >
      <ChevronLeft aria-hidden="true" className="size-[18px]" />
      Back
    </button>
  );
}
