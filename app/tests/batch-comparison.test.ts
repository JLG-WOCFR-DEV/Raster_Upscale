import { describe, expect, it } from "vitest";

import {
  batchItemCompareLabel,
  batchItemComparisonGeometry,
  batchItemEffectiveScale,
  batchItemRevealLabel,
  batchItemRetryLabel,
} from "../src/upscale/batchItemComparison";
import type { UpscaleBatchItem } from "../src/upscale/types";

function item(overrides: Partial<UpscaleBatchItem> = {}): UpscaleBatchItem {
  return {
    itemId: "item-000001",
    sourcePath: "/tmp/portrait.png",
    fileName: "portrait.png",
    sourceWidth: 100,
    sourceHeight: 200,
    targetWidth: 200,
    targetHeight: 400,
    status: "succeeded",
    outputPath: "/tmp/portrait-upscaled.png",
    outputSizeBytes: 12,
    outputWidth: 200,
    outputHeight: 400,
    outputFormat: "png",
    deliverySource: "inherit",
    conflictAction: "rename",
    deliveryVerificationStatus: "verified",
    error: null,
    attemptCount: 1,
    ...overrides,
  };
}

describe("batch comparison presentation", () => {
  it("announces a 4× item inside a 2× batch from its own dimensions", () => {
    const selected = item({
      targetWidth: 400,
      targetHeight: 800,
      outputWidth: 400,
      outputHeight: 800,
    });

    expect(batchItemEffectiveScale(selected)).toBe(4);
    expect(batchItemComparisonGeometry(selected)).toMatchObject({
      scale: 4,
      description: "Original 100 × 200 px · résultat 4× 400 × 800 px PNG enregistré localement",
    });
  });

  it("does not invent a product scale when the result geometry is unknown", () => {
    const selected = item({
      targetWidth: 0,
      targetHeight: 0,
      outputWidth: null,
      outputHeight: null,
    });

    expect(batchItemEffectiveScale(selected)).toBeNull();
    expect(batchItemComparisonGeometry(selected).description).toBe(
      "Original 100 × 200 px · résultat PNG enregistré localement",
    );
  });

  it("keeps a portrait source without swapping axes", () => {
    expect(batchItemComparisonGeometry(item()).description).toBe(
      "Original 100 × 200 px · résultat 2× 200 × 400 px PNG enregistré localement",
    );
  });

  it("does not round a non-uniform result to 2× or 4×", () => {
    const selected = item({
      targetWidth: 400,
      targetHeight: 600,
      outputWidth: 400,
      outputHeight: 600,
    });

    expect(batchItemEffectiveScale(selected)).toBeNull();
    expect(batchItemComparisonGeometry(selected).description).toBe(
      "Original 100 × 200 px · résultat 400 × 600 px PNG enregistré localement",
    );
  });

  it("names the delivered format when an item left the batch envelope", () => {
    expect(
      batchItemComparisonGeometry(
        item({
          outputFormat: "jpeg",
          deliverySource: "override",
        }),
      ).description,
    ).toBe("Original 100 × 200 px · résultat 2× 200 × 400 px JPEG enregistré localement");
  });

  it("names compare, reveal and retry actions with the file name", () => {
    expect(batchItemCompareLabel("portrait.png")).toBe("Comparer portrait.png");
    expect(batchItemRevealLabel("portrait.png")).toBe("Révéler portrait.png dans le Finder");
    expect(batchItemRetryLabel("portrait.png")).toBe("Réessayer portrait.png");
  });
});
