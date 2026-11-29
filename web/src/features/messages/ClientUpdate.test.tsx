import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { toConfirmed, toReview } from "@/features/confirm/draft";
import { SAMPLE_DRAFT } from "@/features/confirm/sampleDraft";
import { ClientUpdate } from "./ClientUpdate";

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

  it("still lets the lawyer share when no client is on file", () => {
    render(<ClientUpdate entry={entry} client={null} onDone={() => {}} />);
    expect(screen.getByRole("heading", { name: "Tell your client" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Share on WhatsApp/ }).getAttribute("href")).toMatch(
      /^https:\/\/wa\.me\/\?text=/,
    );
  });
});
