import type { DeliveryReceipt } from "../upscale/deliverySets";
import { normalizePortablePath } from "./contracts";
import type { EvidenceSummary } from "./types";

export function deliveryReference(summary: EvidenceSummary): string {
  const date = summary.createdAt ? new Date(summary.createdAt) : null;
  const label =
    date && Number.isFinite(date.getTime())
      ? new Intl.DateTimeFormat("fr-FR", {
          day: "2-digit",
          month: "2-digit",
          year: "numeric",
          hour: "2-digit",
          minute: "2-digit",
          hour12: false,
        }).format(date)
      : "Date inconnue";
  return `${label} · ${summary.id.replace(/^delivery-/, "").slice(0, 8)}`;
}

export function deliveryRecordPath(summary: EvidenceSummary): string {
  const path = normalizePortablePath(summary.relativePath);
  if (summary.kind !== "delivery" || path.split("/").pop() !== "delivery-set.json") {
    throw new Error("Cette preuve n’est pas un journal de livraisons.");
  }
  return path;
}

export async function verifyLibraryDelivery(
  summary: EvidenceSummary,
  readReceipt: (relativePath: string) => Promise<DeliveryReceipt>,
): Promise<DeliveryReceipt> {
  const receipt = await readReceipt(deliveryRecordPath(summary));
  if (
    receipt.record.set_id !== summary.id ||
    receipt.record.plan.intent.master.run_id !== summary.delivery?.runId
  ) {
    throw new Error(
      "Le journal a changé depuis sa lecture. Rouvre le dossier pour actualiser la Bibliothèque.",
    );
  }
  if (receipt.record.status === "running" || receipt.inspection_error) {
    throw new Error(
      receipt.inspection_error ?? "L’export n’est pas terminé. Réessaie après sa fin.",
    );
  }
  return receipt;
}
