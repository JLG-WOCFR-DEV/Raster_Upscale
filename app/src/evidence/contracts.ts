import type {
  ArtifactReference,
  EvidenceKind,
  EvidenceStatus,
  EvidenceSummary,
  MetricRow,
} from "./types";

interface RecordContract {
  kind: EvidenceKind;
  maximumVersion: number;
  idFields: readonly string[];
}

export const RECORD_CONTRACTS: Readonly<Record<string, RecordContract>> = {
  "session.json": {
    kind: "session",
    maximumVersion: 6,
    idFields: ["session_id"],
  },
  "run.json": { kind: "run", maximumVersion: 7, idFields: ["run_id"] },
  "batch.json": { kind: "batch", maximumVersion: 7, idFields: ["batch_id"] },
  "job.json": { kind: "job", maximumVersion: 1, idFields: ["job_id"] },
  "delivery-set.json": { kind: "delivery", maximumVersion: 2, idFields: ["set_id"] },
  "workspace.json": {
    kind: "workspace",
    maximumVersion: 2,
    idFields: ["workspace_id"],
  },
};

const STATUS_VALUES = new Set<EvidenceStatus>([
  "succeeded",
  "failed",
  "running",
  "interrupted",
  "partial",
  "pending",
  "unknown",
]);

const IMAGE_SUFFIXES = new Set(["png", "jpg", "jpeg", "webp", "tif", "tiff"]);
const METRIC_ROOTS = ["metrics", "timing", "memory", "measurement", "postprocess"];

function asRecord(value: unknown): Record<string, unknown> | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return null;
  return value as Record<string, unknown>;
}

function stringValue(record: Record<string, unknown>, keys: readonly string[]): string | null {
  for (const key of keys) {
    const value = record[key];
    if (typeof value === "string" && value.trim()) return value;
  }
  return null;
}

function numericVersion(record: Record<string, unknown>): number {
  const value = record.schema_version ?? 1;
  if (typeof value !== "number" || !Number.isInteger(value) || value < 1) {
    throw new Error("schema_version doit être un entier positif");
  }
  return value;
}

function normalizedStatus(value: unknown): EvidenceStatus {
  if (typeof value !== "string") return "unknown";
  if (value === "completed") return "succeeded";
  if (value === "cancelled" || value === "canceled") return "interrupted";
  return STATUS_VALUES.has(value as EvidenceStatus) ? (value as EvidenceStatus) : "unknown";
}

function countItems(record: Record<string, unknown>): number | null {
  for (const key of ["run_ids", "runs", "items", "cases", "transitions", "candidates"]) {
    const value = record[key];
    if (Array.isArray(value)) return value.length;
  }
  return null;
}

function deliveryMetadata(record: Record<string, unknown>): EvidenceSummary["delivery"] {
  const plan = asRecord(record.plan);
  const intent = plan && asRecord(plan.intent);
  const master = intent && asRecord(intent.master);
  const items = Array.isArray(record.items) ? record.items.map(asRecord) : [];
  const targets = intent && Array.isArray(intent.targets) ? intent.targets.map(asRecord) : [];
  const sourceName = master && stringValue(master, ["source_name"]);
  const runId = master && stringValue(master, ["run_id"]);
  if (
    (record.schema_version !== 1 && record.schema_version !== 2) ||
    record.document_type !== "delivery-set" ||
    !["running", "succeeded", "partial", "failed", "cancelled"].includes(String(record.status)) ||
    !sourceName ||
    !runId ||
    items.length < 1 ||
    items.length > 8 ||
    targets.length !== items.length ||
    items.some(
      (item, index) =>
        !item ||
        typeof item.id !== "string" ||
        !item.id ||
        item.id !== targets[index]?.id ||
        !["pending", "succeeded", "failed", "cancelled"].includes(String(item.status)),
    ) ||
    new Set(items.map((item) => item?.id)).size !== items.length
  )
    throw new Error("journal de livraisons v1 invalide ou incomplet");
  return {
    sourceName,
    runId,
    succeededCount: items.filter((item) => item?.status === "succeeded").length,
  };
}

