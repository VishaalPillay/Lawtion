import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  RouterProvider,
} from "@tanstack/react-router";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import { DEMO_IDS, type Diary, type DiaryCase, demoDiary, diaryKey } from "@/features/diary/diary";
import { CaseDetailPage } from "./CaseDetailPage";
import { CasesPage } from "./CasesPage";

// The screens read the diary through TanStack Query; seed it with the fictional demo diary and
// stand in for the server: filing a case answers like POST /api/cases, any reload fails quietly.
const server = vi.hoisted(() => ({
  POST: vi.fn(async (_path: string, init: { body: Record<string, unknown> }) => ({
    data: {
      ...init.body,
      id: "00000000-0000-4000-8000-00000000f11e",
      title: `${init.body.petitioner} vs ${init.body.respondent}`,
      status: "active",
      next_purpose: null,
      last_outcome: null,
    },
    response: new Response(null, { status: 201 }),
  })),
  PATCH: vi.fn(
    async (
      _path: string,
      init: { params: { path: { case_id: string } }; body: Record<string, unknown> },
    ): Promise<{ data?: unknown; response: Response }> => ({
      data: {
        id: init.params.path.case_id,
        title: "Ramesh vs Suresh",
        petitioner: "Ramesh",
        respondent: "Suresh",
        client_name: "Ramesh Kumar",
        client_language: "ta",
        ...init.body,
      },
      response: new Response(null, { status: 200 }),
    }),
  ),
  GET: vi.fn(async () => ({ data: undefined, response: new Response(null, { status: 503 }) })),
}));
vi.mock("@/lib/api/client", () => ({ api: server }));

// The demo diary dates itself from the device's today, and courts don't sit on weekends,
// so pin the clock to a weekday: Monday, 30 November 2026.
const TODAY = "Monday, 30 November 2026";
beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date(2026, 10, 30, 10, 0));
});
afterAll(() => vi.useRealTimers());

