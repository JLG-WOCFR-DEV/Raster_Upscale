import { describe, expect, it } from "vitest";

import {
  historyReplayBatchDirectory,
  historyReplayEligibility,
  initialHistoryReplayState,
} from "../src/evidence/historyReplay";
import type { EvidenceSummary } from "../src/evidence/types";

function summary(overrides: Partial<EvidenceSummary> = {}): EvidenceSummary {
  return {
    id: "run-local",
    kind: "run",
    relativePath: "batch-local/runs/run-local/run.json",
    schemaVersion: 6,
    status: "succeeded",
    createdAt: "2026-08-30T12:00:00Z",
    modelId: "lanczos",
    device: "cpu",
    dtype: "uint8",
    itemCount: null,
    ...overrides,
  };
}

describe("history replay contract", () => {
  it("resolves both a batch record and its nested run to the batch directory", () => {
    expect(historyReplayBatchDirectory(summary())).toBe("batch-local");
    expect(
      historyReplayBatchDirectory(
        summary({ relativePath: "batch-windows\\runs\\run-local\\run.json" }),
      ),
    ).toBe("batch-windows");
    expect(
      historyReplayBatchDirectory(
        summary({ kind: "batch", relativePath: "batch-local/batch.json" }),
      ),
    ).toBe("batch-local");
    expect(
      historyReplayBatchDirectory(summary({ kind: "batch", relativePath: "batch.json" })),
    ).toBe("");
  });

  it("only offers replay for completed batch or run records", () => {
    expect(historyReplayEligibility(summary())).toEqual({ eligible: true });
    expect(historyReplayEligibility(summary({ status: "failed" }))).toEqual({
      eligible: false,
      reason: "Ce traitement n’a pas de résultat réussi à rouvrir.",
    });
    expect(historyReplayEligibility(summary({ kind: "session" }))).toEqual({
      eligible: false,
      reason: "Sélectionne un run ou un batch mono-image terminé.",
    });
    expect(
      historyReplayEligibility(
        summary({ kind: "batch", relativePath: "batch-local/batch.json", itemCount: 3 }),
      ),
    ).toEqual({
      eligible: false,
      reason: "Ce batch contient plusieurs images. Sa reprise reste dans File d’attente.",
    });
  });

  it("fails closed when a run is not nested under a batch runs directory", () => {
    const historical = summary({ relativePath: "benchmarks/session/run.json" });
    expect(historyReplayBatchDirectory(historical)).toBeNull();
    expect(historyReplayEligibility(historical)).toEqual({
      eligible: false,
      reason: "Ce run historique n’est pas relié à un batch produit par l’app.",
    });
  });

  it("starts every history action in an explicit idle state", () => {
    expect(initialHistoryReplayState()).toEqual({ status: "idle" });
  });
});
