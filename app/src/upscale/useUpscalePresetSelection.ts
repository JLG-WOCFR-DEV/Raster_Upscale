import { useCallback, useState } from "react";

import { presetIdForRecipe, upscalePreset, type UpscalePresetId } from "./presets";
import type {
  UpscaleDomain,
  UpscaleEngineId,
  UpscaleIntent,
  UpscaleTreatmentProfile,
} from "./types";

export function useUpscalePresetSelection(
  initialPresetId: UpscalePresetId = "faithful",
  initialDomain?: UpscaleDomain | null,
) {
  const [presetId, setPresetId] = useState<UpscalePresetId>(initialPresetId);
  const [engineId, setEngineId] = useState<UpscaleEngineId>(
    () => upscalePreset(initialPresetId).engineId,
  );
  const [domain, setDomain] = useState<UpscaleDomain>(
    () => initialDomain ?? upscalePreset(initialPresetId).domain,
  );
  const [treatmentProfile, setTreatmentProfile] = useState<UpscaleTreatmentProfile>(
    () => upscalePreset(initialPresetId).treatmentProfile,
  );

  const selectPreset = useCallback((nextPresetId: UpscalePresetId) => {
    const nextPreset = upscalePreset(nextPresetId);
    setPresetId(nextPresetId);
    setEngineId(nextPreset.engineId);
    setDomain(nextPreset.domain);
    setTreatmentProfile(nextPreset.treatmentProfile);
  }, []);

  const selectEngine = useCallback(
    (nextEngineId: UpscaleEngineId) => {
      const nextPresetId =
        nextEngineId === "mflux-seedvr2-3b"
          ? "photo"
          : presetId === "photo"
            ? "faithful"
            : presetId;
      setEngineId(nextEngineId);
      setPresetId(nextPresetId);
      setDomain(upscalePreset(nextPresetId).domain);
      setTreatmentProfile(upscalePreset(nextPresetId).treatmentProfile);
    },
    [presetId],
  );

  const selectRecipe = useCallback(
    (
      nextEngineId: UpscaleEngineId,
      nextDomain: UpscaleDomain,
      nextIntent?: UpscaleIntent | null,
      nextTreatmentProfile?: UpscaleTreatmentProfile,
    ) => {
      const nextPresetId = presetIdForRecipe(nextEngineId, nextDomain, nextIntent);
      const nextPreset = upscalePreset(nextPresetId);
      setEngineId(nextEngineId);
      setPresetId(nextPresetId);
      setDomain(nextDomain);
      setTreatmentProfile(nextTreatmentProfile ?? nextPreset.treatmentProfile);
    },
    [],
  );

  return {
    domain,
    engineId,
    presetId,
    selectEngine,
    selectPreset,
    selectRecipe,
    treatmentProfile,
  };
}
