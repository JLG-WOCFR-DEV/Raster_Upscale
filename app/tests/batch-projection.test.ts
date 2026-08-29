import { describe, expect, it } from "vitest";

import { batchProjection, formatMegapixels } from "../src/upscale/batchProjection";

describe("batch queue projection", () => {
  it("keeps byte totals exact and reports only known dimensions", () => {
    const projection = batchProjection(
      [
        {
          path: "a.png",
          fileName: "a.png",
          extension: "png",
          sizeBytes: 1_024,
          width: 100,
          height: 50,
        },
        { path: "b.png", fileName: "b.png", extension: "png", sizeBytes: 2_048 },
      ],
      4,
    );

    expect(projection).toEqual({
      sourceBytes: 3_072,
      dimensionsKnown: 1,
      targetPixels: 80_000,
      largestTargetPixels: 80_000,
      pixelMultiplier: 16,
    });
    expect(formatMegapixels(projection.targetPixels)).toBe("0.1 MP");
  });

  it("uses the largest sequential item for peak resource projection", () => {
    const projection = batchProjection(
      [
        {
          path: "small.png",
          fileName: "small.png",
          extension: "png",
          sizeBytes: 100,
          width: 100,
          height: 100,
        },
        {
          path: "large.png",
          fileName: "large.png",
          extension: "png",
          sizeBytes: 200,
          width: 300,
          height: 200,
        },
      ],
      2,
    );

    expect(projection.targetPixels).toBe(280_000);
    expect(projection.largestTargetPixels).toBe(240_000);
  });
});
