import { describe, expect, it, vi } from "vitest";

const server = vi.hoisted(() => ({
  POST: vi.fn(async () => ({ data: {}, response: new Response(null, { status: 200 }) })),
}));
vi.mock("./client", () => ({ api: server }));

import { withSession } from "./session";

const answer = (status: number) => ({
  data: status === 200 ? [] : undefined,
  response: new Response(null, { status }),
});

describe("withSession", () => {
  it("starts one demo session on 401 and retries the call", async () => {
    const call = vi.fn().mockResolvedValueOnce(answer(401)).mockResolvedValueOnce(answer(200));
    const result = await withSession(call);
    expect(result.response.status).toBe(200);
    expect(call).toHaveBeenCalledTimes(2);
    expect(server.POST).toHaveBeenCalledWith("/api/session/demo");
  });

  it("shares one session start between screens loading at once", async () => {
    server.POST.mockClear();
    const a = vi.fn().mockResolvedValueOnce(answer(401)).mockResolvedValueOnce(answer(200));
    const b = vi.fn().mockResolvedValueOnce(answer(401)).mockResolvedValueOnce(answer(200));
    await Promise.all([withSession(a), withSession(b)]);
    expect(server.POST).toHaveBeenCalledTimes(1);
  });

  it("leaves other answers alone", async () => {
    server.POST.mockClear();
    const call = vi.fn().mockResolvedValue(answer(200));
    await withSession(call);
    expect(call).toHaveBeenCalledTimes(1);
    expect(server.POST).not.toHaveBeenCalled();
  });
});
