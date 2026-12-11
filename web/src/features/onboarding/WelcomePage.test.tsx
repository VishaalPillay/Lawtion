import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Welcome } from "./WelcomePage";

describe("Welcome", () => {
  beforeEach(() => {
    // jsdom has no WebGL: the glass must fall back to the plain wordmark, not crash.
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  });

  it("shows the wordmark when WebGL is unavailable", () => {
    render(<Welcome onFinish={() => {}} />);
    expect(screen.getByRole("heading", { level: 1, name: "lawtion" })).toBeInTheDocument();
  });

  it("lets the lawyer skip straight to the diary", () => {
    const onFinish = vi.fn();
    render(<Welcome onFinish={onFinish} />);
    fireEvent.click(screen.getByRole("button", { name: "Skip intro" }));
    expect(onFinish).toHaveBeenCalledOnce();
  });

  it("states the guardrails on the inside page", () => {
    render(<Welcome onFinish={() => {}} />);
    expect(screen.getByText(/Nothing is saved until you sign off/)).toBeInTheDocument();
    expect(screen.getByText("Monday, 18 January 2027")).toBeInTheDocument();
    expect(screen.getByText("YEAR?")).toBeInTheDocument();
    expect(screen.getByText("Demo cases are fictional.")).toBeInTheDocument();
  });

  it("opens the diary at once when motion is reduced (no door to swell)", () => {
    const onFinish = vi.fn();
    render(<Welcome onFinish={onFinish} />);
    fireEvent.click(screen.getByRole("button", { name: /Open the demo diary/ }));
    expect(onFinish).toHaveBeenCalledOnce();
    expect(document.getElementById("handoff")).toBeNull();
  });

  it("enters by swipe on the hero, with a tap fallback that never skips the story", () => {
    const onFinish = vi.fn();
    render(<Welcome onFinish={onFinish} />);
    // The hero offers no button into the app; the only way in from the hero is the portal.
    expect(screen.getAllByRole("button", { name: /Open the demo diary/ })).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: /Swipe up to step inside/ }));
    expect(onFinish).not.toHaveBeenCalled();
  });
});
