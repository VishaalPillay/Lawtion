import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { NewCase } from "@/features/diary/diary";
import type { NewCaseDraft } from "@/lib/api/client";
import { IntakePreview } from "./DraftPreview";
import type { Filing } from "./fileIt";
import type { IntakeDraft } from "./intakeEdits";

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

function renderIntake(fields: Partial<IntakeDraft>) {
  render(
    <IntakePreview
      draft={draft(fields)}
      onEditWords={vi.fn()}
      onClose={vi.fn()}
      onSpeakAgain={vi.fn()}
      onFiled={onFiled}
    />,
  );
}

beforeEach(() => {
  addCase.mockClear();
  onFiled.mockClear();
});

describe("IntakePreview, the new case set big", () => {
  it("sets both parties, ours marked, the client's lines under them", () => {
    renderIntake({
      petitioner: { value: "Murugan", status: "ok" },
      respondent: { value: "Selvam", status: "ok" },
      our_side: { value: "petitioner", status: "ok" },
      client_name: { value: "Murugan", status: "ok" },
      client_phone: { value: "+919800000001", status: "ok" },
      client_language: { value: "ta", status: "ok" },
    });
    const parties = screen.getByRole("region", { name: "The parties" });
    expect(within(parties).getByText("Murugan")).toBeInTheDocument();
    expect(within(parties).getByText("Selvam")).toBeInTheDocument();
    expect(within(parties).getByText("Our client")).toBeInTheDocument();
    expect(within(parties).getByText("Opposing party")).toBeInTheDocument();
    const client = screen.getByRole("region", { name: "Client" });
    expect(client).toHaveTextContent("+91 98000 00001 · Messages in Tamil");
    // The client is the petitioner: their name isn't written twice.
    expect(within(client).queryByText(/Murugan/)).toBeNull();
  });

  it("names a criminal case's parties complainant and accused", () => {
    renderIntake({
      petitioner: { value: "Murugan", status: "ok" },
      respondent: { value: "Selvam", status: "ok" },
      our_side: { value: "accused", status: "ok" },
    });
    const parties = screen.getByRole("region", { name: "The parties" });
    expect(within(parties).getByText("Complainant")).toBeInTheDocument();
    expect(within(parties).getByText("Accused")).toBeInTheDocument();
  });

  it("guesses no side and says in red what wasn't heard", () => {
    renderIntake({
      petitioner: { value: "Murugan", status: "ok" },
      client_name: { value: "Vishnu", status: "ok" },
    });
    const parties = screen.getByRole("region", { name: "The parties" });
    expect(within(parties).queryByText("Our client")).toBeNull();
    expect(within(parties).getByText("which side is ours? not heard")).toBeInTheDocument();
    expect(within(parties).getByText("name not heard")).toBeInTheDocument();
    const client = screen.getByRole("region", { name: "Client" });
    expect(within(client).getByText("Vishnu")).toBeInTheDocument();
    expect(within(client).getByText("phone not heard")).toBeInTheDocument();
  });

  it("writes the other side's advocate and phone when they were heard", () => {
    renderIntake({
      respondent: { value: "Selvam", status: "ok" },
      opposite_advocate: { value: "Raghavan", status: "ok" },
      opposite_advocate_phone: { value: "+919841055555", status: "inferred" },
    });
    const other = screen.getByRole("region", { name: "Opposing party" });
    expect(other).toHaveTextContent("Adv. Raghavan · +91 98410 55555");
    expect(within(other).getByText("check")).toBeInTheDocument();
  });

  it("leaves the other side's advocate for later when it wasn't said", () => {
    renderIntake({ respondent: { value: "Selvam", status: "ok" } });
    expect(screen.queryByRole("region", { name: "Opposing party" })).toBeNull();
    const later = screen.getByRole("region", { name: "Not said" });
    expect(within(later).getByRole("button", { name: "Add their advocate" })).toBeInTheDocument();
    expect(
      within(later).getByRole("button", { name: "Add their advocate's phone" }),
    ).toBeInTheDocument();
  });

  it("writes the fees in a line and leaves what wasn't said for later", () => {
    renderIntake({
      fee: {
        kind: { value: "per_appearance", status: "ok" },
        appearance_fee_paise: { value: 130000, status: "ok" },
      } as NewCaseDraft["fee"],
      advance_paise: { value: 500000, status: "ok" },
      advance_status: { value: "paid", status: "ok" },
    });
    expect(screen.getByRole("region", { name: "Fees" })).toHaveTextContent(
      "₹1,300 a hearing · ₹5,000 advance, paid",
    );
    const later = screen.getByRole("region", { name: "Not said" });
    expect(within(later).getByRole("button", { name: "Add court" })).toBeInTheDocument();
    expect(within(later).getByRole("button", { name: "Add next date" })).toBeInTheDocument();
  });
});

