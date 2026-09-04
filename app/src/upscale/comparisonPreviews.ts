import type { UpscaleVariant } from "./types";

export interface ComparisonPreview {
  cacheHit: boolean;
  optimized: boolean;
  previewHeight: number;
  previewPath: string;
  previewWidth: number;
  sourceHeight: number;
  sourcePath: string;
  sourceWidth: number;
}

export function applyComparisonPreviews(
  variants: readonly UpscaleVariant[],
  previews: readonly ComparisonPreview[],
  imageUrl: (path: string) => string,
): UpscaleVariant[] {
  const bySource = new Map<string, ComparisonPreview>();
  for (const preview of previews) {
    if (bySource.has(preview.sourcePath)) {
      throw new Error("Les aperçus locaux contiennent une source en double.");
    }
    bySource.set(preview.sourcePath, preview);
  }
  const expected = new Set(variants.map(({ result }) => result.outputPath));
  if (
    bySource.size !== variants.length ||
    previews.some(({ sourcePath }) => !expected.has(sourcePath))
  ) {
    throw new Error("Les aperçus locaux ne correspondent pas aux versions demandées.");
  }
  return variants.map((variant) => {
    const preview = bySource.get(variant.result.outputPath);
    if (!preview) {
      throw new Error("Les aperçus locaux ne correspondent pas aux versions demandées.");
    }
    return {
      ...variant,
      previewHeight: preview.previewHeight,
      previewOptimized: preview.optimized,
      previewPath: preview.previewPath,
      previewSourceHeight: preview.sourceHeight,
      previewSourceWidth: preview.sourceWidth,
      previewUrl: imageUrl(preview.previewPath),
      previewWidth: preview.previewWidth,
    };
  });
}

export function comparisonPreviewNotice(previews: readonly ComparisonPreview[]): string | null {
  if (!previews.some(({ optimized }) => optimized)) return null;
  return "Aperçus optimisés · 3 072 px max · originaux et preuves inchangés";
}
