import { useCallback, useReducer } from "react";

import type { UpscaleVariant } from "./types";
import { appendUpscaleVariant } from "./variantHistory";

interface VariantComparisonState {
  trigger: HTMLButtonElement | null;
  variants: UpscaleVariant[];
}

type VariantComparisonAction =
  | { type: "close" }
  | { type: "open"; trigger: HTMLButtonElement }
  | { type: "remember"; variant: UpscaleVariant }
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
    case "reset":
      return { trigger: null, variants: [] };
  }
}

export function useVariantComparison() {
  const [state, dispatch] = useReducer(variantComparisonReducer, {
    trigger: null,
    variants: [],
  });
  const closeComparison = useCallback(() => dispatch({ type: "close" }), []);
  const openComparison = useCallback(
    (trigger: HTMLButtonElement) => dispatch({ type: "open", trigger }),
    [],
  );
  const rememberVariant = useCallback(
    (variant: UpscaleVariant) => dispatch({ type: "remember", variant }),
    [],
  );
  const resetVariants = useCallback(() => dispatch({ type: "reset" }), []);

  return {
    closeComparison,
    comparisonTrigger: state.trigger,
    openComparison,
    rememberVariant,
    resetVariants,
    variants: state.variants,
  };
}
