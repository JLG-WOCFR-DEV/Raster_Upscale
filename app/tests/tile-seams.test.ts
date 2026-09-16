import { describe, expect, it } from "vitest";

import {
  TILE_SEAM_LEGEND,
  plannedTileCount,
  tileSeamCopy,
  tileSeamLinesForView,
  tileSeamOverlayVisible,
  verifiedTileSeams,
} from "../src/upscale/tileSeams";
import type { TileSeams } from "../src/upscale/types";

function seams(overrides: Partial<TileSeams> = {}): TileSeams {
  return {
    verticalPx: [160, 320],
    horizontalPx: [240],
    tileCount: 6,
    protocol: "recorded-tile-boundaries-v1",
    limitation: "Frontières enregistrées par l’adapteur. Pas un verdict de couture calibré.",
    ...overrides,
  };
}

describe("verifiedTileSeams", () => {
  it("keeps recorded boundaries without inventing a score or a full-frame grid", () => {
    const verified = verifiedTileSeams(seams(), { width: 640, height: 480 });
    expect(verified).toEqual(seams());
    expect(tileSeamCopy(verified!)).toBe("2 verticales · 1 horizontale · 6 tuiles enregistrées");
    expect(TILE_SEAM_LEGEND).toMatch(/pas un verdict de couture/);
    const encoded = JSON.stringify(verified).toLowerCase();
    expect(encoded).not.toMatch(/score|recommend|advisor|38k|gigapixel/);
    expect(
      verifiedTileSeams(seams({ verticalPx: [], horizontalPx: [] }), { width: 640, height: 480 }),
    ).toBeNull();
    expect(verifiedTileSeams(seams({ verticalPx: [640] }), { width: 640, height: 480 })).toBeNull();
  });

  it("shows Lab overlay on wipe and 1:1 crop, never on RGB difference or Simple", () => {
    expect(tileSeamOverlayVisible({ workspaceMode: "lab" })).toBe(true);
    expect(tileSeamOverlayVisible({ workspaceMode: "simple" })).toBe(false);
    expect(tileSeamOverlayVisible({ workspaceMode: "lab", difference: true })).toBe(false);
    expect(
      tileSeamLinesForView(seams(), { x: 200, y: 300, width: 200, height: 100 }).map(
        (line) => line.key,
      ),
    ).toEqual(["v-320"]);
  });

  it("counts planned tiles only when the plan names a pixel tile size", () => {
    expect(plannedTileCount({ width: 64, height: 48, tileSize: null })).toBeNull();
    expect(plannedTileCount({ width: 64, height: 48, tileSize: 0 })).toBeNull();
    expect(plannedTileCount({ width: 64, height: 48, tileSize: 64 })).toBeNull();
    expect(plannedTileCount({ width: 64, height: 48, tileSize: 32 })).toBe(4);
  });
});
