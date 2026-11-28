import Dexie, { type EntityTable } from "dexie";

/**
 * Offline outbox: updates captured with no network, processed on reconnect / app open
 * (iOS has no Background Sync, so we sync on open everywhere).
 * TODO(workstream A): enqueue from capture, drain on `online` + app start.
 */
export interface OutboxItem {
  id: string;
  createdAt: string; // ISO
  kind: "audio" | "text";
  audio?: Blob; // 16 kHz mono WAV
  text?: string;
  language: "en" | "ta" | "hi";
  status: "pending" | "processing" | "failed";
  error?: string;
}

export const db = new Dexie("lawtion") as Dexie & {
  outbox: EntityTable<OutboxItem, "id">;
};

db.version(1).stores({
  outbox: "id, createdAt, status",
});
