import { type RefObject, useCallback, useEffect, useReducer, useRef } from "react";

import { chooseComparisonRunDirectories, inspectUpscaleRun, localImageUrl } from "./io";
import { expandFaithfulIntermediateVariants } from "./faithfulIntermediate";
import type { PreparedImage, UpscaleResult, UpscaleVariant } from "./types";
import type { StoredVariantComparison } from "./variantPersistence";

type RestoreState =
  | { status: "idle" }
  | { status: "working"; action: "restore" | "relocalize" }
  | { status: "failed"; error: string };

type RestoreAction =
  | { type: "clear" }
  | { type: "start"; action: "restore" | "relocalize" }
  | { type: "fail"; error: string };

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
      return { status: "working", action: action.action };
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
  relinkVariants,
  restoreVariants,
  storedComparison,
}: {
  comparisonButtonRef: RefObject<HTMLButtonElement | null>;
  onOpenComparison: (trigger: HTMLButtonElement) => void;
  onRestored: (comparison: RestoredComparison) => void;
  relinkVariants: (source: PreparedImage, variants: UpscaleVariant[]) => void;
  restoreVariants: (source: PreparedImage, variants: UpscaleVariant[]) => void;
  storedComparison: StoredVariantComparison | null;
}) {
  const [state, dispatch] = useReducer(restoreReducer, { status: "idle" });
  const pendingOpen = useRef(false);

  const applyDirectories = useCallback(
    async (directories: string[], relocalized: boolean) => {
      if (!storedComparison) return;
      const inspections = await Promise.all(directories.map(inspectUpscaleRun));
      const first = inspections[0];
      const last = inspections[inspections.length - 1];
      if (!first || !last) throw new Error("aucune preuve restaurable");
      if (inspections.some(({ source }) => source.path !== first.source.path)) {
        throw new Error("les runs choisis ne partagent pas la même source");
      }
      if (!relocalized && first.source.path !== storedComparison.sourcePath) {
        throw new Error("les runs enregistrés ne partagent plus la même source");
      }
      const runIds = inspections.map(({ result }) => result.runId);
      if (new Set(runIds).size !== runIds.length) {
        throw new Error("la comparaison contient deux fois le même run");
      }
      const variants = inspections.map(({ result }) => ({
        result,
        previewUrl: localImageUrl(result.outputPath),
      }));
      pendingOpen.current = expandFaithfulIntermediateVariants(variants).length >= 2;
      if (relocalized) relinkVariants(first.source, variants);
      else restoreVariants(first.source, variants);
      onRestored({
        outputRoot: last.outputRoot,
        result: last.result,
        source: first.source,
      });
    },
    [onRestored, relinkVariants, restoreVariants, storedComparison],
  );

  const restore = useCallback(async () => {
    if (!storedComparison || state.status === "working") return;
    dispatch({ type: "start", action: "restore" });
    try {
      await applyDirectories(storedComparison.runDirectories, false);
      dispatch({ type: "clear" });
    } catch (reason) {
      dispatch({
        type: "fail",
        error: `Comparaison non restaurée : ${errorMessage(reason)}`,
      });
    }
  }, [applyDirectories, state.status, storedComparison]);

  const relocalize = useCallback(async () => {
    if (!storedComparison || state.status === "working") return;
    const previousError =
      state.status === "failed"
        ? state.error
        : "Les preuves enregistrées ne sont plus accessibles à leur emplacement précédent.";
    dispatch({ type: "start", action: "relocalize" });
    try {
      const directories = await chooseComparisonRunDirectories();
      if (directories.length === 0) {
        dispatch({ type: "fail", error: previousError });
        return;
      }
      if (directories.length !== storedComparison.runDirectories.length) {
        throw new Error(
          `sélectionnez exactement ${storedComparison.runDirectories.length} dossier(s) de preuve`,
        );
      }
      await applyDirectories(directories, true);
      dispatch({ type: "clear" });
    } catch (reason) {
      dispatch({
        type: "fail",
        error: `Comparaison non relocalisée : ${errorMessage(reason)}`,
      });
    }
  }, [applyDirectories, state, storedComparison]);

  useEffect(() => {
    if (!pendingOpen.current) return;
    const trigger = comparisonButtonRef.current;
    if (!trigger) return;
    pendingOpen.current = false;
    onOpenComparison(trigger);
  }, [comparisonButtonRef, onOpenComparison, state.status]);

  return {
    clearRestoreState: useCallback(() => dispatch({ type: "clear" }), []),
    relocalize,
    restore,
    restoreError: state.status === "failed" ? state.error : null,
    relocalizing: state.status === "working" && state.action === "relocalize",
    restoring: state.status === "working" && state.action === "restore",
  };
}
