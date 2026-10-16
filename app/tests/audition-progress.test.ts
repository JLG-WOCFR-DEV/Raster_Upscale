import { describe, expect, it } from "vitest";

import { auditionProgressView, nextElapsedSeconds } from "../src/upscale/auditionProgress";
import { progressPhase } from "../src/upscale/format";
import { applyAuditionTerminal, type AuditionState } from "../src/upscale/useAudition";
import type { AuditionResult, UpscaleProgressEvent } from "../src/upscale/types";

function progress(extra: Partial<UpscaleProgressEvent> = {}): UpscaleProgressEvent {
  return {
    operationId: "op-1",
    event: "progress",
    phase: "audition-candidates",
    current: 1,
    total: 2,
    unit: "candidates",
    elapsedSeconds: 12,
    phaseElapsedSeconds: 8,
    etaSeconds: 40,
    etaIsEstimate: true,
    message: "Fidèle : prêt",
    ...extra,
  };
}

const running = (
  extra: Partial<Extract<AuditionState, { status: "running" }>> = {},
): AuditionState => ({
  status: "running",
  operationId: "op-1",
  progress: progress(),
  cancelRequested: false,
  ...extra,
});

describe("audition progress copy", () => {
  it("names completed candidates from the candidates unit, not from an engine phase", () => {
    const view = auditionProgressView(progress());
    expect(view.candidateSummary).toBe("1 sur 2 traitements terminés");
    expect(view.elapsedLabel).toBe("12 s écoulées");
    expect(view.phaseLabel).toBe("Comparaison locale");
    expect(view.determinate).toBe(false);
    expect(progressPhase("audition-candidates").label).toBe("Comparaison locale");
  });

  it("does not treat inference counts as candidate indexes", () => {
    const view = auditionProgressView(
      progress({ phase: "inference", unit: "tiles", current: 1, total: 8, message: null }),
    );
    expect(view.candidateSummary).toBeNull();
    expect(view.determinate).toBe(true);
    expect(view.phaseLabel).toBe("Agrandissement");
  });

  it("stays indeterminate when the total is unknown", () => {
    const view = auditionProgressView(progress({ current: null, total: null, unit: "items" }));
    expect(view.candidateSummary).toBeNull();
    expect(view.determinate).toBe(false);
  });

  it("keeps elapsed seconds monotone when a later report is older", () => {
    expect(nextElapsedSeconds(15, 12, 0)).toBe(15);
    expect(nextElapsedSeconds(12, 12, 3)).toBe(15);
  });
});

describe("audition terminal publication", () => {
  const result = { candidates: [] } as unknown as AuditionResult;

  it("applies the current success and ignores a stale ready", () => {
    expect(applyAuditionTerminal(running(), "op-1", { status: "ready", result })).toEqual({
      status: "ready",
      result,
    });
    expect(applyAuditionTerminal(running(), "op-old", { status: "ready", result })).toEqual(
      running(),
    );
  });

  it("does not apply a late success after cancel was requested", () => {
    expect(
      applyAuditionTerminal(running({ cancelRequested: true }), "op-1", {
        status: "ready",
        result,
      }),
    ).toEqual({ status: "cancelled" });
  });

  it("keeps a refused cancel running, then can still fail the same operation", () => {
    const refused = running({ cancelRequested: false, cancelError: "refus" });
    expect(applyAuditionTerminal(refused, "op-1", { status: "failed", message: "boom" })).toEqual({
      status: "failed",
      message: "boom",
    });
  });

  it("ignores a stale failure after another operation started", () => {
    const next = running({ operationId: "op-2" });
    expect(applyAuditionTerminal(next, "op-1", { status: "failed", message: "old" })).toEqual(next);
  });
});
