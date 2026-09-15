import type { UpscaleVariant } from "./types";

export const MAX_UPSCALE_VARIANTS = 4;

export function appendUpscaleVariant(
  current: UpscaleVariant[],
  next: UpscaleVariant,
): UpscaleVariant[] {
  if (next.result.variantRole === "faithful-intermediate") return current;
  if (current.some(({ result }) => result.runId === next.result.runId)) {
    return current;
  }
  return [...current, next].slice(0, MAX_UPSCALE_VARIANTS);
}
