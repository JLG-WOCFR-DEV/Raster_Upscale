import type { UpscaleDomain, UpscaleEngineId, UpscaleEngineProbe, UpscaleIntent } from "./types";

export type UpscalePresetId = "faithful" | "photo" | "text-illustration";

export interface UpscalePreset {
  id: UpscalePresetId;
  label: string;
  description: string;
  technicalLabel: string;
  engineId: UpscaleEngineId;
  intent: UpscaleIntent;
  domain: UpscaleDomain;
  experimental: boolean;
}

export const UPSCALE_PRESETS: readonly UpscalePreset[] = [
  {
    id: "faithful",
    label: "Fidèle",
    description: "Rééchantillonne sans créer de nouveaux détails.",
    technicalLabel: "Lanczos · déterministe",
    engineId: "lanczos",
    intent: "faithful",
    domain: "photo",
    experimental: false,
  },
  {
    id: "photo",
    label: "Photo",
    description: "Crée des détails ; peut modifier textures et structures.",
    technicalLabel: "SeedVR2 · créatif expérimental",
    engineId: "mflux-seedvr2-3b",
    intent: "creative-experimental",
    domain: "photo",
    experimental: true,
  },
  {
    id: "text-illustration",
    label: "Texte / illustration",
    description: "Lanczos déterministe pour glyphes, contours et aplats.",
    technicalLabel: "Lanczos · illustration/écran",
    engineId: "lanczos",
    intent: "faithful",
    domain: "illustration-screen",
    experimental: false,
  },
] as const;

export function upscalePreset(presetId: UpscalePresetId): UpscalePreset {
  const preset = UPSCALE_PRESETS.find((candidate) => candidate.id === presetId);
  if (!preset) throw new Error(`Profil d’upscale inconnu : ${presetId}`);
  return preset;
}

export function presetEngineProbe(
  preset: UpscalePreset,
  probes: readonly UpscaleEngineProbe[],
): UpscaleEngineProbe | null {
  return probes.find((probe) => probe.engineId === preset.engineId) ?? null;
}

export function presetIdForRecipe(
  engineId: UpscaleEngineId,
  domain: UpscaleDomain | null,
): UpscalePresetId {
  if (engineId === "mflux-seedvr2-3b") return "photo";
  if (domain === "document-text" || domain === "illustration-screen") {
    return "text-illustration";
  }
  return "faithful";
}

export function presetLabelForRecipe(
  engineId: UpscaleEngineId,
  domain: UpscaleDomain | null,
): string {
  return upscalePreset(presetIdForRecipe(engineId, domain)).label;
}
