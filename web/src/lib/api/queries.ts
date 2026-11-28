import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "./client";

export function useCapabilities() {
  return useQuery({
    queryKey: ["capabilities"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/capabilities");
      if (error) throw new Error("Could not load capabilities");
      return data;
    },
    staleTime: 5 * 60_000,
  });
}

export function useExtractDraft() {
  return useMutation({
    mutationFn: async (transcript: string) => {
      const today = new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD, device-local
      const { data, error } = await api.POST("/api/drafts/extract", {
        body: { transcript, today, input_language: "en" },
      });
      if (error) throw new Error("Could not understand the update");
      return data;
    },
  });
}
