import { describe, expect, it } from "vitest";

import { upscaleResourceProjection } from "../src/upscale/resourceProjection";

describe("macOS upscale resource projection", () => {
  it("reports a geometric floor without claiming engine peak memory", () => {
    const projection = upscaleResourceProjection(100_000_000, 8 * 1024 ** 3);

    expect(projection).toMatchObject({
      targetPixels: 100_000_000,
      pixelWorkingSetBytes: 1_200_000_000,
      pressure: "elevated",
    });
    expect(projection?.memoryShare).toBeCloseTo(0.1397, 3);
  });

  it("keeps pressure unknown when macOS memory capacity is unavailable", () => {
    expect(upscaleResourceProjection(20_000_000, null)).toMatchObject({
      pixelWorkingSetBytes: 240_000_000,
      memoryShare: null,
      pressure: "unknown",
    });
  });

  it("omits the projection until image dimensions are known", () => {
    expect(upscaleResourceProjection(0, 16 * 1024 ** 3)).toBeNull();
  });

  it("uses eight bytes per pixel for native16 working-set floors", () => {
    expect(upscaleResourceProjection(1_000_000, 8 * 1024 ** 3, 16)).toMatchObject({
      pixelWorkingSetBytes: 24_000_000,
    });
  });
});
