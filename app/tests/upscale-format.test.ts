import { describe, expect, it } from "vitest";

import {
  acceptsImageName,
  collidingPreviewNames,
  fileName,
  formatBytes,
  formatDuration,
  formatFrenchCount,
  formatProgressDuration,
  outputFileName,
  previewBatchDeliveryName,
  progressPercentage,
  progressPhase,
  scaledDimensions,
} from "../src/upscale/format";

describe("upscale presentation helpers", () => {
  it("recognizes supported image names case-insensitively", () => {
    expect(acceptsImageName("Portrait.JPEG")).toBe(true);
    expect(acceptsImageName("notes.txt")).toBe(false);
  });

  it("formats local file facts compactly", () => {
    expect(formatBytes(1_572_864)).toBe("1.5 Mo");
    expect(formatBytes(2 * 1_024 ** 3)).toBe("2.0 Go");
    expect(formatDuration(1_240)).toBe("1.2 s");
    expect(formatDuration(148_630)).toBe("149 s");
    expect(formatFrenchCount(1, "image", "images")).toBe("1 image");
    expect(formatFrenchCount(5, "image", "images")).toBe("5 images");
    expect(fileName("/tmp/run/artifacts/output.png")).toBe("output.png");
  });

  it("does not present an absent recorded duration as a zero-second measurement", () => {
    for (const duration of [0, -1, Number.NaN, Number.POSITIVE_INFINITY]) {
      expect(formatDuration(duration)).toBe("non enregistrée");
    }
  });

  it("derives a predictable delivery name and geometry", () => {
    expect(outputFileName("portrait.final.png", 4, "jpeg")).toBe("portrait.final-upscaled-4x.jpg");
    expect(outputFileName("scan", 2, "tiff")).toBe("scan-upscaled-2x.tif");
    expect(scaledDimensions({ width: 160, height: 120 }, 4)).toEqual({
      width: 640,
      height: 480,
      megapixels: 0.3072,
    });
  });

  it("previews the delivered name from the batch scale and the effective format", () => {
    expect(previewBatchDeliveryName("café.png", 2, "jpeg")).toBe("café-upscaled-2x.jpg");
    expect(previewBatchDeliveryName("photo.png", 2, "jpeg")).not.toContain("4x");
    expect(previewBatchDeliveryName("photo.png", 2, "png")).toBe("photo-upscaled-2x.png");
  });

  it("detects flattened delivery-name collisions without renaming historical files", () => {
    const images = [
      { path: "/tmp/photo.png", fileName: "photo.png" },
      { path: "/tmp/nested/photo.jpg", fileName: "photo.jpg" },
    ];
    expect(collidingPreviewNames(images, 2, "png", new Map())).toEqual(
      new Set(["/tmp/photo.png", "/tmp/nested/photo.jpg"]),
    );
    expect(
      collidingPreviewNames(images, 2, "png", new Map([["/tmp/nested/photo.jpg", "jpeg"]])),
    ).toEqual(new Set());
  });

  it("presents structured progress without inventing an ETA", () => {
    expect(progressPhase("inference")).toEqual({
      label: "Agrandissement",
      detail: "Création des nouveaux pixels avec le moteur sélectionné.",
    });
    expect(progressPercentage(1, 4)).toBe(25);
    expect(progressPercentage(0, null)).toBeNull();
    expect(formatProgressDuration(76)).toBe("1 min 16 s");
  });
});
