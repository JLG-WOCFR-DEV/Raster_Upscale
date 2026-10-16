import type {
  UpscaleDomain,
  UpscaleEngineId,
  UpscaleEngineProbe,
  UpscaleIntent,
  UpscaleTreatmentProfile,
} from "./types";

export type UpscalePresetId = "faithful" | "restore" | "photo" | "text-illustration";

export interface UpscalePreset {
  id: UpscalePresetId;
  label: string;
  description: string;
  technicalLabel: string;
  engineId: UpscaleEngineId;
  intent: UpscaleIntent;
  domain: UpscaleDomain;
  treatmentProfile: UpscaleTreatmentProfile;
  experimental: boolean;
}

export const UPSCALE_PRESETS: readonly UpscalePreset[] = [
  {
    id: "faithful",
    label: "Fidèle",
    description: "Rééchantillonne. N’invente aucun détail.",
    technicalLabel: "Lanczos · déterministe",
    engineId: "lanczos",
    intent: "faithful",
    domain: "photo",
    treatmentProfile: "lanczos-faithful",
    experimental: false,
  },
  {
    id: "restore",
    label: "Netteté douce",
    description: "Toujours Lanczos, avec un peu plus de contraste local.",
    technicalLabel: "Lanczos · netteté mesurée",
    engineId: "lanczos",
    intent: "restore",
    domain: "photo",
    treatmentProfile: "lanczos-crisp",
    experimental: false,
  },
  {
    id: "photo",
    label: "Créatif IA",
    description: "Peut inventer texture, texte ou structure. Photos seulement.",
    technicalLabel: "SeedVR2 · créatif expérimental",
    engineId: "mflux-seedvr2-3b",
    intent: "creative-experimental",
    domain: "photo",
    treatmentProfile: "seedvr2-balanced",
    experimental: true,
  },
  {
    id: "text-illustration",
    label: "Texte / illustration",
    description:
      "Même moteur que Fidèle, pour glyphes et aplats. Ce n’est pas une restauration OCR.",
    technicalLabel: "Lanczos · illustration/écran",
    engineId: "lanczos",
    intent: "faithful",
    domain: "illustration-screen",
    treatmentProfile: "lanczos-faithful",
    experimental: false,
  },
] as const;

export const FIRST_FILE_PROFILE_COPY =
  "Fidèle rééchantillonne et n’invente rien. Netteté douce reste Lanczos. Texte / illustration n’est pas une restauration OCR. Créatif IA peut inventer texture, texte ou structure, et reste réservé aux photos.";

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

export function isUpscalePresetAvailable(
  preset: UpscalePreset,
  probe: UpscaleEngineProbe | null,
  native16Source = false,
): boolean {
  if (native16Source && preset.experimental) return false;
  if (!probe) return !preset.experimental;
  return probe.available;
}

export function presetIdForRecipe(
  engineId: UpscaleEngineId,
  domain: UpscaleDomain | null,
  intent?: UpscaleIntent | null,
): UpscalePresetId {
  if (engineId === "mflux-seedvr2-3b") return "photo";
  if (intent === "restore") return "restore";
  if (domain === "document-text" || domain === "illustration-screen") {
    return "text-illustration";
  }
  return "faithful";
}

export function presetLabelForRecipe(
  engineId: UpscaleEngineId,
  domain: UpscaleDomain | null,
  intent?: UpscaleIntent | null,
): string {
  return upscalePreset(presetIdForRecipe(engineId, domain, intent)).label;
}
