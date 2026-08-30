import { useCallback, useEffect, useRef, useState } from "react";

import { chooseLocalModelAsset, installLocalModelAsset } from "./io";
import type { ModelAssetInstallationSnapshot } from "./types";

export interface ModelAssetInstallRequest {
  modelId: string;
  assetId: string;
  acceptedLicense: string;
  replaceExisting: boolean;
}

export type ModelAssetInstallState =
  | { status: "idle" }
  | {
      status: "working";
      request: ModelAssetInstallRequest;
      requestId: number;
      phase: "choosing" | "verifying";
      showActivity: boolean;
    }
  | { status: "cancelled"; request: ModelAssetInstallRequest }
  | { status: "succeeded"; result: ModelAssetInstallationSnapshot }
  | { status: "failed"; request: ModelAssetInstallRequest; message: string };

function errorMessage(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}

export function useModelAssetInstall(onInstalled: () => void | Promise<void>) {
  const requestId = useRef(0);
  const busy = useRef(false);
  const activityTimer = useRef<number | null>(null);
  const [state, setState] = useState<ModelAssetInstallState>({ status: "idle" });

  const install = useCallback(
    async (request: ModelAssetInstallRequest) => {
      if (busy.current) return;
      busy.current = true;
      const currentRequest = requestId.current + 1;
      requestId.current = currentRequest;
      setState({
        status: "working",
        request,
        requestId: currentRequest,
        phase: "choosing",
        showActivity: false,
      });
      if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
      activityTimer.current = window.setTimeout(() => {
        setState((current) =>
          current.status === "working" && current.requestId === currentRequest
            ? { ...current, showActivity: true }
            : current,
        );
      }, 200);
      try {
        const sourcePath = await chooseLocalModelAsset();
        if (requestId.current !== currentRequest) return;
        if (!sourcePath) {
          setState({ status: "cancelled", request });
          return;
        }
        setState({
          status: "working",
          request,
          requestId: currentRequest,
          phase: "verifying",
          showActivity: true,
        });
        const result = await installLocalModelAsset({ ...request, sourcePath });
        if (requestId.current !== currentRequest) return;
        setState({ status: "succeeded", result });
        await onInstalled();
      } catch (reason) {
        if (requestId.current !== currentRequest) return;
        setState({
          status: "failed",
          request,
          message: `Asset non installé : ${errorMessage(reason)}`,
        });
      } finally {
        if (requestId.current === currentRequest) busy.current = false;
        if (activityTimer.current !== null) {
          window.clearTimeout(activityTimer.current);
          activityTimer.current = null;
        }
      }
    },
    [onInstalled],
  );

  useEffect(
    () => () => {
      requestId.current += 1;
      busy.current = false;
      if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
    },
    [],
  );

  return { install, state };
}
