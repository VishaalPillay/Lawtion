import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Sheet } from "./Sheet";

function show() {
  const onClose = vi.fn();
  render(
    <Sheet open title="A new file" onClose={onClose}>
      <label>
        Petitioner <input />
      </label>
    </Sheet>,
  );
  const dialog = screen.getByRole("dialog", { name: "A new file" });
  return { onClose, dialog, field: screen.getByLabelText("Petitioner") };
}

const swipe = (el: Element, from: [number, number], to: [number, number]) => {
  const at = ([clientX, clientY]: [number, number]) => ({ touches: [{ clientX, clientY }] });
  fireEvent.touchStart(el, at(from));
  fireEvent.touchMove(el, at([(from[0] + to[0]) / 2, (from[1] + to[1]) / 2]));
  fireEvent.touchMove(el, at(to));
  fireEvent.touchEnd(el, { touches: [] });
};

describe("Closing a sheet without saving", () => {
  it("closes on a tap in the dark above it", () => {
    const { onClose, dialog } = show();
    fireEvent.pointerDown(dialog);
    fireEvent.click(dialog);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("stays open for a tap inside, or a drag out of a field", () => {
    const { onClose, dialog, field } = show();
    fireEvent.pointerDown(field);
    fireEvent.click(field);
    fireEvent.pointerDown(field);
    fireEvent.click(dialog);
    expect(onClose).not.toHaveBeenCalled();
  });

  it("closes on a swipe down, even one that starts on a field", () => {
    const { onClose, field } = show();
    swipe(field, [100, 200], [110, 400]);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("stays open for a swipe up or sideways, and a tap that slips", () => {
    const { onClose, field } = show();
    swipe(field, [100, 400], [100, 100]);
    swipe(field, [100, 400], [300, 450]);
    swipe(field, [100, 400], [102, 404]);
    expect(onClose).not.toHaveBeenCalled();
  });

  it("scrolls, not closes, while what is in it is scrolled", () => {
    const { onClose, field } = show();
    const panel = field.closest("[data-lenis-prevent]") as HTMLElement;
    panel.scrollTop = 80;
    swipe(field, [100, 200], [100, 420]);
    expect(onClose).not.toHaveBeenCalled();
  });

  it("stays open when the last close is only heard after it is opened again", () => {
    const { onClose, dialog } = show();
    expect(dialog).toHaveAttribute("open");
    fireEvent(dialog, new Event("close"));
    expect(onClose).not.toHaveBeenCalled();
  });

  it("closes from its handle, for a keyboard or a screen reader", () => {
    const { onClose } = show();
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
