import { useEffect, useState } from "react";
import type { OutboxItem } from "./db";

/*
 * The outbox store (Dexie, about 30 KB) loads only when an update is kept or the outbox is
 * read, so it stays out of the first-load bundle (budget: 170 KB gzipped).
 */
const store = () => import("./db").then((m) => m.db);

/** Keep words the lawyer could not send. Returns the new item's id. */
export async function queueUpdate(input: {
  text: string;
  language: OutboxItem["language"];
  caseId?: string;
}): Promise<string> {
  const db = await store();
  const id = crypto.randomUUID();
  await db.outbox.add({
    id,
    createdAt: new Date().toISOString(),
    kind: "text",
    text: input.text,
    language: input.language,
    caseId: input.caseId,
    status: "pending",
  });
  return id;
}

export const getQueued = async (id: string) => (await store()).outbox.get(id);

/** Drop an update once it is saved to the diary, or the lawyer discarded it. */
export const removeQueued = async (id: string) => (await store()).outbox.delete(id);

/** Forget every waiting update (Settings → delete my data). */
export const clearQueued = async () => (await store()).outbox.clear();

/** The waiting updates, oldest first, kept current as they are added and removed. */
export function useOutbox(): OutboxItem[] {
  const [items, setItems] = useState<OutboxItem[]>([]);
  useEffect(() => {
    if (typeof indexedDB === "undefined") return;
    let stop = () => {};
    let gone = false;
    void Promise.all([import("dexie"), store()]).then(([{ liveQuery }, db]) => {
      if (gone) return;
      const sub = liveQuery(() => db.outbox.orderBy("createdAt").toArray()).subscribe({
        next: setItems,
        error: () => setItems([]),
      });
      stop = () => sub.unsubscribe();
    });
    return () => {
      gone = true;
      stop();
    };
  }, []);
  return items;
}
