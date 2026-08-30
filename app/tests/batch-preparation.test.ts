import { describe, expect, it } from "vitest";

import {
  MAX_BATCH_IMAGES,
  prepareBatchImagePaths,
  uniqueBatchCandidates,
} from "../src/upscale/batchPreparation";
import type { PreparedImage } from "../src/upscale/types";

function image(path: string): PreparedImage {
  return {
    path,
    fileName: path.split("/").at(-1) ?? path,
    extension: "png",
    sizeBytes: 1,
  };
}

describe("bounded batch preparation", () => {
  it("deduplicates deterministically and reports paths beyond capacity", () => {
    expect(
      uniqueBatchCandidates(["/b.png", "/a.png", "/b.png", "/c.png"], new Set(["/a.png"]), 1),
    ).toEqual({
      candidates: ["/b.png"],
      overflow: ["/c.png"],
    });

    const paths = Array.from({ length: MAX_BATCH_IMAGES + 5 }, (_, index) => `/image-${index}.png`);
    const result = uniqueBatchCandidates(paths, new Set(), MAX_BATCH_IMAGES);

    expect(result.candidates).toHaveLength(MAX_BATCH_IMAGES);
    expect(result.overflow).toEqual(paths.slice(MAX_BATCH_IMAGES));
  });

  it("preserves input order, successful files and the concurrency ceiling", async () => {
    const paths = Array.from({ length: 12 }, (_, index) => `/image-${index}.png`);
    let active = 0;
    let peak = 0;
    const progress: number[] = [];
    const result = await prepareBatchImagePaths(
      paths,
      async (path) => {
        active += 1;
        peak = Math.max(peak, active);
        await new Promise((resolve) => setTimeout(resolve, path.endsWith("1.png") ? 4 : 1));
        active -= 1;
        if (path.endsWith("5.png") || path.endsWith("9.png")) throw new Error("Image refusée");
        return image(path);
      },
      (completed) => progress.push(completed),
      3,
    );

    expect(peak).toBe(3);
    expect(result.accepted.map(({ path }) => path)).toEqual(
      paths.filter((path) => !path.endsWith("5.png") && !path.endsWith("9.png")),
    );
    expect(result.issues.map(({ path }) => path)).toEqual(["/image-5.png", "/image-9.png"]);
    expect(progress).toHaveLength(paths.length);
    expect(progress.at(-1)).toBe(paths.length);
  });
});
