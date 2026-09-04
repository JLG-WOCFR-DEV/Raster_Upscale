import type { AuditionPixelRect } from "./types";

export interface AuditionImageFit {
  left: number;
  top: number;
  width: number;
  height: number;
  scale: number;
}

export function auditionSelectionSizes(width: number, height: number): number[] {
  const limit = Math.min(width, height, 1024);
  const preferred = [64, 128, 256, 512, 1024].filter((size) => size <= limit);
  if (preferred.length > 0) return preferred;
  return limit >= 32 ? [Math.floor(limit)] : [];
}

export function centeredAuditionRoi(
  sourceWidth: number,
  sourceHeight: number,
  size: number,
): AuditionPixelRect {
  const width = Math.min(Math.max(Math.round(size), 32), sourceWidth, 1024);
  const height = Math.min(Math.max(Math.round(size), 32), sourceHeight, 1024);
  return {
    x: Math.max(0, Math.floor((sourceWidth - width) / 2)),
    y: Math.max(0, Math.floor((sourceHeight - height) / 2)),
    width,
    height,
  };
}

export function moveAuditionRoi(
  roi: AuditionPixelRect,
  x: number,
  y: number,
  sourceWidth: number,
  sourceHeight: number,
): AuditionPixelRect {
  return {
    ...roi,
    x: Math.min(Math.max(Math.round(x), 0), Math.max(0, sourceWidth - roi.width)),
    y: Math.min(Math.max(Math.round(y), 0), Math.max(0, sourceHeight - roi.height)),
  };
}

export function resizeAuditionRoi(
  roi: AuditionPixelRect,
  size: number,
  sourceWidth: number,
  sourceHeight: number,
): AuditionPixelRect {
  const next = centeredAuditionRoi(sourceWidth, sourceHeight, size);
  const centerX = roi.x + roi.width / 2;
  const centerY = roi.y + roi.height / 2;
  return moveAuditionRoi(
    next,
    centerX - next.width / 2,
    centerY - next.height / 2,
    sourceWidth,
    sourceHeight,
  );
}

export function fitAuditionImage(
  containerWidth: number,
  containerHeight: number,
  sourceWidth: number,
  sourceHeight: number,
): AuditionImageFit {
  const scale = Math.min(containerWidth / sourceWidth, containerHeight / sourceHeight);
  const width = sourceWidth * scale;
  const height = sourceHeight * scale;
  return {
    left: (containerWidth - width) / 2,
    top: (containerHeight - height) / 2,
    width,
    height,
    scale,
  };
}

export function roiFromFittedPoint(
  roi: AuditionPixelRect,
  clientX: number,
  clientY: number,
  bounds: Pick<DOMRect, "left" | "top">,
  fit: AuditionImageFit,
  sourceWidth: number,
  sourceHeight: number,
): AuditionPixelRect {
  const sourceX = (clientX - bounds.left - fit.left) / fit.scale;
  const sourceY = (clientY - bounds.top - fit.top) / fit.scale;
  return moveAuditionRoi(
    roi,
    sourceX - roi.width / 2,
    sourceY - roi.height / 2,
    sourceWidth,
    sourceHeight,
  );
}
