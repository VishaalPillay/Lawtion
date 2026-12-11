import { Share, SquarePlus, X } from "lucide-react";
import { useState } from "react";
import { Sheet } from "@/components/ui/Sheet";
import { type InstallState, useInstall } from "@/lib/pwa/install";

const DISMISSED_KEY = "lawtion.installDismissed.v1";

/** iPhone has no install prompt: the three taps, shown plainly. */
export function IosInstallSheet({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Sheet open={open} title="Add LAWTION to your home screen" onClose={onClose}>
      <ol className="flex flex-col gap-4 text-[17px] leading-[1.45]">
        <li className="flex items-start gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-ground">
            <Share aria-hidden="true" className="size-[18px]" />
          </span>
          <span>
            Tap <b>Share</b> in the browser bar (the square with an arrow).
          </span>
        </li>
        <li className="flex items-start gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-ground">
            <SquarePlus aria-hidden="true" className="size-[18px]" />
          </span>
          <span>
            Scroll down and tap <b>Add to Home Screen</b>.
          </span>
        </li>
        <li className="flex items-start gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-ground font-semibold">
            3
          </span>
          <span>
            Tap <b>Add</b>. LAWTION opens from your home screen like any app.
          </span>
        </li>
      </ol>
    </Sheet>
  );
}

/** What the install button says for each way this phone can install. */
export const INSTALL_LABEL: Record<InstallState, string> = {
  installed: "Installed on this phone",
  prompt: "Install the app",
  ios: "Add to Home Screen",
  unavailable: "Install from your browser's menu",
};

/**
 * Today's one-time card: put LAWTION on the home screen, so recording is one tap from it.
 * Shown only where the phone can install it, and gone for good once dismissed.
 */
export function InstallCard() {
  const { state, install } = useInstall();
  const [steps, setSteps] = useState(false);
  const [dismissed, setDismissed] = useState(() => {
    try {
      return localStorage.getItem(DISMISSED_KEY) === "1";
    } catch {
      return false;
    }
  });
  if (dismissed || (state !== "prompt" && state !== "ios")) return null;
  const dismiss = () => {
    setDismissed(true);
    try {
      localStorage.setItem(DISMISSED_KEY, "1");
    } catch {
      // fine: it comes back next time
    }
  };
  return (
    <section
      aria-label="Install LAWTION"
      className="mt-4 flex items-center gap-3 rounded-[24px] border border-pill-line bg-raised py-3 pr-2 pl-5"
    >
      <div className="min-w-0 flex-1">
        <p className="text-[16px] font-semibold">Put LAWTION on your home screen</p>
        <p className="text-[14px] leading-[1.4] font-medium text-ink-dim">
          It opens like an app, one tap from recording.
        </p>
      </div>
      <button
        type="button"
        onClick={() => (state === "prompt" ? void install() : setSteps(true))}
        className="min-h-11 shrink-0 rounded-full bg-ink px-4 text-[15px] font-semibold text-on-accent"
      >
        {state === "prompt" ? "Install" : "How"}
      </button>
      <button
        type="button"
        onClick={dismiss}
        aria-label="Not now"
        className="flex size-11 shrink-0 items-center justify-center rounded-full text-ink-dim"
      >
        <X aria-hidden="true" className="size-5" />
      </button>
      <IosInstallSheet open={steps} onClose={() => setSteps(false)} />
    </section>
  );
}
