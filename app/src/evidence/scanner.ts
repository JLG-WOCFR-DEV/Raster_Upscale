import { RECORD_CONTRACTS, summarizeEvidenceRecord } from "./contracts";
import type { EvidenceFileSystem, EvidenceIndex, EvidenceSummary, EvidenceWarning } from "./types";

const MAX_DEPTH = 12;
const MAX_ENTRIES = 12_000;
const MAX_RECORDS = 750;
const MAX_JSON_BYTES = 8 * 1024 * 1024;

interface PendingDirectory {
  absolutePath: string;
  relativePath: string;
  depth: number;
}

function warning(relativePath: string, error: unknown): EvidenceWarning {
  return {
    relativePath,
    message: error instanceof Error ? error.message : String(error),
  };
}

function rootLabel(path: string): string {
  const normalized = path.replaceAll("\\", "/").replace(/\/+$/, "");
  return normalized.split("/").pop() || path;
}

function parseJson(text: string): unknown {
  try {
    return JSON.parse(text) as unknown;
  } catch (error) {
    throw new Error(error instanceof Error ? `JSON invalide : ${error.message}` : "JSON invalide");
  }
}

export async function scanEvidenceRoot(
  rootPath: string,
  fileSystem: EvidenceFileSystem,
): Promise<EvidenceIndex> {
  const records: EvidenceSummary[] = [];
  const warnings: EvidenceWarning[] = [];
  const pending: PendingDirectory[] = [{ absolutePath: rootPath, relativePath: "", depth: 0 }];
  let visitedEntries = 0;
  let truncated = false;

  while (pending.length > 0 && records.length < MAX_RECORDS) {
    const current = pending.pop();
    if (!current) break;
    if (current.depth > MAX_DEPTH) {
      warnings.push(
        warning(current.relativePath || ".", `profondeur maximale ${MAX_DEPTH} atteinte`),
      );
      continue;
    }

    let entries;
    try {
      entries = await fileSystem.readDir(current.absolutePath);
    } catch (error) {
      warnings.push(warning(current.relativePath || ".", error));
      continue;
    }

    const remainingEntries = MAX_ENTRIES - visitedEntries;
    const boundedEntries = entries.slice(0, Math.max(remainingEntries, 0));
    visitedEntries += boundedEntries.length;
    if (boundedEntries.length < entries.length) truncated = true;

    const resolvedEntriesWithSymlinks = await Promise.all(
      boundedEntries.map(async (entry) =>
        entry.isSymlink
          ? null
          : {
              entry,
              relativePath: current.relativePath
                ? `${current.relativePath}/${entry.name}`
                : entry.name,
              absolutePath: await fileSystem.join(current.absolutePath, entry.name),
            },
      ),
    );
    const resolvedEntries = resolvedEntriesWithSymlinks.filter((entry) => entry !== null);

    for (const resolved of resolvedEntries) {
      if (resolved.entry.isDirectory) {
        pending.push({
          absolutePath: resolved.absolutePath,
          relativePath: resolved.relativePath,
          depth: current.depth + 1,
        });
      }
    }

    const recordCandidates = resolvedEntries
      .filter(({ entry }) => entry.isFile && Boolean(RECORD_CONTRACTS[entry.name]))
      .slice(0, Math.max(MAX_RECORDS - records.length, 0));
    const recordResults = await Promise.all(
      recordCandidates.map(async ({ entry, absolutePath, relativePath }) => {
        try {
          const metadata = await fileSystem.stat(absolutePath);
          if (metadata.size > MAX_JSON_BYTES) {
            throw new Error(`record supérieur à la limite de ${MAX_JSON_BYTES / 1024 / 1024} Mio`);
          }
          const raw = parseJson(await fileSystem.readTextFile(absolutePath));
          return { record: summarizeEvidenceRecord(entry.name, relativePath, raw), warning: null };
        } catch (error) {
          return { record: null, warning: warning(relativePath, error) };
        }
      }),
    );
    records.push(...recordResults.flatMap((result) => (result.record ? [result.record] : [])));
    warnings.push(...recordResults.flatMap((result) => (result.warning ? [result.warning] : [])));
    if (recordCandidates.length < resolvedEntries.length && records.length >= MAX_RECORDS) {
      truncated = true;
    }
    if (truncated) break;
  }

  records.sort((left, right) => {
    const byDate = (right.createdAt ?? "").localeCompare(left.createdAt ?? "");
    return byDate || left.id.localeCompare(right.id);
  });
  return {
    rootPath,
    rootLabel: rootLabel(rootPath),
    scannedAt: new Date().toISOString(),
    records,
    warnings,
    truncated,
  };
}
