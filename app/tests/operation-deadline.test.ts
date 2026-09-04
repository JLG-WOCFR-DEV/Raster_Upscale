import { afterEach, describe, expect, it, vi } from "vitest";

import { withOperationDeadline } from "../src/operationDeadline";

afterEach(() => {
  vi.useRealTimers();
});

describe("operation deadline", () => {
  it("keeps a successful result and clears its timer", async () => {
    vi.useFakeTimers();
    const result = withOperationDeadline(Promise.resolve("ready"), 1_000, "too late");

    await expect(result).resolves.toBe("ready");
    expect(vi.getTimerCount()).toBe(0);
  });

  it("keeps the original operation error", async () => {
    vi.useFakeTimers();
    const result = withOperationDeadline(Promise.reject(new Error("broken")), 1_000, "too late");

    await expect(result).rejects.toThrow("broken");
    expect(vi.getTimerCount()).toBe(0);
  });

  it("stops waiting when the transport never settles", async () => {
    vi.useFakeTimers();
    const pending = new Promise<never>(() => undefined);
    const result = withOperationDeadline(pending, 30_000, "runtime sans réponse");
    const settled = result.catch((reason: unknown) => reason);

    await vi.advanceTimersByTimeAsync(30_000);
    await expect(settled).resolves.toMatchObject({ message: "runtime sans réponse" });
  });

  it("rejects an invalid deadline", () => {
    expect(() => withOperationDeadline(Promise.resolve(true), 0, "invalid")).toThrow(RangeError);
  });
});