function renderAt(
  path: string,
  { loaded = true, diary = demoDiary(new Date()) }: { loaded?: boolean; diary?: Diary } = {},
) {
  const root = createRootRoute({ component: () => <Outlet /> });
  const routes = [
    createRoute({ getParentRoute: () => root, path: "/cases", component: CasesPage }),
    createRoute({ getParentRoute: () => root, path: "/cases/$caseId", component: CaseDetailPage }),
  ];
  const router = createRouter({
    routeTree: root.addChildren(routes),
    history: createMemoryHistory({ initialEntries: [path] }),
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  if (loaded) client.setQueryData(diaryKey(), diary);
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

describe("Cases", () => {
  it("deals every file into the deck, soonest first", async () => {
    renderAt("/cases");
    const shelf = await screen.findByRole("region", { name: "Case files on the shelf" });
    const spines = within(shelf).getAllByRole("link");
    expect(spines).toHaveLength(5);
    expect(spines[0]).toHaveAccessibleName(
      `Ramesh vs Suresh, O.S. No. 412 of 2025, Today · ${TODAY}`,
    );
    expect(spines[0]).toHaveAttribute("href", `/cases/${DEMO_IDS.ramesh412}`);
    // Once each: the deck is the whole shelf.
    expect(screen.getAllByRole("link", { name: /Ramesh vs Suresh/ })).toHaveLength(1);
  });

  it("shows each file as a card with its full date and last outcome", async () => {
    renderAt("/cases");
    const list = await screen.findByRole("region", { name: "Case files on the shelf" });
    const first = within(list).getAllByRole("link")[0] as HTMLElement;
    expect(first).toHaveTextContent("O.S. 412/2025");
    expect(first).toHaveTextContent("Hall 4 · item 12 · for evidence");
    expect(first).toHaveTextContent("today");
    expect(first).toHaveTextContent(TODAY);
    expect(first).toHaveTextContent("Last outcome: Adjourned");
  });

  it("finds a case by number", async () => {
    renderAt("/cases");
    fireEvent.change(await screen.findByLabelText("Search cases"), {
      target: { value: "412/2025" },
    });
    expect(screen.getByText("1 file")).toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Case files on the shelf" }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Ramesh vs Suresh/ })).toHaveAttribute(
      "href",
      `/cases/${DEMO_IDS.ramesh412}`,
    );
  });

  it("doesn't call the shelf empty while the diary is still loading", async () => {
    server.GET.mockImplementationOnce(() => new Promise(() => {})); // never answers
    renderAt("/cases", { loaded: false });
    expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.queryByText(/shelf is empty/i)).not.toBeInTheDocument();
  });

  it("says plainly when nothing matches", async () => {
    renderAt("/cases");
    fireEvent.change(await screen.findByLabelText("Search cases"), { target: { value: "zzz" } });
    expect(screen.getByText(/No case matches “zzz”/)).toBeInTheDocument();
  });

  it("quick-adds a case and opens it", async () => {
    const router = renderAt("/cases");
    fireEvent.click(await screen.findByRole("button", { name: "File a case" }));
    const sheet = screen.getByRole("dialog", { name: "File a case" });
    const add = within(sheet).getByRole("button", { name: "Add case" });
    expect(add).toBeDisabled();
    fireEvent.change(within(sheet).getByLabelText("Case number, optional"), {
      target: { value: "O.S. No. 5 of 2026" },
    });
    fireEvent.change(within(sheet).getByLabelText("Petitioner"), { target: { value: "Meena" } });
    fireEvent.change(within(sheet).getByLabelText("Respondent"), { target: { value: "Arul" } });
    fireEvent.click(add);
    expect(await screen.findByRole("heading", { name: "Meena vs Arul" })).toBeInTheDocument();
    expect(router.state.location.pathname).toMatch(/^\/cases\/.+/);
    expect(screen.getByText("No date listed")).toBeInTheDocument();
  });
});

describe("A case with no number yet", () => {
  it("is filed on both parties alone, and says it has no number", async () => {
    renderAt("/cases");
    fireEvent.click(await screen.findByRole("button", { name: "File a case" }));
    const sheet = screen.getByRole("dialog", { name: "File a case" });
    fireEvent.change(within(sheet).getByLabelText("Petitioner"), { target: { value: "Velan" } });
    fireEvent.change(within(sheet).getByLabelText("Respondent"), { target: { value: "Ponni" } });
    fireEvent.click(within(sheet).getByRole("button", { name: "Add case" }));
    expect(await screen.findByRole("heading", { name: "Velan vs Ponni" })).toBeInTheDocument();
    expect(server.POST.mock.lastCall?.[1].body.case_number).toBeNull();
    expect(screen.getByText("No case number yet")).toBeInTheDocument();
  });

  const unnumbered = () => {
    const diary = demoDiary(new Date());
    const cases = diary.cases.map((c) =>
      c.id === DEMO_IDS.ramesh412 ? { ...c, caseNumber: "" } : c,
    );
    return { diary: { ...diary, cases } };
  };

  it("gets its number on the case page, saved by the lawyer's tap", async () => {
    server.PATCH.mockClear();
    renderAt(`/cases/${DEMO_IDS.ramesh412}`, unnumbered());
    fireEvent.click(await screen.findByRole("button", { name: "Add the case number" }));
    const sheet = screen.getByRole("dialog", { name: "Case number" });
    const save = within(sheet).getByRole("button", { name: "Save the number" });
    expect(save).toBeDisabled();
    fireEvent.change(within(sheet).getByRole("textbox"), {
      target: { value: " O.S. No. 734 of 2026 " },
    });
    expect(server.PATCH).not.toHaveBeenCalled();
    fireEvent.click(save);
    expect(await screen.findByRole("button", { name: "Change the case number" })).toBeVisible();
    expect(server.PATCH.mock.lastCall?.[1]).toMatchObject({
      params: { path: { case_id: DEMO_IDS.ramesh412 } },
      body: { case_number: "O.S. No. 734 of 2026" },
    });
    expect(screen.queryByText(/No case number yet/)).not.toBeInTheDocument();
  });

  it("says so when the number can't be saved, and keeps what was typed", async () => {
    server.PATCH.mockResolvedValueOnce({ response: new Response(null, { status: 500 }) });
    renderAt(`/cases/${DEMO_IDS.ramesh412}`, unnumbered());
    fireEvent.click(await screen.findByRole("button", { name: "Add the case number" }));
    const sheet = screen.getByRole("dialog", { name: "Case number" });
    fireEvent.change(within(sheet).getByRole("textbox"), { target: { value: "O.S. 734/2026" } });
    fireEvent.click(within(sheet).getByRole("button", { name: "Save the number" }));
    expect(await within(sheet).findByRole("alert")).toHaveTextContent("Nothing was changed");
    expect(within(sheet).getByRole("textbox")).toHaveValue("O.S. 734/2026");
  });
});

describe("Filling in a saved case", () => {
  /** The case as it might be filed by voice: both parties, and nothing else on record. */
  const bare = (over: Partial<DiaryCase> = {}) => {
    server.PATCH.mockClear();
    const diary = demoDiary(new Date());
    const cases = diary.cases.map((c) =>
      c.id === DEMO_IDS.ramesh412
        ? {
            ...c,
            caseNumber: "",
            category: "",
            courtName: "",
            courtHall: "",
            clientName: "",
            clientPhone: "",
            ...over,
          }
        : c,
    );
    renderAt(`/cases/${DEMO_IDS.ramesh412}`, { diary: { ...diary, cases } });
  };
  const open = async (name: string) => {
    fireEvent.click(await screen.findByRole("button", { name }));
    return within(screen.getByRole("dialog"));
  };
  const type = (sheet: ReturnType<typeof within>, label: string, value: string) =>
    fireEvent.change(sheet.getByLabelText(label), { target: { value } });
  const sent = () => server.PATCH.mock.lastCall?.[1].body;

  it("every line that is not added yet can be tapped", async () => {
    bare();
    const details = within(await screen.findByRole("region", { name: "Case details" }));
    const client = within(screen.getByRole("region", { name: "Client" }));
    const missing = [
      ...details.queryAllByText("Not added yet"),
      ...client.queryAllByText("Not added yet"),
    ];
    expect(missing).toHaveLength(7);
    for (const line of missing) {
      expect(within(line.closest("dd") as HTMLElement).getByRole("button")).toHaveAccessibleName(
        /^Add /,
      );
    }
    // What is said at the head of the file is added there.
    expect(screen.getByRole("button", { name: "Add the case number" })).toBeInTheDocument();
    expect(screen.getByText("Court not added yet")).toBeInTheDocument();
    expect(screen.getByText("Hall not added yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add the court" })).toBeInTheDocument();
  });

  it("adds the court and hall, sending only what was typed", async () => {
    bare();
    const sheet = await open("Add the court");
    type(sheet, "Court", "Saidapet Court");
    expect(server.PATCH).not.toHaveBeenCalled();
    fireEvent.click(sheet.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("button", { name: "Change the court" })).toBeVisible();
    expect(sent()).toEqual({ court_name: "Saidapet Court" });
    expect(screen.getByText("Saidapet Court")).toBeInTheDocument();
  });

  it("adds a client's phone before their name", async () => {
    bare();
    const sheet = await open("Add the client's phone");
    type(sheet, "Phone", "98000 00066");
    fireEvent.click(sheet.getByRole("button", { name: "Save" }));
    await vi.waitFor(() => expect(server.PATCH).toHaveBeenCalled());
    expect(sent()).toEqual({
      client_name: null,
      client_phone: "+919800000066",
      client_language: "ta",
    });
  });

  it("marks our side, then keeps the other party's phone on their own line", async () => {
    bare({ ourSide: "petitioner" });
    const sheet = await open("Change the respondent");
    const phones = sheet.getAllByLabelText(/^Phone/);
    fireEvent.change(phones[0] as HTMLElement, { target: { value: "9800000077" } });
    fireEvent.click(sheet.getByRole("button", { name: "Save" }));
    await vi.waitFor(() => expect(server.PATCH).toHaveBeenCalled());
    expect(sent()).toEqual({ opposite_party_phone: "+919800000077" });
  });

  it("adds an allegation to those on record", async () => {
    bare({ allegations: ["cruelty"] });
    const sheet = await open("Change the allegations");
    expect(sheet.getByLabelText("Allegation 1")).toHaveValue("cruelty");
    fireEvent.click(sheet.getByRole("button", { name: "Add another" }));
    type(sheet, "Allegation 2", "no maintenance paid");
    fireEvent.click(sheet.getByRole("button", { name: "Save" }));
    await vi.waitFor(() => expect(server.PATCH).toHaveBeenCalled());
    expect(sent()).toEqual({ allegations: ["cruelty", "no maintenance paid"] });
  });

  it("says who we act for", async () => {
    bare({ caseType: "criminal" });
    const accused = within(await screen.findByRole("region", { name: "Accused" }));
    expect(screen.queryByText("Other side")).not.toBeInTheDocument();
    fireEvent.click(accused.getByRole("button", { name: "I act for Suresh" }));
    await vi.waitFor(() => expect(server.PATCH).toHaveBeenCalled());
    expect(sent()).toEqual({ our_side: "accused" });
    expect(await accused.findByText("Your side")).toBeInTheDocument();
  });

  it("marks the client's own side, and asks before it is saved", async () => {
    bare({ petitioner: "Ramesh Kumar", respondent: "Suresh Babu", clientName: "Ramesh Kumar" });
    const ours = within(await screen.findByRole("region", { name: "Petitioner" }));
    expect(ours.getByText("Your client")).toBeInTheDocument();
    const theirs = within(screen.getByRole("region", { name: "Respondent" }));
    expect(theirs.getByText("Other side")).toBeInTheDocument();
    // Shown, not taken as said: nothing is sent until the lawyer says yes.
    expect(screen.getByText("You act for Ramesh Kumar?")).toBeInTheDocument();
    expect(server.PATCH).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Yes" }));
    await vi.waitFor(() => expect(server.PATCH).toHaveBeenCalled());
    expect(sent()).toEqual({ our_side: "petitioner" });
    await vi.waitFor(() => expect(screen.queryByText(/^You act for/)).not.toBeInTheDocument());
  });

  it("marks neither side when the client's name fits both or none", async () => {
    bare({ petitioner: "S. Kumar", respondent: "S. Kumar", clientName: "S. Kumar" });
    expect(await screen.findAllByRole("button", { name: "I act for S. Kumar" })).toHaveLength(2);
    expect(screen.queryByText("Your client")).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Client" })).toBeInTheDocument();
  });

  it("a detail added before the side is confirmed doesn't save the side with it", async () => {
    bare({ petitioner: "Ramesh Kumar", respondent: "Suresh Babu", clientName: "Ramesh Kumar" });
    const sheet = await open("Add the respondent's phone");
    fireEvent.change(sheet.getAllByLabelText(/^Phone/)[0] as HTMLElement, {
      target: { value: "9800000077" },
    });
    fireEvent.click(sheet.getByRole("button", { name: "Save" }));
    await vi.waitFor(() => expect(server.PATCH).toHaveBeenCalled());
    expect(sent()).toEqual({ opposite_party_phone: "+919800000077" });
  });

  it("adds the advance agreed", async () => {
    bare();
    const sheet = await open("Add the advance");
    type(sheet, "Advance agreed", "5,000");
    fireEvent.click(sheet.getByRole("button", { name: "Save" }));
    await vi.waitFor(() => expect(server.PATCH).toHaveBeenCalled());
    expect(sent()).toEqual({ advance_paise: 500_000 });
  });

  it("never saves a case without both its parties", async () => {
    bare();
    const sheet = await open("Change the petitioner");
    type(sheet, "Name or organisation", " ");
    fireEvent.click(sheet.getByRole("button", { name: "Save" }));
    expect(sheet.getByRole("alert")).toHaveTextContent("A case needs both parties");
    expect(server.PATCH).not.toHaveBeenCalled();
  });

  it("corrects someone else on the case", async () => {
    const vishnu = { id: "p-1", name: "", role: "family" as const, relation: "Brother" };
    bare({ contacts: [{ ...vishnu, phone: "+919800000066" }] });
    const sheet = await open("Add their name");
    type(sheet, "Name", "Vishnu");
    fireEvent.click(sheet.getByRole("button", { name: "Save" }));
    await vi.waitFor(() => expect(server.PATCH).toHaveBeenCalled());
    expect(sent()).toEqual({ contact: { ...vishnu, name: "Vishnu", phone: "+919800000066" } });
  });

  it("keeps a fee whose kind wasn't said, and asks for it", async () => {
    bare({ fee: { kind: null, eachPaise: null, totalPaise: 4_000_000 } });
    const details = await screen.findByRole("region", { name: "Case details" });
    expect(details).toHaveTextContent("Fee₹40,000 in allFixed or each hearing? Not set yet");
    const sheet = await open("Change the fee");
    expect(sheet.getByLabelText("Amount")).toHaveValue("40000");
    expect(sheet.getByRole("button", { name: "Pick how it is charged" })).toBeDisabled();
  });
});

