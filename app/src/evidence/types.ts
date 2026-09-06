export type EvidenceKind = "session" | "run" | "batch" | "job" | "workspace" | "delivery";

export type EvidenceStatus =
  | "succeeded"
  | "failed"
  | "running"
  | "interrupted"
  | "partial"
  | "pending"
  | "unknown";

export interface EvidenceSummary {
  id: string;
  kind: EvidenceKind;
  relativePath: string;
  schemaVersion: number;
  status: EvidenceStatus;
  createdAt: string | null;
  modelId: string | null;
  device: string | null;
  dtype: string | null;
  itemCount: number | null;
  delivery?: { sourceName: string; runId: string; succeededCount: number };
}

export interface EvidenceWarning {
  relativePath: string;
  message: string;
}

export interface EvidenceIndex {
  rootPath: string;
  rootLabel: string;
  scannedAt: string;
  records: EvidenceSummary[];
  warnings: EvidenceWarning[];
  truncated: boolean;
}

export interface ArtifactReference {
  key: string;
  relativePath: string;
  previewable: boolean;
}

export interface EvidenceDetail {
  summary: EvidenceSummary;
  artifacts: ArtifactReference[];
  raw: Record<string, unknown>;
}

export interface MetricRow {
  key: string;
  value: string;
}

export interface DirectoryEntryLike {
  name: string;
  isFile: boolean;
  isDirectory: boolean;
  isSymlink: boolean;
}

export interface FileInfoLike {
  size: number;
}

export interface EvidenceFileSystem {
  readDir(path: string): Promise<DirectoryEntryLike[]>;
  readTextFile(path: string): Promise<string>;
  readFile(path: string): Promise<Uint8Array>;
  stat(path: string): Promise<FileInfoLike>;
  join(...parts: string[]): Promise<string>;
}
