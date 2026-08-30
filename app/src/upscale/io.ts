import { Channel, convertFileSrc, invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";

import type { ComparisonPreview } from "./comparisonPreviews";
import type {
  CommercialChallengeExport,
  PreparedImage,
  RuntimeProbe,
  SupportDiagnosticExport,
  UpscaleBatchRequest,
  UpscaleBatchResult,
  UpscaleInspection,
  UpscaleRecipeSummary,
  UpscaleProgressEvent,
  UpscaleRequest,
  UpscaleResult,
} from "./types";

const imageFilters = [
  {
    name: "Images",
    extensions: ["bmp", "jpeg", "jpg", "png", "tif", "tiff", "webp"],
  },
];

let runtimeProbePromise: Promise<RuntimeProbe> | null = null;

export function invalidateRuntimeProbe(): void {
  runtimeProbePromise = null;
}

export async function chooseInputImage(): Promise<string | null> {
  const selected = await open({
    title: "Choisir une image à agrandir",
    directory: false,
    multiple: false,
    filters: imageFilters,
  });
  return typeof selected === "string" ? selected : null;
}

export async function chooseInputImages(): Promise<string[]> {
  const selected = await open({
    title: "Ajouter des images à la file d’attente locale",
    directory: false,
    multiple: true,
    filters: imageFilters,
  });
  if (Array.isArray(selected)) return selected;
  return typeof selected === "string" ? [selected] : [];
}

export async function chooseOutputDirectory(): Promise<string | null> {
  const selected = await open({
    title: "Choisir le dossier de destination",
    directory: true,
    multiple: false,
    recursive: true,
  });
  return typeof selected === "string" ? selected : null;
}

export async function chooseBatchDirectory(): Promise<string | null> {
  const selected = await open({
    title: "Choisir un dossier de file à reprendre",
    directory: true,
    multiple: false,
    recursive: true,
  });
  return typeof selected === "string" ? selected : null;
}

export async function prepareImage(path: string): Promise<PreparedImage> {
  return invoke<PreparedImage>("prepare_image", { path });
}

export function probeRuntime(): Promise<RuntimeProbe> {
  if (!runtimeProbePromise) {
    const request = invoke<RuntimeProbe>("probe_upscale_runtime");
    runtimeProbePromise = request;
    void request.catch(() => {
      if (runtimeProbePromise === request) runtimeProbePromise = null;
    });
  }
  return runtimeProbePromise;
}

export async function executeUpscale(
  request: UpscaleRequest,
  operationId: string,
  onProgress: (event: UpscaleProgressEvent) => void,
): Promise<UpscaleResult> {
  const onEvent = new Channel<UpscaleProgressEvent>();
  onEvent.onmessage = onProgress;
  return invoke<UpscaleResult>("run_upscale", { request, operationId, onEvent });
}

export async function executeUpscaleBatch(
  request: UpscaleBatchRequest,
  operationId: string,
  onProgress: (event: UpscaleProgressEvent) => void,
): Promise<UpscaleBatchResult> {
  const onEvent = new Channel<UpscaleProgressEvent>();
  onEvent.onmessage = onProgress;
  return invoke<UpscaleBatchResult>("run_upscale_batch", { request, operationId, onEvent });
}

export async function inspectUpscaleBatch(path: string): Promise<UpscaleBatchResult> {
  return invoke<UpscaleBatchResult>("inspect_upscale_batch", { path });
}

export async function inspectUpscaleRun(path: string): Promise<UpscaleInspection> {
  return invoke<UpscaleInspection>("inspect_upscale_run", { path });
}

export async function discoverLatestUpscaleRun(
  candidatePath: string | null,
): Promise<UpscaleInspection | null> {
  return invoke<UpscaleInspection | null>("discover_latest_upscale_run", { candidatePath });
}

export async function forgetLatestUpscaleRun(): Promise<boolean> {
  return invoke<boolean>("forget_latest_upscale_run");
}

export async function importUpscaleRecipe(): Promise<UpscaleRecipeSummary | null> {
  return invoke<UpscaleRecipeSummary | null>("import_upscale_recipe");
}

export async function exportUpscaleRecipe(
  engineId: UpscaleRecipeSummary["modelId"],
  domain: UpscaleRecipeSummary["domain"],
): Promise<UpscaleRecipeSummary | null> {
  return invoke<UpscaleRecipeSummary | null>("export_upscale_recipe", { engineId, domain });
}

export async function exportSupportDiagnostic(): Promise<SupportDiagnosticExport | null> {
  return invoke<SupportDiagnosticExport | null>("export_support_diagnostic");
}

export async function exportCommercialChallenge(): Promise<CommercialChallengeExport | null> {
  return invoke<CommercialChallengeExport | null>("export_commercial_challenge");
}

export async function revealCommercialChallenge(path: string): Promise<void> {
  await invoke("reveal_commercial_challenge", { path });
}

export async function prepareComparisonPreviews(paths: string[]): Promise<ComparisonPreview[]> {
  return invoke<ComparisonPreview[]>("prepare_comparison_previews", { paths });
}

export async function cancelUpscale(operationId: string): Promise<boolean> {
  return invoke<boolean>("cancel_upscale", { operationId });
}

export async function pauseUpscale(operationId: string): Promise<boolean> {
  return invoke<boolean>("pause_upscale", { operationId });
}

export async function revealOutput(path: string): Promise<void> {
  await invoke("reveal_output", { path });
}

export function localImageUrl(path: string): string {
  return convertFileSrc(path);
}
