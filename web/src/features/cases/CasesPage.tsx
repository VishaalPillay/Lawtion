import { useNavigate } from "@tanstack/react-router";
import { Plus, Search, X } from "lucide-react";
import { useId, useState } from "react";
import { EmptyState } from "@/components/layout/Page";
import { Sheet } from "@/components/ui/Sheet";
import { byNextDate, daysUntil, searchCases, useDiary } from "@/features/diary/diary";
import { cn } from "@/lib/utils";
import { AddCaseForm } from "./AddCaseForm";
import { CaseFile } from "./CaseFile";
import { CaseShelf } from "./CaseShelf";

type Filter = "next" | "all";
const FILTERS: { value: Filter; label: string }[] = [
  { value: "next", label: "Next up" },
  { value: "all", label: "All files" },
];

const files = (n: number) => (n === 1 ? "1 file" : `${n} files`);

/**
 * Cases: the files on the lawyer's shelf, soonest hearing first, then each one as a manila
 * folder with its last outcome stamped on. Search takes case numbers the way lawyers say
 * them ("412/2025", "os 412") and party, client or hall names.
 */
export function CasesPage() {
  const navigate = useNavigate();
  const { data } = useDiary();
  const [now] = useState(() => new Date());
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("next");
  const [adding, setAdding] = useState(false);
  const searchId = useId();

  const all = [...(data?.cases ?? [])].sort(byNextDate);
  const searching = query.trim().length > 0;
  const cases = searching
    ? searchCases(all, query).sort(byNextDate)
    : all.filter((c) => {
        if (filter === "all") return true;
        const d = daysUntil(c, now);
        return d !== null && d >= 0 && d <= 7;
      });

  return (
    <main className="mx-auto max-w-md px-6 pt-[calc(env(safe-area-inset-top)+20px)] pb-36">
      <header className="flex min-h-11 items-center justify-between gap-4">
        <h1 className="text-[46px] leading-none font-display tracking-[-0.02em]">Cases</h1>
        <button
          type="button"
          onClick={() => setAdding(true)}
          className="flex h-11 items-center gap-1.5 rounded-full bg-accent pr-[18px] pl-3.5 text-[15px] font-medium text-on-accent transition-transform duration-300 ease-spring active:scale-96"
        >
          <Plus aria-hidden="true" className="size-[18px]" />
          File a case
        </button>
      </header>

      <div className="relative mt-3.5">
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
          className="h-13 w-full appearance-none rounded-full border border-line bg-pill pr-12 pl-12 text-left text-[17px] text-ink outline-none backdrop-blur-[18px] placeholder:text-ink-dim focus:border-ink [&::-webkit-search-cancel-button]:hidden"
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
          <div className="mt-5 flex items-baseline justify-between">
            <h2 className="text-[21px] font-display">On your shelf</h2>
            <span className="text-[15px] font-medium text-ink-dim">
              {files(all.length)}
              {data?.demo ? " · fictional demo" : ""}
            </span>
          </div>
          <CaseShelf cases={all} now={now} />

          <div role="radiogroup" aria-label="Show" className="mt-[18px] flex gap-2">
            {FILTERS.map((f) => {
              const on = filter === f.value;
              return (
                // biome-ignore lint/a11y/useSemanticElements: chip-style radio, 44px tap target.
                <button
                  key={f.value}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  onClick={() => setFilter(f.value)}
                  className={cn(
                    "min-h-11 rounded-full border px-4 text-[15px] font-medium transition-colors duration-300",
                    on ? "border-accent bg-accent text-on-accent" : "border-line bg-pill text-ink",
                  )}
                >
                  {f.label}
                </button>
              );
            })}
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
        <ul aria-label="Case files" className="mt-6 flex flex-col gap-4">
          {cases.map((c, i) => (
            <CaseFile key={c.id} c={c} now={now} index={i} />
          ))}
        </ul>
      )}

      <Sheet open={adding} title="File a case" onClose={() => setAdding(false)}>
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
