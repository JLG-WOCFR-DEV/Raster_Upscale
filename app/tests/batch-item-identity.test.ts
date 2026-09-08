import { describe, expect, it } from "vitest";

import { moveBatchImage } from "../src/upscale/batchOrder";
import {
  assignBatchItemIds,
  itemFormatFlags,
  itemGeometryFlags,
  itemGeometryOverrideLabel,
  itemModelFlags,
  itemModelOverrideLabel,
  lanczosItemOverrideLabel,
  lanczosItemParamFlags,
} from "../src/upscale/batchItemIdentity";

describe("batch item identity", () => {
  it("assigns CLI item ids by posix casefold, not UI order", () => {
    const ids = assignBatchItemIds(["/tmp/Zebra.png", "/tmp/alpha.png"]);
    expect(ids.get("/tmp/alpha.png")).toBe("item-000001");
    expect(ids.get("/tmp/Zebra.png")).toBe("item-000002");
  });

  it("keeps the same item id after the queue is reordered", () => {
    const images = ["Zebra.png", "alpha.png"].map((fileName) => ({
      path: `/tmp/${fileName}`,
      fileName,
      extension: "png",
      sizeBytes: 1,
    }));
    const reordered = moveBatchImage(images, "/tmp/Zebra.png", "down");
    expect(reordered.map((image) => image.fileName)).toEqual(["alpha.png", "Zebra.png"]);
    expect(
      lanczosItemParamFlags(
        reordered.map((image) => image.path),
        new Set(["/tmp/Zebra.png"]),
        "lanczos",
        "lanczos-faithful",
      ),
    ).toEqual(["item-000002:sharpening=0.65"]);
  });

  it("builds deterministic item-param flags for Lanczos overlays", () => {
    expect(
      lanczosItemParamFlags(
        ["/tmp/Zebra.png", "/tmp/alpha.png"],
        new Set(["/tmp/Zebra.png", "/tmp/missing.png"]),
        "lanczos",
        "lanczos-faithful",
      ),
    ).toEqual(["item-000002:sharpening=0.65"]);
    expect(
      lanczosItemParamFlags(
        ["/tmp/Zebra.png", "/tmp/alpha.png"],
        new Set(["/tmp/alpha.png"]),
        "lanczos",
        "lanczos-crisp",
      ),
    ).toEqual(["item-000001:sharpening=0.0"]);
  });

  it("hides sharpening overlays for SeedVR2", () => {
    expect(lanczosItemOverrideLabel("mflux-seedvr2-3b", "seedvr2-balanced")).toBeNull();
    expect(
      lanczosItemParamFlags(
        ["/tmp/a.png"],
        new Set(["/tmp/a.png"]),
        "mflux-seedvr2-3b",
        "seedvr2-balanced",
      ),
    ).toEqual([]);
  });

  it("builds deterministic item-geometry flags for the other product scale", () => {
    expect(itemGeometryOverrideLabel(2)).toBe("4 ×");
    expect(itemGeometryOverrideLabel(4)).toBe("2 ×");
    expect(
      itemGeometryFlags(
        ["/tmp/Zebra.png", "/tmp/alpha.png"],
        new Set(["/tmp/Zebra.png", "/tmp/missing.png"]),
        2,
      ),
    ).toEqual(["item-000002:scale=4"]);
    expect(itemGeometryFlags(["/tmp/alpha.png"], new Set(["/tmp/alpha.png"]), 4)).toEqual([
      "item-000001:scale=2",
    ]);
  });

  it("keeps geometry flags after the queue is reordered", () => {
    const images = ["Zebra.png", "alpha.png"].map((fileName) => ({
      path: `/tmp/${fileName}`,
      fileName,
      extension: "png",
      sizeBytes: 1,
    }));
    const reordered = moveBatchImage(images, "/tmp/Zebra.png", "down");
    expect(
      itemGeometryFlags(
        reordered.map((image) => image.path),
        new Set(["/tmp/Zebra.png"]),
        2,
      ),
    ).toEqual(["item-000002:scale=4"]);
  });

  it("admits geometry overlays for SeedVR2", () => {
    expect(itemGeometryFlags(["/tmp/a.png"], new Set(["/tmp/a.png"]), 2)).toEqual([
      "item-000001:scale=4",
    ]);
  });

  it("builds deterministic item-format flags for the other product formats", () => {
    expect(
      itemFormatFlags(
        ["/tmp/Zebra.png", "/tmp/alpha.png"],
        new Map([
          ["/tmp/Zebra.png", "jpeg"],
          ["/tmp/alpha.png", "png"],
          ["/tmp/missing.png", "tiff"],
        ]),
        "png",
      ),
    ).toEqual(["item-000002:format=jpeg"]);
  });

  it("builds item-model flags for the other app engine", () => {
    expect(itemModelOverrideLabel("lanczos")).toBe("SeedVR2");
    expect(
      itemModelFlags(["/tmp/Zebra.png", "/tmp/alpha.png"], new Set(["/tmp/Zebra.png"]), "lanczos"),
    ).toEqual(["item-000002:model=mflux-seedvr2-3b"]);
    expect(
      itemModelFlags(["/tmp/alpha.png"], new Set(["/tmp/alpha.png"]), "mflux-seedvr2-3b"),
    ).toEqual(["item-000001:model=lanczos"]);
  });

  it("keeps the helper for later reactivation without using it on the normal path", () => {
    expect(itemModelFlags(["/tmp/a.png"], new Set(["/tmp/a.png"]), "lanczos")).toEqual([
      "item-000001:model=mflux-seedvr2-3b",
    ]);
  });
});
