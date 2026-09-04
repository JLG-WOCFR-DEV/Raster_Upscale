import { useCallback, useEffect, useState } from "react";

import { invalidateRuntimeProbe, probeRuntime, repairRuntime } from "./io";
import type { RuntimeState } from "./types";

function runtimeErrorMessage(reason: unknown): string {
  if (reason instanceof Error) return reason.message;
  if (typeof reason === "string") return reason;
  return "La vérification locale a échoué sans détail exploitable.";
}

export function useRuntimeState(tauri: boolean): {
  retryRuntime: () => void;
  runtime: RuntimeState;
} {
  const [attempt, setAttempt] = useState(0);
  const [nextAction, setNextAction] = useState<"check" | "repair">("check");
  const [runtime, setRuntime] = useState<RuntimeState>(
    tauri
      ? { status: "checking", action: "check" }
      : { status: "unavailable", detail: "Le traitement réel s’exécute dans l’app macOS." },
  );

  useEffect(() => {
    if (!tauri) return;
    let cancelled = false;
    const request = nextAction === "repair" ? repairRuntime() : probeRuntime();
    request
      .then((probe) => {
        if (cancelled) return;
        setRuntime(
          probe.available
            ? { status: "ready", probe }
            : { status: "unavailable", detail: probe.detail },
        );
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setRuntime({ status: "unavailable", detail: runtimeErrorMessage(reason) });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [attempt, nextAction, tauri]);

  const retryRuntime = useCallback(() => {
    if (!tauri) return;
    const action = runtime.status === "unavailable" ? "repair" : "check";
    invalidateRuntimeProbe();
    setNextAction(action);
    setRuntime({ status: "checking", action });
    setAttempt((current) => current + 1);
  }, [runtime.status, tauri]);

  return { retryRuntime, runtime };
}
