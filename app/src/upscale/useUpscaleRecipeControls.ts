import { useCallback } from "react";

import type { UpscalePresetId } from "./presets";
import type { UpscaleDomain, UpscaleRecipeSummary } from "./types";
import { useRecipePortability } from "./useRecipePortability";
import { useUpscalePresetSelection } from "./useUpscalePresetSelection";

export function useUpscaleRecipeControls({
  initialDomain,
  initialPresetId = "faithful",
  tauri,
}: {
  initialDomain?: UpscaleDomain | null;
  initialPresetId?: UpscalePresetId;
  tauri: boolean;
}) {
  const selection = useUpscalePresetSelection(initialPresetId, initialDomain);
  const { selectRecipe } = selection;
  const applyImportedRecipe = useCallback(
    (recipe: UpscaleRecipeSummary) =>
      selectRecipe(recipe.modelId, recipe.domain, recipe.intent, recipe.treatmentProfile),
    [selectRecipe],
  );
  const portability = useRecipePortability({
    domain: selection.domain,
    engineId: selection.engineId,
    treatmentProfile: selection.treatmentProfile,
    onImported: applyImportedRecipe,
    tauri,
  });
  return {
    ...selection,
    exportRecipe: portability.exportRecipe,
    importRecipe: portability.importRecipe,
    recipeBusy: portability.busy,
    recipeState: portability.state,
  };
}
