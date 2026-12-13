import { type ReactNode, useState } from "react";
import { roles, type Slot, samePerson, sideOf } from "@/features/capture/intakeEdits";
import { type DiaryCase, useUpdateCase } from "@/features/diary/diary";
import { LANGUAGES } from "@/features/messages/compose";
import { cn } from "@/lib/utils";
import { type CaseEdit, CaseEditSheet } from "./CaseEditSheet";
import { CallPill, EditLine } from "./CaseLine";
import { partiesOf, shownSide } from "./caseEdits";

/** One line of a side's card: what it is, what is on record, and a tap to add or change it. */
function Line({
  label,
  what,
  has,
  onEdit,
  children,
}: {
  label: string;
  what: string;
  has: boolean;
  onEdit: () => void;
  children: ReactNode;
}) {
  return (
    <div className="relative border-t border-line px-3.5 pt-3 pb-3.5">
      <dt className="pr-6 text-[15px] leading-[1.4] text-ink-dim">{label}</dt>
      <dd className="flex flex-col">
        {children}
        <EditLine what={what} has={has} onEdit={onEdit} className="top-3.5 right-3" />
      </dd>
    </div>
  );
}

function Value({ children }: { children: string }) {
  return (
    <span
      className={cn(
        "text-[17px] leading-[1.4] break-words",
        children ? "font-medium" : "text-ink-dim",
      )}
    >
      {children || "Not added yet"}
    </span>
  );
}

/**
 * The two sides, side by side, with their lines level so they read across. Ours is the dark
 * card and the other side the light one, and each says so in words: whose side is whose is
 * clear before anything is read. When the lawyer hasn't said but the client is one of the
 * parties by name, that side is shown as theirs and the page asks them to confirm it; when
 * there is nothing to go on, both are light and each card asks.
 */
