import type { PreparedImage } from "./types";

export interface BatchProjection {
  sourceBytes: number;
  dimensionsKnown: number;
  targetPixels: number;
  largestTargetPixels: number;
  pixelMultiplier: number;
}

export function batchProjection(images: PreparedImage[], scale: 2 | 4): BatchProjection {
  return images.reduce<BatchProjection>(
    (projection, image) => ({
      ...projection,
      sourceBytes: projection.sourceBytes + image.sizeBytes,
      dimensionsKnown: projection.dimensionsKnown + (image.width && image.height ? 1 : 0),
      targetPixels:
        projection.targetPixels +
        (image.width && image.height ? image.width * image.height * scale ** 2 : 0),
      largestTargetPixels: Math.max(
        projection.largestTargetPixels,
        image.width && image.height ? image.width * image.height * scale ** 2 : 0,
      ),
    }),
    {
      sourceBytes: 0,
      dimensionsKnown: 0,
      targetPixels: 0,
      largestTargetPixels: 0,
      pixelMultiplier: scale ** 2,
    },
  );
}

export function formatMegapixels(pixels: number): string {
  const megapixels = pixels / 1_000_000;
  return `${megapixels.toFixed(megapixels < 10 ? 1 : 0)} MP`;
}
