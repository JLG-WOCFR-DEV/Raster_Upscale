export type ResourcePressure = "unknown" | "nominal" | "elevated" | "high";

export interface UpscaleResourceProjection {
  targetPixels: number;
  pixelWorkingSetBytes: number;
  totalMemoryBytes: number | null;
  memoryShare: number | null;
  pressure: ResourcePressure;
}

const RGBA_BYTES_PER_PIXEL = 4;
const MINIMUM_CONCURRENT_PIXEL_SURFACES = 3;
const ELEVATED_SHARE = 0.1;
const HIGH_SHARE = 0.25;

export function upscaleResourceProjection(
  targetPixels: number,
  totalMemoryBytes: number | null,
  bitDepth: 8 | 16 = 8,
): UpscaleResourceProjection | null {
  if (!Number.isFinite(targetPixels) || targetPixels <= 0) return null;
  const bytesPerPixel = bitDepth === 16 ? 8 : RGBA_BYTES_PER_PIXEL;
  const pixelWorkingSetBytes = targetPixels * bytesPerPixel * MINIMUM_CONCURRENT_PIXEL_SURFACES;
  const memoryShare =
    totalMemoryBytes && totalMemoryBytes > 0 ? pixelWorkingSetBytes / totalMemoryBytes : null;
  const pressure =
    memoryShare === null
      ? "unknown"
      : memoryShare >= HIGH_SHARE
        ? "high"
        : memoryShare >= ELEVATED_SHARE
          ? "elevated"
          : "nominal";
  return {
    targetPixels,
    pixelWorkingSetBytes,
    totalMemoryBytes,
    memoryShare,
    pressure,
  };
}
