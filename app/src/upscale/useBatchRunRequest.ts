import { useCallback, type Dispatch, type SetStateAction } from "react";

import { batchProgressOutcome } from "./batchProgress";
import {
  itemFormatFlags,
  itemGeometryFlags,
  itemModelFlags,
  lanczosItemParamFlags,
} from "./batchItemIdentity";
import { executeUpscaleBatch } from "./io";
import type {
  OutputFormat,
  PreparedImage,
  UpscaleBatchResult,
  UpscaleDomain,
  UpscaleEngineId,
  UpscaleProgressEvent,
  UpscaleTreatmentProfile,
} from "./types";

export const LAST_BATCH_KEY = "raster-upscale:last-batch";
export type QueueState = "idle" | "preparing" | "running" | "pausing" | "cancelling";

export function batchQueueErrorMessage(reason: unknown): string {
  if (reason instanceof Error) return reason.message;
  if (typeof reason === "string") return reason;
  return "La file d’attente locale a échoué sans détail exploitable.";
}

export function useBatchRunRequest({
  busy,
  chooseDestination,
  domain,
  engineId,
  treatmentProfile,
  images,
  itemOverlayPaths,
  itemGeometryOverlayPaths,
  itemFormatOverlays,
  itemModelOverlayPaths,
  outputFormat,
  outputRoot,
  scale,
  setError,
  setImages,
  setOperationId,
  setProgress,
  setResult,
  setState,
  tauri,
}: {
  busy: boolean;
  chooseDestination: () => Promise<string | null>;
  domain: UpscaleDomain;
  engineId: UpscaleEngineId;
  treatmentProfile: UpscaleTreatmentProfile;
  images: PreparedImage[];
  itemOverlayPaths: ReadonlySet<string>;
  itemGeometryOverlayPaths: ReadonlySet<string>;
  itemFormatOverlays: ReadonlyMap<string, OutputFormat>;
  itemModelOverlayPaths: ReadonlySet<string>;
  outputFormat: OutputFormat;
  outputRoot: string | null;
  scale: 2 | 4;
  setError: Dispatch<SetStateAction<string | null>>;
  setImages: Dispatch<SetStateAction<PreparedImage[]>>;
  setOperationId: Dispatch<SetStateAction<string | null>>;
  setProgress: Dispatch<SetStateAction<UpscaleProgressEvent | null>>;
  setResult: Dispatch<SetStateAction<UpscaleBatchResult | null>>;
  setState: Dispatch<SetStateAction<QueueState>>;
  tauri: boolean;
}) {
  return useCallback(
    async (resumeBatch?: string, rerunItemIds: string[] = []) => {
      if (!tauri || busy) return;
      let request;
      if (resumeBatch) {
        request = { resumeBatch, rerunItemIds } as const;
      } else {
        if (!images.length) return;
        const destination = outputRoot ?? (await chooseDestination());
        if (!destination) return;
        request = {
          inputPaths: images.map((image) => image.path),
          outputRoot: destination,
          scale,
          outputFormat,
          engineId,
          domain,
          treatmentProfile,
          itemParameterOverlays: lanczosItemParamFlags(
            images.map((image) => image.path),
            itemOverlayPaths,
            engineId,
            treatmentProfile,
          ),
          itemGeometryOverlays: itemGeometryFlags(
            images.map((image) => image.path),
            itemGeometryOverlayPaths,
            scale,
          ),
          itemFormatOverlays: itemFormatFlags(
            images.map((image) => image.path),
            itemFormatOverlays,
            outputFormat,
          ),
          itemModelOverlays: itemModelFlags(
            images.map((image) => image.path),
            itemModelOverlayPaths,
            engineId,
          ),
        } as const;
      }
      const nextOperationId = crypto.randomUUID();
      setState("running");
      setOperationId(nextOperationId);
      setError(null);
      setProgress({
        operationId: nextOperationId,
        event: "started",
        phase: "launch",
        current: null,
        total: null,
        unit: null,
        elapsedSeconds: 0,
        phaseElapsedSeconds: 0,
        etaSeconds: null,
        etaIsEstimate: false,
        message: "Préparation de la file d’attente locale",
      });
      try {
        const nextResult = await executeUpscaleBatch(request, nextOperationId, (nextProgress) => {
          setProgress(nextProgress);
          const outcome = batchProgressOutcome(nextProgress.message);
          if (!outcome) return;
          setResult((current) =>
            current
              ? {
                  ...current,
                  items: current.items.map((item) =>
                    item.itemId === outcome.itemId
                      ? {
                          ...item,
                          status: outcome.status,
                          error: outcome.status === "succeeded" ? null : item.error,
                          attemptCount: item.attemptCount + 1,
                        }
                      : item,
                  ),
                }
              : current,
          );
        });
        setResult(nextResult);
        setImages([]);
        window.localStorage.setItem(LAST_BATCH_KEY, nextResult.batchDirectory);
      } catch (reason) {
        setError(batchQueueErrorMessage(reason));
      } finally {
        setState("idle");
        setOperationId(null);
      }
    },
    [
      busy,
      chooseDestination,
      domain,
      engineId,
      images,
      itemOverlayPaths,
      itemGeometryOverlayPaths,
      itemFormatOverlays,
      itemModelOverlayPaths,
      outputFormat,
      outputRoot,
      scale,
      setError,
      setImages,
      setOperationId,
      setProgress,
      setResult,
      setState,
      tauri,
      treatmentProfile,
    ],
  );
}
