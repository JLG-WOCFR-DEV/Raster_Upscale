import { MAX_UPSCALE_VARIANTS } from "./variantHistory";
import { presetLabelForRecipe } from "./presets";
import type { FaithfulIntermediate, UpscaleResult, UpscaleVariant } from "./types";

export const FAITHFUL_INTERMEDIATE_RUN_SUFFIX = "::faithful-intermediate";

export function isFaithfulIntermediateVariant(variant: UpscaleVariant): boolean {
  return variant.result.variantRole === "faithful-intermediate";
}

export function isDeliveryVariant(variant: UpscaleVariant): boolean {
  return !isFaithfulIntermediateVariant(variant);
}

export function comparisonRecipeLabel(variant: UpscaleVariant): string {
  if (isFaithfulIntermediateVariant(variant)) return "Fidèle (intermédiaire)";
  if (variant.result.intent === "creative-experimental") return "Créatif IA";
  return presetLabelForRecipe(
    variant.result.engineId,
    variant.result.domain,
    variant.result.intent,
  );
}

export function verifiedFaithfulIntermediate(result: UpscaleResult): FaithfulIntermediate | null {
  if (result.intent !== "creative-experimental") return null;
  if (result.variantRole === "faithful-intermediate") return null;
  const intermediate = result.faithfulIntermediate;
  if (
    !intermediate ||
    intermediate.path.trim().length === 0 ||
    intermediate.sha256.length !== 64 ||
    !/^[0-9a-f]{64}$/.test(intermediate.sha256) ||
    intermediate.width !== result.outputWidth ||
    intermediate.height !== result.outputHeight ||
    intermediate.sizeBytes <= 0 ||
    intermediate.path === result.outputPath
  ) {
    return null;
  }
  return intermediate;
}

export function twoPassResultCopy(result: UpscaleResult): string | null {
  return verifiedFaithfulIntermediate(result) ? "2 passes · intermédiaire fidèle conservé" : null;
}

export function verifiedSha256(value: string | null | undefined): string | null {
  if (!value || value.length !== 64 || !/^[0-9a-f]{64}$/.test(value)) return null;
  return value;
}

export function inventionAllowedLabel(result: UpscaleResult): string {
  if (result.inventionAllowed === true) return "autorisée";
  if (result.inventionAllowed === false) return "non autorisée";
  return result.intent === "creative-experimental" ? "autorisée" : "non autorisée";
}

export function faithfulIntermediateVariant(parent: UpscaleVariant): UpscaleVariant | null {
  const intermediate = verifiedFaithfulIntermediate(parent.result);
  if (!intermediate) return null;
  return {
    previewUrl: parent.previewUrl,
    result: {
      ...parent.result,
      runId: `${parent.result.runId}${FAITHFUL_INTERMEDIATE_RUN_SUFFIX}`,
      outputPath: intermediate.path,
      outputFormat: "png",
      outputWidth: intermediate.width,
      outputHeight: intermediate.height,
      outputSizeBytes: intermediate.sizeBytes,
      durationMs: 0,
      qualityMetrics: {},
      engineId: "lanczos",
      intent: "faithful",
      variantRole: "faithful-intermediate",
      faithfulIntermediate: null,
      difficultyMap: null,
      tileSeams: null,
      runtime: {
        status: "not-executed",
        runtimeId: "lanczos-intermediate",
        framework: "Pillow",
        provider: "Lanczos",
        device: "cpu",
        dtype: "uint8",
      },
    },
  };
}

export function expandFaithfulIntermediateVariants(
  variants: readonly UpscaleVariant[],
): UpscaleVariant[] {
  const panes: UpscaleVariant[] = [];
  for (const variant of variants) {
    if (isFaithfulIntermediateVariant(variant)) {
      if (panes.length < MAX_UPSCALE_VARIANTS) panes.push(variant);
      continue;
    }
    const intermediate = faithfulIntermediateVariant(variant);
    if (intermediate) panes.push(intermediate);
    panes.push(variant);
  }
  if (panes.length <= MAX_UPSCALE_VARIANTS) return panes;
  return panes.slice(panes.length - MAX_UPSCALE_VARIANTS);
}

export function deliveryVariants(variants: readonly UpscaleVariant[]): UpscaleVariant[] {
  return variants.filter(isDeliveryVariant);
}
