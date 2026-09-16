import { describe, expect, it } from "vitest";

import {
  OVER_RESTORE_LIMITATION,
  creativeEngineBlockedForDocument,
  jpegSourceExtension,
  overRestoreNotice,
  scaleLooksTwoX,
} from "../src/upscale/overRestore";

describe("overRestoreNotice", () => {
  it("warns in Lab for a still-readable document at 2× and never in Simple", () => {
    const lab = overRestoreNotice({
      workspaceMode: "lab",
      domain: "illustration-screen",
      sourceExtension: "png",
      geometryMode: "scale",
      scale: 2,
    });
    expect(lab?.title).toBe("Trop restaurer");
    expect(lab?.body).toMatch(/Tester une zone/);
    expect(lab?.body).toMatch(/Aucun pré-downscale/);
    expect(lab?.body).not.toMatch(/HDR|creativity|fractality/);
    expect(lab?.limitation).toBe(OVER_RESTORE_LIMITATION);

    expect(
      overRestoreNotice({
        workspaceMode: "simple",
        domain: "illustration-screen",
        sourceExtension: "png",
        geometryMode: "scale",
        scale: 2,
      }),
    ).toBeNull();
    expect(
      overRestoreNotice({
        workspaceMode: "lab",
        domain: "photo",
        sourceExtension: "jpg",
        geometryMode: "scale",
        scale: 2,
      }),
    ).toBeNull();
    expect(
      overRestoreNotice({
        workspaceMode: "lab",
        domain: "document-text",
        sourceExtension: "jpg",
        geometryMode: "scale",
        scale: 4,
      }),
    ).toBeNull();
  });

  it("names JPEG when the source extension is already jpeg and keeps SeedVR2 off documents", () => {
    const jpeg = overRestoreNotice({
      workspaceMode: "lab",
      domain: "document-text",
      sourceExtension: "JPEG",
      geometryMode: "scale",
      scale: 2,
    });
    expect(jpeg?.body).toMatch(/^JPEG ×2/);
    expect(jpegSourceExtension("jpg")).toBe(true);
    expect(jpegSourceExtension("png")).toBe(false);
    expect(creativeEngineBlockedForDocument("document-text")).toBe(true);
    expect(creativeEngineBlockedForDocument("photo")).toBe(false);
    expect(
      scaleLooksTwoX({
        geometryMode: "dimensions",
        scale: 4,
        effectiveScaleX: 2,
        effectiveScaleY: 2,
      }),
    ).toBe(true);
    expect(
      scaleLooksTwoX({
        geometryMode: "dimensions",
        scale: 2,
        effectiveScaleX: 4,
        effectiveScaleY: 4,
      }),
    ).toBe(false);
  });
});
