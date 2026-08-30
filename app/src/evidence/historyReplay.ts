import { normalizePortablePath, recordDirectory } from "./contracts";
import type { EvidenceSummary } from "./types";
import type { UpscaleInspection } from "../upscale/types";

export type HistoryReplayAction = "open-result" | "prepare-again";

export type HistoryReplayState =
  | { status: "idle" }
  | {
      status: "verifying";
      action: HistoryReplayAction;
      recordPath: string;
      showActivity: boolean;
    }
  | {
      status: "failed";
      action: HistoryReplayAction;
      message: string;
      recordPath: string;
    };

export interface HistoryHandoff {
  requestId: string;
  action: HistoryReplayAction;
  inspection: UpscaleInspection;
}

export type HistoryReplayEligibility = { eligible: true } | { eligible: false; reason: string };

export function initialHistoryReplayState(): HistoryReplayState {
  return { status: "idle" };
}

export function historyReplayBatchDirectory(summary: EvidenceSummary): string | null {
  let normalized: string;
  try {
    normalized = normalizePortablePath(summary.relativePath);
  } catch {
    return null;
  }
  const segments = normalized.split("/");
  if (summary.kind === "batch") {
    if (segments.at(-1) !== "batch.json") return null;
    return recordDirectory(normalized);
  }
  if (summary.kind !== "run" || segments.at(-1) !== "run.json") return null;
  const runsIndex = segments.length - 3;
  if (runsIndex < 1 || segments[runsIndex] !== "runs") return null;
  return segments.slice(0, runsIndex).join("/");
}

export function historyReplayEligibility(summary: EvidenceSummary): HistoryReplayEligibility {
  if (summary.kind !== "run" && summary.kind !== "batch") {
    return { eligible: false, reason: "Sélectionne un run ou un batch mono-image terminé." };
  }
  if (summary.status !== "succeeded") {
    return { eligible: false, reason: "Ce traitement n’a pas de résultat réussi à rouvrir." };
  }
  if (summary.kind === "batch" && summary.itemCount !== null && summary.itemCount !== 1) {
    return {
      eligible: false,
      reason: "Ce batch contient plusieurs images. Sa reprise reste dans File d’attente.",
    };
  }
  if (historyReplayBatchDirectory(summary) === null) {
    return {
      eligible: false,
      reason: "Ce run historique n’est pas relié à un batch produit par l’app.",
    };
  }
  return { eligible: true };
}
