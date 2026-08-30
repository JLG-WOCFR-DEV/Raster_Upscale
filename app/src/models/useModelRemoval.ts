import { useCallback, useEffect, useRef, useState } from "react";

import { removeLocalModel } from "./io";
import type { ModelRemovalSnapshot } from "./types";

export type ModelRemovalState =
  | { status: "idle" }
  | { status: "removing"; modelId: string; requestId: number; showActivity: boolean }
  | { status: "succeeded"; result: ModelRemovalSnapshot }
  | { status: "failed"; modelId: string; message: string };

function errorMessage(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}

export function useModelRemoval(onRemoved: () => void | Promise<void>) {
  const requestId = useRef(0);
  const busy = useRef(false);
  const activityTimer = useRef<number | null>(null);
  const [state, setState] = useState<ModelRemovalState>({ status: "idle" });

  const remove = useCallback(
    async (modelId: string) => {
      if (busy.current) return;
      busy.current = true;
      const currentRequest = requestId.current + 1;
      requestId.current = currentRequest;
      setState({ status: "removing", modelId, requestId: currentRequest, showActivity: false });
      if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
      activityTimer.current = window.setTimeout(() => {
        setState((current) =>
          current.status === "removing" && current.requestId === currentRequest
            ? { ...current, showActivity: true }
            : current,
        );
      }, 200);
      try {
        const result = await removeLocalModel(modelId);
        if (requestId.current !== currentRequest) return;
        setState({ status: "succeeded", result });
        await onRemoved();
      } catch (reason) {
        if (requestId.current !== currentRequest) return;
        setState({
          status: "failed",
          modelId,
          message: `Suppression non confirmée : ${errorMessage(reason)}`,
        });
      } finally {
        if (requestId.current === currentRequest) busy.current = false;
        if (activityTimer.current !== null) {
          window.clearTimeout(activityTimer.current);
          activityTimer.current = null;
        }
      }
    },
    [onRemoved],
  );

  useEffect(
    () => () => {
      requestId.current += 1;
      busy.current = false;
      if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
    },
    [],
  );

  return { remove, state };
}
