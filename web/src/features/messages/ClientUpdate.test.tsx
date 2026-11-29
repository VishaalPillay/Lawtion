import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render as rtlRender, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { toConfirmed, toReview } from "@/features/confirm/draft";
import { SAMPLE_DRAFT } from "@/features/confirm/sampleDraft";
import { ClientUpdate } from "./ClientUpdate";

// The saved hearing's message comes from POST /api/hearings/{id}/message.
const server = vi.hoisted(() => ({
  POST: vi.fn(async () => ({
    data: {
      language: "ta",
      body: "வணக்கம் from the server",
      gloss_en: "Hello from the server",
      flags: [],
      source: "template",
    },
    response: new Response(null, { status: 200 }),
  })),
}));
vi.mock("@/lib/api/client", () => ({ api: server }));

function render(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return rtlRender(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const entry = toConfirmed(toReview(SAMPLE_DRAFT));
const client = {
  name: "Ramesh Kumar",
  phone: "+919800000001",
  language: "ta" as const,
  caseNumber: "O.S. No. 412 of 2025",
};

describe("ClientUpdate", () => {
  it("drafts in the client's language, Tamil here, with an English reading", () => {
    render(<ClientUpdate entry={entry} client={client} onDone={() => {}} />);
    expect(screen.getByRole("heading", { name: "Tell Ramesh" })).toBeInTheDocument();
    expect(screen.getByText(/அடுத்த விசாரணை: திங்கள், 18 ஜனவரி, 2027/)).toBeInTheDocument();
    expect(screen.getByText(/Next hearing: Monday, 18 January 2027/)).toBeInTheDocument();
  });

  it("hands the exact text to WhatsApp for the lawyer to send, including edits", () => {
    render(<ClientUpdate entry={entry} client={client} onDone={() => {}} />);
    fireEvent.click(screen.getByRole("radio", { name: "English" }));
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("Edit the message"), {
      target: { value: "See you in court." },
    });
    const link = screen.getByRole("link", { name: /Share on WhatsApp/ });
    expect(link).toHaveAttribute("href", "https://wa.me/919800000001?text=See%20you%20in%20court.");
    expect(link).toHaveAttribute("target", "_blank");
    expect(screen.getByText(/Never sent automatically/)).toBeInTheDocument();
  });

  it("uses the server's checked template once the hearing is saved", async () => {
    render(<ClientUpdate entry={entry} hearingId="h-1" client={client} onDone={() => {}} />);
    expect(await screen.findByText("வணக்கம் from the server")).toBeInTheDocument();
    expect(screen.getByText("Hello from the server")).toBeInTheDocument();
    expect(screen.getByText(/Saved to the diary/)).toBeInTheDocument();
    expect(server.POST).toHaveBeenCalledWith("/api/hearings/{hearing_id}/message", {
      params: { path: { hearing_id: "h-1" } },
      body: { language: "ta" },
    });
  });

  it("still lets the lawyer share when no client is on file", () => {
    render(<ClientUpdate entry={entry} client={null} onDone={() => {}} />);
    expect(screen.getByRole("heading", { name: "Tell your client" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Share on WhatsApp/ }).getAttribute("href")).toMatch(
      /^https:\/\/wa\.me\/\?text=/,
    );
  });
});