export function CaseParties({ c }: { c: DiaryCase }) {
  const [edit, setEdit] = useState<CaseEdit | null>(null);
  const update = useUpdateCase();
  const named = roles(c.ourSide, c.caseType);
  const parties = partiesOf(c);
  const { ours, confirmed } = shownSide(c);
  const criminal = named.petitioner === "Complainant";
  const language = LANGUAGES.find((l) => l.value === c.clientLanguage)?.name;
  const clientKnown = !!(c.clientName || c.clientPhone);

  const actFor = (slot: Slot) =>
    update.mutate({ caseId: c.id, patch: { our_side: sideOf(slot, criminal) } });

  const card = (slot: Slot) => {
    const name = parties[slot];
    const role = named[slot];
    const mine = slot === ours;
    // "His brother came": the client is someone other than the party itself.
    const apart = !!c.clientName && !samePerson(c.clientName, name);
    return (
      <section
        key={slot}
        aria-label={role}
        className={cn(
          "row-span-3 grid min-w-0 grid-cols-[minmax(0,1fr)] grid-rows-subgrid overflow-hidden rounded-[14px] border",
          mine ? "on-coat border-transparent bg-ground" : "border-line bg-ground",
        )}
      >
        <div className="relative px-3.5 pt-3 pb-3.5">
          <h2 className="pr-6 text-[15px] leading-[1.4] text-ink-dim">{role}</h2>
          <p
            className={cn(
              "mt-0.5 leading-[1.2] font-medium break-words",
              // A long word ("Constructions") is set smaller rather than broken in two.
              /\S{12}/.test(name) ? "text-[18px]" : "text-[21px]",
            )}
          >
            {name || "Not added yet"}
          </p>
          {ours && (
            <p
              className={cn(
                "mt-1.5 text-[15px] leading-[1.4] font-medium",
                mine ? "text-ember" : "text-ink-dim",
              )}
            >
              {mine ? (apart || !clientKnown ? "Your side" : "Your client") : "Other side"}
            </p>
          )}
          <EditLine
            what={`the ${role.toLowerCase()}`}
            has={!!name}
            onEdit={() => setEdit(slot)}
            className="top-3.5 right-3"
          />
        </div>

        {!ours && c.ourSide !== "other" && (
          <div className="row-span-2 px-2 pb-2">
            <button
              type="button"
              disabled={update.isPending}
              aria-label={`I act for ${name || role}`}
              onClick={() => actFor(slot)}
              className="flex min-h-12 w-full items-center justify-center rounded-full border border-ink/40 px-2 text-[15px] font-medium transition-transform duration-300 ease-spring active:scale-96 disabled:opacity-60"
            >
              I act for them
            </button>
          </div>
        )}

        {mine && (
          <dl className="contents">
            <Line
              label={apart ? "Client" : "Phone"}
              what={apart ? "the client" : "the client's phone"}
              has={apart || !!c.clientPhone}
              onEdit={() => setEdit("client")}
            >
              {apart && <Value>{c.clientName}</Value>}
              {c.clientPhone ? (
                <CallPill
                  phone={c.clientPhone}
                  who={`${c.clientName || "them"}, client`}
                  className="-mx-1.5 mt-1.5"
                />
              ) : (
                <Value>{apart ? "No phone yet" : ""}</Value>
              )}
            </Line>
            {clientKnown && (
              <Line
                label="Client updates"
                what="the language of client updates"
                has
                onEdit={() => setEdit("client")}
              >
                <Value>{`In ${language}`}</Value>
              </Line>
            )}
          </dl>
        )}

        {ours && !mine && (
          <dl className="contents">
            <Line
              label="Phone"
              what={`the ${role.toLowerCase()}'s phone`}
              has={!!c.oppositePartyPhone}
              onEdit={() => setEdit(slot)}
            >
              {c.oppositePartyPhone ? (
                <CallPill
                  phone={c.oppositePartyPhone}
                  who={`${name || "them"}, ${role.toLowerCase()}`}
                  className="-mx-1.5 mt-1.5"
                />
              ) : (
                <Value>{""}</Value>
              )}
            </Line>
            <Line
              label="Advocate"
              what="the opposing advocate"
              has={!!c.oppositeAdvocate}
              onEdit={() => setEdit("advocate")}
            >
              <Value>{c.oppositeAdvocate}</Value>
              {c.oppositeAdvocatePhone && (
                <CallPill
                  phone={c.oppositeAdvocatePhone}
                  who={`${c.oppositeAdvocate || "them"}, opposing advocate`}
                  className="-mx-1.5 mt-1.5"
                />
              )}
            </Line>
          </dl>
        )}
      </section>
    );
  };

  return (
    <section aria-label="Parties">
      <div className="grid grid-cols-2 grid-rows-[auto_auto_auto] gap-x-2.5">
        {card("petitioner")}
        {card("respondent")}
      </div>

      {ours && !confirmed && (
        <div className="mt-2.5 flex items-center gap-2 rounded-[14px] bg-surface py-2 pr-2 pl-3.5">
          <p className="min-w-0 flex-1 text-[15px] leading-[1.35] font-medium">
            You act for {parties[ours]}?
          </p>
          <button
            type="button"
            onClick={() => setEdit("side")}
            className="flex h-12 items-center rounded-full border border-pill-line px-4 text-[15px] font-medium"
          >
            No
          </button>
          <button
            type="button"
            disabled={update.isPending}
            onClick={() => actFor(ours)}
            className="flex h-12 items-center rounded-full bg-accent px-5 text-[15px] font-medium text-on-accent disabled:opacity-60"
          >
            Yes
          </button>
        </div>
      )}
      {c.ourSide === "other" && (
        <p className="mt-3 text-[15px] leading-[1.45] text-ink-dim">
          You act for another party in this case.
        </p>
      )}
      {update.isError && (
        <p role="alert" className="mt-3 text-[15px] leading-[1.45] font-medium text-danger">
          {update.error.message} Nothing was changed.
        </p>
      )}
      {/* The forms open on the side as it is shown; only what the lawyer changes is sent. */}
      <CaseEditSheet
        c={ours && !confirmed && edit !== "side" ? { ...c, ourSide: sideOf(ours, criminal) } : c}
        edit={edit}
        onClose={() => setEdit(null)}
      />
    </section>
  );
}
