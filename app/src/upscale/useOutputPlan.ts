import { useRef, useState } from "react";
import { cancelUpscale, previewUpscale } from "./io";
import type { UpscaleOutputPlan, UpscaleRequest } from "./types";

export function outputPlanKey(request: UpscaleRequest | null, context = ""): string {
  return JSON.stringify({ request, context });
}

export function useOutputPlan(request: UpscaleRequest | null, context: string) {
  const key = outputPlanKey(request, context);
  const active = useRef<{ id: string; cancelled: boolean } | null>(null);
  const [checking, setChecking] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [state, setState] = useState<{
    key: string;
    id: string | null;
    plan: UpscaleOutputPlan | null;
    error: string | null;
  }>({ key, id: null, plan: null, error: null });
  // Reset at render, not in an effect: stale approvals must never survive even one frame.
  if (state.key !== key) setState({ key, id: null, plan: null, error: null });
  const current = state.key === key ? state : null;

  const verify = async (target: UpscaleRequest) => {
    if (active.current) return;
    setChecking(true);
    const id = crypto.randomUUID();
    const operation = { id, cancelled: false };
    active.current = operation;
    setCancelling(false);
    const targetKey = outputPlanKey(target, context);
    setState({ key: targetKey, id, plan: null, error: null });
    try {
      const plan = await previewUpscale(target, id);
      setState((latest) =>
        latest.id === id && latest.key === targetKey
          ? operation.cancelled
            ? { ...latest, error: "Vérification annulée. Tu peux réessayer." }
            : { ...latest, plan }
          : latest,
      );
    } catch (reason) {
      setState((latest) =>
        latest.id === id && latest.key === targetKey
          ? {
              ...latest,
              error: operation.cancelled
                ? "Vérification annulée. Tu peux réessayer."
                : reason instanceof Error
                  ? reason.message
                  : String(reason),
            }
          : latest,
      );
    } finally {
      active.current = null;
      setChecking(false);
      setCancelling(false);
    }
  };
  const cancel = async () => {
    const operation = active.current;
    if (!operation || operation.cancelled) return;
    operation.cancelled = true;
    setCancelling(true);
    try {
      await cancelUpscale(operation.id);
    } catch (reason) {
      if (active.current === operation) {
        operation.cancelled = false;
        setCancelling(false);
        setState((latest) => ({ ...latest, error: `Annulation impossible : ${String(reason)}` }));
      }
    }
  };
  return {
    plan: current?.plan ?? null,
    error: current?.error ?? null,
    checking,
    cancelling,
    verify,
    cancel,
  };
}
