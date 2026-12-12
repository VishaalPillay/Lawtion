import { useNavigate, useSearch } from "@tanstack/react-router";
import { Check, Plus, Search, X } from "lucide-react";
import { useId, useRef, useState } from "react";
import { EmptyState } from "@/components/layout/Page";
import { WordmarkFooter } from "@/components/layout/WordmarkFooter";
import { Sheet } from "@/components/ui/Sheet";
import { useFiledLanding } from "@/features/capture/fileIt";
import { byNextDate, daysUntil, searchCases, useDiary } from "@/features/diary/diary";
import { gsap, riseLetters, ScrollTrigger, useMotion } from "@/lib/gsap";
import { cn } from "@/lib/utils";
import { AddCaseForm } from "./AddCaseForm";
import { CaseCard, isDue } from "./CaseCard";
import { CaseDeck } from "./CaseDeck";
import { CaseFile } from "./CaseFile";

type Filter = "next" | "all";
const FILTERS: { value: Filter; label: string }[] = [
  { value: "next", label: "Next up" },
  { value: "all", label: "All files" },
];

const files = (n: number) => (n === 1 ? "1 file" : `${n} files`);

/**
 * Cases: every file as a deck of cards to flick through, soonest hearing first, then the
 * register below it, row by row. Search takes case numbers the way lawyers say them
 * ("412/2025", "os 412") and party, client or hall names.
 */
