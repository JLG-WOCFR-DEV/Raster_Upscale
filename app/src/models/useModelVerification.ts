import { useCallback, useEffect, useRef, useState } from "react";

import { verifyModelAssets } from "./io";
import type { ModelVerificationSnapshot } from "./types";

export type ModelVerificationState =
  | { status: "idle" }
  | { status: "verifying"; modelId: string; requestId: number; showActivity: boolean }
  | { status: "succeeded"; result: ModelVerificationSnapshot }
  | { status: "failed"; modelId: string; message: string };

function errorMessage(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}

export function useModelVerification(onVerified: () => void | Promise<void>) {
  const requestId = useRef(0);
  const busy = useRef(false);
  const activityTimer = useRef<number | null>(null);
  const [state, setState] = useState<ModelVerificationState>({ status: "idle" });

  const verify = useCallback(
    async (modelId: string) => {
      if (busy.current) return;
      busy.current = true;
      const currentRequest = requestId.current + 1;
      requestId.current = currentRequest;
      setState({ status: "verifying", modelId, requestId: currentRequest, showActivity: false });
      if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
      activityTimer.current = window.setTimeout(() => {
        setState((current) =>
          current.status === "verifying" && current.requestId === currentRequest
            ? { ...current, showActivity: true }
            : current,
        );
      }, 200);
      try {
        const result = await verifyModelAssets(modelId);
        if (requestId.current !== currentRequest) return;
        setState({ status: "succeeded", result });
        await onVerified();
      } catch (reason) {
        if (requestId.current !== currentRequest) return;
        setState({
          status: "failed",
          modelId,
          message: `Vérification interrompue : ${errorMessage(reason)}`,
        });
      } finally {
        if (requestId.current === currentRequest) busy.current = false;
        if (activityTimer.current !== null) {
          window.clearTimeout(activityTimer.current);
          activityTimer.current = null;
        }
      }
    },
    [onVerified],
  );

  useEffect(
    () => () => {
      requestId.current += 1;
      busy.current = false;
      if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
    },
    [],
  );

  return { state, verify };
}
