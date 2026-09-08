import { describe, expect, it } from "vitest";

import { inventoryPreparationPlan, type BatchFolderInventory } from "../src/upscale/batchInventory";
import { batchConsultationView, isBatchExecutionOrderView } from "../src/upscale/batchQueueView";
import type { PreparedImage } from "../src/upscale/types";

function image(path: string, relativeSource?: string): PreparedImage {
  return {
    path,
    fileName: path.split("/").at(-1) ?? path,
    extension: "png",
    sizeBytes: 1,
    relativeSource,
  };
}

function inventory(
  items: BatchFolderInventory["items"],
  rejections: BatchFolderInventory["rejections"] = [],
): BatchFolderInventory {
  return {
    items,
    rejections,
    truncated: false,
    recursive: true,
    limit: 200,
    visited: items.length,
  };
}

describe("folder inventory consultation", () => {
  it("maps core rejections and remaining capacity without inventing glob rules", () => {
    const plan = inventoryPreparationPlan(
      inventory(
        [
          { path: "/photos/a/one.png", relativeSource: "a/one.png" },
          { path: "/photos/b/two.png", relativeSource: "b/two.png" },
          { path: "/photos/c/three.png", relativeSource: "c/three.png" },
        ],
        [{ path: "/photos/alias.png", code: "symlink", message: "lien symbolique refusé" }],
      ),
      new Set(["/photos/a/one.png"]),
      1,
    );

    expect(plan.paths).toEqual(["/photos/b/two.png"]);
    expect(plan.relativeSources.get("/photos/b/two.png")).toBe("b/two.png");
    expect(plan.issues).toEqual([
      {
        kind: "inventory",
        path: "/photos/alias.png",
        message: "lien symbolique refusé",
      },
      {
        kind: "limit",
        path: "/photos/c/three.png",
        message: "Limite de 200 images atteinte.",
      },
    ]);
  });

  it("keeps filter and sort as a consultation view distinct from queue order", () => {
    const images = [
      image("/z.png", "z.png"),
      image("/nested/a.png", "nested/a.png"),
      image("/b.png", "b.png"),
    ];

    expect(isBatchExecutionOrderView("", "queue")).toBe(true);
    expect(isBatchExecutionOrderView("a", "queue")).toBe(false);
    expect(batchConsultationView(images, "", "queue").map((item) => item.path)).toEqual([
      "/z.png",
      "/nested/a.png",
      "/b.png",
    ]);
    expect(batchConsultationView(images, "nested", "queue").map((item) => item.path)).toEqual([
      "/nested/a.png",
    ]);
    expect(batchConsultationView(images, "", "name").map((item) => item.fileName)).toEqual([
      "a.png",
      "b.png",
      "z.png",
    ]);
  });
});
