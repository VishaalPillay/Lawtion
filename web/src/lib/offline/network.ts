import { useEffect, useState } from "react";

/** Whether the phone says it has a network, kept current. */
export function useOnline(): boolean {
  const [online, setOnline] = useState(() => navigator.onLine);
  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);
  return online;
}

/**
 * True when a request failed for want of a network, not because the server said no: the
 * phone reports offline, or fetch itself threw (it throws a TypeError when it can't connect).
 */
export function isNetworkFailure(e: unknown, online = navigator.onLine): boolean {
  return !online || e instanceof TypeError;
}
