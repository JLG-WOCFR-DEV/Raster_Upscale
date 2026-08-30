import { useCallback, useReducer, useState } from "react";

import type { PreparedImage, UpscaleVariant } from "./types";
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

export function useVariantComparison() {
  const [storedComparison, setStoredComparison] = useState<StoredVariantComparison | null>(() =>
    typeof window === "undefined"
      ? null
      : parseStoredVariantComparison(window.localStorage.getItem(LAST_UPSCALE_COMPARISON_KEY)),
  );
  const [state, dispatch] = useReducer(variantComparisonReducer, {
    trigger: null,
    variants: [],
  });
  const closeComparison = useCallback(() => dispatch({ type: "close" }), []);
  const openComparison = useCallback(
    (trigger: HTMLButtonElement) => dispatch({ type: "open", trigger }),
    [],
  );
  const persist = useCallback((source: PreparedImage, variants: UpscaleVariant[]) => {
    const next = storedVariantComparison(source, variants);
    if (!next) return;
    window.localStorage.setItem(LAST_UPSCALE_COMPARISON_KEY, JSON.stringify(next));
    setStoredComparison(next);
  }, []);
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
  const resetVariants = useCallback(() => {
    dispatch({ type: "reset" });
  }, []);
  const forgetStoredComparison = useCallback(() => {
    window.localStorage.removeItem(LAST_UPSCALE_COMPARISON_KEY);
    setStoredComparison(null);
  }, []);

  return {
    closeComparison,
    comparisonTrigger: state.trigger,
    forgetStoredComparison,
    openComparison,
    rememberVariant,
    resetVariants,
    restoreVariants,
    storedComparison,
    variants: state.variants,
  };
}