describe("IntakePreview, fixed by tap", () => {
  const typeIn = (label: string, value: string) =>
    fireEvent.change(screen.getByLabelText(label), { target: { value } });

  it("renames a party and sets ours from its sheet", () => {
    renderIntake({
      petitioner: { value: "Murugesan", status: "inferred", note: "Read from what you said." },
      respondent: { value: "Selvam", status: "ok" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Change the petitioner" }));
    const sheet = screen.getByRole("dialog", { name: "Petitioner" });
    expect(within(sheet).getByLabelText("Name")).toHaveValue("Murugesan");
    typeIn("Name", "Murugan");
    fireEvent.click(within(sheet).getByRole("radio", { name: "Our client" }));
    fireEvent.click(within(sheet).getByRole("button", { name: "Use these" }));

    const parties = screen.getByRole("region", { name: "The parties" });
    expect(within(parties).getByText("Murugan")).toBeInTheDocument();
    expect(within(parties).getByText("Our client")).toBeInTheDocument();
    // The lawyer set it: no flag left, and no "which side" question.
    expect(within(parties).queryByText("check")).toBeNull();
    expect(within(parties).queryByText(/which side is ours/)).toBeNull();
  });

  it("adds the opposing advocate from the not-said line, the phone kept like the server's", () => {
    renderIntake({ respondent: { value: "Selvam", status: "ok" } });
    fireEvent.click(screen.getByRole("button", { name: "Add their advocate" }));
    const sheet = screen.getByRole("dialog", { name: "Opposing party" });
    typeIn("Their advocate", "Raghavan");
    typeIn("Their advocate's phone", "98410 55555");
    fireEvent.click(within(sheet).getByRole("button", { name: "Use these" }));
    expect(screen.getByRole("region", { name: "Opposing party" })).toHaveTextContent(
      "Adv. Raghavan · +91 98410 55555",
    );
    expect(screen.queryByRole("button", { name: "Add their advocate" })).toBeNull();
  });

  it("fills in the fees, money typed in rupees", () => {
    renderIntake({});
    fireEvent.click(screen.getByRole("button", { name: "Change fees" }));
    const sheet = screen.getByRole("dialog", { name: "Fees" });
    fireEvent.click(within(sheet).getByRole("radio", { name: "Per hearing" }));
    typeIn("Each hearing", "₹1,500");
    typeIn("Advance", "5000");
    fireEvent.click(within(sheet).getByRole("radio", { name: "Paid" }));
    fireEvent.click(within(sheet).getByRole("button", { name: "Use these" }));
    expect(screen.getByRole("region", { name: "Fees" })).toHaveTextContent(
      "₹1,500 a hearing · ₹5,000 advance, paid",
    );
  });

  it("leaves a field emptied in the sheet as not given, never guessed", () => {
    renderIntake({ client_phone: { value: "+919800000001", status: "inferred" } });
    fireEvent.click(screen.getByRole("button", { name: "Change client" }));
    typeIn("Phone", "");
    fireEvent.click(screen.getByRole("button", { name: "Use these" }));
    expect(
      within(screen.getByRole("region", { name: "Client" })).getByText("phone not heard"),
    ).toBeInTheDocument();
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

  it("never files by itself, and waits for the case number", () => {
    renderIntake({ ...ready, case_number: { status: "missing" } });
    expect(addCase).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Add the case number to file it" }));
    // The tap opens the sheet to add it, it doesn't file.
    expect(screen.getByRole("dialog", { name: "Case" })).toBeInTheDocument();
    expect(addCase).not.toHaveBeenCalled();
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
