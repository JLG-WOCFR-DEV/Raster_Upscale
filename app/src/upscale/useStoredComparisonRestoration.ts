import { type RefObject, useCallback, useEffect, useReducer, useRef } from "react";

import { inspectUpscaleRun, localImageUrl } from "./io";
import type { PreparedImage, UpscaleResult, UpscaleVariant } from "./types";
import type { StoredVariantComparison } from "./variantPersistence";

type RestoreState =
  | { status: "idle" }
  | { status: "restoring" }
  | { status: "failed"; error: string };

type RestoreAction = { type: "clear" } | { type: "start" } | { type: "fail"; error: string };

export interface RestoredComparison {
  outputRoot: string;
  result: UpscaleResult;
  source: PreparedImage;
}

function restoreReducer(_: RestoreState, action: RestoreAction): RestoreState {
  switch (action.type) {
    case "clear":
      return { status: "idle" };
    case "start":
      return { status: "restoring" };
    case "fail":
      return { status: "failed", error: action.error };
  }
}

function errorMessage(reason: unknown): string {
  if (reason instanceof Error) return reason.message;
  if (typeof reason === "string") return reason;
  return "la vérification locale a échoué sans détail exploitable";
}

export function useStoredComparisonRestoration({
  comparisonButtonRef,
  onOpenComparison,
  onRestored,
  restoreVariants,
  storedComparison,
}: {
  comparisonButtonRef: RefObject<HTMLButtonElement | null>;
  onOpenComparison: (trigger: HTMLButtonElement) => void;
  onRestored: (comparison: RestoredComparison) => void;
  restoreVariants: (source: PreparedImage, variants: UpscaleVariant[]) => void;
  storedComparison: StoredVariantComparison | null;
}) {
  const [state, dispatch] = useReducer(restoreReducer, { status: "idle" });
  const pendingOpen = useRef(false);

  const restore = useCallback(async () => {
    if (!storedComparison || state.status === "restoring") return;
    dispatch({ type: "start" });
    try {
      const inspections = await Promise.all(
        storedComparison.runDirectories.map((directory) => inspectUpscaleRun(directory)),
      );
      if (
        inspections.some(
          ({ source: inspectedSource }) => inspectedSource.path !== storedComparison.sourcePath,
        )
      ) {
        throw new Error("les runs enregistrés ne partagent plus la même source");
      }
      const runIds = inspections.map(({ result }) => result.runId);
      if (new Set(runIds).size !== runIds.length) {
        throw new Error("la comparaison contient deux fois le même run");
      }
      const first = inspections[0];
      const last = inspections[inspections.length - 1];
      if (!first || !last) throw new Error("aucune preuve restaurable");
      const variants = inspections.map(({ result }) => ({
        result,
        previewUrl: localImageUrl(result.outputPath),
      }));
      pendingOpen.current = variants.length >= 2;
      restoreVariants(first.source, variants);
      onRestored({
        outputRoot: last.outputRoot,
        result: last.result,
        source: first.source,
      });
      dispatch({ type: "clear" });
    } catch (reason) {
      dispatch({
        type: "fail",
        error: `Comparaison non restaurée : ${errorMessage(reason)}`,
      });
    }
  }, [onRestored, restoreVariants, state.status, storedComparison]);

  useEffect(() => {
    if (!pendingOpen.current) return;
    const trigger = comparisonButtonRef.current;
    if (!trigger) return;
    pendingOpen.current = false;
    onOpenComparison(trigger);
  }, [comparisonButtonRef, onOpenComparison, state.status]);

  return {
    clearRestoreState: useCallback(() => dispatch({ type: "clear" }), []),
    restore,
    restoreError: state.status === "failed" ? state.error : null,
    restoring: state.status === "restoring",
  };
}
