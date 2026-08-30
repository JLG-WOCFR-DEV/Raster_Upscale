import { describe, expect, it } from "vitest";

import {
  acceptsImageName,
  fileName,
  formatBytes,
  formatDuration,
  formatFrenchCount,
  formatProgressDuration,
  outputFileName,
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
    expect(formatFrenchCount(1, "image", "images")).toBe("1 image");
    expect(formatFrenchCount(5, "image", "images")).toBe("5 images");
    expect(fileName("/tmp/run/artifacts/output.png")).toBe("output.png");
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
