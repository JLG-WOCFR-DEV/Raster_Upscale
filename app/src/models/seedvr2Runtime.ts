export interface RuntimeNotice {
  artifact: string;
  sha256: string;
  documents: Array<{ path: string; text: string }>;
}

export interface Seedvr2Plan {
  schema_version: 1;
  prepared: boolean;
  download_bytes: number;
  unpacked_bytes: number | null;
  required_free_bytes: number | null;
  license_set_sha256: string | null;
  notices: RuntimeNotice[];
}

export interface Seedvr2Status {
  schema_version: 1;
  managed: {
    state: string;
    runtime_ready: boolean;
    last_operation: { state: string; error?: string } | null;
  };
  selection: { source: "managed" | "environment" | "development" | null; error?: string };
}

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Réponse runtime invalide.");
  return value as Record<string, unknown>;
}
function text(value: unknown): string {
  if (typeof value !== "string" || value.length > 8 * 1024 ** 2)
    throw new Error("Texte runtime invalide.");
  return value;
}
function bytes(value: unknown): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0)
    throw new Error("Taille runtime invalide.");
  return value;
}
function hash(value: unknown): string {
  const result = text(value);
  if (!/^[a-f0-9]{64}$/.test(result)) throw new Error("Empreinte de licences invalide.");
  return result;
}
export function readSeedvr2Plan(value: unknown): Seedvr2Plan {
  const data = object(value);
  if (
    data.schema_version !== 1 ||
    typeof data.prepared !== "boolean" ||
    !Array.isArray(data.notices) ||
    data.notices.length > 128 ||
    JSON.stringify(data).length > 8 * 1024 ** 2
  )
    throw new Error("Plan runtime hors contrat.");
  const notices = data.notices.map((entry): RuntimeNotice => {
    const notice = object(entry);
    if (
      !Array.isArray(notice.documents) ||
      !notice.documents.length ||
      notice.documents.length > 1024
    )
      throw new Error("Notices runtime incomplètes.");
    return {
      artifact: text(notice.artifact),
      sha256: hash(notice.sha256),
      documents: notice.documents.map((entry) => {
        const document = object(entry);
        return { path: text(document.path), text: text(document.text) };
      }),
    };
  });
  const fingerprint = data.license_set_sha256 === null ? null : hash(data.license_set_sha256);
  const unpacked = data.unpacked_bytes === null ? null : bytes(data.unpacked_bytes);
  const required = data.required_free_bytes === null ? null : bytes(data.required_free_bytes);
  if (data.prepared && (!fingerprint || !notices.length || unpacked === null || required === null))
    throw new Error("Dossier de licences non préparé.");
  if (!data.prepared && fingerprint !== null)
    throw new Error("Acceptation impossible avant préparation complète.");
  return {
    schema_version: 1,
    prepared: data.prepared,
    download_bytes: bytes(data.download_bytes),
    unpacked_bytes: unpacked,
    required_free_bytes: required,
    license_set_sha256: fingerprint,
    notices,
  };
}

export function readSeedvr2Status(value: unknown): Seedvr2Status {
  const data = object(value);
  const managed = object(data.managed);
  const selection = object(data.selection);
  if (data.schema_version !== 1 || typeof managed.runtime_ready !== "boolean")
    throw new Error("Statut runtime hors contrat.");
  const state = text(managed.state);
  if (managed.runtime_ready && state !== "verified")
    throw new Error("Runtime annoncé prêt sans vérification.");
  const source = selection.source;
  if (
    source !== null &&
    source !== "managed" &&
    source !== "environment" &&
    source !== "development"
  )
    throw new Error("Origine du runtime inconnue.");
  const last = managed.last_operation == null ? null : object(managed.last_operation);
  return {
    schema_version: 1,
    managed: {
      state,
      runtime_ready: managed.runtime_ready,
      last_operation: last
        ? { state: text(last.state), ...(last.error ? { error: text(last.error) } : {}) }
        : null,
    },
    selection: { source, ...(selection.error ? { error: text(selection.error) } : {}) },
  };
}

export function runtimeError(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}

export function runtimeStateLabel(state: string): string {
  const labels: Record<string, string> = {
    missing: "absent",
    installing: "installation en cours",
    interrupted: "interrompue",
    verified: "vérifiée",
    removed: "retirée",
  };
  return labels[state] ?? "état non reconnu, relire le statut";
}
