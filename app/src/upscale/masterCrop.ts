import { clamp, normalizedViewportCenter, type InspectorViewportGeometry } from "./imageInspector";
import type { UpscaleVariant } from "./types";

export const MAX_MASTER_CROP_EDGE = 1_024;
export const MIN_MASTER_CROP_EDGE = 32;

export interface MasterCropRequest {
  centerX: number;
  centerY: number;
  height: number;
  width: number;
}

export interface MasterCrop {
  cacheHit: boolean;
  cropHeight: number;
  cropPath: string;
  cropWidth: number;
  cropX: number;
  cropY: number;
  masterBitDepth: number;
  masterColorSpace: string;
  masterHasAlpha: boolean;
  masterHeight: number;
  masterWidth: number;
  previewBitDepth: number;
  previewColorSpace: string;
  previewHasAlpha: boolean;
  sourcePath: string;
}

function finitePositive(value: number, fallback = 1): number {
  return Number.isFinite(value) && value > 0 ? value : fallback;
}

export function boundedMasterCropEdge(requested: number, sourceEdge: number): number {
  const source = Math.max(1, Math.floor(finitePositive(sourceEdge)));
  const maxEdge = Math.min(MAX_MASTER_CROP_EDGE, source);
  const minEdge = Math.min(MIN_MASTER_CROP_EDGE, maxEdge);
  const value = Math.floor(finitePositive(requested, maxEdge));
  return clamp(value, minEdge, maxEdge);
}

export function needsMasterCrop(variant: UpscaleVariant): boolean {
  if (!variant.previewOptimized) return false;
  const previewWidth = variant.previewWidth ?? variant.result.outputWidth;
  const previewHeight = variant.previewHeight ?? variant.result.outputHeight;
  const sourceWidth = variant.previewSourceWidth ?? variant.result.outputWidth;
  const sourceHeight = variant.previewSourceHeight ?? variant.result.outputHeight;
  return sourceWidth > previewWidth || sourceHeight > previewHeight;
}

export function visibleMasterCropRequest({
  centerX,
  centerY,
  previewHeight,
  previewWidth,
  sourceHeight,
  sourceWidth,
  viewport,
  zoomPercent,
}: {
  centerX?: number;
  centerY?: number;
  previewHeight: number;
  previewWidth: number;
  sourceHeight: number;
  sourceWidth: number;
  viewport?: InspectorViewportGeometry | null;
  zoomPercent: number;
}): MasterCropRequest {
  const safePreviewWidth = finitePositive(previewWidth);
  const safePreviewHeight = finitePositive(previewHeight);
  const safeSourceWidth = finitePositive(sourceWidth);
  const safeSourceHeight = finitePositive(sourceHeight);
  const fallbackCenter = viewport ? normalizedViewportCenter(viewport) : { x: 0.5, y: 0.5 };
  const resolvedCenterX =
    typeof centerX === "number" && Number.isFinite(centerX)
      ? clamp(centerX, 0, 1)
      : fallbackCenter.x;
  const resolvedCenterY =
    typeof centerY === "number" && Number.isFinite(centerY)
      ? clamp(centerY, 0, 1)
      : fallbackCenter.y;
  const zoomScale = finitePositive(zoomPercent, 100) / 100;
  let desiredWidth = MAX_MASTER_CROP_EDGE;
  let desiredHeight = MAX_MASTER_CROP_EDGE;
  if (viewport) {
    const visiblePreviewWidth = Math.min(safePreviewWidth, viewport.clientWidth / zoomScale);
    const visiblePreviewHeight = Math.min(safePreviewHeight, viewport.clientHeight / zoomScale);
    desiredWidth = Math.round(visiblePreviewWidth * (safeSourceWidth / safePreviewWidth));
    desiredHeight = Math.round(visiblePreviewHeight * (safeSourceHeight / safePreviewHeight));
  }
  return {
    centerX: resolvedCenterX,
    centerY: resolvedCenterY,
    width: boundedMasterCropEdge(desiredWidth, safeSourceWidth),
    height: boundedMasterCropEdge(desiredHeight, safeSourceHeight),
  };
}

export function masterCropsBelongToVariants(
  crops: readonly MasterCrop[],
  variants: readonly UpscaleVariant[],
): boolean {
  if (crops.length !== variants.length) return false;
  const expected = new Set(variants.map(({ result }) => result.outputPath));
  if (expected.size !== variants.length) return false;
  const seen = new Set<string>();
  for (const crop of crops) {
    if (seen.has(crop.sourcePath) || !expected.has(crop.sourcePath)) return false;
    seen.add(crop.sourcePath);
  }
  return seen.size === expected.size;
}

export function applyMasterCrops(
  variants: readonly UpscaleVariant[],
  crops: readonly MasterCrop[],
  imageUrl: (path: string) => string,
): UpscaleVariant[] {
  const bySource = new Map<string, MasterCrop>();
  for (const crop of crops) {
    if (bySource.has(crop.sourcePath)) {
      throw new Error("Les crops master contiennent une source en double.");
    }
    bySource.set(crop.sourcePath, crop);
  }
  const expected = new Set(variants.map(({ result }) => result.outputPath));
  if (
    bySource.size !== variants.length ||
    crops.some(({ sourcePath }) => !expected.has(sourcePath))
  ) {
    throw new Error("Les crops master ne correspondent pas aux versions demandées.");
  }
  return variants.map((variant) => {
    const crop = bySource.get(variant.result.outputPath);
    if (!crop) {
      throw new Error("Les crops master ne correspondent pas aux versions demandées.");
    }
    return {
      ...variant,
      cropX: crop.cropX,
      cropY: crop.cropY,
      masterBitDepth: crop.masterBitDepth,
      masterColorSpace: crop.masterColorSpace,
      previewBitDepth: crop.previewBitDepth,
      previewColorSpace: crop.previewColorSpace,
      previewHeight: crop.cropHeight,
      previewMasterCrop: true,
      previewOptimized: false,
      previewPath: crop.cropPath,
      previewSourceHeight: crop.masterHeight,
      previewSourceWidth: crop.masterWidth,
      previewUrl: imageUrl(crop.cropPath),
      previewWidth: crop.cropWidth,
    };
  });
}

export function masterCropNotice(crops: readonly MasterCrop[]): string {
  const first = crops[0];
  if (!first) return "Crop master 1:1 · originaux et preuves inchangés";
  const alpha =
    first.masterHasAlpha === first.previewHasAlpha ? null : "alpha d’aperçu distinct du fichier";
  return [
    `Crop master 1:1 · ${first.cropWidth} × ${first.cropHeight} px extraits à ${first.cropX}, ${first.cropY}`,
    `aperçu écran ${first.previewBitDepth} bits ${first.previewColorSpace}`,
    `le fichier reste ${first.masterBitDepth} bits ${first.masterColorSpace}`,
    alpha,
    "originaux et preuves inchangés",
  ]
    .filter((part): part is string => Boolean(part))
    .join(" · ");
}

export function masterCropCaption(variant: UpscaleVariant): string | null {
  if (!variant.previewMasterCrop) return null;
  return `crop master ${variant.cropX ?? 0}, ${variant.cropY ?? 0} · ${variant.previewWidth ?? 0} × ${variant.previewHeight ?? 0} px`;
}
