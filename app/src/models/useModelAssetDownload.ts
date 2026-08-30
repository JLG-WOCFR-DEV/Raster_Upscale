import { useCallback, useEffect, useRef, useState } from "react";

import type { UpscaleProgressEvent } from "../upscale/types";
import { cancelModelDownload, downloadModelAsset } from "./io";
import type { ModelAssetInstallationSnapshot } from "./types";

export interface ModelAssetDownloadRequest {
  modelId: string;
  assetId: string;
  acceptedLicense: string;
  replaceExisting: boolean;
}

export type ModelAssetDownloadState =
  | { status: "idle" }
  | {
      status: "downloading";
      request: ModelAssetDownloadRequest;
      operationId: string;
      progress: UpscaleProgressEvent;
      cancelRequested: boolean;
      cancelError?: string;
    }
  | { status: "interrupted"; request: ModelAssetDownloadRequest; progress: UpscaleProgressEvent }
  | { status: "succeeded"; result: ModelAssetInstallationSnapshot }
  | {
      status: "failed";
      request: ModelAssetDownloadRequest;
      message: string;
      progress: UpscaleProgressEvent;
    };

interface ActiveDownload {
  operationId: string;
  cancelRequested: boolean;
}

function errorMessage(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}

function initialProgress(operationId: string): UpscaleProgressEvent {
  return {
    operationId,
    event: "started",
    phase: "download",
    current: 0,
    total: null,
    unit: "bytes",
    elapsedSeconds: 0,
    phaseElapsedSeconds: 0,
    etaSeconds: null,
    etaIsEstimate: false,
    message: "Préparation du téléchargement",
  };
}

export function useModelAssetDownload(onInstalled: () => void | Promise<void>) {
  const sequence = useRef(0);
  const active = useRef<ActiveDownload | null>(null);
  const [state, setState] = useState<ModelAssetDownloadState>({ status: "idle" });

  const download = useCallback(
    async (request: ModelAssetDownloadRequest) => {
      if (active.current) return;
      sequence.current += 1;
      const operationId = `model-download-${Date.now()}-${sequence.current}`;
      const progress = initialProgress(operationId);
      active.current = { operationId, cancelRequested: false };
      setState({
        status: "downloading",
        request,
        operationId,
        progress,
        cancelRequested: false,
      });
      let latestProgress = progress;
      try {
        const result = await downloadModelAsset(request, operationId, (event) => {
          if (active.current?.operationId !== operationId) return;
          latestProgress = event;
          setState((current) =>
            current.status === "downloading" && current.operationId === operationId
              ? { ...current, progress: event }
              : current,
          );
        });
        if (active.current?.operationId !== operationId) return;
        active.current = null;
        setState({ status: "succeeded", result });
        await onInstalled();
      } catch (reason) {
        if (active.current?.operationId !== operationId) return;
        const interrupted = active.current.cancelRequested;
        active.current = null;
        setState(
          interrupted
            ? { status: "interrupted", request, progress: latestProgress }
            : {
                status: "failed",
                request,
                progress: latestProgress,
                message: `Téléchargement impossible : ${errorMessage(reason)}`,
              },
        );
      }
    },
    [onInstalled],
  );

  const cancel = useCallback(async () => {
    const current = active.current;
    if (!current || current.cancelRequested) return;
    current.cancelRequested = true;
    setState((value) =>
      value.status === "downloading" && value.operationId === current.operationId
        ? { ...value, cancelRequested: true, cancelError: undefined }
        : value,
    );
    try {
      const accepted = await cancelModelDownload(current.operationId);
      if (!accepted) throw new Error("le traitement local n’est plus actif");
    } catch (reason) {
      current.cancelRequested = false;
      setState((value) =>
        value.status === "downloading" && value.operationId === current.operationId
          ? {
              ...value,
              cancelRequested: false,
              cancelError: `Interruption impossible : ${errorMessage(reason)}`,
            }
          : value,
      );
    }
  }, []);

  useEffect(
    () => () => {
      const current = active.current;
      active.current = null;
      if (current) void cancelModelDownload(current.operationId).catch(() => undefined);
    },
    [],
  );

  return { cancel, download, state };
}
