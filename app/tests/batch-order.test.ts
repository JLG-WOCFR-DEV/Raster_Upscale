import { describe, expect, it } from "vitest";

import { itemOrderFromImages } from "../src/upscale/batchItemIdentity";
import { moveBatchImage } from "../src/upscale/batchOrder";
import type { PreparedImage } from "../src/upscale/types";

const images: PreparedImage[] = ["a.png", "b.png", "c.png"].map((fileName, index) => ({
  path: `/${fileName}`,
  fileName,
  extension: "png",
  sizeBytes: 1,
  itemId: `item-${String(index + 1).padStart(6, "0")}`,
}));

describe("batch queue order", () => {
  it("moves one image without mutating the existing queue", () => {
    const reordered = moveBatchImage(images, "/b.png", "up");
    expect(reordered.map((image) => image.fileName)).toEqual(["b.png", "a.png", "c.png"]);
    expect(images.map((image) => image.fileName)).toEqual(["a.png", "b.png", "c.png"]);
  });

  it("keeps boundary moves stable", () => {
    expect(moveBatchImage(images, "/a.png", "up")).toBe(images);
    expect(moveBatchImage(images, "/c.png", "down")).toBe(images);
  });

  it("changes execution order without reassigning item identifiers", () => {
    const reordered = moveBatchImage(images, "/b.png", "up");
    expect(itemOrderFromImages(reordered)).toEqual(["item-000002", "item-000001", "item-000003"]);
    expect(reordered.map((image) => image.itemId)).toEqual([
      "item-000002",
      "item-000001",
      "item-000003",
    ]);
    expect(images.map((image) => image.itemId)).toEqual([
      "item-000001",
      "item-000002",
      "item-000003",
    ]);
  });
});
