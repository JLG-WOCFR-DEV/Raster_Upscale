import { useCallback, useState } from "react";

import { upscalePreset, type UpscalePresetId } from "./presets";
import type { UpscaleEngineId } from "./types";

export function useUpscalePresetSelection(initialPresetId: UpscalePresetId = "faithful") {
  const [presetId, setPresetId] = useState<UpscalePresetId>(initialPresetId);
  const [engineId, setEngineId] = useState<UpscaleEngineId>(
    () => upscalePreset(initialPresetId).engineId,
  );

  const selectPreset = useCallback((nextPresetId: UpscalePresetId) => {
    const nextPreset = upscalePreset(nextPresetId);
    setPresetId(nextPresetId);
    setEngineId(nextPreset.engineId);
  }, []);

  const selectEngine = useCallback((nextEngineId: UpscaleEngineId) => {
    setEngineId(nextEngineId);
    setPresetId((currentPresetId) => {
      if (nextEngineId === "mflux-seedvr2-3b") return "photo";
      return currentPresetId === "photo" ? "faithful" : currentPresetId;
    });
  }, []);

  return {
    engineId,
    preset: upscalePreset(presetId),
    presetId,
    selectEngine,
    selectPreset,
  };
}
