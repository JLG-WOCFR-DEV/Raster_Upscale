import { useCallback, useMemo, useRef, useState } from "react";

import { cancelUpscale, executeAudition } from "./io";
import type {
  AuditionCandidateRequest,
  AuditionPixelRect,
  AuditionProfile,
  AuditionResult,
  UpscaleDomain,
  UpscaleProgressEvent,
} from "./types";

export interface AuditionProfileDetail {
  profile: AuditionProfile;
  label: string;
  detail: string;
  experimental: boolean;
}

export const AUDITION_PROFILE_DETAILS: readonly AuditionProfileDetail[] = [
  {
    profile: "lanczos-faithful",
    label: "Fidèle",
    detail: "Interpolation locale, sans accentuation.",
    experimental: false,
  },
  {
    profile: "lanczos-crisp",
    label: "Net",
    detail: "Même interpolation, avec une netteté mesurée.",
    experimental: false,
  },
  {
    profile: "seedvr2-balanced",
    label: "Photo IA",
    detail: "SeedVR2 local sur Apple Silicon, plus inventif.",
    experimental: true,
  },
];

export function auditionProfileForLabel(label: string): AuditionProfile | null {
  return AUDITION_PROFILE_DETAILS.find((item) => item.label === label)?.profile ?? null;
}

export type AuditionState =
  | { status: "idle" }
  | {
      status: "running";
      operationId: string;
      progress: UpscaleProgressEvent;
      cancelRequested: boolean;
      cancelError?: string;
    }
  | { status: "ready"; result: AuditionResult }
  | { status: "cancelled" }
  | { status: "failed"; message: string };

function errorMessage(reason: unknown): string {
  if (reason instanceof Error) return reason.message;
  if (typeof reason === "string") return reason;
  return "L’audition locale a échoué sans détail exploitable.";
}

function initialProgress(operationId: string): UpscaleProgressEvent {
  return {
    operationId,
    event: "started",
    phase: "launch",
    current: null,
    total: null,
    unit: null,
    elapsedSeconds: 0,
    phaseElapsedSeconds: 0,
    etaSeconds: null,
    etaIsEstimate: false,
    message: null,
  };
}

function orderedProfiles(profiles: ReadonlySet<AuditionProfile>): AuditionProfile[] {
  return AUDITION_PROFILE_DETAILS.flatMap((item) =>
    profiles.has(item.profile) ? [item.profile] : [],
  );
}

function candidateRequests(
  profiles: ReadonlySet<AuditionProfile>,
  domain: UpscaleDomain,
): AuditionCandidateRequest[] {
  return AUDITION_PROFILE_DETAILS.flatMap((item) =>
    profiles.has(item.profile) ? [{ label: item.label, profile: item.profile, domain }] : [],
  );
}

export function useAudition({
  domain,
  inputPath,
  roi,
  runtimeReady,
  scale,
}: {
  domain: UpscaleDomain;
  inputPath: string;
  roi: AuditionPixelRect;
  runtimeReady: boolean;
  scale: 2 | 4;
}) {
  const [profiles, setProfiles] = useState<AuditionProfile[]>([
    "lanczos-faithful",
    "lanczos-crisp",
  ]);
  const [state, setState] = useState<AuditionState>({ status: "idle" });
  const cancelled = useRef(new Set<string>());
  const profileSet = useMemo(() => new Set(profiles), [profiles]);

  const invalidateResult = useCallback(() => {
    setState((current) => (current.status === "running" ? current : { status: "idle" }));
  }, []);

  const toggleProfile = useCallback(
    (profile: AuditionProfile) => {
      setProfiles((current) => {
        const next = new Set(current);
        if (next.has(profile)) next.delete(profile);
        else if (next.size < 3) next.add(profile);
        return orderedProfiles(next);
      });
      invalidateResult();
    },
    [invalidateResult],
  );

  const run = useCallback(async () => {
    if (profileSet.size < 2 || !runtimeReady) return;
    const operationId = crypto.randomUUID();
    setState({
      status: "running",
      operationId,
      progress: initialProgress(operationId),
      cancelRequested: false,
    });
    try {
      const result = await executeAudition(
        {
          inputPath,
          scale,
          roi,
          contextPixels: 64,
          candidates: candidateRequests(profileSet, domain),
        },
        operationId,
        (progress) => {
          setState((current) =>
            current.status === "running" && current.operationId === operationId
              ? { ...current, progress }
              : current,
          );
        },
      );
      cancelled.current.delete(operationId);
      setState({ status: "ready", result });
    } catch (reason) {
      const wasCancelled = cancelled.current.delete(operationId);
      setState(
        wasCancelled
          ? { status: "cancelled" }
          : { status: "failed", message: errorMessage(reason) },
      );
    }
  }, [domain, inputPath, profileSet, roi, runtimeReady, scale]);

  const cancel = useCallback(async () => {
    if (state.status !== "running" || state.cancelRequested) return;
    const operationId = state.operationId;
    cancelled.current.add(operationId);
    setState({ ...state, cancelRequested: true, cancelError: undefined });
    try {
      const accepted = await cancelUpscale(operationId);
      if (accepted) return;
      cancelled.current.delete(operationId);
      setState((current) =>
        current.status === "running" && current.operationId === operationId
          ? { ...current, cancelRequested: false }
          : current,
      );
    } catch (reason) {
      cancelled.current.delete(operationId);
      setState((current) =>
        current.status === "running" && current.operationId === operationId
          ? { ...current, cancelRequested: false, cancelError: errorMessage(reason) }
          : current,
      );
    }
  }, [state]);

  return {
    cancel,
    invalidateResult,
    profileSet,
    profiles,
    restart: () => setState({ status: "idle" }),
    run,
    running: state.status === "running",
    state,
    toggleProfile,
  };
}
