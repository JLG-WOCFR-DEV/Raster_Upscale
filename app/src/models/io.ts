import { invoke } from "@tauri-apps/api/core";

import type { ModelCatalogSnapshot } from "./types";

export async function listModelCatalog(): Promise<ModelCatalogSnapshot> {
  return invoke<ModelCatalogSnapshot>("list_model_catalog");
}
