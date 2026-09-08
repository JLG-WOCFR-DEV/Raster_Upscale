import { describe, expect, it } from "vitest";

import {
  batchProjection,
  formatMegapixels,
  formatPixelCharge,
} from "../src/upscale/batchProjection";
import type { PreparedImage } from "../src/upscale/types";

function image(path: string, sizeBytes: number, width?: number, height?: number): PreparedImage {
  return {
    path,
    fileName: path.split("/").pop() ?? path,
    extension: "png",
    sizeBytes,
    width,
    height,
  };
}

describe("batch queue projection", () => {
  it("keeps byte totals exact and reports only known dimensions", () => {
    const projection = batchProjection([image("a.png", 1_024, 100, 50), image("b.png", 2_048)], 4);

    expect(projection).toEqual({
      sourceBytes: 3_072,
      dimensionsKnown: 1,
      targetPixels: 80_000,
      largestTargetPixels: 80_000,
      pixelMultiplier: 16,
      scaleMix: "4",
    });
    expect(formatMegapixels(projection.targetPixels)).toBe("0.1 MP");
  });

  it("uses the largest sequential item for peak resource projection", () => {
    const projection = batchProjection(
      [image("small.png", 100, 100, 100), image("large.png", 200, 300, 200)],
      2,
    );

    expect(projection.targetPixels).toBe(280_000);
    expect(projection.largestTargetPixels).toBe(240_000);
    expect(projection.scaleMix).toBe("2");
    expect(formatPixelCharge(projection)).toBe("×4");
  });

  it("counts a 1 MP source at 4× as 16 MP even when the batch factor is 2", () => {
    const projection = batchProjection(
      [image("/tmp/chart.png", 100, 1000, 1000)],
      2,
      new Set(["/tmp/chart.png"]),
    );

    expect(projection.targetPixels).toBe(16_000_000);
    expect(projection.largestTargetPixels).toBe(16_000_000);
    expect(projection.scaleMix).toBe("4");
    expect(formatPixelCharge(projection)).toBe("×16");
  });

  it("totals mixed 2×/4× items and peaks on the largest output, not the largest source", () => {
    const projection = batchProjection(
      [image("/tmp/wide.png", 1, 1000, 1000), image("/tmp/tall.png", 1, 600, 600)],
      2,
      new Set(["/tmp/tall.png"]),
    );

    expect(projection.targetPixels).toBe(4_000_000 + 5_760_000);
    expect(projection.largestTargetPixels).toBe(5_760_000);
    expect(projection.scaleMix).toBe("mixte");
    expect(projection.pixelMultiplier).toBeNull();
    expect(formatPixelCharge(projection)).toBe("mixte · 2× et 4×");
  });

  it("ignores unknown dimensions in pixel totals but still reports the mixed scales", () => {
    const projection = batchProjection(
      [image("/tmp/known.png", 10, 100, 100), image("/tmp/unknown.png", 20)],
      2,
      new Set(["/tmp/unknown.png"]),
    );

    expect(projection.dimensionsKnown).toBe(1);
    expect(projection.targetPixels).toBe(40_000);
    expect(projection.scaleMix).toBe("mixte");
  });

  it("returns to inherited batch scale when an overlay is removed", () => {
    const images = [image("/tmp/a.png", 1, 1000, 1000)];
    const withOverlay = batchProjection(images, 2, new Set(["/tmp/a.png"]));
    const inherited = batchProjection(images, 2, new Set());

    expect(withOverlay.targetPixels).toBe(16_000_000);
    expect(inherited.targetPixels).toBe(4_000_000);
    expect(inherited.scaleMix).toBe("2");
  });
});
