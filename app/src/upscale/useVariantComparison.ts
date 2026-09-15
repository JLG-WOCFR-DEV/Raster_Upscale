import { useCallback, useReducer, useRef, useState } from "react";

import {
  namedComparisonRoisForSource,
  parseNamedComparisonRois,
  retainAuditionComparisonRoi,
  type NamedComparisonRoi,
  type RetainAuditionComparisonRoiResult,
} from "./comparisonRois";
import type { AuditionPixelRect, PreparedImage, UpscaleVariant } from "./types";
import { appendUpscaleVariant } from "./variantHistory";
import {
  LAST_UPSCALE_COMPARISON_KEY,
  parseStoredVariantComparison,
  storedVariantComparison,
  type StoredVariantComparison,
} from "./variantPersistence";

interface VariantComparisonState {
  trigger: HTMLButtonElement | null;
  variants: UpscaleVariant[];
}

type VariantComparisonAction =
  | { type: "close" }
  | { type: "open"; trigger: HTMLButtonElement }
  | { type: "remember"; variant: UpscaleVariant }
  | { type: "restore"; variants: UpscaleVariant[] }
  | { type: "reset" };

function variantComparisonReducer(
  state: VariantComparisonState,
  action: VariantComparisonAction,
): VariantComparisonState {
  switch (action.type) {
    case "close":
      return { ...state, trigger: null };
    case "open":
      return { ...state, trigger: action.trigger };
    case "remember":
      return { ...state, variants: appendUpscaleVariant(state.variants, action.variant) };
    case "restore":
      return { trigger: null, variants: action.variants };
    case "reset":
      return { trigger: null, variants: [] };
  }
}

export function useVariantComparison(initialVariants: UpscaleVariant[] = []) {
  const [storedComparison, setStoredComparison] = useState<StoredVariantComparison | null>(() =>
    typeof window === "undefined"
      ? null
      : parseStoredVariantComparison(window.localStorage.getItem(LAST_UPSCALE_COMPARISON_KEY)),
  );
  const storedComparisonRef = useRef(storedComparison);
  const pendingAuditionRoisRef = useRef<{ sourcePath: string; rois: NamedComparisonRoi[] } | null>(
    null,
  );
  const [state, dispatch] = useReducer(variantComparisonReducer, {
    trigger: null,
    variants: initialVariants,
  });
  const closeComparison = useCallback(() => dispatch({ type: "close" }), []);
  const openComparison = useCallback(
    (trigger: HTMLButtonElement) => dispatch({ type: "open", trigger }),
    [],
  );
  const updateStoredComparison = useCallback((next: StoredVariantComparison | null) => {
    if (next) {
      window.localStorage.setItem(LAST_UPSCALE_COMPARISON_KEY, JSON.stringify(next));
    } else {
      window.localStorage.removeItem(LAST_UPSCALE_COMPARISON_KEY);
    }
    storedComparisonRef.current = next;
    setStoredComparison(next);
  }, []);
  const roisFor = useCallback((sourcePath: string) => {
    return namedComparisonRoisForSource(
      storedComparisonRef.current?.sourcePath ?? null,
      storedComparisonRef.current?.rois ?? [],
      pendingAuditionRoisRef.current?.sourcePath ?? null,
      pendingAuditionRoisRef.current?.rois ?? [],
      sourcePath,
    );
  }, []);
  const persist = useCallback(
    (source: PreparedImage, variants: UpscaleVariant[]) => {
      const rois = roisFor(source.path);
      const next = storedVariantComparison(source, variants, rois);
      if (next) {
        updateStoredComparison(next);
        if (pendingAuditionRoisRef.current?.sourcePath === source.path) {
          pendingAuditionRoisRef.current = null;
        }
      }
    },
    [roisFor, updateStoredComparison],
  );
  const rememberVariant = useCallback(
    (source: PreparedImage, variant: UpscaleVariant) => {
      const nextVariants = appendUpscaleVariant(state.variants, variant);
      dispatch({ type: "remember", variant });
      persist(source, nextVariants);
    },
    [persist, state.variants],
  );
  const restoreVariants = useCallback(
    (source: PreparedImage, variants: UpscaleVariant[]) => {
      dispatch({ type: "restore", variants });
      persist(source, variants);
    },
    [persist],
  );
  const relinkVariants = useCallback(
    (source: PreparedImage, variants: UpscaleVariant[]) => {
      dispatch({ type: "restore", variants });
      const next = storedVariantComparison(source, variants, roisFor(source.path));
      if (next) {
        updateStoredComparison(next);
        if (pendingAuditionRoisRef.current?.sourcePath === source.path) {
          pendingAuditionRoisRef.current = null;
        }
      }
    },
    [roisFor, updateStoredComparison],
  );
  const resetVariants = useCallback(() => {
    pendingAuditionRoisRef.current = null;
    dispatch({ type: "reset" });
  }, []);
  const saveComparisonRois = useCallback(
    (rois: readonly NamedComparisonRoi[]) => {
      const current = storedComparisonRef.current;
      if (!current) return;
      updateStoredComparison({ ...current, rois: parseNamedComparisonRois(rois) });
    },
    [updateStoredComparison],
  );
  const forgetStoredComparison = useCallback(() => {
    pendingAuditionRoisRef.current = null;
    updateStoredComparison(null);
  }, [updateStoredComparison]);
  const retainAuditionRoi = useCallback(
    (
      source: PreparedImage,
      roi: AuditionPixelRect,
      sourceWidth: number,
      sourceHeight: number,
      label?: string,
    ): RetainAuditionComparisonRoiResult => {
      const result = retainAuditionComparisonRoi(roisFor(source.path), {
        label,
        roi,
        sourceHeight,
        sourceWidth,
      });
      if (result.status !== "retained") return result;
      const stored = storedComparisonRef.current;
      if (stored && stored.sourcePath === source.path) {
        updateStoredComparison({ ...stored, rois: result.rois });
        if (pendingAuditionRoisRef.current?.sourcePath === source.path) {
          pendingAuditionRoisRef.current = null;
        }
      } else {
        pendingAuditionRoisRef.current = { sourcePath: source.path, rois: result.rois };
      }
      return result;
    },
    [roisFor, updateStoredComparison],
  );

  return {
    closeComparison,
    comparisonRois: storedComparison?.rois ?? [],
    comparisonTrigger: state.trigger,
    forgetStoredComparison,
    openComparison,
    rememberVariant,
    relinkVariants,
    resetVariants,
    restoreVariants,
    retainAuditionRoi,
    saveComparisonRois,
    storedComparison,
    variants: state.variants,
  };
}
