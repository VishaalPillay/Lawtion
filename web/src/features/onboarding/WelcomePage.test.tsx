import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Welcome } from "./WelcomePage";

/** A finger pressed at one height and let go at another. (jsdom has no PointerEvent fields.) */
function swipe(from: number, to: number) {
  const el = screen.getByRole("main");
  const at = (type: string, clientY: number) => {
    const e = new MouseEvent(type, { bubbles: true, clientY, button: 0 });
    Object.defineProperty(e, "isPrimary", { value: true });
    fireEvent(el, e);
  };
  at("pointerdown", from);
  at("pointermove", to);
  at("pointerup", to);
}

describe("Welcome", () => {
  beforeEach(() => {
    // jsdom has no WebGL: the glass must fall back to the plain wordmark, not crash.
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  });

  it("shows the wordmark when WebGL is unavailable", () => {
    render(<Welcome onEnter={() => {}} />);
    expect(screen.getByRole("heading", { level: 1, name: "lawtion" })).toBeInTheDocument();
  });

  it("goes straight to Today on a tap: one way in, nothing in between", () => {
    const onEnter = vi.fn();
    render(<Welcome onEnter={onEnter} />);
    expect(screen.getAllByRole("button")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: /Swipe up to step inside/ }));
    expect(onEnter).toHaveBeenCalledOnce();
  });

  it("goes in once on a swipe up, even when a tap follows it", () => {
    const onEnter = vi.fn();
    render(<Welcome onEnter={onEnter} />);
    swipe(700, 400);
    fireEvent.click(screen.getByRole("button"));
    expect(onEnter).toHaveBeenCalledOnce();
  });

  it("stays for a swipe down or a finger that barely moves", () => {
    const onEnter = vi.fn();
    render(<Welcome onEnter={onEnter} />);
    swipe(400, 700);
    swipe(400, 390);
    expect(onEnter).not.toHaveBeenCalled();
  });

  it("goes in on a scroll down, for a laptop", () => {
    const onEnter = vi.fn();
    render(<Welcome onEnter={onEnter} />);
    fireEvent.wheel(screen.getByRole("main"), { deltaY: 40 });
    expect(onEnter).toHaveBeenCalledOnce();
  });
});
