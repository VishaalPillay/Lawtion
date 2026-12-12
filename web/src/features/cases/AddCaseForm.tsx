import { format } from "date-fns";
import { type FormEvent, type ReactNode, useId, useRef, useState } from "react";
import { PrimaryButton } from "@/components/ui/PillButton";
import { BAD_PHONE } from "@/features/capture/IntakeEditor";
import { badPhone } from "@/features/capture/intakeEdits";
import { type NewCase, useAddCase } from "@/features/diary/diary";
import { LANGUAGES } from "@/features/messages/compose";
import { gsap, reducedMotion } from "@/lib/gsap";
import { cn } from "@/lib/utils";
import { DateStamp, FileBoard, OutcomeStamp, Printed, Tape } from "./paper";

const EMPTY: NewCase = {
  caseNumber: "",
  petitioner: "",
  respondent: "",
  category: "",
  courtName: "",
  courtHall: "",
  clientName: "",
  clientPhone: "",
  clientLanguage: "ta",
  nextDate: null,
};

/** A blank on the printed form: you write on the dotted rule in pen, the hint is in pencil. */
const blank =
  "w-full min-w-0 appearance-none rounded-none border-0 border-b border-dotted border-print/50 bg-transparent px-0.5 pb-0.5 font-pen font-bold text-pen caret-stamp-ink outline-none transition-colors placeholder:font-normal placeholder:text-pencil/55 focus:border-solid focus:border-pen focus:bg-pen/[0.05]";

/**
 * One blank on the cover: the printed words are its label. `spoken` is what a screen reader
 * says instead, where the print is an abbreviation ("No." is the case number).
 */
function Blank({
  printed,
  spoken,
  after,
  stacked,
  className,
  children,
}: {
  printed: string;
  spoken?: string;
  /** Printed at the right end of the rule instead of before it ("Petitioner"). */
  after?: boolean;
  /** Printed above the rule, for a narrow blank that needs its whole width (the date). */
  stacked?: boolean;
  className?: string;
  /** Render the input with this id; `name`, when given, goes on it as its aria-label. */
  children: (id: string, name?: string) => ReactNode;
}) {
  const id = useId();
  const label = (
    <label htmlFor={id} className="shrink-0">
      <Printed>{printed}</Printed>
    </label>
  );
  return (
    <span className={cn("flex gap-2", stacked ? "flex-col gap-1" : "items-baseline", className)}>
      {!after && label}
      {children(id, spoken)}
      {after && label}
    </span>
  );
}

/**
 * File a case on a blank file cover: the same printed form the files on the shelf are written
 * on. Both parties are required; everything else can come later, the case number too (a new
 * matter has none until it is filed). When it is added the tape is knotted and the cover stamped
 * FILED with today's date. Saved to the diary with POST /api/cases (useAddCase).
 */
