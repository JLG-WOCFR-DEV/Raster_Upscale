import { describe, expect, it } from "vitest";

import {
  batchDraftPreflight,
  blockingPreflightReason,
  sourceHasAlpha,
} from "../src/upscale/batchDraftPreflight";
import type { PreparedImage } from "../src/upscale/types";

function image(
  overrides: Partial<PreparedImage> & Pick<PreparedImage, "path" | "fileName">,
): PreparedImage {
  return {
    extension: "png",
    sizeBytes: 1,
    ...overrides,
  };
}

describe("batch draft preflight", () => {
  it("blocks JPEG on an alpha source without dropping the valid sibling", () => {
    const images = [
      image({ path: "/tmp/opaque.png", fileName: "opaque.png", mode: "RGB" }),
      image({ path: "/tmp/glass.png", fileName: "glass.png", mode: "RGBA" }),
    ];
    const issues = batchDraftPreflight({
      images,
      batchScale: 2,
      batchFormat: "png",
      formatOverlays: new Map([["/tmp/glass.png", "jpeg"]]),
    });
    expect(sourceHasAlpha(images[1])).toBe(true);
    expect(issues).toEqual([
      expect.objectContaining({
        path: "/tmp/glass.png",
        code: "alpha-jpeg",
        severity: "blocking",
      }),
    ]);
    expect(images.map((entry) => entry.fileName)).toEqual(["opaque.png", "glass.png"]);
    expect(blockingPreflightReason(issues)).toContain("JPEG refuse une source avec canal alpha");
  });

  it("blocks a batch JPEG envelope that would hit an alpha source at launch", () => {
    const issues = batchDraftPreflight({
      images: [image({ path: "/tmp/glass.png", fileName: "glass.png", mode: "RGBA" })],
      batchScale: 2,
      batchFormat: "jpeg",
      formatOverlays: new Map(),
    });
    expect(issues[0]?.code).toBe("alpha-jpeg");
  });

  it("warns when a paletted PNG might carry transparency toward JPEG", () => {
    const issues = batchDraftPreflight({
      images: [image({ path: "/tmp/indexed.png", fileName: "indexed.png", mode: "P" })],
      batchScale: 2,
      batchFormat: "jpeg",
      formatOverlays: new Map(),
    });
    expect(issues[0]).toMatchObject({ code: "palette-jpeg", severity: "warning" });
    expect(blockingPreflightReason(issues)).toBeNull();
  });

  it("collects several blocking issues without inventing a silent rename", () => {
    const images = [
      image({ path: "/tmp/photo.png", fileName: "photo.png", mode: "RGB" }),
      image({ path: "/tmp/nested/photo.jpg", fileName: "photo.jpg", mode: "RGB" }),
      image({ path: "/tmp/glass.png", fileName: "glass.png", mode: "RGBA" }),
    ];
    const issues = batchDraftPreflight({
      images,
      batchScale: 2,
      batchFormat: "png",
      formatOverlays: new Map([["/tmp/glass.png", "jpeg"]]),
    });
    expect(issues.map((issue) => issue.code).sort()).toEqual([
      "alpha-jpeg",
      "name-collision",
      "name-collision",
    ]);
    expect(blockingPreflightReason(issues)).toContain("autre");
  });
});
