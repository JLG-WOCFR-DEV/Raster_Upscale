import { describe, expect, it } from "vitest";

import { batchProgressOutcome } from "../src/upscale/batchProgress";

describe("batch queue progress", () => {
  it("recognizes only durable item outcomes", () => {
    expect(batchProgressOutcome("item-000004: succeeded")).toEqual({
      itemId: "item-000004",
      status: "succeeded",
    });
    expect(batchProgressOutcome("[item-000004] Validating output")).toBeNull();
    expect(batchProgressOutcome("4 outcomes already durable")).toBeNull();
  });
});
