import Dexie, { type EntityTable } from "dexie";

/**
 * Offline outbox: hearing updates the lawyer spoke or typed with no signal. They wait on the
 * phone until there is a network, then the lawyer checks each one on the confirm card like
 * any other update: nothing reaches the diary without that confirmation. iOS has no
 * Background Sync, so the app looks at the outbox on open and on `online` everywhere.
 */
export interface OutboxItem {
  id: string;
  createdAt: string; // ISO
  kind: "audio" | "text";
  audio?: Blob; // 16 kHz mono WAV (not used yet: voice arrives here already as words)
  text?: string;
  language: "en" | "ta" | "hi";
  /** The case the lawyer tapped on Today before recording, if any. */
  caseId?: string;
  status: "pending" | "processing" | "failed";
  error?: string;
}

export const db = new Dexie("lawtion") as Dexie & {
  outbox: EntityTable<OutboxItem, "id">;
};

db.version(1).stores({
  outbox: "id, createdAt, status",
});
