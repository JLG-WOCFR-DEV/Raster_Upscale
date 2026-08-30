import type { PreparedImage, UpscaleVariant } from "./types";
import { MAX_UPSCALE_VARIANTS } from "./variantHistory";

export const LAST_UPSCALE_COMPARISON_KEY = "raster-upscale:last-comparison:v1";

export interface StoredVariantComparison {
  schemaVersion: 1;
  sourcePath: string;
  sourceFileName: string;
  runDirectories: string[];
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

export function parseStoredVariantComparison(raw: string | null): StoredVariantComparison | null {
  if (!raw) return null;
  try {
    const value = JSON.parse(raw) as Partial<StoredVariantComparison>;
    if (
      value.schemaVersion !== 1 ||
      !isNonEmptyString(value.sourcePath) ||
      !isNonEmptyString(value.sourceFileName) ||
      !Array.isArray(value.runDirectories) ||
      value.runDirectories.length < 1 ||
      value.runDirectories.length > MAX_UPSCALE_VARIANTS ||
      !value.runDirectories.every(isNonEmptyString) ||
      new Set(value.runDirectories).size !== value.runDirectories.length
    ) {
      return null;
    }
    return {
      schemaVersion: 1,
      sourcePath: value.sourcePath,
      sourceFileName: value.sourceFileName,
      runDirectories: [...value.runDirectories],
    };
  } catch {
    return null;
  }
}

export function storedVariantComparison(
  source: PreparedImage,
  variants: readonly UpscaleVariant[],
): StoredVariantComparison | null {
  const runDirectories = variants
    .slice(0, MAX_UPSCALE_VARIANTS)
    .map(({ result }) => result.runDirectory);
  if (!isNonEmptyString(source.path) || !isNonEmptyString(source.fileName)) return null;
  if (runDirectories.length < 1 || runDirectories.some((path) => !isNonEmptyString(path))) {
    return null;
  }
  if (new Set(runDirectories).size !== runDirectories.length) return null;
  return {
    schemaVersion: 1,
    sourcePath: source.path,
    sourceFileName: source.fileName,
    runDirectories,
  };
}
