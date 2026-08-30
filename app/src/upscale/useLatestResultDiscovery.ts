import { useCallback, useEffect, useRef, useState } from "react";

import { discoverLatestUpscaleRun, forgetLatestUpscaleRun } from "./io";
import type { UpscaleInspection } from "./types";

export type LatestResultDiscoveryState =
  | { status: "idle" }
  | { status: "discovering"; requestId: number; showActivity: boolean }
  | { status: "empty" }
  | { status: "ready"; inspection: UpscaleInspection }
  | { status: "failed"; message: string }
  | { status: "forgetting"; requestId: number; showActivity: boolean };

function errorMessage(reason: unknown): string {
  if (reason instanceof Error) return reason.message;
  if (typeof reason === "string") return reason;
  return "La vérification locale a échoué sans détail exploitable.";
}

export function useLatestResultDiscovery({
  candidatePath,
  enabled,
  onForgotten,
}: {
  candidatePath: string | null;
  enabled: boolean;
  onForgotten: () => void;
}) {
  const requestId = useRef(0);
  const activityTimer = useRef<number | null>(null);
  const [state, setState] = useState<LatestResultDiscoveryState>({ status: "idle" });

  const clearTimer = useCallback(() => {
    if (activityTimer.current !== null) window.clearTimeout(activityTimer.current);
    activityTimer.current = null;
  }, []);

  const discover = useCallback(async () => {
    if (!enabled) return;
    const request = ++requestId.current;
    clearTimer();
    setState({ status: "discovering", requestId: request, showActivity: false });
    activityTimer.current = window.setTimeout(() => {
      activityTimer.current = null;
      setState((current) =>
        current.status === "discovering" && current.requestId === request
          ? { ...current, showActivity: true }
          : current,
      );
    }, 200);
    try {
      const inspection = await discoverLatestUpscaleRun(candidatePath);
      if (requestId.current !== request) return;
      setState(inspection ? { status: "ready", inspection } : { status: "empty" });
    } catch (reason) {
      if (requestId.current !== request) return;
      setState({ status: "failed", message: errorMessage(reason) });
    } finally {
      if (requestId.current === request) clearTimer();
    }
  }, [candidatePath, clearTimer, enabled]);

  useEffect(() => {
    if (!enabled) {
      requestId.current += 1;
      clearTimer();
      // Discovery is contextual to the empty Upscale surface.
      // oxlint-disable-next-line react/set-state-in-effect
      setState({ status: "idle" });
      return;
    }
    void discover();
    return () => {
      requestId.current += 1;
      clearTimer();
    };
  }, [clearTimer, discover, enabled]);

  useEffect(
    () => () => {
      requestId.current += 1;
      clearTimer();
    },
    [clearTimer],
  );

  const forget = useCallback(async () => {
    if (state.status === "forgetting" || state.status === "discovering") return;
    const request = ++requestId.current;
    clearTimer();
    setState({ status: "forgetting", requestId: request, showActivity: false });
    activityTimer.current = window.setTimeout(() => {
      activityTimer.current = null;
      setState((current) =>
        current.status === "forgetting" && current.requestId === request
          ? { ...current, showActivity: true }
          : current,
      );
    }, 200);
    try {
      await forgetLatestUpscaleRun();
      if (requestId.current !== request) return;
      onForgotten();
      setState({ status: "empty" });
    } catch (reason) {
      if (requestId.current !== request) return;
      setState({ status: "failed", message: `Raccourci non oublié : ${errorMessage(reason)}` });
    } finally {
      if (requestId.current === request) clearTimer();
    }
  }, [clearTimer, onForgotten, state.status]);

  return { discover, forget, state };
}
