import { useEffect, useState } from "react";
import { useCapabilities } from "@/lib/api/queries";
import { type PushState, pushState, turnOff, turnOn } from "@/lib/pwa/push";

const NOTE: Record<PushState, string> = {
  unsupported: "This browser can't show notifications. Today still lists fees not paid yet.",
  "install-first":
    "On iPhone, add LAWTION to your Home Screen first, then turn this on in the app there.",
  blocked:
    "Notifications are blocked for LAWTION in this browser's settings. Allow them there, then come back.",
  off: "When a fee from that day's hearing is still unpaid. No client names on the lock screen.",
  on: "When a fee from that day's hearing is still unpaid. No client names on the lock screen.",
};

/** The 7 pm fee reminder on this phone: on only by the lawyer's tap (and the browser's ask). */
export function NotificationsSection({ onInstall }: { onInstall: () => void }) {
  const { data: caps } = useCapabilities();
  const configured = caps?.push?.configured ?? false;
  const [state, setState] = useState<PushState | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tested, setTested] = useState(false);

  useEffect(() => {
    void pushState().then(setState, () => setState("unsupported"));
  }, []);

  const on = state === "on";
  const toggle = async () => {
    setBusy(true);
    setError(null);
    try {
      const next = on ? await turnOff() : await turnOn();
      setTested(next === "on");
      setState(next);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong. Nothing was changed.");
    } finally {
      setBusy(false);
    }
  };

  const note = !caps
    ? "Checking…"
    : !configured
      ? "Not set up on this server (key not set). Today still lists fees not paid yet."
      : state
        ? NOTE[state]
        : "Checking…";
  const canSwitch = configured && (state === "on" || state === "off");

  return (
    <>
      <h2 className="mt-8 mb-2 text-[21px] leading-[1.2] font-display">Notifications</h2>
      <ul className="border-b border-line">
        <li className="flex min-h-14 items-center justify-between gap-4 border-t border-line py-3">
          <span>
            <span id="fee-push-label" className="block text-lg font-medium">
              Fee reminders at 7 pm
            </span>
            <span className="block text-[15px] leading-[1.45] font-medium text-ink-dim">
              {note}
            </span>
            {tested && on && (
              <span
                role="status"
                className="mt-1 block text-[15px] leading-[1.45] font-medium text-positive"
              >
                On. A test notification was sent to this phone.
              </span>
            )}
          </span>
          {canSwitch && (
            <button
              type="button"
              role="switch"
              aria-checked={on}
              aria-labelledby="fee-push-label"
              disabled={busy}
              onClick={() => void toggle()}
              className={`relative h-8 w-14 shrink-0 rounded-full transition-colors disabled:opacity-50 ${
                on ? "bg-ink" : "bg-line"
              }`}
            >
              <span
                aria-hidden="true"
                className={`absolute top-1 size-6 rounded-full bg-ground transition-[left] ${
                  on ? "left-7" : "left-1"
                }`}
              />
            </button>
          )}
        </li>
        {configured && state === "install-first" && (
          <li className="border-t border-line">
            <button
              type="button"
              onClick={onInstall}
              className="flex min-h-14 w-full items-center py-3 text-left text-lg font-medium"
            >
              How to add it to the Home Screen
            </button>
          </li>
        )}
      </ul>
      {error && (
        <p role="alert" className="mt-2 text-[15px] font-medium text-danger">
          {error}
        </p>
      )}
    </>
  );
}
