import { ArrowUpRight } from "lucide-react";
import type { AnchorHTMLAttributes, ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

type Props = Omit<ButtonHTMLAttributes<HTMLButtonElement>, "type">;

/**
 * Style 2 primary button: an accent pill with the arrow in an on-accent disc. One per view,
 * and the label names the action. 52px tall in apps.
 */
export function PrimaryButton({ children, className, ...props }: Props) {
  return (
    <button
      {...props}
      type="button"
      className={cn(
        "group flex h-13 w-full items-center justify-between rounded-full bg-accent pr-1 pl-6 text-[17px] font-medium text-on-accent transition-transform duration-300 ease-spring active:scale-96 disabled:opacity-50",
        className,
      )}
    >
      <span>{children}</span>
      <span className="flex size-11 items-center justify-center rounded-full bg-on-accent text-accent transition-transform duration-450 ease-spring group-hover:rotate-45">
        <ArrowUpRight aria-hidden="true" className="size-[18px]" strokeWidth={2.6} />
      </span>
    </button>
  );
}

/** The primary button as a real link, for actions that leave the app (WhatsApp). */
export function PrimaryLink({
  children,
  className,
  ...props
}: AnchorHTMLAttributes<HTMLAnchorElement>) {
  return (
    <a
      {...props}
      className={cn(
        "group flex h-13 w-full items-center justify-between rounded-full bg-accent pr-1 pl-6 text-[17px] font-medium text-on-accent transition-transform duration-300 ease-spring active:scale-96",
        className,
      )}
    >
      <span>{children}</span>
      <span className="flex size-11 items-center justify-center rounded-full bg-on-accent text-accent transition-transform duration-450 ease-spring group-hover:rotate-45">
        <ArrowUpRight aria-hidden="true" className="size-[18px]" strokeWidth={2.6} />
      </span>
    </a>
  );
}

/** Frosted pill for small actions on the Calm ground ("Back", "File a case"). */
export function FrostedPill({ children, className, ...props }: Props) {
  return (
    <button
      {...props}
      type="button"
      className={cn(
        "flex h-11 items-center gap-1.5 rounded-full border border-pill-line bg-pill px-[18px] text-[15px] font-medium text-on-pill backdrop-blur-[18px] transition-transform duration-300 ease-spring active:scale-96",
        className,
      )}
    >
      {children}
    </button>
  );
}

/** Style 2 secondary: an ink outline pill. */
export function SecondaryButton({ children, className, ...props }: Props) {
  return (
    <button
      {...props}
      type="button"
      className={cn(
        "flex h-13 w-full items-center justify-center rounded-full border-[1.5px] border-ink px-6 text-[17px] font-medium text-ink transition-transform duration-300 ease-spring active:scale-96 disabled:opacity-50",
        className,
      )}
    >
      {children}
    </button>
  );
}
