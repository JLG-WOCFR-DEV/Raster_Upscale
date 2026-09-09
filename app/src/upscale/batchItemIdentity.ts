import type {
  OutputFormat,
  PreparedImage,
  UpscaleEngineId,
  UpscaleTreatmentProfile,
} from "./types";

export const LANCZOS_CRISP_SHARPENING = "0.65";
export const LANCZOS_FAITHFUL_SHARPENING = "0.0";

export interface CoreItemIdentity {
  path: string;
  itemId: string;
}

export function applyCoreItemIds(
  images: readonly PreparedImage[],
  assignments: readonly CoreItemIdentity[],
): PreparedImage[] {
  const ids = new Map(assignments.map((entry) => [entry.path, entry.itemId]));
  return images.map((image) => {
    const itemId = ids.get(image.path);
    return itemId ? { ...image, itemId } : image;
  });
}

export function requireItemIds(images: readonly PreparedImage[]): Map<string, string> {
  const ids = new Map<string, string>();
  for (const image of images) {
    if (!image.itemId) {
      throw new Error(
        "Identifiants d’item absents ; le cœur n’a pas encore attribué les identités.",
      );
    }
    ids.set(image.path, image.itemId);
  }
  return ids;
}

export function itemOrderFromImages(images: readonly PreparedImage[]): string[] {
  requireItemIds(images);
  return images.map((image) => image.itemId as string);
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
  ids: ReadonlyMap<string, string>,
  overlayPaths: ReadonlySet<string>,
  engineId: UpscaleEngineId,
  treatmentProfile: UpscaleTreatmentProfile,
): string[] {
  if (engineId !== "lanczos") return [];
  const sharpening = overlaySharpening(treatmentProfile);
  if (sharpening === null) return [];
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
  ids: ReadonlyMap<string, string>,
  overlayPaths: ReadonlySet<string>,
  batchScale: 2 | 4,
): string[] {
  const scale = overlayScale(batchScale);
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
  ids: ReadonlyMap<string, string>,
  overlays: ReadonlyMap<string, OutputFormat>,
  batchFormat: OutputFormat,
): string[] {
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

export function itemEffectiveFormat(
  path: string,
  batchFormat: OutputFormat,
  overlays: ReadonlyMap<string, OutputFormat>,
): OutputFormat {
  return overlays.get(path) ?? batchFormat;
}

export function batchResultFormatSummary(
  items: readonly { outputFormat?: OutputFormat }[],
  batchFormat: OutputFormat,
): string {
  const formats = new Set(items.map((item) => item.outputFormat ?? batchFormat));
  if (formats.size <= 1) {
    return itemFormatLabel([...formats][0] ?? batchFormat);
  }
  return "formats mixtes";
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
  ids: ReadonlyMap<string, string>,
  overlayPaths: ReadonlySet<string>,
  engineId: UpscaleEngineId,
): string[] {
  const model = overlayEngine(engineId);
  const flags: string[] = [];
  for (const path of overlayPaths) {
    const itemId = ids.get(path);
    if (!itemId) continue;
    flags.push(`${itemId}:model=${model}`);
  }
  flags.sort();
  return flags;
}
