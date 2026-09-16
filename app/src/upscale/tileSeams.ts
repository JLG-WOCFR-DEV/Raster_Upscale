import type { WorkspaceMode } from "../workspaceMode";
import type { TileSeams } from "./types";

export const MAX_TILE_SEAM_LINES = 64;

export const TILE_SEAM_LEGEND =
  "Frontières de tuiles enregistrées — lecture seule, pas un verdict de couture. Aucune action.";

function finitePositiveInt(value: number): boolean {
  return typeof value === "number" && Number.isInteger(value) && value > 0;
}

function verifiedBoundaries(
  values: readonly number[] | null | undefined,
  extent: number,
): number[] | null {
  if (!values) return [];
  if (values.length > MAX_TILE_SEAM_LINES) return null;
  const next: number[] = [];
  for (const value of values) {
    if (!Number.isInteger(value) || value <= 0 || value >= extent) return null;
    next.push(value);
  }
  return [...new Set(next)].sort((left, right) => left - right);
}

export function verifiedTileSeams(
  value: TileSeams | null | undefined,
  image: { height: number; width: number },
): TileSeams | null {
  if (!value) return null;
  if (image.width <= 0 || image.height <= 0) return null;
  if (value.protocol.trim().length === 0 || value.limitation.trim().length === 0) return null;
  const verticalPx = verifiedBoundaries(value.verticalPx, image.width);
  const horizontalPx = verifiedBoundaries(value.horizontalPx, image.height);
  if (!verticalPx || !horizontalPx) return null;
  if (verticalPx.length === 0 && horizontalPx.length === 0) return null;
  const tileCount = value.tileCount;
  if (
    tileCount != null &&
    (!finitePositiveInt(tileCount) ||
      tileCount < 2 ||
      tileCount > MAX_TILE_SEAM_LINES * MAX_TILE_SEAM_LINES)
  ) {
    return null;
  }
  return {
    verticalPx,
    horizontalPx,
    tileCount: tileCount ?? null,
    protocol: value.protocol,
    limitation: value.limitation,
  };
}

export function tileSeamOverlayVisible(input: {
  difference?: boolean;
  workspaceMode: WorkspaceMode;
}): boolean {
  return input.workspaceMode === "lab" && !input.difference;
}

export function plannedTileCount(input: {
  height: number;
  tileSize: number | null | undefined;
  width: number;
}): number | null {
  const tileSize = input.tileSize;
  if (tileSize == null || !Number.isInteger(tileSize) || tileSize <= 0) return null;
  if (!Number.isInteger(input.width) || input.width <= 0) return null;
  if (!Number.isInteger(input.height) || input.height <= 0) return null;
  let count = 0;
  for (let top = 0; top < input.height; top += tileSize) {
    for (let left = 0; left < input.width; left += tileSize) {
      count += 1;
      if (count > MAX_TILE_SEAM_LINES * MAX_TILE_SEAM_LINES) return null;
    }
  }
  return count >= 2 ? count : null;
}

export function tileSeamCopy(seams: TileSeams): string {
  const parts = [
    `${seams.verticalPx.length} verticale${seams.verticalPx.length === 1 ? "" : "s"}`,
    `${seams.horizontalPx.length} horizontale${seams.horizontalPx.length === 1 ? "" : "s"}`,
  ];
  if (seams.tileCount != null) parts.push(`${seams.tileCount} tuiles enregistrées`);
  return parts.join(" · ");
}

export function tileSeamLinesForView(
  seams: TileSeams,
  view: { height: number; width: number; x: number; y: number },
): { axis: "horizontal" | "vertical"; key: string; percent: number }[] {
  if (view.width <= 0 || view.height <= 0) return [];
  const lines: { axis: "horizontal" | "vertical"; key: string; percent: number }[] = [];
  for (const x of seams.verticalPx) {
    if (x <= view.x || x >= view.x + view.width) continue;
    lines.push({
      axis: "vertical",
      key: `v-${x}`,
      percent: ((x - view.x) / view.width) * 100,
    });
  }
  for (const y of seams.horizontalPx) {
    if (y <= view.y || y >= view.y + view.height) continue;
    lines.push({
      axis: "horizontal",
      key: `h-${y}`,
      percent: ((y - view.y) / view.height) * 100,
    });
  }
  return lines;
}

export function tileSeamLineStyle(line: { axis: "horizontal" | "vertical"; percent: number }): {
  height?: string;
  left?: string;
  top?: string;
  width?: string;
} {
  if (line.axis === "vertical") {
    return { left: `${line.percent}%`, top: "0", height: "100%", width: "0" };
  }
  return { top: `${line.percent}%`, left: "0", width: "100%", height: "0" };
}
