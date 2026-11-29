import { api } from "./client";

/**
 * The demo session. Every data route needs the httpOnly `lawtion_session` cookie; the browser
 * sends it on its own, so all the app has to do is start a demo session the first time the
 * server says 401. Concurrent screens share one start, so only one workspace is created.
 */
let starting: Promise<void> | null = null;

export function startDemoSession(): Promise<void> {
  starting ??= api
    .POST("/api/session/demo")
    .then(({ response }) => {
      if (!response.ok) throw new Error("Could not start the demo diary");
    })
    .finally(() => {
      starting = null;
    });
  return starting;
}

/** Run an API call; on 401, start a demo session once and run it again. */
export async function withSession<T extends { response: Response }>(
  run: () => Promise<T>,
): Promise<T> {
  const first = await run();
  if (first.response.status !== 401) return first;
  await startDemoSession();
  return run();
}

/** The data of a successful call, or an error the screen can show. */
export function ok<D>(result: { data?: D; response: Response }, what: string): D {
  if (!result.response.ok || result.data === undefined) {
    throw new Error(`Could not ${what}. Check your connection and try again.`);
  }
  return result.data;
}
