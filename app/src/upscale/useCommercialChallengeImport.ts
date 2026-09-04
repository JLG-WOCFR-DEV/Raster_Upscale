import { useCallback, useEffect, useRef, useState } from "react";

import { importCommercialChallenge } from "./io";
import type { CommercialChallengeImport, CommercialChallengeImportRequest } from "./types";

export type CommercialChallengeImportState =
  | { status: "idle" }
  | { status: "importing"; requestId: number; showActivity: boolean }
  | { status: "cancelled" }
  | { status: "succeeded"; session: CommercialChallengeImport }
  | { status: "failed"; message: string };

function errorMessage(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}

export function useCommercialChallengeImport() {
  const requestId = useRef(0);
  const activityTimer = useRef<number | null>(null);
  const [state, setState] = useState<CommercialChallengeImportState>({ status: "idle" });

  useEffect(
    () => () => {
      requestId.current += 1;
      if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
    },
    [],
  );

  const importChallenge = useCallback(
    async (request: CommercialChallengeImportRequest) => {
      if (state.status === "importing") return;
      const currentRequest = requestId.current + 1;
      requestId.current = currentRequest;
      setState({ status: "importing", requestId: currentRequest, showActivity: false });
      if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
      activityTimer.current = window.setTimeout(() => {
        setState((current) =>
          current.status === "importing" && current.requestId === currentRequest
            ? { ...current, showActivity: true }
            : current,
        );
      }, 200);
      try {
        const session = await importCommercialChallenge(request);
        if (requestId.current !== currentRequest) return;
        setState(session ? { status: "succeeded", session } : { status: "cancelled" });
      } catch (reason) {
        if (requestId.current !== currentRequest) return;
        setState({
          status: "failed",
          message: `Challenge non importé : ${errorMessage(reason)}`,
        });
      } finally {
        if (activityTimer.current !== null) {
          window.clearTimeout(activityTimer.current);
          activityTimer.current = null;
        }
      }
    },
    [state.status],
  );

  return { importChallenge, state };
}
