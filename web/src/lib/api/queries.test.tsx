import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { useExtractDraft } from "./queries";

// A dead server or dev proxy answers 502 with an empty body: openapi-fetch then gives
// neither `data` nor `error`.
vi.mock("./client", () => ({
  api: {
    POST: vi.fn(async () => ({
      data: undefined,
      error: undefined,
      response: new Response(null, { status: 502 }),
    })),
  },
}));

function wrapper({ children }: { children: ReactNode }) {
  return <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>;
}

describe("useExtractDraft", () => {
  it("fails loudly instead of handing the confirm card an empty draft", async () => {
    const { result } = renderHook(() => useExtractDraft(), { wrapper });
    await act(async () => {
      await expect(
        result.current.mutateAsync({ transcript: "Ramesh versus Suresh" }),
      ).rejects.toThrow(/Could not reach LAWTION/);
    });
  });
});
