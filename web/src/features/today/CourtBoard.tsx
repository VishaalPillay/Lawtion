import { Link } from "@tanstack/react-router";
import { format } from "date-fns";
import { ChevronLeft, ChevronRight, Mic } from "lucide-react";
import { Fragment, useLayoutEffect, useRef, useState } from "react";
import { Printed, wobble } from "@/features/cases/paper";
import type { Diary, ScheduledCase } from "@/features/diary/diary";
import { caseName } from "@/features/diary/format";
import { warmAudio } from "@/lib/audio/mic";
import { gsap, reducedMotion } from "@/lib/gsap";
import { cn } from "@/lib/utils";
import { type CourtDay, courtDays, type HallList } from "./courtDays";

const FULL = "EEEE, d MMMM yyyy";

const hearings = (n: number) => (n === 1 ? "1 hearing" : `${n} hearings`);

/** "today", "tomorrow", "in 5 days". */
function away(d: number): string {
  if (d === 0) return "today";
  if (d === 1) return "tomorrow";
  return `in ${d} days`;
}

/**
 * The court days in the diary as a rail: today, then each later date with a case on it and
 * how many. Nothing here is a fixed week: file a case or move a date and the rail follows.
 */
function DayRail({
  days,
  selected,
  onPick,
}: {
  days: CourtDay[];
  selected: CourtDay;
  onPick: (iso: string) => void;
}) {
  const rail = useRef<HTMLFieldSetElement>(null);
  const first = useRef(true);

  // Keep the chosen day in view (the arrows can move past the edge of the rail).
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs when the day changes.
  useLayoutEffect(() => {
    const box = rail.current;
    const on = box?.querySelector<HTMLElement>("[aria-pressed='true']");
    if (!box || !on) return;
    const left = on.offsetLeft - (box.clientWidth - on.offsetWidth) / 2;
    const smooth = !first.current && !reducedMotion();
    first.current = false;
    box.scrollTo?.({ left, behavior: smooth ? "smooth" : "auto" });
  }, [selected.iso]);

  return (
    <fieldset
      ref={rail}
      aria-label="Court days"
      className="no-scrollbar relative -mx-6 mt-4 flex min-w-0 snap-x scroll-px-6 gap-2 overflow-x-auto px-6"
    >
      {days.map((d, i) => {
        const on = d.iso === selected.iso;
        const before = days[i - 1];
        const newMonth = before && format(before.date, "yyyy-MM") !== format(d.date, "yyyy-MM");
        return (
          <Fragment key={d.iso}>
            {newMonth && (
              <span
                aria-hidden="true"
                className="flex shrink-0 items-center border-l border-line pl-3 text-[13px] font-semibold text-ink-dim"
              >
                {format(d.date, "MMM")}
              </span>
            )}
            <button
              type="button"
              aria-pressed={on}
              aria-label={`${format(d.date, FULL)}, ${away(d.inDays)}, ${d.count ? hearings(d.count) : "nothing listed"}`}
              onClick={() => onPick(d.iso)}
              className={cn(
                "flex h-[92px] w-[68px] shrink-0 snap-start flex-col items-center justify-center gap-1.5 rounded-[20px] transition-[background-color,color,transform] duration-300 ease-spring active:scale-95",
                on ? "bg-ink text-ground" : "bg-raised text-ink",
              )}
            >
              <span
                aria-hidden="true"
                className={cn("text-[12px] leading-none font-semibold", !on && "text-ink-dim")}
              >
                {d.inDays === 0 ? "Today" : format(d.date, "EEE")}
              </span>
              <span aria-hidden="true" className="font-dots text-[28px] leading-none font-black">
                {format(d.date, "d")}
              </span>
              <span
                aria-hidden="true"
                className={cn(
                  "text-[12px] leading-none font-semibold",
                  d.count > 0 ? (on ? "text-stamp-ink" : "text-ember") : "text-ink-dim",
                )}
              >
                {d.count === 0 ? "free" : d.count === 1 ? "1 case" : `${d.count} cases`}
              </span>
            </button>
          </Fragment>
        );
      })}
    </fieldset>
  );
}

