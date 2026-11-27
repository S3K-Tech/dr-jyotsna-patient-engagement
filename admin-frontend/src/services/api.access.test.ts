import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "./api";

const memory = new Map<string, string>();
const storage = {
  getItem: (key: string) => memory.get(key) ?? null,
  setItem: (key: string, value: string) => {
    memory.set(key, value);
  },
  removeItem: (key: string) => {
    memory.delete(key);
  },
  clear: () => memory.clear(),
};

Object.assign(globalThis, {
  sessionStorage: storage,
  window: { dispatchEvent: () => true, location: { pathname: "/patients" } },
});

describe("forbidden responses", () => {
  afterEach(() => {
    memory.clear();
    vi.unstubAllGlobals();
  });

  it("keeps the signed-in session when the server returns 403", async () => {
    storage.setItem("token", "desk-token");
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ detail: "You do not have access to this." }), { status: 403 })),
    );
    await expect(api("/api/campaigns")).rejects.toBeInstanceOf(ApiError);
    expect(storage.getItem("token")).toBe("desk-token");
  });
});
