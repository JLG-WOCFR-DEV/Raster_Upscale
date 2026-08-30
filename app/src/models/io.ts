import { invoke } from "@tauri-apps/api/core";

import type { ModelCatalogSnapshot, ModelVerificationSnapshot } from "./types";

export async function listModelCatalog(): Promise<ModelCatalogSnapshot> {
  return invoke<ModelCatalogSnapshot>("list_model_catalog");
}

export async function verifyModelAssets(modelId: string): Promise<ModelVerificationSnapshot> {
  return invoke<ModelVerificationSnapshot>("verify_model_assets", { modelId });
}
