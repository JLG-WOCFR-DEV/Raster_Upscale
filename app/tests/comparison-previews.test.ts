import { describe, expect, it } from "vitest";

import {
  applyComparisonPreviews,
  comparisonPreviewNotice,
  type ComparisonPreview,
} from "../src/upscale/comparisonPreviews";
import type { UpscaleVariant } from "../src/upscale/types";

function variant(outputPath: string): UpscaleVariant {
  return {
    previewUrl: `asset://original/${outputPath}`,
    result: { outputPath } as UpscaleVariant["result"],
  };
}

function preview(sourcePath: string, previewPath: string, optimized = true): ComparisonPreview {
  return {
    cacheHit: false,
    optimized,
    previewHeight: optimized ? 2_304 : 2_400,
    previewPath,
    previewWidth: optimized ? 3_072 : 3_200,
    sourceHeight: 2_400,
    sourcePath,
    sourceWidth: 3_200,
  };
}

describe("bounded comparison previews", () => {
  it("matches cache responses by canonical source path while preserving variant order", () => {
    const variants = [variant("/outputs/a.png"), variant("/outputs/b.png")];
    const prepared = applyComparisonPreviews(
      variants,
      [preview("/outputs/b.png", "/cache/b.png"), preview("/outputs/a.png", "/cache/a.png")],
      (path) => `asset://cache/${path}`,
    );

    expect(prepared.map(({ previewPath }) => previewPath)).toEqual([
      "/cache/a.png",
      "/cache/b.png",
    ]);
    expect(prepared.map(({ previewUrl }) => previewUrl)).toEqual([
      "asset://cache//cache/a.png",
      "asset://cache//cache/b.png",
    ]);
  });

  it("fails closed when the backend omits or substitutes a requested source", () => {
    const variants = [variant("/outputs/a.png"), variant("/outputs/b.png")];

    expect(() =>
      applyComparisonPreviews(
        variants,
        [preview("/outputs/a.png", "/cache/a.png"), preview("/outputs/c.png", "/cache/c.png")],
        String,
      ),
    ).toThrow(/ne correspondent pas/);
  });

  it("announces the bounded screen preview without presenting it as evidence", () => {
    expect(
      comparisonPreviewNotice([
        preview("/outputs/a.png", "/cache/a.png"),
        preview("/outputs/b.png", "/outputs/b.png", false),
      ]),
    ).toBe("Aperçus optimisés · 3 072 px max · originaux et preuves inchangés");
    expect(
      comparisonPreviewNotice([
        preview("/outputs/a.png", "/outputs/a.png", false),
        preview("/outputs/b.png", "/outputs/b.png", false),
      ]),
    ).toBeNull();
    expect(
      comparisonPreviewNotice([preview("/outputs/a.png", "/outputs/a.png", false)], true),
    ).toBe("Aperçu écran 8 bits · le master reste 16 bits");
  });
});
