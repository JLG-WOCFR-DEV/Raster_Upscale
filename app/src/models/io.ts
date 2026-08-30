import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";

import type {
  ModelAssetInstallationSnapshot,
  ModelCatalogSnapshot,
  ModelVerificationSnapshot,
} from "./types";

export async function listModelCatalog(): Promise<ModelCatalogSnapshot> {
  return invoke<ModelCatalogSnapshot>("list_model_catalog");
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
}): Promise<ModelAssetInstallationSnapshot> {
  return invoke<ModelAssetInstallationSnapshot>("install_local_model_asset", request);
}