/** Someone else's matter on the list: its place, and bars where the names would be. */
function OtherRow({ item }: { item: number }) {
  const seed = String(item);
  return (
    <li
      aria-hidden="true"
      className="grid h-8 grid-cols-[46px_minmax(0,1fr)] items-center gap-2 text-print/45"
    >
      <span className="text-center text-[15px] font-medium tabular-nums">{item}</span>
      <span className="flex gap-1.5">
        <span
          className="h-2 rounded-[2px] bg-print/18"
          style={{ width: `${26 + wobble(seed, 1) * 18}%` }}
        />
        <span
          className="h-2 rounded-[2px] bg-print/18"
          style={{ width: `${18 + wobble(seed, 2) * 22}%` }}
        />
      </span>
    </li>
  );
}

/** The lawyer's own matter: swiped with a highlighter, its item number ringed in red pen. */
function MyRow({
  c,
  day,
  date,
  todo,
}: {
  c: ScheduledCase;
  day: CourtDay;
  date: string;
  todo: number;
}) {
  const at = [c.courtHall, c.item ? `item ${c.item}` : ""].filter(Boolean).join(", ");
  return (
    <li className="relative grid grid-cols-[46px_minmax(0,1fr)_auto] items-start gap-2 py-2.5">
      <span aria-hidden="true" className="relative -mt-2 flex h-10 items-center justify-center">
        <span className="text-[19px] leading-none font-semibold tracking-[-0.02em] tabular-nums">
          {c.item ?? "–"}
        </span>
        {c.item !== null && (
          <svg
            aria-hidden="true"
            viewBox="0 0 52 40"
            className="absolute inset-0 m-auto h-10 w-[52px] -translate-x-[3px] overflow-visible"
          >
            {/* One loop that overshoots its start, as a pen does. */}
            <path
              data-ring
              pathLength={1}
              d="M34 5C20 1 4 8 4 20s14 17 27 15 18-10 17-18S36 4 22 6"
              fill="none"
              strokeWidth={2}
              strokeLinecap="round"
              className="stroke-stamp-ink"
              transform={`rotate(${(wobble(c.id, 2) - 0.5) * 10} 26 20)`}
            />
          </svg>
        )}
      </span>
      <span className="min-w-0">
        <Link
          to="/cases/$caseId"
          params={{ caseId: c.id }}
          aria-label={[caseName(c), date, at].filter(Boolean).join(", ")}
          className="block text-[17px] leading-[1.3] font-semibold tracking-[-0.01em] after:absolute after:inset-0 after:rounded-[6px] focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-print"
        >
          <span
            data-swipe
            className="box-decoration-clone bg-[linear-gradient(var(--color-marker),var(--color-marker))] bg-no-repeat px-1 py-px [background-size:100%_100%]"
          >
            {c.title}
          </span>
        </Link>
        <span className="mt-1 block px-1 text-[13px] leading-[1.35] font-medium text-print/80">
          {[c.caseNumber || "No case number yet", c.purpose && `for ${c.purpose.toLowerCase()}`]
            .filter(Boolean)
            .join(" · ")}
        </span>
        {todo > 0 && (
          <Link
            to="/tasks"
            aria-label={`${todo} to do before ${c.title}`}
            className="relative z-[1] -mb-2.5 flex min-h-12 w-fit items-center px-1 font-pen text-[16px] leading-none font-bold text-pen underline decoration-pen/40 underline-offset-4"
          >
            {todo} to do before this
          </Link>
        )}
      </span>
      {day.inDays === 0 && (
        <Link
          to="/capture"
          search={{ case: c.id, listen: true }}
          onClick={warmAudio}
          aria-label={`Record the update for ${c.title}`}
          className="relative z-[1] flex size-12 items-center justify-center rounded-full bg-ember text-on-ember transition-transform duration-300 ease-spring active:scale-90"
        >
          <Mic aria-hidden="true" className="size-5" strokeWidth={2.2} />
        </Link>
      )}
    </li>
  );
}

