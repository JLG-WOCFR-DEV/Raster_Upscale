import { type Dispatch, type SetStateAction, useCallback } from "react";

import { localImageUrl } from "./io";
import { geometryFromResult } from "./outputGeometry";
import type {
  ImageSource,
  OutputFormat,
  OutputGeometry,
  UpscaleDomain,
  UpscaleEngineId,
  UpscaleIntent,
  UpscaleSession,
} from "./types";
import type { Dimensions } from "./UpscaleStage";
import type { RestoredComparison } from "./useStoredComparisonRestoration";

export function useApplyRestoredComparison({
  setNameTemplate,
  selectRecipe,
  setInputDimensions,
  setOutputDimensions,
  setOutputFormat,
  setOutputRoot,
  setGeometry,
  setSession,
}: {
  setNameTemplate: (template: string | null) => void;
  selectRecipe: (
    engineId: UpscaleEngineId,
    domain: UpscaleDomain,
    intent?: UpscaleIntent | null,
  ) => void;
  setInputDimensions: (dimensions: Dimensions | null) => void;
  setOutputDimensions: (dimensions: Dimensions | null) => void;
  setOutputFormat: (format: OutputFormat) => void;
  setOutputRoot: (root: string | null) => void;
  setGeometry: (geometry: OutputGeometry) => void;
  setSession: Dispatch<SetStateAction<UpscaleSession>>;
}) {
  return useCallback(
    ({ outputRoot, result, source }: RestoredComparison) => {
      const restoredSource: ImageSource = {
        kind: "tauri",
        image: source,
        previewUrl: localImageUrl(source.path),
      };
      setGeometry(geometryFromResult(result));
      setNameTemplate(result.nameTemplate ?? null);
      setOutputFormat(result.outputFormat);
      selectRecipe(result.engineId, result.domain ?? "photo", result.intent);
      setOutputRoot(outputRoot);
      setInputDimensions(null);
      setOutputDimensions(null);
      setSession({
        status: "succeeded",
        source: restoredSource,
        outputRoot,
        result,
        outputPreviewUrl: localImageUrl(result.outputPath),
      });
    },
    [
      selectRecipe,
      setInputDimensions,
      setOutputDimensions,
      setOutputFormat,
      setOutputRoot,
      setGeometry,
      setNameTemplate,
      setSession,
    ],
  );
}
