import { Pencil, Phone, Plus } from "lucide-react";
import { displayPhone } from "@/features/messages/whatsapp";
import { cn } from "@/lib/utils";

/**
 * The button over a whole line of the file: a tap anywhere on the line adds or changes what is
 * on it. The line itself must be `relative`; links on it sit above with `z-[1]`.
 */
export function EditLine({
  what,
  has,
  onEdit,
  className,
}: {
  /** What a tap changes, read out: "the court". */
  what: string;
  has: boolean;
  onEdit: () => void;
  /** Where the icon sits. */
  className?: string;
}) {
  const Icon = has ? Pencil : Plus;
  return (
    <button
      type="button"
      aria-label={`${has ? "Change" : "Add"} ${what}`}
      onClick={onEdit}
      className="absolute inset-0 rounded-[8px] outline-none focus-visible:ring-2 focus-visible:ring-ink active:bg-ink/5"
    >
      <Icon
        aria-hidden="true"
        className={cn(
          "absolute",
          has ? "size-[15px] text-ink-dim" : "size-[18px] text-missing",
          className,
        )}
      />
    </button>
  );
}

/** The number is the button that calls it, above the line's own. */
export function CallPill({
  phone,
  who,
  className,
}: {
  phone: string;
  who: string;
  className?: string;
}) {
  return (
    <a
      href={`tel:${phone}`}
      aria-label={`Call ${who}`}
      className={cn(
        "relative z-[1] flex min-h-12 items-center justify-center gap-2 rounded-full border border-pill-line bg-pill px-2 text-[15px] leading-[1.2] font-medium tracking-[-0.01em] whitespace-nowrap transition-transform duration-300 ease-spring active:scale-96",
        className,
      )}
    >
      {/* On the narrowest phones the number needs the whole button. */}
      <Phone aria-hidden="true" className="size-4 shrink-0 max-[350px]:hidden" />
      {/* Indian numbers drop the +91, so the number keeps to one line. */}
      {displayPhone(phone).replace(/^\+91 /, "")}
    </a>
  );
}