export function CasesPage() {
  const navigate = useNavigate();
  const { data } = useDiary();
  const [now] = useState(() => new Date());
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("next");
  const [adding, setAdding] = useState(false);
  const searchId = useId();
  const root = useRef<HTMLElement>(null);
  const loaded = Boolean(data);
  const { filed } = useSearch({ from: "/cases" });
  const justFiled = filed ? data?.cases.find((c) => c.id === filed) : undefined;
  const landing = useRef<HTMLElement>(null);
  useFiledLanding(root, landing);

  useMotion(root, () => {
    const h1 = root.current?.querySelector("h1");
    if (h1) riseLetters(h1, 0.05);
    gsap.from("[data-lift]", { y: 18, autoAlpha: 0, stagger: 0.1, delay: 0.2 });
  }, [loaded]);

  const all = [...(data?.cases ?? [])].sort(byNextDate);
  const searching = query.trim().length > 0;
  const cases = searching
    ? searchCases(all, query).sort(byNextDate)
    : all.filter((c) => {
        if (filter === "all") return true;
        const d = daysUntil(c, now);
        return d !== null && d >= 0 && d <= 7;
      });

  // The register piles up: as each file slides over the one before, that one settles back
  // into the pile and falls into soft shade, still paper. Never dark enough to read as a
  // black slab on the black desk.
  const listKey = cases.map((c) => c.id).join();
  useMotion(root, () => {
    const stack = gsap.utils.toArray<HTMLElement>("[data-stack]");
    stack.forEach((li, i) => {
      const next = stack[i + 1];
      const card = li.firstElementChild;
      if (!next || !card) return;
      // fromTo, not to: a filter tweened from "none" starts at brightness(0), so the file
      // would flash black the moment the next one began to slide over it.
      gsap.fromTo(
        card,
        { scale: 1, filter: "brightness(1)" },
        {
          scale: 0.94,
          filter: "brightness(0.78)",
          ease: "none",
          scrollTrigger: { trigger: next, start: "top 70%", end: "top 6%", scrub: true },
        },
      );
    });
    ScrollTrigger.refresh();
  }, [listKey]);

  return (
    <main ref={root} className="mx-auto max-w-md px-6 pt-[calc(env(safe-area-inset-top)+16px)]">
      <header className="flex min-h-11 items-start justify-between gap-4">
        <h1 className="pt-1 text-[52px] leading-[0.95] font-extralight tracking-[-0.045em]">
          case <em className="font-serif text-[58px] font-normal tracking-[-0.01em]">files.</em>
        </h1>
        <button
          type="button"
          data-lift
          onClick={() => setAdding(true)}
          className="mt-1 flex h-12 shrink-0 items-center gap-1.5 rounded-full bg-accent pr-[18px] pl-3.5 text-[15px] font-medium text-on-accent transition-transform duration-300 ease-spring active:scale-96"
        >
          <Plus aria-hidden="true" className="size-[18px]" />
          File a case
        </button>
      </header>

      {justFiled && (
        <section ref={landing} aria-label="Filed just now" className="mt-6">
          <p className="flex items-center gap-1.5 text-[15px] font-medium text-ember">
            <Check aria-hidden="true" className="size-4" strokeWidth={2.4} />
            Filed just now
          </p>
          <div className="relative pt-7">
            <span
              data-glow
              aria-hidden="true"
              className="pointer-events-none absolute -inset-x-2 top-5 -bottom-2 rounded-[14px] border-2 border-ember opacity-0"
            />
            <CaseCard c={justFiled} now={now} ember />
          </div>
        </section>
      )}

      <div data-lift className="relative mt-5">
        <label htmlFor={searchId} className="sr-only">
          Search cases
        </label>
        <Search
          aria-hidden="true"
          className="pointer-events-none absolute top-1/2 left-4 z-10 size-5 -translate-y-1/2 text-ink-dim"
        />
        <input
          id={searchId}
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Case no., party or client"
          enterKeyHint="search"
          className="h-13 w-full appearance-none rounded-full border border-pill-line bg-pill pr-12 pl-12 text-left text-[17px] text-ink outline-none backdrop-blur-[18px] placeholder:text-ink-dim focus:border-ink [&::-webkit-search-cancel-button]:hidden"
        />
        {searching && (
          <button
            type="button"
            aria-label="Clear search"
            onClick={() => setQuery("")}
            className="absolute top-1/2 right-1 z-10 flex size-11 -translate-y-1/2 items-center justify-center rounded-full text-ink-dim"
          >
            <X aria-hidden="true" className="size-5" />
          </button>
        )}
      </div>

      {!searching && all.length > 0 && (
        <>
          <CaseDeck cases={all} now={now} />

          <div className="mt-8 flex items-center justify-between gap-3">
            <h2 className="text-[30px] leading-[1.1] font-light tracking-[-0.03em]">register</h2>
            <div
              role="radiogroup"
              aria-label="Show"
              className="relative flex rounded-full border border-pill-line bg-pill p-1"
            >
              <span
                aria-hidden="true"
                className="absolute top-1 left-1 h-10 w-[92px] rounded-full bg-accent transition-transform duration-500 ease-spring"
                style={{ transform: `translateX(${filter === "all" ? 92 : 0}px)` }}
              />
              {FILTERS.map((f) => {
                const on = filter === f.value;
                return (
                  // biome-ignore lint/a11y/useSemanticElements: segmented radio, 44px tap target.
                  <button
                    key={f.value}
                    type="button"
                    role="radio"
                    aria-checked={on}
                    onClick={() => setFilter(f.value)}
                    className={cn(
                      "relative h-10 w-[92px] rounded-full text-[15px] font-medium transition-colors duration-300",
                      on ? "text-on-accent" : "text-ink",
                    )}
                  >
                    {f.label}
                  </button>
                );
              })}
            </div>
          </div>
        </>
      )}

      <p
        className={cn("text-[15px] font-medium text-ink-dim", searching ? "mt-5" : "sr-only")}
        aria-live="polite"
      >
        {files(cases.length)}
      </p>

      {!data ? null : cases.length === 0 ? (
        // Only once the diary has loaded: before that, "empty" would be a false claim.
        <div className="mt-6">
          <EmptyState>
            {searching
              ? `No case matches “${query.trim()}”. Try the number without dots, or a party's name.`
              : all.length === 0
                ? "The shelf is empty. File your first case to start the diary."
                : "Nothing listed in the coming week. All files has the rest."}
          </EmptyState>
        </div>
      ) : (
        <ul aria-label="Case files" className="mt-2 flex flex-col gap-4">
          {cases.map((c, i) => (
            <CaseFile
              key={c.id}
              c={c}
              now={now}
              index={i}
              ember={i === cases.findIndex((x) => isDue(x, now))}
            />
          ))}
        </ul>
      )}

      <WordmarkFooter />

      <Sheet
        open={adding}
        title="File a case"
        heading={
          <>
            a new <em className="font-serif text-[38px] font-normal tracking-[-0.01em]">file.</em>
          </>
        }
        onClose={() => setAdding(false)}
      >
        {adding && (
          <AddCaseForm
            onAdded={(caseId) => {
              setAdding(false);
              void navigate({ to: "/cases/$caseId", params: { caseId } });
            }}
          />
        )}
      </Sheet>
    </main>
  );
}