/**
 * One hall's part of the list. On a light day the matters just before the lawyer's are there
 * too, blanked out, because that is how a lawyer reads the sheet: run down to your number. On
 * a busy day only the lawyer's own rows are printed, so nothing has to be hunted for.
 */
function Hall({
  list,
  day,
  date,
  todo,
}: {
  list: HallList;
  day: CourtDay;
  date: string;
  todo: Map<string, number>;
}) {
  const light = day.count <= 2;
  return (
    <section
      aria-label={list.hall || "Hall not added yet"}
      className="border-t-[1.5px] border-print/70 pt-2 pb-1"
    >
      <h4 className="flex items-baseline justify-between gap-3">
        <span className="shrink-0 font-print text-[18px] leading-tight">
          {list.hall || "Hall not added yet"}
        </span>
        <span className="min-w-0 text-right text-[12px] leading-[1.3] font-medium text-print/80">
          {list.court}
        </span>
      </h4>
      <ul className="mt-1 divide-y divide-dotted divide-print/30">
        {list.cases.map((c) => {
          const n = c.item;
          const mine = new Set(list.cases.map((x) => x.item));
          const above = light && n !== null ? [n - 2, n - 1] : [];
          return (
            <Fragment key={c.id}>
              {above
                .filter((i) => i > 0 && !mine.has(i))
                .map((i) => (
                  <OtherRow key={i} item={i} />
                ))}
              <MyRow c={c} day={day} date={date} todo={todo.get(c.id) ?? 0} />
            </Fragment>
          );
        })}
      </ul>
    </section>
  );
}

/** A brass drawing pin. */
function Pin({ className }: { className: string }) {
  return (
    <span
      aria-hidden="true"
      data-pin
      className={cn(
        "absolute top-2.5 z-[2] size-3.5 rounded-full bg-[radial-gradient(circle_at_35%_30%,var(--color-sheet),var(--color-led)_45%,var(--color-board-edge))] shadow-[0_2px_3px_rgb(0_0_0/0.45)]",
        className,
      )}
    />
  );
}

/**
 * The court notice board: green baize, and pinned on it the cause list for the chosen day, the
 * sheet every court hangs outside its hall each morning. The lawyer's own matters are swiped
 * with a highlighter and ringed, the way they are found on the real one. The days over it are
 * the court days in the diary; changing the day puts up that day's sheet.
 */
