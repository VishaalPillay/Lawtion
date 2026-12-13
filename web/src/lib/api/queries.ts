import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { forgetLocalData } from "@/lib/offline/copy";
import { api, type HearingDraft, type InputLanguage, type Schemas } from "./client";
import { ok, withSession } from "./session";

const CAPABILITIES_KEY = "lawtion.capabilities";

/** The last capabilities seen on this phone, so a mic tap right after opening the app picks
 * the right engine before /api/capabilities answers (it is refreshed straight away). */
function keptCapabilities(): Schemas["Capabilities"] | undefined {
  try {
    const raw = localStorage.getItem(CAPABILITIES_KEY);
    return raw ? (JSON.parse(raw) as Schemas["Capabilities"]) : undefined;
  } catch {
    return undefined;
  }
}

export function useCapabilities() {
  return useQuery({
    queryKey: ["capabilities"],
    queryFn: async () => {
      const { data, response } = await api.GET("/api/capabilities");
      // A dead server or proxy can answer 5xx with an empty body: no `error`, no `data`.
      if (!response.ok || !data) throw new Error("Could not load capabilities");
      try {
        localStorage.setItem(CAPABILITIES_KEY, JSON.stringify(data));
      } catch {
        // Private mode or storage full: the kept copy is only a head start.
      }
      return data;
    },
    initialData: keptCapabilities,
    initialDataUpdatedAt: 0, // always refresh the kept copy
    staleTime: 5 * 60_000,
  });
}

export function useExtractDraft() {
  return useMutation({
    mutationFn: async ({
      transcript,
      caseId,
      language = "en",
    }: {
      transcript: string;
      caseId?: string;
      language?: "en" | "ta" | "hi";
    }) => {
      const today = new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD, device-local
      const { data, response } = await api.POST("/api/drafts/extract", {
        body: { transcript, today, input_language: language, case_id: caseId ?? null },
      });
      // Never hand the confirm card an empty draft: a 5xx with no body has no `error` either.
      if (!response.ok || !data)
        throw new Error("Could not reach LAWTION to understand the update");
      return data;
    },
  });
}

/**
 * The one mic: POST /api/understand works out which of four things the lawyer meant (new
 * case, hearing update, payment, question) and returns the card or answer for it. Never
 * writes. The tapped case is not sent as context: the server would take it for a hearing
 * without reading the words, and the confirm card asks when the two disagree.
 */
export function useUnderstand() {
  return useMutation({
    mutationFn: async ({
      transcript,
      language = "en",
      screen,
    }: {
      transcript: string;
      language?: InputLanguage;
      /** Words added on a card ("Add by voice"): the card's intent, not the router's. */
      screen?: "new_case" | "payment";
    }) => {
      const today = new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD, device-local
      const { data, response } = await api.POST("/api/understand", {
        body: {
          transcript,
          today,
          input_language: language,
          ...(screen ? { context: { screen } } : {}),
        },
      });
      if (!response.ok || !data) throw new Error("Could not reach LAWTION to understand that");
      return data;
    },
  });
}

/**
 * A spoken or typed correction on the confirm card: POST /api/drafts/correct. Stateless: the
 * server returns a corrected copy and the fields it changed, and nothing is saved.
 */
export function useCorrectDraft() {
  return useMutation({
    mutationFn: async ({ draft, utterance }: { draft: HearingDraft; utterance: string }) => {
      const today = new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD, device-local
      const { data, response } = await api.POST("/api/drafts/correct", {
        body: { draft, utterance, today },
      });
      if (!response.ok || !data) throw new Error("Could not reach LAWTION to make the change");
      return data;
    },
  });
}

/**
 * Confirm and save: POST /api/hearings, the only write in the core flow. On success the
 * diary reloads so Today, the case and Tasks show the new next date and tasks.
 */
export function useSaveHearing() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (entry: Schemas["ConfirmedHearing"]) =>
      ok(await withSession(() => api.POST("/api/hearings", { body: entry })), "save the entry"),
    onSuccess: () => client.invalidateQueries({ queryKey: ["diary"] }),
  });
}

/**
 * The client update for a saved hearing in one language, from the server's checked templates
 * (and Sarvam translation when a key is set). Never sent by us.
 */
export function useClientMessage(hearingId: string | null, language: Schemas["Language"]) {
  return useQuery({
    queryKey: ["client-message", hearingId, language],
    enabled: hearingId !== null,
    staleTime: Number.POSITIVE_INFINITY,
    retry: 1,
    queryFn: async () =>
      ok(
        await withSession(() =>
          api.POST("/api/hearings/{hearing_id}/message", {
            params: { path: { hearing_id: hearingId ?? "" } },
            body: { language },
          }),
        ),
        "draft the client update",
      ),
  });
}

/**
 * Record that the lawyer shared the update (they tapped Share; WhatsApp does the sending).
 * Case history then says "Update shared with client". Best effort: a failure changes nothing
 * the lawyer sees.
 */
export function useMarkShared(hearingId: string | null) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (message: Schemas["SharedRequest"]) =>
      ok(
        await withSession(() =>
          api.POST("/api/hearings/{hearing_id}/shared", {
            params: { path: { hearing_id: hearingId ?? "" } },
            body: message,
          }),
        ),
        "record the share",
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: ["diary"] }),
  });
}

/** The caller's workspace (demo or real, and whether AI is allowed). */
export function useWorkspace() {
  return useQuery({
    queryKey: ["workspace"],
    queryFn: async () => ok(await withSession(() => api.GET("/api/workspace")), "open settings"),
  });
}

export function useSetAiConsent() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (aiConsent: boolean) =>
      ok(
        await withSession(() => api.PATCH("/api/workspace", { body: { ai_consent: aiConsent } })),
        "change AI consent",
      ),
    onSuccess: (ws) => client.setQueryData(["workspace"], ws),
  });
}

/** Delete the whole workspace (DPDP). The next screen starts a fresh demo diary. */
export function useDeleteWorkspace() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { response } = await api.DELETE("/api/workspace");
      if (!response.ok && response.status !== 401) throw new Error("Could not delete your data");
      await forgetLocalData();
    },
    onSuccess: () => client.removeQueries(),
  });
}
