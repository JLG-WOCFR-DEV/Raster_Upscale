import { useCallback, useEffect, useRef, useState } from "react";

import { exportCommercialChallenge } from "./io";
import type { CommercialChallengeExport } from "./types";

export type CommercialChallengeExportState =
  | { status: "idle" }
  | { status: "exporting"; requestId: number; showActivity: boolean }
  | { status: "cancelled" }
  | { status: "succeeded"; challenge: CommercialChallengeExport }
  | { status: "failed"; message: string };

function errorMessage(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}

export function useCommercialChallengeExport() {
  const requestId = useRef(0);
  const activityTimer = useRef<number | null>(null);
  const [state, setState] = useState<CommercialChallengeExportState>({ status: "idle" });

  useEffect(
    () => () => {
      requestId.current += 1;
      if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
    },
    [],
  );

  const exportChallenge = useCallback(async () => {
    if (state.status === "exporting") return;
    const currentRequest = requestId.current + 1;
    requestId.current = currentRequest;
    setState({ status: "exporting", requestId: currentRequest, showActivity: false });
    if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
    activityTimer.current = window.setTimeout(() => {
      setState((current) =>
        current.status === "exporting" && current.requestId === currentRequest
          ? { ...current, showActivity: true }
          : current,
      );
    }, 200);
    try {
      const challenge = await exportCommercialChallenge();
      if (requestId.current !== currentRequest) return;
      setState(challenge ? { status: "succeeded", challenge } : { status: "cancelled" });
    } catch (reason) {
      if (requestId.current !== currentRequest) return;
      setState({
        status: "failed",
        message: `Challenge non créé : ${errorMessage(reason)}`,
      });
    } finally {
      if (activityTimer.current !== null) {
        window.clearTimeout(activityTimer.current);
        activityTimer.current = null;
      }
    }
  }, [state.status]);

  return { exportChallenge, state };
}
