import { describe, expect, it } from "vitest";

import { moveBatchImage } from "../src/upscale/batchOrder";

const images = ["a.png", "b.png", "c.png"].map((fileName) => ({
  path: `/${fileName}`,
  fileName,
  extension: "png",
  sizeBytes: 1,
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
});
