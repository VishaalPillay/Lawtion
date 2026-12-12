import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ListenOptions, SpeechEvents, Understanding } from "@/lib/audio/speech";
import { VoiceCapture } from "./VoiceCapture";

// A fake engine: the test plays the part of the microphone and recognizer.
let events: SpeechEvents | null = null;
let options: ListenOptions | undefined;
let heardIn: string | undefined;
const stop = vi.fn();
const cancel = vi.fn();
vi.mock("@/lib/audio/speech", async (original) => ({
  ...(await original<typeof import("@/lib/audio/speech")>()),
  startListening: (_engine: string, lang: string, e: SpeechEvents, o?: ListenOptions) => {
    events = e;
    heardIn = lang;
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
    localStorage.clear();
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
    expect(props.onHeard).toHaveBeenCalledWith(
      "Ramesh versus Suresh adjourned",
      "ta_en",
      undefined,
    );
  });

  it("waits for a tap unless it was opened to listen", () => {
    renderVoice();
    expect(events).toBeNull();
    expect(screen.getByRole("button", { name: "Start speaking" })).toBeInTheDocument();
  });

  it("starts listening as it opens from the tab bar's mic, no second tap", () => {
    renderVoice({ listenNow: true });
    expect(events).not.toBeNull();
    expect(screen.getByRole("heading", { name: "Listening" })).toBeInTheDocument();
  });

  it("offers all five languages, Hindi and Hinglish included", () => {
    renderVoice();
    fireEvent.click(screen.getByRole("button", { name: "Language: Tanglish" }));
    const picker = screen.getByRole("radiogroup", { name: "Language you are speaking" });
    expect(
      within(picker)
        .getAllByRole("radio")
        .map((r) => r.textContent),
    ).toEqual(["English", "தமிழ்Tamil", "Tanglish", "हिंदीHindi", "Hinglish"]);
    expect(within(picker).getByRole("radio", { name: "Tanglish" })).toBeChecked();
    fireEvent.click(within(picker).getByRole("radio", { name: "Hinglish" }));
    expect(screen.getByRole("button", { name: "Language: Hinglish" })).toBeInTheDocument();
    expect(localStorage.getItem("lawtion.speechLang.v1")).toBe("hi_en");
    fireEvent.click(screen.getByRole("button", { name: "Start speaking" }));
    expect(heardIn).toBe("hi_en");
  });

  it("remembers Tanglish picked before Hindi came in", () => {
    localStorage.setItem("lawtion.speechLang.v1", "mix");
    renderVoice();
    expect(screen.getByRole("button", { name: "Language: Tanglish" })).toBeInTheDocument();
  });

  it("starts again in the language picked while it listens", () => {
    const props = renderVoice({ listenNow: true });
    expect(heardIn).toBe("ta_en");
    fireEvent.click(screen.getByRole("button", { name: "Language: Tanglish" }));
    // Choosing stops the mic, so a pause can't send the words while the sheet is open.
    expect(cancel).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByRole("radio", { name: /தமிழ்/ }));
    expect(heardIn).toBe("ta");
    expect(screen.getByRole("heading", { name: "Listening" })).toBeInTheDocument();
    expect(screen.getByText(/Starting again in/)).toHaveTextContent("Starting again in தமிழ்.");
    act(() => events?.onEnd({ transcript: "vazhakku thalli vaikkapattathu", reason: "pause" }));
    expect(props.onHeard).toHaveBeenCalledWith("vazhakku thalli vaikkapattathu", "ta", undefined);
  });

  it("asks the server to read the words, and hands its reading on with them", () => {
    const props = renderVoice({ engine: "stream" });
    fireEvent.click(screen.getByRole("button", { name: "Start speaking" }));
    expect(options).toEqual({ understand: true });
    const understanding = {} as Understanding;
    act(() => events?.onEnd({ transcript: "Murugan paid 2000", reason: "pause", understanding }));
    expect(props.onHeard).toHaveBeenCalledWith("Murugan paid 2000", "ta_en", understanding);
  });

  it("says when the phone's own recognizer has taken over", () => {
    renderVoice({ engine: "stream" });
    fireEvent.click(screen.getByRole("button", { name: "Start speaking" }));
    expect(screen.getByText("Stops by itself when you pause.")).toBeInTheDocument();
    act(() => events?.onPhoneRecognizer?.(true));
    expect(screen.getByText(/Live transcription didn't connect/)).toBeInTheDocument();
    expect(screen.queryByText("Stops by itself when you pause.")).not.toBeInTheDocument();
  });

  it("says it is fetching the last words once told to stop", () => {
    renderVoice({ engine: "stream" });
    fireEvent.click(screen.getByRole("button", { name: "Start speaking" }));
    act(() => events?.onStopping?.());
    expect(screen.getByText("Getting your last words…")).toBeInTheDocument();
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
