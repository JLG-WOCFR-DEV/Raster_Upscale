import { describe, expect, it } from "vitest";

import {
  applyMasterCrops,
  boundedMasterCropEdge,
  masterCropCaption,
  masterCropNotice,
  MAX_MASTER_CROP_EDGE,
  needsMasterCrop,
  visibleMasterCropRequest,
  type MasterCrop,
} from "../src/upscale/masterCrop";
import type { UpscaleVariant } from "../src/upscale/types";

function variant(outputPath: string, extra: Partial<UpscaleVariant> = {}): UpscaleVariant {
  return {
    previewUrl: `asset://original/${outputPath}`,
    previewOptimized: true,
    previewWidth: 3_072,
    previewHeight: 2_304,
    previewSourceWidth: 8_000,
    previewSourceHeight: 6_000,
    result: {
      outputPath,
      outputWidth: 8_000,
      outputHeight: 6_000,
    } as UpscaleVariant["result"],
    ...extra,
  };
}

function crop(sourcePath: string, extra: Partial<MasterCrop> = {}): MasterCrop {
  return {
    cacheHit: false,
    cropHeight: 1_024,
    cropPath: `/cache/${sourcePath}`,
    cropWidth: 1_024,
    cropX: 3_488,
    cropY: 2_488,
    masterBitDepth: 16,
    masterColorSpace: "RGB",
    masterHasAlpha: false,
    masterHeight: 6_000,
    masterWidth: 8_000,
    previewBitDepth: 8,
    previewColorSpace: "RGB",
    previewHasAlpha: false,
    sourcePath,
    ...extra,
  };
}

describe("master crop 1:1", () => {
  it("caps the visible 3072 preview window to a 1024 master extract around the same center", () => {
    const request = visibleMasterCropRequest({
      previewWidth: 3_072,
      previewHeight: 2_304,
      sourceWidth: 8_000,
      sourceHeight: 6_000,
      zoomPercent: 100,
      viewport: {
        clientWidth: 900,
        clientHeight: 700,
        scrollWidth: 3_072,
        scrollHeight: 2_304,
        scrollLeft: 1_086,
        scrollTop: 802,
      },
    });
    expect(request.width).toBe(MAX_MASTER_CROP_EDGE);
    expect(request.height).toBe(MAX_MASTER_CROP_EDGE);
    expect(request.centerX).toBeCloseTo((1_086 + 450) / 3_072, 5);
    expect(request.centerY).toBeCloseTo((802 + 350) / 2_304, 5);
    expect(boundedMasterCropEdge(2_344, 8_000)).toBe(1_024);
  });

  it("prefers a named ROI center so a known lash or glyph stays in the extract", () => {
    const request = visibleMasterCropRequest({
      centerX: 0.42,
      centerY: 0.31,
      previewWidth: 3_072,
      previewHeight: 2_304,
      sourceWidth: 8_000,
      sourceHeight: 6_000,
      zoomPercent: 100,
      viewport: {
        clientWidth: 900,
        clientHeight: 700,
        scrollWidth: 3_072,
        scrollHeight: 2_304,
        scrollLeft: 0,
        scrollTop: 0,
      },
    });
    expect(request.centerX).toBe(0.42);
    expect(request.centerY).toBe(0.31);
    expect(needsMasterCrop(variant("/outputs/a.png"))).toBe(true);
    expect(
      needsMasterCrop(
        variant("/outputs/a.png", {
          previewOptimized: true,
          previewWidth: 320,
          previewHeight: 240,
          previewSourceWidth: 320,
          previewSourceHeight: 240,
        }),
      ),
    ).toBe(false);
  });

  it("replaces the 3072 copy with hashed crop geometry and names the screen preview", () => {
    const prepared = applyMasterCrops(
      [variant("/outputs/a.png"), variant("/outputs/b.png")],
      [
        crop("/outputs/b.png", { cropPath: "/cache/b.png" }),
        crop("/outputs/a.png", { cropPath: "/cache/a.png" }),
      ],
      (path) => `asset://crop/${path}`,
    );
    expect(prepared.map(({ previewPath }) => previewPath)).toEqual([
      "/cache/a.png",
      "/cache/b.png",
    ]);
    expect(prepared[0]?.previewMasterCrop).toBe(true);
    expect(prepared[0]?.previewOptimized).toBe(false);
    expect(prepared[0]?.previewWidth).toBe(1_024);
    expect(masterCropCaption(prepared[0]!)).toBe("crop master 3488, 2488 · 1024 × 1024 px");
    expect(masterCropNotice([crop("/outputs/a.png")])).toBe(
      "Crop master 1:1 · 1024 × 1024 px extraits à 3488, 2488 · aperçu écran 8 bits RGB · le fichier reste 16 bits RGB · originaux et preuves inchangés",
    );
  });

  it("fails closed when a crop is missing or duplicated, and never invents a score", () => {
    expect(() =>
      applyMasterCrops(
        [variant("/outputs/a.png"), variant("/outputs/b.png")],
        [crop("/outputs/a.png"), crop("/outputs/c.png")],
        String,
      ),
    ).toThrow(/ne correspondent pas/);
    expect(masterCropNotice([crop("/outputs/a.png")])).not.toMatch(/psnr|lpips|score/i);
  });
});
