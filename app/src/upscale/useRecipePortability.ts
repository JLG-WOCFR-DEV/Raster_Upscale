import { useCallback, useEffect, useRef, useState } from "react";

import { exportUpscaleRecipe, importUpscaleRecipe } from "./io";
import type {
  UpscaleDomain,
  UpscaleEngineId,
  UpscaleRecipeSummary,
  UpscaleTreatmentProfile,
} from "./types";

export type RecipePortabilityAction = "import" | "export";

export type RecipePortabilityState =
  | { status: "idle" }
  | {
      status: "working";
      action: RecipePortabilityAction;
      requestId: number;
      showActivity: boolean;
    }
  | { status: "succeeded"; action: RecipePortabilityAction; recipe: UpscaleRecipeSummary }
  | { status: "failed"; action: RecipePortabilityAction; message: string };

function recipeErrorMessage(reason: unknown): string {
  if (reason instanceof Error) return reason.message;
  if (typeof reason === "string") return reason;
  return "L’opération de recette locale a échoué sans détail exploitable.";
}

export function useRecipePortability({
  domain,
  engineId,
  treatmentProfile,
  onImported,
  tauri,
}: {
  domain: UpscaleDomain;
  engineId: UpscaleEngineId;
  treatmentProfile: UpscaleTreatmentProfile;
  onImported: (recipe: UpscaleRecipeSummary) => void;
  tauri: boolean;
}) {
  const [state, setState] = useState<RecipePortabilityState>({ status: "idle" });
  const requestId = useRef(0);
  const active = useRef(false);
  const activityTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearActivityTimer = useCallback(() => {
    if (activityTimer.current !== null) clearTimeout(activityTimer.current);
    activityTimer.current = null;
  }, []);

  useEffect(
    () => () => {
      requestId.current += 1;
      active.current = false;
      clearActivityTimer();
    },
    [clearActivityTimer],
  );

  const run = useCallback(
    async (action: RecipePortabilityAction) => {
      if (!tauri || active.current) return;
      active.current = true;
      clearActivityTimer();
      const currentRequest = ++requestId.current;
      setState({ status: "working", action, requestId: currentRequest, showActivity: false });
      activityTimer.current = setTimeout(() => {
        setState((current) =>
          current.status === "working" && current.requestId === currentRequest
            ? { ...current, showActivity: true }
            : current,
        );
      }, 200);
      try {
        const recipe =
          action === "import"
            ? await importUpscaleRecipe()
            : await exportUpscaleRecipe(engineId, domain, treatmentProfile);
        if (requestId.current !== currentRequest) return;
        clearActivityTimer();
        active.current = false;
        if (!recipe) {
          setState({ status: "idle" });
          return;
        }
        if (action === "import") onImported(recipe);
        setState({ status: "succeeded", action, recipe });
      } catch (reason) {
        if (requestId.current !== currentRequest) return;
        clearActivityTimer();
        active.current = false;
        setState({ status: "failed", action, message: recipeErrorMessage(reason) });
      }
    },
    [clearActivityTimer, domain, engineId, onImported, tauri, treatmentProfile],
  );

  return {
    busy: state.status === "working",
    exportRecipe: useCallback(() => run("export"), [run]),
    importRecipe: useCallback(() => run("import"), [run]),
    state,
  };
}
