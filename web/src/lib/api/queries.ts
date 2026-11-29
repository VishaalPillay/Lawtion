import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "./client";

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
