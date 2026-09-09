import { describe, expect, it } from "vitest";

import { moveBatchImage } from "../src/upscale/batchOrder";
import {
  applyCoreItemIds,
  batchResultFormatSummary,
  itemEffectiveFormat,
  itemFormatFlags,
  itemGeometryFlags,
  itemGeometryOverrideLabel,
  itemModelFlags,
  itemModelOverrideLabel,
  lanczosItemOverrideLabel,
  lanczosItemParamFlags,
  requireItemIds,
} from "../src/upscale/batchItemIdentity";

const CORE_IDS = new Map([
  ["/tmp/alpha.png", "item-000001"],
  ["/tmp/Zebra.png", "item-000002"],
  ["/tmp/a.png", "item-000001"],
]);

describe("batch item identity", () => {
  it("uses core-assigned ids rather than inferring them from UI order", () => {
    const images = applyCoreItemIds(
      [
        { path: "/tmp/Zebra.png", fileName: "Zebra.png", extension: "png", sizeBytes: 1 },
        { path: "/tmp/alpha.png", fileName: "alpha.png", extension: "png", sizeBytes: 1 },
      ],
      [
        { path: "/tmp/alpha.png", itemId: "item-000001" },
        { path: "/tmp/Zebra.png", itemId: "item-000002" },
      ],
    );
    expect(requireItemIds(images).get("/tmp/alpha.png")).toBe("item-000001");
    expect(requireItemIds(images).get("/tmp/Zebra.png")).toBe("item-000002");
  });

  it("keeps the same item id after the queue is reordered", () => {
    const images = applyCoreItemIds(
      ["Zebra.png", "alpha.png"].map((fileName) => ({
        path: `/tmp/${fileName}`,
        fileName,
        extension: "png",
        sizeBytes: 1,
      })),
      [
        { path: "/tmp/alpha.png", itemId: "item-000001" },
        { path: "/tmp/Zebra.png", itemId: "item-000002" },
      ],
    );
    const reordered = moveBatchImage(images, "/tmp/Zebra.png", "down");
    expect(reordered.map((image) => image.fileName)).toEqual(["alpha.png", "Zebra.png"]);
    expect(
      lanczosItemParamFlags(
        requireItemIds(reordered),
        new Set(["/tmp/Zebra.png"]),
        "lanczos",
        "lanczos-faithful",
      ),
    ).toEqual(["item-000002:sharpening=0.65"]);
  });

  it("builds deterministic item-param flags for Lanczos overlays", () => {
    expect(
      lanczosItemParamFlags(
        CORE_IDS,
        new Set(["/tmp/Zebra.png", "/tmp/missing.png"]),
        "lanczos",
        "lanczos-faithful",
      ),
    ).toEqual(["item-000002:sharpening=0.65"]);
    expect(
      lanczosItemParamFlags(CORE_IDS, new Set(["/tmp/alpha.png"]), "lanczos", "lanczos-crisp"),
    ).toEqual(["item-000001:sharpening=0.0"]);
  });

  it("hides sharpening overlays for SeedVR2", () => {
    expect(lanczosItemOverrideLabel("mflux-seedvr2-3b", "seedvr2-balanced")).toBeNull();
    expect(
      lanczosItemParamFlags(
        CORE_IDS,
        new Set(["/tmp/a.png"]),
        "mflux-seedvr2-3b",
        "seedvr2-balanced",
      ),
    ).toEqual([]);
  });

  it("builds deterministic item-geometry flags for the other product scale", () => {
    expect(itemGeometryOverrideLabel(2)).toBe("4 ×");
    expect(itemGeometryOverrideLabel(4)).toBe("2 ×");
    expect(itemGeometryFlags(CORE_IDS, new Set(["/tmp/Zebra.png", "/tmp/missing.png"]), 2)).toEqual(
      ["item-000002:scale=4"],
    );
    expect(itemGeometryFlags(CORE_IDS, new Set(["/tmp/alpha.png"]), 4)).toEqual([
      "item-000001:scale=2",
    ]);
  });

  it("keeps geometry flags after the queue is reordered", () => {
    const images = applyCoreItemIds(
      ["Zebra.png", "alpha.png"].map((fileName) => ({
        path: `/tmp/${fileName}`,
        fileName,
        extension: "png",
        sizeBytes: 1,
      })),
      [
        { path: "/tmp/alpha.png", itemId: "item-000001" },
        { path: "/tmp/Zebra.png", itemId: "item-000002" },
      ],
    );
    const reordered = moveBatchImage(images, "/tmp/Zebra.png", "down");
    expect(itemGeometryFlags(requireItemIds(reordered), new Set(["/tmp/Zebra.png"]), 2)).toEqual([
      "item-000002:scale=4",
    ]);
  });

  it("admits geometry overlays for SeedVR2", () => {
    expect(itemGeometryFlags(CORE_IDS, new Set(["/tmp/a.png"]), 2)).toEqual([
      "item-000001:scale=4",
    ]);
  });

  it("builds deterministic item-format flags for the other product formats", () => {
    expect(
      itemFormatFlags(
        CORE_IDS,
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
    expect(itemModelFlags(CORE_IDS, new Set(["/tmp/Zebra.png"]), "lanczos")).toEqual([
      "item-000002:model=mflux-seedvr2-3b",
    ]);
    expect(itemModelFlags(CORE_IDS, new Set(["/tmp/alpha.png"]), "mflux-seedvr2-3b")).toEqual([
      "item-000001:model=lanczos",
    ]);
  });

  it("keeps the helper for later reactivation without using it on the normal path", () => {
    expect(itemModelFlags(CORE_IDS, new Set(["/tmp/a.png"]), "lanczos")).toEqual([
      "item-000001:model=mflux-seedvr2-3b",
    ]);
  });

  it("inherits the batch format unless an overlay names another product format", () => {
    const overlays = new Map([["/tmp/Zebra.png", "jpeg" as const]]);
    expect(itemEffectiveFormat("/tmp/alpha.png", "png", overlays)).toBe("png");
    expect(itemEffectiveFormat("/tmp/Zebra.png", "png", overlays)).toBe("jpeg");
  });

  it("announces mixed delivered formats without hiding the batch envelope", () => {
    expect(batchResultFormatSummary([{ outputFormat: "png" }], "png")).toBe("PNG");
    expect(
      batchResultFormatSummary([{ outputFormat: "png" }, { outputFormat: "jpeg" }], "png"),
    ).toBe("formats mixtes");
  });

  it("serializes two hundred format overlays without dropping the last item", () => {
    const ids = new Map(
      Array.from({ length: 200 }, (_, index) => {
        const item = String(index + 1).padStart(6, "0");
        return [`/tmp/img-${item}.png`, `item-${item}`] as const;
      }),
    );
    const overlays = new Map([...ids.keys()].map((path) => [path, "jpeg" as const]));
    const flags = itemFormatFlags(ids, overlays, "png");
    expect(flags).toHaveLength(200);
    expect(flags[0]).toBe("item-000001:format=jpeg");
    expect(flags[199]).toBe("item-000200:format=jpeg");
  });
});
