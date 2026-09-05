import { Channel, invoke } from "@tauri-apps/api/core";
import { withOperationDeadline } from "../operationDeadline";
import type { DeliveryPlan, DeliveryReceipt, DeliveryRequest } from "./deliverySets";
import type { UpscaleProgressEvent } from "./types";

export function previewDeliverySet(
  request: DeliveryRequest,
  operationId: string,
): Promise<DeliveryPlan> {
  return withOperationDeadline(
    invoke<DeliveryPlan>("preview_delivery_set", { request, operationId }),
    90_000,
    "La vérification des livrables n’a pas répondu. Vérifie le runtime puis réessaie.",
  );
}
export function runDeliverySet(
  request: DeliveryRequest,
  expectedPlanHash: string,
  operationId: string,
  progress: (event: UpscaleProgressEvent) => void,
): Promise<DeliveryReceipt> {
  const onEvent = new Channel<UpscaleProgressEvent>();
  onEvent.onmessage = progress;
  return invoke<DeliveryReceipt>("run_delivery_set", {
    request,
    expectedPlanHash,
    operationId,
    onEvent,
  });
}
export function inspectDeliverySet(path: string): Promise<DeliveryReceipt> {
  const directory = path.replace(/[\\/]delivery-set\.json$/, "");
  return withOperationDeadline(
    invoke<DeliveryReceipt>("inspect_delivery_set", { path: directory }),
    45_000,
    "La relecture des livrables n’a pas répondu. Les fichiers restent dans leur dossier.",
  );
}
