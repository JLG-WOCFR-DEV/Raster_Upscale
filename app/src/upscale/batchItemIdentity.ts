import type { OutputFormat, UpscaleEngineId, UpscaleTreatmentProfile } from "./types";

export const LANCZOS_CRISP_SHARPENING = "0.65";
export const LANCZOS_FAITHFUL_SHARPENING = "0.0";

export function posixCasefold(path: string): string {
  return path.replaceAll("\\", "/").toLowerCase();
}

export function assignBatchItemIds(paths: readonly string[]): Map<string, string> {
  const unique = [...new Set(paths)];
  const sorted = unique.slice().sort((left, right) => {
    const foldedLeft = posixCasefold(left);
    const foldedRight = posixCasefold(right);
    if (foldedLeft < foldedRight) return -1;
    if (foldedLeft > foldedRight) return 1;
    return 0;
  });
  return new Map(sorted.map((path, index) => [path, `item-${String(index + 1).padStart(6, "0")}`]));
}

export function lanczosItemOverrideLabel(
  engineId: UpscaleEngineId,
  treatmentProfile: UpscaleTreatmentProfile,
): string | null {
  if (engineId !== "lanczos") return null;
  if (treatmentProfile === "lanczos-faithful") return "Accentuer";
  if (treatmentProfile === "lanczos-crisp") return "Sans accentuation";
  return null;
}

export function lanczosItemOverrideTitle(
  engineId: UpscaleEngineId,
  treatmentProfile: UpscaleTreatmentProfile,
): string | null {
  if (engineId !== "lanczos") return null;
  if (treatmentProfile === "lanczos-faithful") {
    return "Appliquer l’accentuation du profil net (0,65) à cette image seulement. L’ordre visuel ne change pas l’identifiant d’item.";
  }
  if (treatmentProfile === "lanczos-crisp") {
    return "Retirer l’accentuation (0) pour cette image seulement. L’ordre visuel ne change pas l’identifiant d’item.";
  }
  return null;
}

function overlaySharpening(
  treatmentProfile: UpscaleTreatmentProfile,
): typeof LANCZOS_CRISP_SHARPENING | typeof LANCZOS_FAITHFUL_SHARPENING | null {
  if (treatmentProfile === "lanczos-faithful") return LANCZOS_CRISP_SHARPENING;
  if (treatmentProfile === "lanczos-crisp") return LANCZOS_FAITHFUL_SHARPENING;
  return null;
}

export function lanczosItemParamFlags(
  paths: readonly string[],
  overlayPaths: ReadonlySet<string>,
  engineId: UpscaleEngineId,
  treatmentProfile: UpscaleTreatmentProfile,
): string[] {
  if (engineId !== "lanczos") return [];
  const sharpening = overlaySharpening(treatmentProfile);
  if (sharpening === null) return [];
  const ids = assignBatchItemIds(paths);
  const flags: string[] = [];
  for (const path of overlayPaths) {
    const itemId = ids.get(path);
    if (!itemId) continue;
    flags.push(`${itemId}:sharpening=${sharpening}`);
  }
  flags.sort();
  return flags;
}

export function overlayScale(batchScale: 2 | 4): 2 | 4 {
  return batchScale === 2 ? 4 : 2;
}

export function itemGeometryOverrideLabel(batchScale: 2 | 4): string {
  return `${overlayScale(batchScale)} ×`;
}

export function itemGeometryOverrideTitle(batchScale: 2 | 4): string {
  return `Appliquer ${overlayScale(batchScale)} × à cette image seulement. L’ordre visuel ne change pas l’identifiant d’item.`;
}

export function itemGeometryFlags(
  paths: readonly string[],
  overlayPaths: ReadonlySet<string>,
  batchScale: 2 | 4,
): string[] {
  const scale = overlayScale(batchScale);
  const ids = assignBatchItemIds(paths);
  const flags: string[] = [];
  for (const path of overlayPaths) {
    const itemId = ids.get(path);
    if (!itemId) continue;
    flags.push(`${itemId}:scale=${scale}`);
  }
  flags.sort();
  return flags;
}

export const PRODUCT_OUTPUT_FORMATS: readonly OutputFormat[] = ["png", "jpeg", "webp", "tiff"];

const FORMAT_LABELS: Record<OutputFormat, string> = {
  png: "PNG",
  jpeg: "JPEG",
  webp: "WebP",
  tiff: "TIFF",
};

export function itemFormatLabel(format: OutputFormat): string {
  return FORMAT_LABELS[format];
}

export function itemFormatFlags(
  paths: readonly string[],
  overlays: ReadonlyMap<string, OutputFormat>,
  batchFormat: OutputFormat,
): string[] {
  const ids = assignBatchItemIds(paths);
  const flags: string[] = [];
  for (const [path, format] of overlays) {
    if (format === batchFormat) continue;
    const itemId = ids.get(path);
    if (!itemId) continue;
    flags.push(`${itemId}:format=${format}`);
  }
  flags.sort();
  return flags;
}

export function itemEffectiveScale(
  path: string,
  batchScale: 2 | 4,
  overlayPaths: ReadonlySet<string>,
): 2 | 4 {
  return overlayPaths.has(path) ? overlayScale(batchScale) : batchScale;
}

export const PER_ITEM_ENGINE_UNAVAILABLE_REASON =
  "Le moteur de chaque image suit le lot. Un moteur distinct par image n’est pas encore disponible ; les enregistrements existants restent lisibles.";

export function overlayEngine(engineId: UpscaleEngineId): UpscaleEngineId {
  return engineId === "lanczos" ? "mflux-seedvr2-3b" : "lanczos";
}

export function itemModelOverrideLabel(engineId: UpscaleEngineId): string {
  return overlayEngine(engineId) === "lanczos" ? "Lanczos" : "SeedVR2";
}

export function itemModelOverrideTitle(engineId: UpscaleEngineId): string {
  return `Enregistrer ${itemModelOverrideLabel(engineId)} pour cette image. Un moteur distinct n’est pas exécuté dans cette tranche ; l’item échouera après enregistrement.`;
}

export function itemModelFlags(
  paths: readonly string[],
  overlayPaths: ReadonlySet<string>,
  engineId: UpscaleEngineId,
): string[] {
  const model = overlayEngine(engineId);
  const ids = assignBatchItemIds(paths);
  const flags: string[] = [];
  for (const path of overlayPaths) {
    const itemId = ids.get(path);
    if (!itemId) continue;
    flags.push(`${itemId}:model=${model}`);
  }
  flags.sort();
  return flags;
}
