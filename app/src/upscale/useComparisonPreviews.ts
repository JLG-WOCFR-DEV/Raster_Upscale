import { useCallback, useEffect, useState } from "react";

import { isTauriRuntime } from "../tauriRuntime";
import {
  applyComparisonPreviews,
  comparisonPreviewNotice,
  type ComparisonPreview,
} from "./comparisonPreviews";
import { localImageUrl, prepareComparisonPreviews } from "./io";
import type { UpscaleVariant } from "./types";

export type ComparisonPreviewState =
  | { status: "preparing"; showActivity: boolean }
  | {
      status: "ready";
      notice: string | null;
      previews: ComparisonPreview[];
      variants: UpscaleVariant[];
    }
  | { status: "failed"; message: string };

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function browserPreviews(variants: readonly UpscaleVariant[]): ComparisonPreview[] {
  return variants.map(({ previewPath, result }) => ({
    cacheHit: false,
    optimized: false,
    previewHeight: result.outputHeight,
    previewPath: previewPath ?? result.outputPath,
    previewWidth: result.outputWidth,
    sourceHeight: result.outputHeight,
    sourcePath: result.outputPath,
    sourceWidth: result.outputWidth,
  }));
}

export function useComparisonPreviews(variants: readonly UpscaleVariant[]) {
  const tauri = isTauriRuntime();
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<ComparisonPreviewState>({
    status: "preparing",
    showActivity: false,
  });

  useEffect(() => {
    let active = true;
    let activityTimer: number | null = window.setTimeout(() => {
      activityTimer = null;
      if (active) setState({ status: "preparing", showActivity: true });
    }, 200);
    const run = async () => {
      try {
        const previews = tauri
          ? await prepareComparisonPreviews(variants.map(({ result }) => result.outputPath))
          : browserPreviews(variants);
        const preparedVariants = applyComparisonPreviews(
          variants,
          previews,
          tauri
            ? localImageUrl
            : (path) =>
                variants.find(
                  ({ previewPath, result }) => (previewPath ?? result.outputPath) === path,
                )?.previewUrl ?? path,
        );
        if (!active) return;
        if (activityTimer !== null) window.clearTimeout(activityTimer);
        setState({
          status: "ready",
          notice: comparisonPreviewNotice(
            previews,
            variants.some((variant) => variant.result.outputBitDepth === 16),
          ),
          previews,
          variants: preparedVariants,
        });
      } catch (error) {
        if (!active) return;
        if (activityTimer !== null) window.clearTimeout(activityTimer);
        setState({ status: "failed", message: errorMessage(error) });
      }
    };
    void run();
    return () => {
      active = false;
      if (activityTimer !== null) window.clearTimeout(activityTimer);
    };
  }, [attempt, tauri, variants]);

  const retry = useCallback(() => {
    setState({ status: "preparing", showActivity: false });
    setAttempt((current) => current + 1);
  }, []);

  return {
    retry,
    state,
  };
}
