import { useCallback, useState } from "react";

import { presetIdForRecipe, upscalePreset, type UpscalePresetId } from "./presets";
import type { UpscaleDomain, UpscaleEngineId } from "./types";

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

  const selectPreset = useCallback((nextPresetId: UpscalePresetId) => {
    const nextPreset = upscalePreset(nextPresetId);
    setPresetId(nextPresetId);
    setEngineId(nextPreset.engineId);
    setDomain(nextPreset.domain);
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
    },
    [presetId],
  );

  const selectRecipe = useCallback((nextEngineId: UpscaleEngineId, nextDomain: UpscaleDomain) => {
    setEngineId(nextEngineId);
    setPresetId(presetIdForRecipe(nextEngineId, nextDomain));
    setDomain(nextDomain);
  }, []);

  return {
    domain,
    engineId,
    presetId,
    selectEngine,
    selectPreset,
    selectRecipe,
  };
}
