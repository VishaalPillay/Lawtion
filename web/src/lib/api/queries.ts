import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type HearingDraft, type Schemas } from "./client";
import { ok, withSession } from "./session";

export function useCapabilities() {
  return useQuery({
    queryKey: ["capabilities"],
    queryFn: async () => {
      const { data, response } = await api.GET("/api/capabilities");
      // A dead server or proxy can answer 5xx with an empty body: no `error`, no `data`.
      if (!response.ok || !data) throw new Error("Could not load capabilities");
      return data;
    },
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
 * One spoken correction ("change the date to 15 January") applied to the draft under review:
 * POST /api/drafts/correct. Stateless: nothing is saved. With no session it uses the rule
 * grammar only; the LLM fallback needs a provider and the workspace's AI consent.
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
    },
    onSuccess: () => client.removeQueries(),
  });
}