export function AddCaseForm({ onAdded }: { onAdded: (caseId: string) => void }) {
  const [form, setForm] = useState<NewCase>(EMPTY);
  /** Rupees for each appearance, as typed; whole rupees only. */
  const [feeEach, setFeeEach] = useState("");
  const [today] = useState(() => new Date());
  /** The phone is only called wrong once it has been typed in full. */
  const [phoneLeft, setPhoneLeft] = useState(false);
  const add = useAddCase();
  const cover = useRef<HTMLDivElement>(null);
  const set = <K extends keyof NewCase>(key: K, value: NewCase[K]) =>
    setForm((f) => ({ ...f, [key]: value }));
  const wrongPhone = badPhone(form.clientPhone);
  const ready = form.petitioner.trim() !== "" && form.respondent.trim() !== "" && !wrongPhone;
  const next = form.nextDate ? new Date(`${form.nextDate}T00:00:00`) : null;

  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!ready || add.isPending) return;
    const rupeesEach = Number(feeEach);
    const added = await add
      .mutateAsync({
        ...form,
        fee:
          rupeesEach > 0
            ? { kind: "per_appearance", appearance_fee_paise: rupeesEach * 100, total_paise: null }
            : null,
      })
      .catch(() => null); // said below the form
    if (!added) return;
    const el = cover.current;
    if (!el || reducedMotion()) {
      onAdded(added.id);
      return;
    }
    // The button sits below the cover: bring the stamp into view first if it has scrolled off.
    const stamp = el.querySelector<HTMLElement>("[data-filed]");
    const box = stamp?.getBoundingClientRect();
    // Measured against the sheet's own scroll box: its top edge clips well below the window's.
    const view = el.closest("[data-lenis-prevent]")?.getBoundingClientRect() ?? {
      top: 0,
      bottom: window.innerHeight,
    };
    const hidden = !!box && (box.top < view.top || box.bottom > view.bottom);
    if (hidden) stamp?.scrollIntoView({ block: "center", behavior: "smooth" });
    // Knot the tape, then thump the FILED stamp on, then open the new file.
    gsap
      .timeline({ delay: hidden ? 0.45 : 0, onComplete: () => onAdded(added.id) })
      .fromTo(
        el.querySelector("[data-knot]"),
        { scale: 0, rotate: -40, transformOrigin: "50% 40%" },
        { scale: 1, rotate: 0, duration: 0.5, ease: "spring" },
      )
      .fromTo(
        stamp,
        { scale: 1.9, autoAlpha: 0 },
        { scale: 1, autoAlpha: 1, duration: 0.28, ease: "power4.in" },
        "+=0.05",
      )
      .to(el, { y: 3, duration: 0.06, yoyo: true, repeat: 1, ease: "none" })
      .to({}, { duration: 0.45 });
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div ref={cover} className="pt-7">
        <FileBoard id="a-new-file" sheets={1} coverClassName="pt-5 pr-5 pb-6 pl-8">
          <Blank printed="In the court of" spoken="Court, optional" className="flex-col gap-1.5">
            {(id, name) => (
              <input
                id={id}
                aria-label={name}
                className={cn(blank, "text-[17px]")}
                value={form.courtName}
                placeholder="City Civil Court, Chennai"
                onChange={(e) => set("courtName", e.target.value)}
              />
            )}
          </Blank>

          <Blank printed="No." spoken="Case number, optional" className="mt-5">
            {(id, name) => (
              <input
                id={id}
                aria-label={name}
                className={cn(blank, "text-[24px] leading-[1.15]")}
                value={form.caseNumber}
                placeholder="If it has one yet"
                autoCapitalize="characters"
                onChange={(e) => set("caseNumber", e.target.value)}
              />
            )}
          </Blank>

          <span className="mt-5 flex flex-col">
            <Blank printed="Petitioner" after>
              {(id, name) => (
                <input
                  id={id}
                  aria-label={name}
                  className={cn(blank, "text-[22px]")}
                  value={form.petitioner}
                  required
                  onChange={(e) => set("petitioner", e.target.value)}
                />
              )}
            </Blank>
            <Printed className="my-2 self-center text-[9px]">— Versus —</Printed>
            <Blank printed="Respondent" after>
              {(id, name) => (
                <input
                  id={id}
                  aria-label={name}
                  className={cn(blank, "text-[22px]")}
                  value={form.respondent}
                  required
                  onChange={(e) => set("respondent", e.target.value)}
                />
              )}
            </Blank>
          </span>

          <span className="mt-7 block">
            <Tape knotAt={0.8} tied={false} />
          </span>

          <span className="mt-6 flex items-end gap-4">
            <Blank printed="Next date" spoken="Next date, optional" stacked className="flex-1">
              {(id, name) => (
                <input
                  id={id}
                  aria-label={name}
                  type="date"
                  className={cn(blank, "text-[16px] [color-scheme:light]")}
                  value={form.nextDate ?? ""}
                  onChange={(e) => set("nextDate", e.target.value || null)}
                />
              )}
            </Blank>
            <Blank printed="Hall" spoken="Hall, optional" stacked className="w-[30%]">
              {(id, name) => (
                <input
                  id={id}
                  aria-label={name}
                  className={cn(blank, "text-[17px]")}
                  value={form.courtHall}
                  placeholder="Hall 4"
                  onChange={(e) => set("courtHall", e.target.value)}
                />
              )}
            </Blank>
          </span>
          {/* The date is stamped back in full, so a slip of the picker shows at once. */}
          {next && (
            <DateStamp
              label="Next date"
              weekday={format(next, "EEEE")}
              date={format(next, "d MMMM yyyy")}
              className="mt-4 self-start"
            />
          )}

          <span className="mt-5 flex flex-col gap-4">
            <Blank printed="Client" spoken="Client, optional">
              {(id, name) => (
                <input
                  id={id}
                  aria-label={name}
                  className={cn(blank, "text-[18px]")}
                  value={form.clientName}
                  autoComplete="off"
                  onChange={(e) => set("clientName", e.target.value)}
                />
              )}
            </Blank>
            <Blank printed="WhatsApp" spoken="Client's WhatsApp number, optional">
              {(id, name) => (
                <input
                  id={id}
                  aria-label={name}
                  type="tel"
                  inputMode="tel"
                  className={cn(blank, "text-[18px]")}
                  value={form.clientPhone}
                  placeholder="+91 98000 00000"
                  autoComplete="off"
                  onFocus={() => setPhoneLeft(false)}
                  onBlur={() => setPhoneLeft(true)}
                  onChange={(e) => set("clientPhone", e.target.value)}
                />
              )}
            </Blank>
            <Blank printed="Fee each hearing ₹" spoken="Fee for each hearing in rupees, optional">
              {(id, name) => (
                <input
                  id={id}
                  aria-label={name}
                  inputMode="numeric"
                  className={cn(blank, "text-[18px]")}
                  value={feeEach}
                  placeholder="1500"
                  autoComplete="off"
                  onChange={(e) => setFeeEach(e.target.value.replace(/\D/g, "").slice(0, 7))}
                />
              )}
            </Blank>
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-2">
                <Printed>Client reads updates in</Printed>
              </legend>
              <span className="flex flex-wrap gap-x-5 gap-y-2">
                {LANGUAGES.map((l) => {
                  const on = form.clientLanguage === l.value;
                  return (
                    <label
                      key={l.value}
                      className="relative flex min-h-11 cursor-pointer items-center gap-2"
                    >
                      <input
                        type="radio"
                        name="client-language"
                        value={l.value}
                        checked={on}
                        onChange={() => set("clientLanguage", l.value)}
                        className="peer absolute size-px opacity-0"
                      />
                      {/* A printed box, ticked in pen. */}
                      <span
                        aria-hidden="true"
                        className="relative size-[18px] rounded-[2px] border-[1.5px] border-print/70 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-pen"
                      >
                        {on && (
                          <svg
                            aria-hidden="true"
                            viewBox="0 0 24 24"
                            className="absolute -top-2 -left-0.5 size-7 text-pen"
                            fill="none"
                          >
                            <path
                              d="M4 13c2 1.5 4 4 5 6 3-7 7-12 12-16"
                              stroke="currentColor"
                              strokeWidth="2.6"
                              strokeLinecap="round"
                              strokeLinejoin="round"
                            />
                          </svg>
                        )}
                      </span>
                      <span className="font-pen text-[17px] font-bold text-pen">{l.name}</span>
                    </label>
                  );
                })}
              </span>
            </fieldset>
          </span>

          <span
            data-filed
            aria-hidden="true"
            className="pointer-events-none invisible absolute top-[34%] right-4 z-[4] opacity-0"
          >
            <OutcomeStamp tilt={-9}>
              <span className="block text-center text-[21px] tracking-[0.24em]">Filed</span>
              <span className="mt-1 block text-center text-[8.5px] tracking-[0.1em]">
                {format(today, "EEEE, d MMMM yyyy")}
              </span>
            </OutcomeStamp>
          </span>
        </FileBoard>
      </div>

      {(add.isError || (wrongPhone && phoneLeft)) && (
        <p role="alert" className="text-[15px] leading-[1.45] font-medium text-danger">
          {wrongPhone ? BAD_PHONE : `${add.error?.message} Nothing was saved.`}
        </p>
      )}
      <PrimaryButton onClick={() => void submit()} disabled={!ready || add.isPending}>
        Add case
      </PrimaryButton>
    </form>
  );
}
