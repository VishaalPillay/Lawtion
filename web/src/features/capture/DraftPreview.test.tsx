import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { NewCase } from "@/features/diary/diary";
import type { NewCaseDraft } from "@/lib/api/client";
import { IntakePreview } from "./DraftPreview";
import type { Filing } from "./fileIt";
import type { Edits, IntakeDraft } from "./intakeEdits";

const addCase = vi.fn(async (_c: NewCase) => ({ id: "case-1" }));
vi.mock("@/features/diary/diary", async (original) => ({
  ...(await original<typeof import("@/features/diary/diary")>()),
  useAddCase: () => ({ mutateAsync: addCase }),
}));
// The show itself runs in the browser; here filing just saves and moves on.
vi.mock("./fileIt", () => ({
  fileIt: ({ saved, go, fail }: Filing) => saved.then(go, fail),
}));

// Fictional demo names only.
const draft = (fields: Partial<IntakeDraft>) =>
  ({ transcript: "New case for Murugan against Selvam", ...fields }) as IntakeDraft;

const onFiled = vi.fn();
const onAddByVoice = vi.fn();

function renderIntake(fields: Partial<IntakeDraft>, edits?: Edits) {
  render(
    <IntakePreview
      draft={draft(fields)}
      edits={edits}
      onEditWords={vi.fn()}
      onClose={vi.fn()}
      onAddByVoice={onAddByVoice}
      onFiled={onFiled}
    />,
  );
}

beforeEach(() => {
  addCase.mockClear();
  onFiled.mockClear();
  onAddByVoice.mockClear();
});

const region = (name: string) => screen.getByRole("region", { name });
/** Tap a party's folder: their sheet comes out. */
const openFolder = (name: RegExp) => fireEvent.click(screen.getByRole("button", { name }));

