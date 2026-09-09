import { itemFormatLabel } from "./batchItemIdentity";
import type { UpscaleBatchItem } from "./types";

export interface BatchItemComparisonGeometry {
  scale: 2 | 4 | null;
  sourceWidth: number;
  sourceHeight: number;
  resultWidth: number | null;
  resultHeight: number | null;
  description: string;
}

function exactProductScale(ratio: number): 2 | 4 | null {
  if (ratio === 2) return 2;
  if (ratio === 4) return 4;
  return null;
}

export function batchItemResultSize(item: UpscaleBatchItem): {
  width: number | null;
  height: number | null;
} {
  if (item.outputWidth && item.outputHeight) {
    return { width: item.outputWidth, height: item.outputHeight };
  }
  if (item.targetWidth && item.targetHeight) {
    return { width: item.targetWidth, height: item.targetHeight };
  }
  return { width: null, height: null };
}

export function batchItemEffectiveScale(item: UpscaleBatchItem): 2 | 4 | null {
  const { width, height } = batchItemResultSize(item);
  if (!item.sourceWidth || !item.sourceHeight || !width || !height) return null;
  const scaleX = width / item.sourceWidth;
  const scaleY = height / item.sourceHeight;
  if (scaleX !== scaleY) return null;
  return exactProductScale(scaleX);
}

export function batchItemComparisonGeometry(item: UpscaleBatchItem): BatchItemComparisonGeometry {
  const { width, height } = batchItemResultSize(item);
  const scale = batchItemEffectiveScale(item);
  const source = `Original ${item.sourceWidth} × ${item.sourceHeight} px`;
  const scaleLabel = scale ? `résultat ${scale}×` : "résultat";
  const resultSize = width && height ? `${width} × ${height} px` : null;
  const formatLabel = item.outputFormat ? ` ${itemFormatLabel(item.outputFormat)}` : "";
  return {
    scale,
    sourceWidth: item.sourceWidth,
    sourceHeight: item.sourceHeight,
    resultWidth: width,
    resultHeight: height,
    description: resultSize
      ? `${source} · ${scaleLabel} ${resultSize}${formatLabel} enregistré localement`
      : `${source} · ${scaleLabel}${formatLabel} enregistré localement`,
  };
}

export function batchItemCompareLabel(fileName: string): string {
  return `Comparer ${fileName}`;
}

export function batchItemRevealLabel(fileName: string): string {
  return `Révéler ${fileName} dans le Finder`;
}

export function batchItemRetryLabel(fileName: string): string {
  return `Réessayer ${fileName}`;
}
