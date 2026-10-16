import { describe, expect, it } from "vitest";

import { batchProgressOutcome } from "../src/upscale/batchProgress";
import { queueLaunchSummary } from "../src/upscale/batchQueueView";

describe("batch queue progress", () => {
  it("recognizes only durable item outcomes", () => {
    expect(batchProgressOutcome("item-000004: succeeded")).toEqual({
      itemId: "item-000004",
      status: "succeeded",
    });
    expect(batchProgressOutcome("[item-000004] Validating output")).toBeNull();
    expect(batchProgressOutcome("4 outcomes already durable")).toBeNull();
  });

  it("summarizes destination, count and effective format next to launch", () => {
    expect(
      queueLaunchSummary({
        destination: "/Users/me/Sorties",
        format: "png",
        imageCount: 3,
        scale: 2,
      }),
    ).toBe("3 images · 2× · PNG · Sorties");
    expect(
      queueLaunchSummary({
        destination: null,
        format: "tiff",
        imageCount: 0,
        scale: 4,
      }),
    ).toBe("Aucune image · 4× · TIFF · destination à choisir");
  });
});