export function summarizeEvidenceRecord(
  fileName: string,
  relativePath: string,
  rawValue: unknown,
): EvidenceSummary {
  if (fileName === "native16-conversion.json") {
    throw new Error("reçu de conversion native16, pas un run IA ni une preuve de Bibliothèque");
  }
  const contract = RECORD_CONTRACTS[fileName];
  if (!contract) throw new Error(`type de preuve non pris en charge : ${fileName}`);
  const record = asRecord(rawValue);
  if (!record) throw new Error("la racine JSON doit être un objet");
  const version = numericVersion(record);
  if (version > contract.maximumVersion) {
    throw new Error(
      `version future ${version} refusée (maximum pris en charge : ${contract.maximumVersion})`,
    );
  }
  const id = stringValue(record, contract.idFields);
  if (!id) throw new Error(`identifiant requis absent (${contract.idFields.join(" ou ")})`);

  const request = asRecord(record.request);
  const state = contract.kind === "job" ? record.state : record.status;
  const delivery = contract.kind === "delivery" ? deliveryMetadata(record) : undefined;
  return {
    id,
    kind: contract.kind,
    relativePath,
    schemaVersion: version,
    status: normalizedStatus(state),
    createdAt: stringValue(record, ["created_at", "started_at"]),
    modelId:
      stringValue(record, ["model_id"]) ?? (request ? stringValue(request, ["model_id"]) : null),
    device: stringValue(record, ["device"]) ?? (request ? stringValue(request, ["device"]) : null),
    dtype: stringValue(record, ["dtype"]) ?? (request ? stringValue(request, ["dtype"]) : null),
    itemCount: countItems(record),
    ...(delivery ? { delivery } : {}),
  };
}

export function normalizePortablePath(input: string): string {
  if (!input || input.includes("\0")) throw new Error("chemin vide ou invalide");
  const normalized = input.replaceAll("\\", "/");
  if (normalized.startsWith("/") || /^[A-Za-z]:\//.test(normalized)) {
    throw new Error("les chemins absolus sont refusés");
  }
  const segments = normalized.split("/").filter((segment) => segment !== "" && segment !== ".");
  if (segments.some((segment) => segment === "..")) {
    throw new Error("la traversée de répertoire est refusée");
  }
  if (segments.length === 0) throw new Error("chemin vide ou invalide");
  return segments.join("/");
}

export function recordDirectory(relativePath: string): string {
  const normalized = normalizePortablePath(relativePath);
  const end = normalized.lastIndexOf("/");
  return end === -1 ? "" : normalized.slice(0, end);
}

export function collectArtifacts(raw: Record<string, unknown>): ArtifactReference[] {
  const artifacts = asRecord(raw.artifacts);
  if (!artifacts) return [];
  const result: ArtifactReference[] = [];
  for (const [key, value] of Object.entries(artifacts)) {
    if (typeof value !== "string") continue;
    try {
      const relativePath = normalizePortablePath(value);
      const suffix = relativePath.split(".").pop()?.toLowerCase() ?? "";
      result.push({ key, relativePath, previewable: IMAGE_SUFFIXES.has(suffix) });
    } catch {
      // Invalid paths remain visible in raw JSON but never become loadable artifacts.
    }
  }
  return result.sort((left, right) => left.key.localeCompare(right.key));
}

function flattenMetrics(value: unknown, prefix: string, rows: MetricRow[], depth: number): void {
  if (rows.length >= 18 || depth > 4) return;
  if (typeof value === "number" && Number.isFinite(value)) {
    rows.push({
      key: prefix,
      value: Number.isInteger(value) ? String(value) : value.toPrecision(6),
    });
    return;
  }
  if (typeof value === "string" || typeof value === "boolean") {
    rows.push({ key: prefix, value: String(value) });
    return;
  }
  const record = asRecord(value);
  if (!record) return;
  for (const [key, child] of Object.entries(record)) {
    flattenMetrics(child, prefix ? `${prefix}.${key}` : key, rows, depth + 1);
    if (rows.length >= 18) return;
  }
}

export function collectMetricRows(raw: Record<string, unknown>): MetricRow[] {
  const rows: MetricRow[] = [];
  for (const root of METRIC_ROOTS) {
    if (raw[root] !== undefined && raw[root] !== null) flattenMetrics(raw[root], root, rows, 0);
  }
  return rows;
}