describe("IntakePreview, the new case as an open file", () => {
  const twoParties = {
    petitioner: { value: "Murugan", status: "ok" },
    respondent: { value: "Selvam", status: "ok" },
    our_side: { value: "petitioner", status: "ok" },
    client_name: { value: "Murugan", status: "ok" },
  } satisfies Partial<IntakeDraft>;

  it("sets both parties, with our client's sheet out first", () => {
    renderIntake({
      ...twoParties,
      client_phone: { value: "+919800000001", status: "ok" },
      client_language: { value: "ta", status: "ok" },
    });
    const parties = region("The parties");
    expect(within(parties).getByText("Murugan")).toBeInTheDocument();
    expect(within(parties).getByText("Selvam")).toBeInTheDocument();
    const client = region("Our client");
    expect(client).toHaveTextContent("+91 98000 00001");
    expect(client).toHaveTextContent("LanguageTamil");
    expect(client).toHaveTextContent("AdvocateYou");
    // The client is the petitioner: the tab has their name, it isn't written twice.
    expect(within(client).queryByText(/Murugan/)).toBeNull();
    expect(screen.queryByRole("region", { name: "Opposing party" })).toBeNull();
  });

  it("shows the opposing party's details and advocate on a tap", () => {
    renderIntake({
      ...twoParties,
      opposite_advocate: { value: "Raghavan", status: "ok" },
      opposite_advocate_phone: { value: "+919841055555", status: "inferred" },
    });
    openFolder(/^Opposing party: Selvam/);
    const other = region("Opposing party");
    expect(other).toHaveTextContent("Adv. Raghavan");
    expect(other).toHaveTextContent("+91 98410 55555");
    expect(within(other).getByText("check")).toBeInTheDocument();
    // Nobody gave their own phone: an open blank, not an error.
    expect(
      within(other).getByRole("button", { name: "Add opposing party's phone" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Our client" })).toBeNull();
  });

  it("names a criminal case's parties complainant and accused", () => {
    renderIntake({ ...twoParties, our_side: { value: "accused", status: "ok" } });
    const parties = region("The parties");
    expect(within(parties).getByText("Complainant")).toBeInTheDocument();
    expect(within(parties).getByText("Accused")).toBeInTheDocument();
  });

  it("guesses no side, asks which is ours, and flags what wasn't heard", () => {
    renderIntake({
      petitioner: { value: "Murugan", status: "ok" },
      client_name: { value: "Vishnu", status: "ok" },
    });
    expect(within(region("The parties")).queryByText("Our client")).toBeNull();
    expect(within(region("The parties")).getByText("Not heard")).toBeInTheDocument();
    const sheet = region("Petitioner");
    expect(sheet).toHaveTextContent("Which side is ours?");
    expect(within(sheet).getByText("Vishnu")).toBeInTheDocument();
    expect(within(sheet).getByRole("button", { name: "Add client's phone" })).toBeInTheDocument();
    fireEvent.click(within(sheet).getByRole("radio", { name: "Petitioner" }));
    expect(within(region("The parties")).getByText("Our client")).toBeInTheDocument();
    // The client named is someone else: both names stay.
    expect(region("Our client")).toHaveTextContent("Vishnu");
  });

  it("stamps one case type and lists the allegations apart from it", () => {
    renderIntake({
      case_type: { value: "civil", status: "ok" },
      category: { value: "attacked, threatened, money back, damage", status: "inferred" },
    });
    const type = region("Case type");
    expect(type).toHaveTextContent("Civil");
    expect(type).not.toHaveTextContent(/attacked/i);
    const lines = within(region("Allegations")).getAllByRole("listitem");
    expect(lines.map((l) => l.textContent)).toEqual([
      "1Attacked",
      "2Threatened",
      "3Money back",
      "4Damage",
    ]);
  });

  it("shows no case type when the words fit more than one", () => {
    renderIntake({ case_type: { value: null, status: "ambiguous", note: "Two kinds: check it." } });
    const type = region("Case type");
    expect(within(type).getByText("unclear")).toBeInTheDocument();
    expect(within(type).getByRole("button", { name: "Add case type" })).toBeInTheDocument();
  });

  it("splits the fees into the amount, fixed or variable, and the advance, paid or not", () => {
    renderIntake({
      fee: {
        kind: { value: "per_appearance", status: "ok" },
        appearance_fee_paise: { value: 130000, status: "ok" },
      } as NewCaseDraft["fee"],
      advance_paise: { value: 500000, status: "ok" },
      advance_status: { value: "not_said", status: "ambiguous" },
    });
    const fees = region("Fees");
    expect(fees).toHaveTextContent("₹1,300each hearing");
    expect(within(fees).getByRole("radio", { name: "Variable" })).toBeChecked();
    expect(fees).toHaveTextContent("₹5,000");
    // Naming an advance is not paying it: neither box is ticked.
    expect(within(fees).getByRole("radio", { name: "Paid" })).not.toBeChecked();
    expect(within(fees).getByRole("radio", { name: "Not paid" })).not.toBeChecked();
    expect(within(fees).getByText("paid or not?")).toBeInTheDocument();
    fireEvent.click(within(fees).getByRole("radio", { name: "Not paid" }));
    expect(within(fees).getByRole("radio", { name: "Not paid" })).toBeChecked();
    expect(within(fees).queryByText("paid or not?")).toBeNull();
  });

  it("keeps the amount heard when the fee is ticked fixed, and back", () => {
    renderIntake({
      fee: {
        kind: { value: "per_appearance", status: "ok" },
        appearance_fee_paise: { value: 130000, status: "ok" },
      } as NewCaseDraft["fee"],
    });
    const fees = region("Fees");
    fireEvent.click(within(fees).getByRole("radio", { name: "Fixed" }));
    expect(fees).toHaveTextContent("₹1,300for the whole case");
    fireEvent.click(within(fees).getByRole("radio", { name: "Variable" }));
    expect(fees).toHaveTextContent("₹1,300each hearing");
  });
});

describe("IntakePreview, fixed by tap", () => {
  const typeIn = (within_: HTMLElement, label: string, value: string) =>
    fireEvent.change(within(within_).getByLabelText(label), { target: { value } });

  it("renames a party and sets ours from its sheet", () => {
    renderIntake({
      petitioner: { value: "Murugesan", status: "inferred", note: "Read from what you said." },
      respondent: { value: "Selvam", status: "ok" },
      client_name: { value: "Murugesan", status: "inferred" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Change the petitioner" }));
    const sheet = screen.getByRole("dialog", { name: "Petitioner" });
    expect(within(sheet).getByLabelText("Name or organisation")).toHaveValue("Murugesan");
    typeIn(sheet, "Name or organisation", "Murugan");
    fireEvent.click(within(sheet).getByRole("radio", { name: "Our client" }));
    fireEvent.click(within(sheet).getByRole("button", { name: "Use these" }));

    expect(within(region("The parties")).getByText("Murugan")).toBeInTheDocument();
    // The lawyer set it: no flag left, no question, and the client follows the new name.
    const client = region("Our client");
    expect(within(client).queryByText("check")).toBeNull();
    expect(client).not.toHaveTextContent("Which side is ours?");
    expect(client).not.toHaveTextContent("Murugesan");
  });

  it("adds the opposing party's phone and advocate, kept like the server's", () => {
    renderIntake({
      petitioner: { value: "Murugan", status: "ok" },
      respondent: { value: "Selvam", status: "ok" },
      our_side: { value: "petitioner", status: "ok" },
    });
    openFolder(/^Opposing party/);
    fireEvent.click(screen.getByRole("button", { name: "Add their advocate" }));
    const sheet = screen.getByRole("dialog", { name: "Respondent" });
    typeIn(sheet, "Phone", "98400 11111");
    typeIn(sheet, "Their advocate", "Raghavan");
    typeIn(sheet, "Their advocate's phone", "98410 55555");
    fireEvent.click(within(sheet).getByRole("button", { name: "Use these" }));
    const other = region("Opposing party");
    expect(other).toHaveTextContent("+91 98400 11111");
    expect(other).toHaveTextContent("Adv. Raghavan");
    expect(other).toHaveTextContent("+91 98410 55555");
  });

  it("rewords, removes and adds allegations, and stops at what the diary can keep", () => {
    renderIntake({ category: { value: "attacked, damage", status: "inferred" } });
    fireEvent.click(screen.getByRole("button", { name: "Change allegations" }));
    const sheet = screen.getByRole("dialog", { name: "Allegations" });
    typeIn(sheet, "Allegation 1", "x".repeat(101));
    expect(within(sheet).getByRole("alert")).toHaveTextContent("Too long to file by 1 letter");
    expect(within(sheet).getByRole("button", { name: "Use these" })).toBeDisabled();
    typeIn(sheet, "Allegation 1", "assaulted");
    fireEvent.click(within(sheet).getByRole("button", { name: "Remove allegation 2" }));
    fireEvent.click(within(sheet).getByRole("button", { name: "Add another" }));
    typeIn(sheet, "Allegation 2", "threatened");
    fireEvent.click(within(sheet).getByRole("button", { name: "Use these" }));
    const lines = within(region("Allegations")).getAllByRole("listitem");
    expect(lines.map((l) => l.textContent)).toEqual(["1Assaulted", "2Threatened"]);
  });

  it("fills in the fees, money typed in rupees", () => {
    renderIntake({});
    fireEvent.click(screen.getByRole("button", { name: "Change fees" }));
    const sheet = screen.getByRole("dialog", { name: "Fees" });
    fireEvent.click(within(sheet).getByRole("radio", { name: "Per hearing" }));
    typeIn(sheet, "Each hearing", "₹1,500");
    typeIn(sheet, "Advance", "5000");
    fireEvent.click(within(sheet).getByRole("radio", { name: "Paid" }));
    fireEvent.click(within(sheet).getByRole("button", { name: "Use these" }));
    const fees = region("Fees");
    expect(fees).toHaveTextContent("₹1,500each hearing");
    expect(fees).toHaveTextContent("₹5,000");
    expect(within(fees).getByRole("radio", { name: "Paid" })).toBeChecked();
  });

  it("leaves a field emptied in the sheet as not given, never guessed", () => {
    renderIntake({ client_phone: { value: "+919800000001", status: "inferred" } });
    fireEvent.click(screen.getByRole("button", { name: "Change client's phone" }));
    const sheet = screen.getByRole("dialog", { name: "Client" });
    typeIn(sheet, "Phone", "");
    fireEvent.click(within(sheet).getByRole("button", { name: "Use these" }));
    expect(screen.getByRole("button", { name: "Add client's phone" })).toBeInTheDocument();
  });
});

describe("IntakePreview, added to by voice", () => {
  it("hands the lawyer's own changes to the mic, so they come back with the card", () => {
    renderIntake({
      petitioner: { value: "Murugesan", status: "inferred" },
      respondent: { value: "Selvam", status: "ok" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Change the petitioner" }));
    const sheet = screen.getByRole("dialog", { name: "Petitioner" });
    fireEvent.change(within(sheet).getByLabelText("Name or organisation"), {
      target: { value: "Murugan" },
    });
    fireEvent.click(within(sheet).getByRole("button", { name: "Use these" }));
    fireEvent.click(screen.getByRole("button", { name: /Add by voice/ }));
    expect(onAddByVoice).toHaveBeenCalledWith(
      expect.objectContaining({ petitioner: expect.objectContaining({ value: "Murugan" }) }),
    );
  });

  it("keeps the lawyer's changes on top of what the added words read", () => {
    // Heard again with the new words: the old name, and now a phone. The lawyer's name stays.
    renderIntake(
      {
        transcript: "New case for Murugesan against Selvam. My client's phone is 98000 00001.",
        petitioner: { value: "Murugesan", status: "inferred" },
        respondent: { value: "Selvam", status: "ok" },
        our_side: { value: "petitioner", status: "ok" },
        client_name: { value: "Murugesan", status: "inferred" },
        client_phone: { value: "+919800000001", status: "ok" },
      },
      {
        petitioner: { value: "Murugan", status: "ok" },
        client_name: { value: "Murugan", status: "ok" },
      },
    );
    const parties = region("The parties");
    expect(parties).toHaveTextContent("Murugan");
    expect(parties).not.toHaveTextContent("Murugesan");
    expect(region("Our client")).toHaveTextContent("+91 98000 00001");
  });
});

describe("IntakePreview, filed by one tap", () => {
  const ready = {
    petitioner: { value: "Murugan", status: "ok" },
    respondent: { value: "Selvam", status: "ok" },
    our_side: { value: "petitioner", status: "ok" },
    case_number: { value: "OS 412/2026", status: "ok" },
    client_phone: { value: "+919840012345", status: "ok" },
  } satisfies Partial<IntakeDraft>;

  it("never files by itself, and waits for both parties", () => {
    renderIntake({ ...ready, respondent: { status: "missing" } });
    expect(addCase).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Add the respondent to file it" }));
    // The tap opens the sheet to add it, it doesn't file.
    expect(screen.getByRole("dialog", { name: "Respondent" })).toBeInTheDocument();
    expect(addCase).not.toHaveBeenCalled();
  });

  it("files a new matter that has no case number yet", () => {
    renderIntake({ ...ready, case_number: { status: "missing" } });
    expect(screen.getByRole("button", { name: "Add case number" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "File it" }));
    expect(addCase.mock.calls[0]?.[0].caseNumber).toBe("");
  });

  it("files on the tap with what was said, then goes to the shelf", async () => {
    renderIntake(ready);
    expect(addCase).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "File it" }));
    expect(addCase).toHaveBeenCalledTimes(1);
    expect(addCase.mock.calls[0]?.[0]).toMatchObject({
      caseNumber: "OS 412/2026",
      petitioner: "Murugan",
      respondent: "Selvam",
      clientName: "Murugan",
      clientPhone: "+919840012345",
    });
    await vi.waitFor(() => expect(onFiled).toHaveBeenCalledWith("case-1"));
  });

  it("files the opposing party's own phone, apart from the client's", () => {
    renderIntake({ ...ready, opposite_party_phone: { value: "+919840011111", status: "ok" } });
    fireEvent.click(screen.getByRole("button", { name: "File it" }));
    expect(addCase.mock.calls[0]?.[0]).toMatchObject({
      clientPhone: "+919840012345",
      oppositePartyPhone: "+919840011111",
      contacts: [],
    });
  });

  it("files the matter's words as a list of allegations, once", () => {
    renderIntake({ ...ready, category: { value: "attacked, damage", status: "inferred" } });
    fireEvent.click(screen.getByRole("button", { name: "File it" }));
    expect(addCase.mock.calls[0]?.[0]).toMatchObject({
      allegations: ["attacked", "damage"],
      category: "",
    });
  });

  it("files none of the allegations the lawyer took off", () => {
    renderIntake({ ...ready, category: { value: "attacked", status: "inferred" } });
    fireEvent.click(screen.getByRole("button", { name: "Change allegations" }));
    const sheet = screen.getByRole("dialog", { name: "Allegations" });
    fireEvent.click(within(sheet).getByRole("button", { name: "Remove allegation 1" }));
    fireEvent.click(within(sheet).getByRole("button", { name: "Use these" }));
    fireEvent.click(screen.getByRole("button", { name: "File it" }));
    expect(addCase.mock.calls[0]?.[0]).toMatchObject({ allegations: [], category: "" });
  });

  it("says a phone is wrong once it is typed, before the diary would refuse it", () => {
    renderIntake(ready);
    fireEvent.click(screen.getByRole("button", { name: "Change client's phone" }));
    const sheet = screen.getByRole("dialog", { name: "Petitioner" });
    fireEvent.change(within(sheet).getByLabelText("Phone"), { target: { value: "98400 1234" } });
    expect(within(sheet).queryByRole("alert")).not.toBeInTheDocument();
    fireEvent.blur(within(sheet).getByLabelText("Phone"));
    expect(within(sheet).getByRole("alert")).toHaveTextContent("A phone number has 10 digits");
    expect(within(sheet).getByRole("button", { name: "Use these" })).toBeDisabled();
  });

  it("says so when the save fails, and saves nothing", async () => {
    addCase.mockRejectedValueOnce(new Error("Could not file the case."));
    renderIntake(ready);
    fireEvent.click(screen.getByRole("button", { name: "File it" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not file the case. Nothing was saved.",
    );
    expect(onFiled).not.toHaveBeenCalled();
  });
});
