import { MAX_BATCH_IMAGES, type BatchPreparationIssue } from "./batchPreparation";

export interface BatchFolderInventoryItem {
  path: string;
  relativeSource: string;
}

export interface BatchFolderInventoryRejection {
  path: string;
  code: string;
  message: string;
}

export interface BatchFolderInventory {
  items: BatchFolderInventoryItem[];
  rejections: BatchFolderInventoryRejection[];
  truncated: boolean;
  recursive: boolean;
  limit: number;
  visited: number;
}

export function inventoryPreparationPlan(
  inventory: BatchFolderInventory,
  existingPaths: ReadonlySet<string>,
  remainingCapacity: number,
): {
  paths: string[];
  relativeSources: Map<string, string>;
  issues: BatchPreparationIssue[];
} {
  const issues: BatchPreparationIssue[] = inventory.rejections.map((rejection) => ({
    kind: rejection.code === "limit" ? "limit" : "inventory",
    message: rejection.message,
    path: rejection.path,
  }));
  const relativeSources = new Map<string, string>();
  const unique: string[] = [];
  const seen = new Set(existingPaths);
  for (const item of inventory.items) {
    if (seen.has(item.path)) continue;
    seen.add(item.path);
    unique.push(item.path);
    relativeSources.set(item.path, item.relativeSource);
  }
  const capacity = Math.max(0, remainingCapacity);
  for (const path of unique.slice(capacity)) {
    issues.push({
      kind: "limit",
      message: `Limite de ${MAX_BATCH_IMAGES} images atteinte.`,
      path,
    });
  }
  return {
    paths: unique.slice(0, capacity),
    relativeSources,
    issues,
  };
}
