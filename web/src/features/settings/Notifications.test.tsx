import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationsSection } from "./Notifications";

const fake = vi.hoisted(() => ({
  caps: { push: { provider: "webpush", configured: true } } as unknown,
  state: "off" as string,
  turnOn: vi.fn(async () => "on"),
  turnOff: vi.fn(async () => "off"),
}));
vi.mock("@/lib/api/queries", () => ({ useCapabilities: () => ({ data: fake.caps }) }));
vi.mock("@/lib/pwa/push", () => ({
  pushState: async () => fake.state,
  turnOn: fake.turnOn,
  turnOff: fake.turnOff,
}));

beforeEach(() => {
  fake.caps = { push: { provider: "webpush", configured: true } };
  fake.state = "off";
  fake.turnOn.mockClear();
  fake.turnOff.mockClear();
});

describe("Fee reminders at 7 pm", () => {
  it("turns on only by the lawyer's tap, then says a test was sent", async () => {
    render(<NotificationsSection onInstall={() => {}} />);
    const sw = await screen.findByRole("switch", { name: "Fee reminders at 7 pm" });
    expect(sw).not.toBeChecked();
    expect(fake.turnOn).not.toHaveBeenCalled();
    fireEvent.click(sw);
    expect(
      await screen.findByText("On. A test notification was sent to this phone."),
    ).toBeInTheDocument();
    expect(fake.turnOn).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("switch", { name: "Fee reminders at 7 pm" })).toBeChecked();
  });

  it("turns off with the same switch", async () => {
    fake.state = "on";
    render(<NotificationsSection onInstall={() => {}} />);
    fireEvent.click(await screen.findByRole("switch", { name: "Fee reminders at 7 pm" }));
    await vi.waitFor(() => expect(fake.turnOff).toHaveBeenCalled());
    expect(await screen.findByRole("switch", { name: "Fee reminders at 7 pm" })).not.toBeChecked();
  });

  it("says key not set and offers no switch when the server has no keys", async () => {
    fake.caps = { push: { provider: "webpush", configured: false } };
    render(<NotificationsSection onInstall={() => {}} />);
    expect(await screen.findByText(/key not set/)).toBeInTheDocument();
    expect(screen.queryByRole("switch")).toBeNull();
  });

  it("on an iPhone browser tab, points to the Home Screen first", async () => {
    fake.state = "install-first";
    const onInstall = vi.fn();
    render(<NotificationsSection onInstall={onInstall} />);
    fireEvent.click(
      await screen.findByRole("button", { name: "How to add it to the Home Screen" }),
    );
    expect(onInstall).toHaveBeenCalled();
    expect(screen.queryByRole("switch")).toBeNull();
  });

  it("says plainly when the browser blocked it", async () => {
    fake.state = "blocked";
    render(<NotificationsSection onInstall={() => {}} />);
    expect(await screen.findByText(/blocked for LAWTION/)).toBeInTheDocument();
    expect(screen.queryByRole("switch")).toBeNull();
  });

  it("shows an error and changes nothing when turning on fails", async () => {
    fake.turnOn.mockRejectedValueOnce(new Error("Could not turn notifications on."));
    render(<NotificationsSection onInstall={() => {}} />);
    fireEvent.click(await screen.findByRole("switch", { name: "Fee reminders at 7 pm" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not turn notifications on.");
    expect(screen.getByRole("switch", { name: "Fee reminders at 7 pm" })).not.toBeChecked();
  });
});
