import { formatProgressDuration, progressPhase } from "./format";
import type { UpscaleProgressEvent } from "./types";

export type AuditionProgressView = {
  candidateSummary: string | null;
  determinate: boolean;
  elapsedLabel: string;
  message: string | null;
  phaseDetail: string;
  phaseLabel: string;
};

export function nextElapsedSeconds(
  displayed: number,
  reported: number | null,
  extrasSinceReport: number,
): number {
  const candidate = Math.max(0, reported ?? 0) + Math.max(0, extrasSinceReport);
  return Math.max(displayed, candidate);
}

export function auditionProgressView(progress: UpscaleProgressEvent): AuditionProgressView {
  const phase = progressPhase(progress.phase);
  const elapsed = Math.max(0, progress.elapsedSeconds ?? 0);
  const candidateSummary =
    progress.unit === "candidates" && progress.total !== null && progress.total > 0
      ? progress.current === null
        ? `${progress.total} traitements locaux`
        : `${Math.min(progress.current, progress.total)} sur ${progress.total} traitements terminés`
      : null;
  return {
    candidateSummary,
    determinate:
      progress.unit !== "candidates" &&
      progress.current !== null &&
      progress.total !== null &&
      progress.total > 0,
    elapsedLabel: `${formatProgressDuration(elapsed)} écoulées`,
    message: progress.message,
    phaseDetail: phase.detail,
    phaseLabel: phase.label,
  };
}
