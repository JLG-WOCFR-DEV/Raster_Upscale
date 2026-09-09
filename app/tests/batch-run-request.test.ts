import { describe, expect, it } from "vitest";

import { PER_ITEM_ENGINE_UNAVAILABLE_REASON } from "../src/upscale/batchItemIdentity";
import { buildNewBatchRequest } from "../src/upscale/useBatchRunRequest";
import type { PreparedImage } from "../src/upscale/types";

function image(path: string, itemId: string): PreparedImage {
  return {
    path,
    fileName: path.split("/").pop() ?? path,
    extension: "png",
    sizeBytes: 1,
    itemId,
  };
}

describe("normal batch run request", () => {
  it("keeps geometry, format and sharpening overlays without emitting a per-image engine", () => {
    const request = buildNewBatchRequest({
      domain: "photo",
      engineId: "lanczos",
      images: [image("/tmp/Zebra.png", "item-000002"), image("/tmp/alpha.png", "item-000001")],
      itemFormatOverlays: new Map([["/tmp/Zebra.png", "jpeg"]]),
      itemGeometryOverlayPaths: new Set(["/tmp/Zebra.png"]),
      itemOverlayPaths: new Set(["/tmp/alpha.png"]),
      outputFormat: "png",
      outputRoot: "/tmp/out",
      scale: 2,
      treatmentProfile: "lanczos-faithful",
    });

    expect(request.engineId).toBe("lanczos");
    expect(request.itemGeometryOverlays).toEqual(["item-000002:scale=4"]);
    expect(request.itemFormatOverlays).toEqual(["item-000002:format=jpeg"]);
    expect(request.itemParameterOverlays).toEqual(["item-000001:sharpening=0.65"]);
    expect(request.itemModelOverlays).toBeUndefined();
    expect(request.itemOrder).toEqual(["item-000002", "item-000001"]);
    expect(JSON.stringify(request)).not.toContain(":model=");
    expect(JSON.stringify(request)).not.toContain("mflux-seedvr2-3b");
  });

  it("does not emit a SeedVR2 item engine when the batch itself is SeedVR2", () => {
    const request = buildNewBatchRequest({
      domain: "photo",
      engineId: "mflux-seedvr2-3b",
      images: [image("/tmp/alpha.png", "item-000001")],
      itemFormatOverlays: new Map(),
      itemGeometryOverlayPaths: new Set(["/tmp/alpha.png"]),
      itemOverlayPaths: new Set(["/tmp/alpha.png"]),
      outputFormat: "png",
      outputRoot: "/tmp/out",
      scale: 2,
      treatmentProfile: "seedvr2-balanced",
    });

    expect(request.engineId).toBe("mflux-seedvr2-3b");
    expect(request.itemGeometryOverlays).toEqual(["item-000001:scale=4"]);
    expect(request.itemParameterOverlays).toEqual([]);
    expect(request.itemModelOverlays).toBeUndefined();
    expect(request.itemOrder).toEqual(["item-000001"]);
  });

  it("explains that a distinct per-image engine is unavailable", () => {
    expect(PER_ITEM_ENGINE_UNAVAILABLE_REASON).toContain("n’est pas encore disponible");
  });
});
