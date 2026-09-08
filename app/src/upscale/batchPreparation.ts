import type { PreparedImage } from "./types";

export const MAX_BATCH_IMAGES = 200;
export const BATCH_PREPARATION_CONCURRENCY = 4;

export interface BatchPreparationIssue {
  kind: "limit" | "prepare" | "inventory";
  message: string;
  path: string;
}

export interface BatchPreparationResult {
  accepted: PreparedImage[];
  issues: BatchPreparationIssue[];
}

function errorMessage(reason: unknown): string {
  if (reason instanceof Error) return reason.message;
  if (typeof reason === "string") return reason;
  return "Fichier inaccessible ou format non reconnu.";
}

export function uniqueBatchCandidates(
  paths: readonly string[],
  existingPaths: ReadonlySet<string>,
  capacity: number,
): { candidates: string[]; overflow: string[] } {
  const unique: string[] = [];
  const seen = new Set(existingPaths);
  for (const path of paths) {
    if (seen.has(path)) continue;
    seen.add(path);
    unique.push(path);
  }
  const boundedCapacity = Math.max(0, capacity);
  return {
    candidates: unique.slice(0, boundedCapacity),
    overflow: unique.slice(boundedCapacity),
  };
}

export async function prepareBatchImagePaths(
  paths: readonly string[],
  prepare: (path: string) => Promise<PreparedImage>,
  onProgress?: (completed: number, total: number) => void,
  concurrency = BATCH_PREPARATION_CONCURRENCY,
): Promise<BatchPreparationResult> {
  if (paths.length === 0) return { accepted: [], issues: [] };
  const results: Array<PreparedImage | BatchPreparationIssue | null> = Array.from(
    { length: paths.length },
    () => null,
  );
  const workerCount = Math.min(paths.length, Math.max(1, Math.floor(concurrency)));
  let cursor = 0;
  let completed = 0;

  async function worker() {
    while (cursor < paths.length) {
      const index = cursor;
      cursor += 1;
      const path = paths[index]!;
      try {
        results[index] = await prepare(path);
      } catch (reason) {
        results[index] = { kind: "prepare", message: errorMessage(reason), path };
      } finally {
        completed += 1;
        onProgress?.(completed, paths.length);
      }
    }
  }

  await Promise.all(Array.from({ length: workerCount }, () => worker()));
  return {
    accepted: results.filter(
      (entry): entry is PreparedImage => entry !== null && !("kind" in entry),
    ),
    issues: results.filter(
      (entry): entry is BatchPreparationIssue => entry !== null && "kind" in entry,
    ),
  };
}