export function CourtBoard({ diary, now }: { diary: Diary; now: Date }) {
  const days = courtDays(diary.cases, now);
  const [picked, setPicked] = useState<string | null>(null);
  // Until a day is tapped, the first one with a hearing; the same if the tapped day has gone
  // from the diary since (its case was moved).
  const day =
    days.find((d) => d.iso === picked) ?? days.find((d) => d.count > 0) ?? (days[0] as CourtDay);
  const at = days.indexOf(day);
  const date = format(day.date, FULL);
  const todo = new Map<string, number>();
  for (const t of diary.tasks) if (!t.done) todo.set(t.caseId, (todo.get(t.caseId) ?? 0) + 1);

  const sheet = useRef<HTMLDivElement>(null);
  const turned = useRef(0);
  const pick = (iso: string) => {
    if (iso === day.iso) return;
    turned.current = iso > day.iso ? 1 : -1;
    setPicked(iso);
  };
  const step = (by: number) => {
    const to = days[at + by];
    if (to) pick(to.iso);
  };

  // A new day: its sheet swings in from the side time moves, and is marked up by hand.
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs when the day changes.
  useLayoutEffect(() => {
    const dir = turned.current;
    turned.current = 0;
    if (!dir || !sheet.current || reducedMotion()) return;
    const ctx = gsap.context(() => {
      gsap
        .timeline()
        .fromTo(
          sheet.current,
          { x: 60 * dir, rotation: 5 * dir, autoAlpha: 0 },
          { x: 0, rotation: 0, autoAlpha: 1, duration: 0.5, clearProps: "all" },
        )
        .from("[data-pin]", { scale: 2.2, autoAlpha: 0, duration: 0.25, stagger: 0.06 }, 0.28)
        .from("[data-swipe]", { backgroundSize: "0% 100%", duration: 0.4, stagger: 0.07 }, 0.36)
        .fromTo(
          "[data-ring]",
          { strokeDasharray: 1, strokeDashoffset: 1 },
          {
            strokeDashoffset: 0,
            duration: 0.45,
            stagger: 0.07,
            ease: "power1.inOut",
            clearProps: "strokeDasharray,strokeDashoffset",
          },
          0.5,
        );
    }, sheet);
    return () => ctx.revert();
  }, [day.iso]);

  const arrow =
    "flex size-12 items-center justify-center rounded-full border border-pill-line transition-transform duration-300 ease-spring active:scale-90 disabled:opacity-30";

  return (
    // No scroll anchoring: sheets differ in height, and the page must stay put under the thumb.
    <section aria-labelledby="board-title" className="mt-3 [overflow-anchor:none]">
      <div className="flex items-center justify-between">
        <h2
          id="board-title"
          className="text-[26px] leading-[1.1] font-light tracking-[-0.03em] whitespace-nowrap"
        >
          {format(day.date, "MMMM")}{" "}
          <span className="text-ink-dim">{format(day.date, "yyyy")}</span>
        </h2>
        <span className="flex gap-2">
          <button
            type="button"
            aria-label="Previous court day"
            disabled={at === 0}
            onClick={() => step(-1)}
            className={arrow}
          >
            <ChevronLeft aria-hidden="true" className="size-5" />
          </button>
          <button
            type="button"
            aria-label="Next court day"
            disabled={at === days.length - 1}
            onClick={() => step(1)}
            className={arrow}
          >
            <ChevronRight aria-hidden="true" className="size-5" />
          </button>
        </span>
      </div>

      <DayRail days={days} selected={day} onPick={pick} />

      <div className="baize -mx-3 mt-5 rounded-[28px] border border-pill-line px-4 pb-5 shadow-[inset_0_2px_10px_rgb(0_0_0/0.5)]">
        <p className="py-4 text-center font-print text-[12px] leading-none tracking-[0.22em] text-led uppercase">
          Court notice board
        </p>
        <div ref={sheet} className="relative">
          <Pin className="left-3" />
          <Pin className="right-3" />
          <section
            aria-label={`Cause list for ${date}`}
            aria-live="polite"
            className="relative rounded-[4px] bg-sheet px-4 pt-5 pb-4 text-print shadow-[0_10px_24px_rgb(0_0_0/0.4)]"
          >
            <header className="pb-3 text-center">
              <Printed>Cause list</Printed>
              <h3 className="mt-1.5 font-print text-[21px] leading-[1.2]">{date}</h3>
              <p className="mt-1 text-[14px] leading-[1.35] font-medium text-print/80">
                {day.count === 0 ? "" : `${hearings(day.count)} `}
                {away(day.inDays)}
              </p>
            </header>
            {day.count === 0 ? (
              <p className="border-t-[1.5px] border-print/70 py-8 text-center font-pen text-[22px] leading-[1.3] font-bold text-pen">
                {day.inDays === 0 ? "Nothing listed today." : "Nothing listed."}
              </p>
            ) : (
              <div className="flex flex-col gap-3">
                {day.halls.map((h) => (
                  <Hall key={`${h.hall}|${h.court}`} list={h} day={day} date={date} todo={todo} />
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </section>
  );
}
