import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { inspectDeliverySet, previewDeliverySet, runDeliverySet } from "./deliveryIo";
import {
  deliveryError,
  type DeliveryPlan,
  type DeliveryReceipt,
  type DeliveryRequest,
} from "./deliverySets";
import { cancelUpscale } from "./io";
import type { UpscaleProgressEvent } from "./types";

type DeliveryState =
  | { status: "idle"; error?: string }
  | { status: "checking" | "inspecting" }
  | { status: "planned"; plan: DeliveryPlan }
  | { status: "running"; plan: DeliveryPlan; progress: UpscaleProgressEvent | null }
  | { status: "completed"; receipt: DeliveryReceipt };

export function useDeliverySet(
  request: DeliveryRequest | null,
  runId: string,
  onReceipt: (receipt: DeliveryReceipt) => void,
) {
  const key = JSON.stringify(request);
  const latestKey = useRef(key);
  useLayoutEffect(() => {
    latestKey.current = key;
  }, [key]);
  const active = useRef<{ id: string; cancelled: boolean } | null>(null);
  const [versioned, setVersioned] = useState<{ key: string; state: DeliveryState }>({
    key,
    state: { status: "idle" },
  });
  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState<string | null>(null);
  if (versioned.key !== key) setVersioned({ key, state: { status: "idle" } });
  const state: DeliveryState = versioned.key === key ? versioned.state : { status: "idle" };
  const set = (next: DeliveryState) => {
    if (latestKey.current === key) setVersioned({ key, state: next });
  };
  useEffect(
    () => () => {
      if (active.current) void cancelUpscale(active.current.id).catch(() => undefined);
    },
    [],
  );

  const perform = async (kind: "verify" | "run" | "inspect", path?: string) => {
    if (active.current || (!request && kind !== "inspect")) return;
    const plan = state.status === "planned" ? state.plan : null;
    if (kind === "run" && !plan) return;
    const operation = { id: crypto.randomUUID(), cancelled: false };
    active.current = operation;
    setCancelling(false);
    setCancelError(null);
    set(
      kind === "run"
        ? { status: "running", plan: plan!, progress: null }
        : { status: kind === "inspect" ? "inspecting" : "checking" },
    );
    try {
      if (kind === "verify") {
        const preview = await previewDeliverySet(request!, operation.id);
        set(
          operation.cancelled
            ? { status: "idle", error: "Vérification annulée. Tu peux réessayer." }
            : { status: "planned", plan: preview },
        );
      } else {
        const receipt =
          kind === "inspect"
            ? await inspectDeliverySet(path!)
            : await runDeliverySet(request!, plan!.plan_hash, operation.id, (progress) => {
                if (progress.operationId === operation.id)
                  set({ status: "running", plan: plan!, progress });
              });
        if (receipt.record.plan.intent.master.run_id !== runId)
          throw new Error("Ces livrables appartiennent à un autre résultat.");
        set({ status: "completed", receipt });
        if (latestKey.current === key) onReceipt(receipt);
      }
    } catch (reason) {
      set({ status: "idle", error: deliveryError(reason) });
    } finally {
      active.current = null;
      setCancelling(false);
    }
  };
  const cancel = async () => {
    if (!active.current || state.status === "inspecting") return;
    const operation = active.current;
    operation.cancelled = true;
    setCancelling(true);
    try {
      await cancelUpscale(operation.id);
    } catch (reason) {
      operation.cancelled = false;
      setCancelling(false);
      setCancelError(deliveryError(reason));
    }
  };
  return {
    state,
    cancelling,
    cancelError,
    busy: ["checking", "running", "inspecting"].includes(state.status),
    verify: () => perform("verify"),
    run: () => perform("run"),
    inspect: (path: string) => perform("inspect", path),
    cancel,
    edit: () => set({ status: "idle" }),
  };
}
