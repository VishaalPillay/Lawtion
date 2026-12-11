import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ListenOptions, SpeechEvents, Understanding } from "@/lib/audio/speech";
import { VoiceCapture } from "./VoiceCapture";

// A fake engine: the test plays the part of the microphone and recognizer.
let events: SpeechEvents | null = null;
let options: ListenOptions | undefined;
const stop = vi.fn();
const cancel = vi.fn();
vi.mock("@/lib/audio/speech", async (original) => ({
  ...(await original<typeof import("@/lib/audio/speech")>()),
  startListening: (_engine: string, _lang: string, e: SpeechEvents, o?: ListenOptions) => {
    events = e;
    options = o;
    return { stop, cancel };
  },
}));

function renderVoice(overrides: Partial<Parameters<typeof VoiceCapture>[0]> = {}) {
  const props = {
    engine: "browser" as const,
    understanding: null,
    problem: null,
    onClose: vi.fn(),
    onType: vi.fn(),
    onHeard: vi.fn(),
    ...overrides,
  };
  render(<VoiceCapture {...props} />);
  return props;
}

describe("VoiceCapture", () => {
  beforeEach(() => {
    events = null;
    stop.mockClear();
    cancel.mockClear();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  });

  it("listens on tap, shows the words as they come, and hands over the transcript", () => {
    const props = renderVoice();
    fireEvent.click(screen.getByRole("button", { name: "Start speaking" }));
    expect(screen.getByRole("heading", { name: "Listening" })).toBeInTheDocument();
    act(() => events?.onPartial("Ramesh versus Suresh adjourned"));
    // The newest word is drawn apart in ember, so read the whole of what was heard.
    expect(screen.getByLabelText("What you said")).toHaveTextContent(
      "Ramesh versus Suresh adjourned",
    );
    fireEvent.click(screen.getByRole("button", { name: "Stop and check" }));
    expect(stop).toHaveBeenCalledOnce();
    act(() => events?.onEnd({ transcript: "Ramesh versus Suresh adjourned", reason: "tap" }));
    expect(props.onHeard).toHaveBeenCalledWith("Ramesh versus Suresh adjourned", "mix", undefined);
  });

  it("asks the server to read the words, and hands its reading on with them", () => {
    const props = renderVoice({ engine: "stream" });
    fireEvent.click(screen.getByRole("button", { name: "Start speaking" }));
    expect(options).toEqual({ understand: true });
    const understanding = {} as Understanding;
    act(() => events?.onEnd({ transcript: "Murugan paid 2000", reason: "pause", understanding }));
    expect(props.onHeard).toHaveBeenCalledWith("Murugan paid 2000", "mix", understanding);
  });

  it("explains a blocked microphone in plain words and keeps typing available", () => {
    renderVoice();
    fireEvent.click(screen.getByRole("button", { name: "Start speaking" }));
    act(() => events?.onError("permission"));
    expect(screen.getByRole("alert")).toHaveTextContent(/can't use the microphone/);
    expect(screen.getByRole("button", { name: "Type instead" })).toBeEnabled();
  });

  it("switches to typing mid-sentence without losing the words", () => {
    const props = renderVoice();
    fireEvent.click(screen.getByRole("button", { name: "Start speaking" }));
    act(() => events?.onPartial("Lakshmi versus Karthik"));
    fireEvent.click(screen.getByRole("button", { name: "Type instead" }));
    expect(cancel).toHaveBeenCalledOnce();
    expect(props.onType).toHaveBeenCalledWith("Lakshmi versus Karthik");
  });

  it("shows what is being understood and blocks a second recording meanwhile", () => {
    renderVoice({ understanding: "Ramesh versus Suresh adjourned" });
    expect(screen.getByRole("heading", { name: "Understanding…" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start speaking" })).toBeDisabled();
  });
});
