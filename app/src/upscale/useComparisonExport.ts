import { useCallback, useRef, useState, type RefObject } from "react";

import {
  comparisonPaneLabel,
  saveComparisonPng,
  type ComparisonDisplayMode,
} from "./comparisonExport";
import { fileName } from "./format";
import { presetLabelForRecipe } from "./presets";
import type { UpscaleVariant } from "./types";

export type ComparisonExportState =
  | { status: "idle" }
  | { status: "exporting" }
  | { status: "cancelled" }
  | { status: "succeeded"; fileName: string }
  | { status: "failed"; message: string };

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

export function useComparisonExport({
  mode,
  sourceFileName,
  variants,
  viewports,
  zoom,
}: {
  mode: ComparisonDisplayMode;
  sourceFileName: string;
  variants: readonly UpscaleVariant[];
  viewports: RefObject<Array<HTMLElement | null>>;
  zoom: number;
}) {
  const images = useRef<Array<HTMLImageElement | null>>([]);
  const differenceReferences = useRef<Array<HTMLImageElement | null>>([]);
  const [exportState, setExportState] = useState<ComparisonExportState>({ status: "idle" });

  const attachImage = useCallback((index: number, image: HTMLImageElement | null) => {
    images.current[index] = image;
  }, []);

  const attachDifferenceReference = useCallback((index: number, image: HTMLImageElement | null) => {
    differenceReferences.current[index] = image;
  }, []);

  const resetExportState = useCallback(() => {
    setExportState((current) => (current.status === "idle" ? current : { status: "idle" }));
  }, []);

  const exportCurrentView = useCallback(async () => {
    if (exportState.status === "exporting") return;
    setExportState({ status: "exporting" });
    try {
      const panes = variants.map((variant, index) => {
        const image = images.current[index];
        const viewport = viewports.current[index];
        if (!image || !viewport) {
          throw new Error(`La version ${index + 1} n’est pas encore prête.`);
        }
        const result = variant.result;
        const previewPath = variant.previewPath ?? result.outputPath;
        return {
          detail: `${presetLabelForRecipe(result.engineId, result.domain, result.intent)} · ${result.outputWidth} × ${result.outputHeight} px · ${fileName(result.outputPath)}`,
          differenceReference: differenceReferences.current[index] ?? null,
          differenceReferencePath:
            mode === "differences" && index > 0
              ? (variants[0]?.previewPath ?? variants[0]?.result.outputPath ?? null)
              : null,
          image,
          imagePath: previewPath,
          label: comparisonPaneLabel(index, mode),
          runId: result.runId,
          viewport,
        };
      });
      const savedPath = await saveComparisonPng({ mode, panes, sourceFileName, zoom });
      setExportState(
        savedPath
          ? { status: "succeeded", fileName: fileName(savedPath) }
          : { status: "cancelled" },
      );
    } catch (error) {
      setExportState({ status: "failed", message: errorMessage(error) });
    }
  }, [exportState.status, mode, sourceFileName, variants, viewports, zoom]);

  return {
    attachDifferenceReference,
    attachImage,
    exportCurrentView,
    exportState,
    resetExportState,
  };
}
