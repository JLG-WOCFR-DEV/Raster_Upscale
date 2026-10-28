import { Channel, convertFileSrc, invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";

import { withOperationDeadline } from "../operationDeadline";
import type { BatchFolderInventory } from "./batchInventory";
import type { CoreItemIdentity } from "./batchItemIdentity";
import type { ComparisonPreview } from "./comparisonPreviews";
import type { MasterCrop } from "./masterCrop";
import type {
  AppBuildIdentity,
  AuditionRequest,
  AuditionResult,
  CommercialChallengeExport,
  CommercialChallengeImport,
  CommercialChallengeImportRequest,
  PreparedImage,
  RuntimeProbe,
  SupportDiagnosticExport,
  UpscaleBatchRequest,
  UpscaleBatchResult,
  UpscaleInspection,
  UpscaleOutputPlan,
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
const RUNTIME_DEADLINE_MS = 40_000;
const INSPECTION_DEADLINE_MS = 20_000;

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

export async function chooseInputDirectory(): Promise<string | null> {
  const selected = await open({
    title: "Ajouter un dossier d’images à la file d’attente locale",
    directory: true,
    multiple: false,
    recursive: true,
  });
  return typeof selected === "string" ? selected : null;
}

export async function inventoryBatchFolder(
  path: string,
  recursive: boolean,
): Promise<BatchFolderInventory> {
  return withOperationDeadline(
    invoke<BatchFolderInventory>("inventory_batch_folder", { path, recursive }),
    20_000,
    "L’inventaire du dossier n’a pas répondu après 20 secondes.",
  );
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

export async function chooseComparisonRunDirectories(): Promise<string[]> {
  const selected = await open({
    title: "Relocaliser les dossiers de preuve de la comparaison",
    directory: true,
    multiple: true,
    recursive: true,
  });
  if (Array.isArray(selected)) return selected;
  return typeof selected === "string" ? [selected] : [];
}

export async function prepareImage(path: string): Promise<PreparedImage> {
  return invoke<PreparedImage>("prepare_image", { path });
}

export async function assignBatchItemIds(paths: readonly string[]): Promise<CoreItemIdentity[]> {
  if (!paths.length) return [];
  return withOperationDeadline(
    invoke<CoreItemIdentity[]>("assign_batch_item_ids", { paths: [...paths] }),
    20_000,
    "L’attribution des identifiants d’item n’a pas répondu après 20 secondes.",
  );
}

export function probeRuntime(): Promise<RuntimeProbe> {
  if (!runtimeProbePromise) {
    const request = withOperationDeadline(
      invoke<RuntimeProbe>("probe_upscale_runtime"),
      RUNTIME_DEADLINE_MS,
      "Le runtime local n’a pas répondu après 40 secondes. Réparez-le puis réessayez.",
    );
    runtimeProbePromise = request;
    void request.catch(() => {
      if (runtimeProbePromise === request) runtimeProbePromise = null;
    });
  }
  return runtimeProbePromise;
}

export function repairRuntime(): Promise<RuntimeProbe> {
  invalidateRuntimeProbe();
  return withOperationDeadline(
    invoke<RuntimeProbe>("repair_upscale_runtime"),
    RUNTIME_DEADLINE_MS,
    "La réparation du runtime local n’a pas répondu après 40 secondes. Exportez le diagnostic si le problème persiste.",
  );
}

export async function previewUpscale(
  request: UpscaleRequest,
  operationId: string,
): Promise<UpscaleOutputPlan> {
  return withOperationDeadline(
    invoke<UpscaleOutputPlan>("preview_upscale", { request, operationId }),
    90_000,
    "La vérification de sortie n’a pas répondu. Vérifie le runtime local puis réessaie.",
  );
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

export async function executeAudition(
  request: AuditionRequest,
  operationId: string,
  onProgress: (event: UpscaleProgressEvent) => void,
): Promise<AuditionResult> {
  const onEvent = new Channel<UpscaleProgressEvent>();
  onEvent.onmessage = onProgress;
  return invoke<AuditionResult>("run_audition", { request, operationId, onEvent });
}

export async function inspectUpscaleBatch(path: string): Promise<UpscaleBatchResult> {
  return invoke<UpscaleBatchResult>("inspect_upscale_batch", { path });
}

export async function inspectUpscaleRun(path: string): Promise<UpscaleInspection> {
  return withOperationDeadline(
    invoke<UpscaleInspection>("inspect_upscale_run", { path }),
    INSPECTION_DEADLINE_MS,
    "La vérification des preuves n’a pas répondu après 20 secondes.",
  );
}

export async function discoverLatestUpscaleRun(
  candidatePath: string | null,
): Promise<UpscaleInspection | null> {
  return withOperationDeadline(
    invoke<UpscaleInspection | null>("discover_latest_upscale_run", { candidatePath }),
    INSPECTION_DEADLINE_MS,
    "La recherche du dernier résultat n’a pas répondu après 20 secondes.",
  );
}

export async function forgetLatestUpscaleRun(): Promise<boolean> {
  return withOperationDeadline(
    invoke<boolean>("forget_latest_upscale_run"),
    10_000,
    "L’oubli du raccourci local n’a pas répondu après 10 secondes.",
  );
}

export async function importUpscaleRecipe(): Promise<UpscaleRecipeSummary | null> {
  return invoke<UpscaleRecipeSummary | null>("import_upscale_recipe");
}

export async function exportUpscaleRecipe(
  engineId: UpscaleRecipeSummary["modelId"],
  domain: UpscaleRecipeSummary["domain"],
  treatmentProfile: UpscaleRecipeSummary["treatmentProfile"],
): Promise<UpscaleRecipeSummary | null> {
  return invoke<UpscaleRecipeSummary | null>("export_upscale_recipe", {
    engineId,
    domain,
    treatmentProfile,
  });
}

export async function readAppBuildIdentity(): Promise<AppBuildIdentity> {
  return invoke<AppBuildIdentity>("app_build_identity");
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

export async function importCommercialChallenge(
  request: CommercialChallengeImportRequest,
): Promise<CommercialChallengeImport | null> {
  return invoke<CommercialChallengeImport | null>("import_commercial_challenge", { ...request });
}

export async function prepareComparisonPreviews(paths: string[]): Promise<ComparisonPreview[]> {
  return invoke<ComparisonPreview[]>("prepare_comparison_previews", { paths });
}

export async function prepareMasterCrops(request: {
  centerX: number;
  centerY: number;
  height: number;
  paths: string[];
  width: number;
}): Promise<MasterCrop[]> {
  return invoke<MasterCrop[]>("prepare_master_crops", request);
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
