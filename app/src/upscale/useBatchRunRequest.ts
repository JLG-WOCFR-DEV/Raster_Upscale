import { useCallback, type Dispatch, type SetStateAction } from "react";

import { batchProgressOutcome } from "./batchProgress";
import { batchDraftPreflight, blockingPreflightReason } from "./batchDraftPreflight";
import {
  applyCoreItemIds,
  itemFormatFlags,
  itemGeometryFlags,
  itemOrderFromImages,
  lanczosItemParamFlags,
  requireItemIds,
} from "./batchItemIdentity";
import { assignBatchItemIds, executeUpscaleBatch } from "./io";
import type {
  NewUpscaleBatchRequest,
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

export function buildNewBatchRequest({
  domain,
  engineId,
  images,
  itemFormatOverlays,
  itemGeometryOverlayPaths,
  itemOverlayPaths,
  outputFormat,
  outputRoot,
  scale,
  treatmentProfile,
}: {
  domain: UpscaleDomain;
  engineId: UpscaleEngineId;
  images: readonly PreparedImage[];
  itemFormatOverlays: ReadonlyMap<string, OutputFormat>;
  itemGeometryOverlayPaths: ReadonlySet<string>;
  itemOverlayPaths: ReadonlySet<string>;
  outputFormat: OutputFormat;
  outputRoot: string;
  scale: 2 | 4;
  treatmentProfile: UpscaleTreatmentProfile;
}): NewUpscaleBatchRequest {
  const ids = requireItemIds(images);
  return {
    inputPaths: images.map((image) => image.path),
    outputRoot,
    scale,
    outputFormat,
    engineId,
    domain,
    treatmentProfile,
    itemParameterOverlays: lanczosItemParamFlags(ids, itemOverlayPaths, engineId, treatmentProfile),
    itemGeometryOverlays: itemGeometryFlags(ids, itemGeometryOverlayPaths, scale),
    itemFormatOverlays: itemFormatFlags(ids, itemFormatOverlays, outputFormat),
    itemOrder: itemOrderFromImages(images),
  };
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
        const planIssues = batchDraftPreflight({
          images,
          batchScale: scale,
          batchFormat: outputFormat,
          formatOverlays: itemFormatOverlays,
        });
        const blocked = blockingPreflightReason(planIssues);
        if (blocked) {
          setError(blocked);
          return;
        }
        const assignments = await assignBatchItemIds(images.map((image) => image.path));
        const identified = applyCoreItemIds(images, assignments);
        request = buildNewBatchRequest({
          domain,
          engineId,
          images: identified,
          itemFormatOverlays,
          itemGeometryOverlayPaths,
          itemOverlayPaths,
          outputFormat,
          outputRoot: destination,
          scale,
          treatmentProfile,
        });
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
