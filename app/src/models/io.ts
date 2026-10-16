import { Channel, invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";

import { withOperationDeadline } from "../operationDeadline";
import { invalidateRuntimeProbe } from "../upscale/io";
import type {
  ModelAssetInstallationSnapshot,
  ModelCatalogSnapshot,
  ModelRemovalSnapshot,
  ModelVerificationSnapshot,
} from "./types";
import type { UpscaleProgressEvent } from "../upscale/types";

export async function listModelCatalog(): Promise<ModelCatalogSnapshot> {
  // Asset mutations refresh this inventory. Never reuse the processing probe
  // from before their runtime/weights changed, even when the inventory read fails.
  invalidateRuntimeProbe();
  return withOperationDeadline(
    invoke<ModelCatalogSnapshot>("list_model_catalog"),
    65_000,
    "Le catalogue local n’a pas répondu après 65 secondes. Réparez le runtime ou réessayez.",
  );
}

export async function verifyModelAssets(modelId: string): Promise<ModelVerificationSnapshot> {
  return invoke<ModelVerificationSnapshot>("verify_model_assets", { modelId });
}

export async function chooseLocalModelAsset(): Promise<string | null> {
  const selected = await open({
    title: "Choisir les poids déjà présents sur ce Mac",
    directory: false,
    multiple: false,
    filters: [{ name: "Poids safetensors", extensions: ["safetensors"] }],
  });
  return typeof selected === "string" ? selected : null;
}

export async function installLocalModelAsset(request: {
  modelId: string;
  assetId: string;
  acceptedLicense: string;
  sourcePath: string;
  replaceExisting: boolean;
}): Promise<ModelAssetInstallationSnapshot> {
  return invoke<ModelAssetInstallationSnapshot>("install_local_model_asset", request);
}

export async function downloadModelAsset(
  request: {
    modelId: string;
    assetId: string;
    acceptedLicense: string;
    replaceExisting: boolean;
  },
  operationId: string,
  onProgress: (event: UpscaleProgressEvent) => void,
): Promise<ModelAssetInstallationSnapshot> {
  const onEvent = new Channel<UpscaleProgressEvent>();
  onEvent.onmessage = onProgress;
  return invoke<ModelAssetInstallationSnapshot>("download_model_asset", {
    ...request,
    operationId,
    onEvent,
  });
}

export async function cancelModelDownload(operationId: string): Promise<boolean> {
  return invoke<boolean>("cancel_upscale", { operationId });
}

export async function removeLocalModel(modelId: string): Promise<ModelRemovalSnapshot> {
  return invoke<ModelRemovalSnapshot>("remove_local_model", { modelId });
}
