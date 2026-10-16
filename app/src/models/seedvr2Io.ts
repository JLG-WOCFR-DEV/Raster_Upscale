import { Channel, invoke } from "@tauri-apps/api/core";

import type { UpscaleProgressEvent } from "../upscale/types";
import {
  readSeedvr2Plan,
  readSeedvr2Status,
  runtimeError,
  type Seedvr2Plan,
  type Seedvr2Status,
} from "./seedvr2Runtime";

export interface Seedvr2Overview {
  status: Seedvr2Status | null;
  statusError: string | null;
  plan: Seedvr2Plan | null;
  planError: string | null;
}

let inFlight: Promise<Seedvr2Overview> | null = null;

// Join a real native integrity read across refreshes and screen remounts. No polling.
export function readSeedvr2Overview(): Promise<Seedvr2Overview> {
  if (inFlight) return inFlight;
  const request = Promise.allSettled([
    invoke<unknown>("seedvr2_runtime_status").then(readSeedvr2Status),
    invoke<unknown>("seedvr2_runtime_plan").then(readSeedvr2Plan),
  ]).then(([status, plan]): Seedvr2Overview => ({
    status: status.status === "fulfilled" ? status.value : null,
    statusError: status.status === "rejected" ? runtimeError(status.reason) : null,
    plan: plan.status === "fulfilled" ? plan.value : null,
    planError: plan.status === "rejected" ? runtimeError(plan.reason) : null,
  }));
  inFlight = request;
  void request.finally(() => {
    if (inFlight === request) inFlight = null;
  });
  return request;
}

export function runSeedvr2Operation(
  action: "prepare" | "install",
  operationId: string,
  onProgress: (event: UpscaleProgressEvent) => void,
  acceptedLicenseSet?: string,
) {
  const onEvent = new Channel<UpscaleProgressEvent>();
  onEvent.onmessage = onProgress;
  return invoke<unknown>(
    action === "prepare" ? "prepare_seedvr2_runtime" : "install_seedvr2_runtime",
    { operationId, onEvent, ...(action === "install" ? { acceptedLicenseSet } : {}) },
  );
}

export function removeSeedvr2Runtime(removeDownloads: boolean) {
  return invoke<unknown>("remove_seedvr2_runtime", { removeDownloads });
}
