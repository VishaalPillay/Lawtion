import type { ReactNode } from "react";
import type { FieldStatus } from "@/lib/api/client";
import { cn } from "@/lib/utils";
import type { Value } from "./intakeEdits";

/**
 * The few parts the new case file is made of. One mark for doubt: the word "check" under a
 * highlighter, once beside what was read from the words. What wasn't heard says so plainly.
 */

/** The highlighter: on a word that asks the lawyer to look. */
export function Mark({
  children = "check",
  onEmber = false,
}: {
  children?: ReactNode;
  onEmber?: boolean;
}) {
  return (
    <mark
      className={cn(
        "relative -top-px inline-block rounded-[4px] px-1.5 py-[3px] text-[13px] leading-none font-semibold tracking-normal whitespace-nowrap text-on-ember",
        onEmber ? "bg-sheet/50" : "bg-caution/70",
      )}
    >
      {children}
    </mark>
  );
}

/** A value as heard: plain when certain, with "check" after it when it needs a look. */
export function Heard({
  status,
  children,
  onEmber = false,
}: {
  status: FieldStatus;
  children: ReactNode;
  onEmber?: boolean;
}) {
  return (
    <>
      {children}
      {status !== "ok" && (
        <>
          {" "}
          <span className="ml-0.5 align-middle">
            <Mark onEmber={onEmber} />
          </span>
        </>
      )}
    </>
  );
}

/**
 * One detail: its name small, its value under it. The whole cell is the button that opens its
 * form. `needed` ones say "Not heard"; the rest wait as a quiet "Add".
 */
export function Cell({
  label,
  name = label.toLowerCase(),
  field,
  text,
  needed = false,
  onEmber = false,
  wide = false,
  onEdit,
}: {
  label: string;
  /** What the button says it changes or adds. */
  name?: string;
  field: Value<unknown> | undefined;
  text: string | null;
  needed?: boolean;
  onEmber?: boolean;
  /** Takes the whole line. */
  wide?: boolean;
  /** Without it the detail is only read. */
  onEdit?: () => void;
}) {
  const status = field?.status ?? "missing";
  return (
    <div className={cn("relative min-w-0 py-2", wide && "col-span-2")}>
      <p className="text-[13px] leading-[1.3] font-medium opacity-75">{label}</p>
      <p className="mt-0.5 text-[16px] leading-[1.4] font-medium tracking-[-0.01em] break-words">
        {text !== null ? (
          <Heard status={status} onEmber={onEmber}>
            {text}
          </Heard>
        ) : status === "ambiguous" ? (
          <Mark onEmber={onEmber}>unclear</Mark>
        ) : needed ? (
          <span className={cn(onEmber ? "font-semibold" : "text-missing")}>Not heard</span>
        ) : (
          <span className="opacity-75">Add</span>
        )}
      </p>
      {text === null && field?.note && (
        <p className="mt-0.5 text-[13px] leading-[1.35] font-medium opacity-75">{field.note}</p>
      )}
      {onEdit && (
        <button
          type="button"
          aria-label={`${text === null ? "Add" : "Change"} ${name}`}
          onClick={onEdit}
          className="absolute -inset-x-2 inset-y-0 rounded-[12px] outline-none focus-visible:ring-2 focus-visible:ring-current active:bg-print/8"
        />
      )}
    </div>
  );
}

/** One of two, set right on the sheet. Neither is filled until the lawyer has said. */
export function OneOf<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { value: T; label: string }[];
  value: T | null;
  onChange: (v: T) => void;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="flex rounded-full bg-print/10 p-1">
      {options.map((o) => {
        const on = o.value === value;
        return (
          // biome-ignore lint/a11y/useSemanticElements: a segmented pill, not a list of native radios.
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={on}
            onClick={() => onChange(o.value)}
            className={cn(
              // The pill is 40px high; the touch area reaches past it to 48px.
              "relative h-10 rounded-full px-3.5 text-[14px] leading-none font-semibold whitespace-nowrap transition-colors duration-200 outline-none after:absolute after:-inset-y-1 after:inset-x-0 focus-visible:ring-2 focus-visible:ring-print",
              on ? "bg-ground text-ink" : "text-print/75",
            )}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}
