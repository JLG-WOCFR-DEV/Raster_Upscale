import { geometryDraft, parseGeometryDraft } from "./outputGeometry";
import type { OutputFormat, OutputGeometry } from "./types";

export interface DeliverySettings {
  geometry: OutputGeometry;
  outputFormat: OutputFormat;
  outputRoot: string | null;
  nameTemplate: string | null;
}
export interface DeliveryPreset extends DeliverySettings {
  id: string;
  name: string;
}
export const DELIVERY_PRESETS_KEY = "raster-upscale.delivery-presets.v1";

export function nameTemplateError(template: string | null): string | null {
  if (template === null) return null;
  if (!template || new TextEncoder().encode(template).length > 200)
    return "Indique une règle de 1 à 200 octets.";
  if (/[{}]/u.test(template.replace(/\{(name|width|height|index)\}/gu, "token")))
    return "Utilise uniquement {name}, {width}, {height} et {index}.";
  if (/^[.\s]|[.\s]$|[<>:"/\\|?*\p{C}]/u.test(template) || template.startsWith("--"))
    return "Indique un nom de fichier, sans chemin ni caractère réservé.";
  return null;
}

export function parseDeliveryPresets(raw: string | null): DeliveryPreset[] {
  if (raw === null) return [];
  if (raw.length > 120_000) throw new Error("Registre de presets trop volumineux.");
  const value = JSON.parse(raw);
  if (value?.schemaVersion !== 1 || !Array.isArray(value.presets) || value.presets.length > 20)
    throw new Error("Version ou contenu du registre de presets non pris en charge.");
  const ids = new Set<string>();
  const names = new Set<string>();
  for (const preset of value.presets) {
    if (
      !preset ||
      Object.keys(preset).some(
        (key) =>
          !["id", "name", "geometry", "outputFormat", "outputRoot", "nameTemplate"].includes(key),
      ) ||
      typeof preset.id !== "string" ||
      !/^[a-zA-Z0-9-]{1,80}$/u.test(preset.id) ||
      ids.has(preset.id) ||
      typeof preset.name !== "string" ||
      !preset.name.trim() ||
      preset.name !== preset.name.trim() ||
      preset.name.length > 64 ||
      /[\p{C}]/u.test(preset.name) ||
      names.has(preset.name.normalize("NFC").toLocaleLowerCase("fr")) ||
      !["png", "jpeg", "webp", "tiff"].includes(preset.outputFormat) ||
      !(
        preset.outputRoot === null ||
        (typeof preset.outputRoot === "string" &&
          preset.outputRoot.length > 0 &&
          preset.outputRoot.length <= 4096 &&
          !/[\p{C}]/u.test(preset.outputRoot))
      ) ||
      !(preset.nameTemplate === null || typeof preset.nameTemplate === "string") ||
      nameTemplateError(preset.nameTemplate)
    )
      throw new Error("Un preset enregistré est invalide ; le registre a été conservé.");
    const geometry = parseGeometryDraft(geometryDraft(preset.geometry)).geometry;
    if (
      !geometry ||
      JSON.stringify(geometry) !== JSON.stringify(preset.geometry) ||
      (geometry.mode === "scale" && geometry.scale !== 2 && geometry.scale !== 4) ||
      (geometry.mode === "physical" && !["cm", "mm", "in"].includes(geometry.physical_unit))
    )
      throw new Error("Dimensions du preset invalides ; le registre a été conservé.");
    ids.add(preset.id);
    names.add(preset.name.normalize("NFC").toLocaleLowerCase("fr"));
  }
  return value.presets;
}

export function storeDeliveryPresets(
  storage: Pick<Storage, "getItem" | "setItem">,
  previous: string | null,
  presets: DeliveryPreset[],
): string {
  if (storage.getItem(DELIVERY_PRESETS_KEY) !== previous)
    throw new Error(
      "Les presets ont changé dans une autre fenêtre. Recharge-les avant de réessayer.",
    );
  const raw = JSON.stringify({ schemaVersion: 1, presets });
  parseDeliveryPresets(raw);
  storage.setItem(DELIVERY_PRESETS_KEY, raw);
  return raw;
}