describe("Case detail", () => {
  it("leads with the next hearing and the way to record it", async () => {
    renderAt(`/cases/${DEMO_IDS.ramesh412}`);
    expect(await screen.findByRole("heading", { name: "Ramesh vs Suresh" })).toBeInTheDocument();
    const hearing = screen.getByRole("region", { name: "Next hearing" });
    expect(hearing).toHaveTextContent(`Next hearingToday${TODAY}`);
    expect(screen.getByRole("link", { name: /Record today's update/ })).toHaveAttribute(
      "href",
      `/capture?case=${DEMO_IDS.ramesh412}&listen=true`,
    );
  });

  it("shows the client, open tasks and the hearing history", async () => {
    renderAt(`/cases/${DEMO_IDS.ramesh412}`);
    expect(await screen.findByText("Ramesh Kumar")).toBeInTheDocument();
    expect(screen.getByText("+91 98000 00001")).toBeInTheDocument();
    expect(screen.getByText("Updates in Tamil")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Call Ramesh Kumar, client" })).toHaveAttribute(
      "href",
      "tel:+919800000001",
    );
    // Each behind its own divider.
    fireEvent.click(screen.getByRole("tab", { name: /^Tasks/ }));
    expect(screen.getByRole("checkbox", { name: /Bring the rent receipts/ })).not.toBeChecked();
    fireEvent.click(screen.getByRole("tab", { name: /^Hearings/ }));
    expect(
      screen.getByText("Court directed: Petitioner to file proof affidavit"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Update shared with client")).toHaveLength(2);
  });

  it("turns between the sheets with the arrow keys", async () => {
    renderAt(`/cases/${DEMO_IDS.ramesh412}`);
    const first = await screen.findByRole("tab", { name: "Case" });
    expect(first).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(first, { key: "ArrowLeft" });
    const last = screen.getByRole("tab", { name: /^Hearings/ });
    expect(last).toHaveFocus();
    expect(screen.getByRole("tabpanel", { name: /^Hearings/ })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Parties" })).not.toBeInTheDocument();
    fireEvent.keyDown(last, { key: "ArrowRight" });
    expect(screen.getByRole("region", { name: "Parties" })).toBeInTheDocument();
  });

  it("shows every detail on the file, with or without a next date", async () => {
    const diary = demoDiary(new Date());
    const cases = diary.cases.map((c) =>
      c.id === DEMO_IDS.ramesh412
        ? {
            ...c,
            caseNumber: "",
            nextDate: null,
            petitioner: "Ramesh Kumar",
            respondent: "Suresh Babu",
            caseType: "criminal" as const,
            ourSide: "complainant" as const,
            oppositePartyPhone: "+919800000077",
            allegations: ["cheating", "threats"],
            oppositeAdvocate: "Raghavan",
            oppositeAdvocatePhone: "+919800000055",
            contacts: [
              {
                id: "p-1",
                name: "Vishnu",
                role: "family" as const,
                relation: "Brother",
                phone: "+919800000066",
              },
            ],
            fee: {
              kind: "per_appearance" as const,
              eachPaise: 150_000,
              totalPaise: null,
            },
            advancePaise: 500_000,
            advancePaid: false,
          }
        : c,
    );
    renderAt(`/cases/${DEMO_IDS.ramesh412}`, { diary: { ...diary, cases } });
    const details = await screen.findByRole("region", { name: "Case details" });
    expect(screen.getByText("No date listed")).toBeInTheDocument();
    expect(screen.getByText(/^No case number yet/)).toBeInTheDocument();
    for (const line of [
      "Case typeCriminal",
      "Allegationscheating, threats",
      "Fee₹1,500 each hearing",
      "Advance₹5,000Not paid yet",
      "BrotherVishnu+91 98000 00066",
    ]) {
      expect(details).toHaveTextContent(line);
    }
    // Said once, at the head of the file.
    expect(screen.getAllByText(/Rental dispute/)).toHaveLength(1);
    expect(screen.getAllByText("Hall 4")).toHaveLength(1);
    expect(details).not.toHaveTextContent("Court");
    // A card for each side, with the same lines on both.
    expect(screen.getByRole("region", { name: "Complainant" })).toHaveTextContent(
      "ComplainantRamesh KumarYour clientPhone98000 00001Client updatesIn Tamil",
    );
    expect(screen.getByRole("region", { name: "Accused" })).toHaveTextContent(
      "AccusedSuresh BabuOther sidePhone98000 00077AdvocateRaghavan98000 00055",
    );
    expect(screen.queryByRole("region", { name: "Client" })).not.toBeInTheDocument();
    for (const [name, phone] of [
      ["Call Ramesh Kumar, client", "+919800000001"],
      ["Call Suresh Babu, accused", "+919800000077"],
      ["Call Raghavan, opposing advocate", "+919800000055"],
    ] as const) {
      expect(screen.getByRole("link", { name })).toHaveAttribute("href", `tel:${phone}`);
    }
    expect(within(details).getByRole("link", { name: "Call Vishnu, brother" })).toHaveAttribute(
      "href",
      "tel:+919800000066",
    );
  });

  it("keeps a line for every detail, and says which are not added yet", async () => {
    const diary = demoDiary(new Date());
    const cases = diary.cases.map((c) => ({
      ...c,
      category: "",
      courtName: "",
      courtHall: "",
      clientPhone: "",
    }));
    renderAt(`/cases/${DEMO_IDS.ramesh412}`, { diary: { ...diary, cases } });
    const details = await screen.findByRole("region", { name: "Case details" });
    for (const label of ["Case type", "Allegations", "Opposing advocate", "Fee", "Advance"]) {
      const row = within(details).getByText(label).parentElement;
      expect(row).toHaveTextContent(`${label}Not added yet`);
    }
    // The parties are known from the title even on an older kept copy.
    expect(screen.getByRole("region", { name: "Petitioner" })).toHaveTextContent("Ramesh");
    expect(screen.getByRole("region", { name: "Respondent" })).toHaveTextContent("Suresh");
    expect(screen.getByRole("region", { name: "Client" })).toHaveTextContent("PhoneNot added yet");
  });

  it("says the advance is paid only when its payment is on record", async () => {
    const diary = demoDiary(new Date());
    const fee = {
      kind: "fixed" as const,
      eachPaise: null,
      totalPaise: 4_000_000,
    };
    const paid = {
      id: "l-1",
      kind: "payment" as const,
      amountPaise: -500_000,
      date: "2026-11-30",
      method: "upi" as const,
      receiptNo: 1,
      hearingId: null,
      note: "Advance",
    };
    const cases = diary.cases.map((c) => ({
      ...c,
      fee,
      advancePaise: 500_000,
      advancePaid: true,
      paidPaise: 500_000,
      money: [paid],
    }));
    renderAt(`/cases/${DEMO_IDS.ramesh412}`, { diary: { ...diary, cases } });
    const details = await screen.findByRole("region", { name: "Case details" });
    expect(details).toHaveTextContent("Fee₹40,000 fixed fee");
    expect(details).toHaveTextContent("Advance₹5,000Paid");
  });

  it("says how much of a raised advance has come", async () => {
    const diary = demoDiary(new Date());
    const money = [
      {
        id: "l-1",
        kind: "payment" as const,
        amountPaise: -500_000,
        date: "2026-11-30",
        method: "upi" as const,
        receiptNo: 1,
        hearingId: null,
        note: "Advance",
      },
    ];
    const raised = { advancePaise: 700_000, advancePaid: true, paidPaise: 500_000, money };
    const cases = diary.cases.map((c) => ({ ...c, ...raised }));
    renderAt(`/cases/${DEMO_IDS.ramesh412}`, { diary: { ...diary, cases } });
    const details = await screen.findByRole("region", { name: "Case details" });
    expect(details).toHaveTextContent("Advance₹7,000₹5,000 of it paid");
  });

  it("handles a case that is not in the diary", async () => {
    renderAt("/cases/unknown");
    expect(await screen.findByRole("heading", { name: "Case not found" })).toBeInTheDocument();
  });
});
