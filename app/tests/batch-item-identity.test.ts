import { describe, expect, it } from "vitest";

import { moveBatchImage } from "../src/upscale/batchOrder";
import {
  assignBatchItemIds,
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

  it("hides overlays for SeedVR2", () => {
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
});
