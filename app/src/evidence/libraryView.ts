import type { EvidenceScreen } from "../navigation";
import type { EvidenceKind, EvidenceSummary } from "./types";

export const EVIDENCE_SCREEN_KINDS: Record<EvidenceScreen, readonly EvidenceKind[]> = {
  library: ["delivery", "session", "run", "batch", "job", "workspace"],
  sessions: ["session", "run", "batch"],
  jobs: ["job"],
  compare: ["workspace"],
  history: ["delivery", "session", "run", "batch", "job", "workspace"],
};

export function libraryResultCopy(record: EvidenceSummary): { title: string; meta: string } {
  const title = record.delivery?.sourceName ?? record.id;
  const when = record.createdAt ?? "date inconnue";
  const kind = record.kind === "delivery" ? "livraison" : record.kind;
  return {
    title,
    meta: record.delivery
      ? `${when} · ${record.delivery.succeededCount}/${record.itemCount ?? 0} fichiers`
      : `${kind} · ${when}`,
  };
}

export function filterEvidenceRecords(
  records: readonly EvidenceSummary[],
  screen: EvidenceScreen,
  kindFilter: EvidenceKind | "all",
  search: string,
): EvidenceSummary[] {
  const allowed = new Set(EVIDENCE_SCREEN_KINDS[screen]);
  const needle = search.trim().toLocaleLowerCase("fr");
  return records.filter((record) => {
    if (!allowed.has(record.kind)) return false;
    if (kindFilter !== "all" && record.kind !== kindFilter) return false;
    if (!needle) return true;
    return [
      record.id,
      record.relativePath,
      record.modelId,
      record.device,
      record.dtype,
      record.delivery?.sourceName,
      record.delivery?.runId,
    ]
      .filter(Boolean)
      .some((value) => value?.toLocaleLowerCase("fr").includes(needle));
  });
}
