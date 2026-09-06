import { join } from "@tauri-apps/api/path";
import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import { readDir, readFile, readTextFile, stat } from "@tauri-apps/plugin-fs";

import {
  collectArtifacts,
  normalizePortablePath,
  recordDirectory,
  summarizeEvidenceRecord,
} from "./contracts";
import { historyReplayBatchDirectory } from "./historyReplay";
import type {
  EvidenceDetail,
  EvidenceFileSystem,
  EvidenceIndex,
  EvidenceSummary,
  EvidenceWarning,
} from "./types";

const MAX_JSON_BYTES = 8 * 1024 * 1024;
const MAX_IMAGE_BYTES = 24 * 1024 * 1024;

export const tauriFileSystem: EvidenceFileSystem = {
  readDir: async (path) => {
    if (path.replaceAll("\\", "/").split("/").pop() === ".raster-upscale-evidence") {
      await invoke("allow_evidence_directory", { path });
    }
    return readDir(path);
  },
  readTextFile,
  readFile,
  stat,
  join,
};

function parseJson(text: string): unknown {
  try {
    return JSON.parse(text) as unknown;
  } catch (error) {
    throw new Error(error instanceof Error ? `JSON invalide : ${error.message}` : "JSON invalide");
  }
}

function warning(relativePath: string, error: unknown): EvidenceWarning {
  return {
    relativePath,
    message: error instanceof Error ? error.message : String(error),
  };
}

export function isTauriRuntime(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

export async function chooseEvidenceRoot(): Promise<string | null> {
  const selected = await open({
    title: "Choisir une racine de preuves Raster Upscale",
    directory: true,
    multiple: false,
    recursive: true,
  });
  return typeof selected === "string" ? selected : null;
}

async function absoluteRecordPath(
  rootPath: string,
  relativePath: string,
  fileSystem: EvidenceFileSystem,
): Promise<string> {
  const normalized = normalizePortablePath(relativePath);
  return fileSystem.join(rootPath, ...normalized.split("/"));
}

export async function readEvidenceDetail(
  index: EvidenceIndex,
  summary: EvidenceSummary,
  fileSystem: EvidenceFileSystem = tauriFileSystem,
): Promise<EvidenceDetail> {
  const absolutePath = await absoluteRecordPath(index.rootPath, summary.relativePath, fileSystem);
  const metadata = await fileSystem.stat(absolutePath);
  if (metadata.size > MAX_JSON_BYTES) throw new Error("record trop volumineux pour l’inspecteur");
  const parsed = parseJson(await fileSystem.readTextFile(absolutePath));
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    throw new Error("la racine JSON doit être un objet");
  }
  return {
    summary,
    raw: parsed as Record<string, unknown>,
    artifacts: collectArtifacts(parsed as Record<string, unknown>),
  };
}

export async function resolveHistoryReplayBatchPath(
  index: EvidenceIndex,
  summary: EvidenceSummary,
): Promise<string> {
  const relativeDirectory = historyReplayBatchDirectory(summary);
  if (relativeDirectory === null) {
    throw new Error("Ce record ne pointe pas vers un traitement produit par l’app.");
  }
  return relativeDirectory ? join(index.rootPath, ...relativeDirectory.split("/")) : index.rootPath;
}

function imageMime(relativePath: string): string {
  const suffix = relativePath.split(".").pop()?.toLowerCase();
  if (suffix === "jpg" || suffix === "jpeg") return "image/jpeg";
  if (suffix === "webp") return "image/webp";
  if (suffix === "tif" || suffix === "tiff") return "image/tiff";
  return "image/png";
}

export async function readArtifactBlob(
  index: EvidenceIndex,
  summary: EvidenceSummary,
  artifactPath: string,
  fileSystem: EvidenceFileSystem = tauriFileSystem,
): Promise<Blob> {
  const normalizedArtifact = normalizePortablePath(artifactPath);
  const directory = recordDirectory(summary.relativePath);
  const joined = directory ? `${directory}/${normalizedArtifact}` : normalizedArtifact;
  const absolutePath = await absoluteRecordPath(index.rootPath, joined, fileSystem);
  const metadata = await fileSystem.stat(absolutePath);
  if (metadata.size > MAX_IMAGE_BYTES)
    throw new Error("image trop volumineuse pour la prévisualisation");
  const bytes = await fileSystem.readFile(absolutePath);
  const copy = Uint8Array.from(bytes);
  return new Blob([copy.buffer], { type: imageMime(normalizedArtifact) });
}

export async function loadFixtureIndex(): Promise<EvidenceIndex> {
  const manifestResponse = await fetch("/fixtures/evidence-root/manifest.json");
  if (!manifestResponse.ok) throw new Error("fixture du viewer indisponible");
  const manifest = (await manifestResponse.json()) as { records: string[] };
  const results = await Promise.all(
    manifest.records.map(async (relativePath) => {
      try {
        const response = await fetch(`/fixtures/evidence-root/${relativePath}`);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const fileName = relativePath.split("/").pop() ?? "";
        return {
          record: summarizeEvidenceRecord(fileName, relativePath, await response.json()),
          warning: null,
        };
      } catch (error) {
        return { record: null, warning: warning(relativePath, error) };
      }
    }),
  );
  const records = results.flatMap((result) => (result.record ? [result.record] : []));
  const warnings = results.flatMap((result) => (result.warning ? [result.warning] : []));
  records.sort((left, right) => (right.createdAt ?? "").localeCompare(left.createdAt ?? ""));
  return {
    rootPath: "/fixtures/evidence-root",
    rootLabel: "Fixture macOS",
    scannedAt: new Date().toISOString(),
    records,
    warnings,
    truncated: false,
  };
}

export async function readFixtureDetail(summary: EvidenceSummary): Promise<EvidenceDetail> {
  const response = await fetch(`/fixtures/evidence-root/${summary.relativePath}`);
  if (!response.ok) throw new Error(`fixture introuvable : HTTP ${response.status}`);
  const raw = (await response.json()) as Record<string, unknown>;
  return { summary, raw, artifacts: collectArtifacts(raw) };
}

export function fixtureArtifactUrl(summary: EvidenceSummary, artifactPath: string): string {
  const normalized = normalizePortablePath(artifactPath);
  const directory = recordDirectory(summary.relativePath);
  return `/fixtures/evidence-root/${directory ? `${directory}/` : ""}${normalized}`;
}
