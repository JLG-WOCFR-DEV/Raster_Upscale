import { itemEffectiveScale } from "./batchItemIdentity";
import type { PreparedImage } from "./types";

export type BatchScaleMix = "2" | "4" | "mixte";

export interface BatchProjection {
  sourceBytes: number;
  dimensionsKnown: number;
  targetPixels: number;
  largestTargetPixels: number;
  pixelMultiplier: number | null;
  scaleMix: BatchScaleMix;
}

export function batchProjection(
  images: PreparedImage[],
  scale: 2 | 4,
  geometryOverlayPaths: ReadonlySet<string> = new Set(),
): BatchProjection {
  let sourceBytes = 0;
  let dimensionsKnown = 0;
  let targetPixels = 0;
  let largestTargetPixels = 0;
  const scales = new Set<2 | 4>();

  for (const image of images) {
    const itemScale = itemEffectiveScale(image.path, scale, geometryOverlayPaths);
    scales.add(itemScale);
    sourceBytes += image.sizeBytes;
    if (!image.width || !image.height) continue;
    dimensionsKnown += 1;
    const itemPixels = image.width * image.height * itemScale ** 2;
    targetPixels += itemPixels;
    largestTargetPixels = Math.max(largestTargetPixels, itemPixels);
  }

  const scaleMix: BatchScaleMix = scales.size > 1 ? "mixte" : scales.has(4) ? "4" : "2";

  return {
    sourceBytes,
    dimensionsKnown,
    targetPixels,
    largestTargetPixels,
    pixelMultiplier: scaleMix === "mixte" ? null : scaleMix === "4" ? 16 : 4,
    scaleMix,
  };
}

export function formatMegapixels(pixels: number): string {
  const megapixels = pixels / 1_000_000;
  return `${megapixels.toFixed(megapixels < 10 ? 1 : 0)} MP`;
}

export function formatPixelCharge(projection: BatchProjection): string {
  if (projection.scaleMix === "mixte") return "mixte · 2× et 4×";
  if (projection.pixelMultiplier === null) return "inconnu";
  return `×${projection.pixelMultiplier}`;
}
