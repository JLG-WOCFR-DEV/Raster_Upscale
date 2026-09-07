import { describe, expect, it } from "vitest";

import {
  collectArtifacts,
  collectMetricRows,
  normalizePortablePath,
  summarizeEvidenceRecord,
} from "../src/evidence/contracts";
import { scanEvidenceRoot } from "../src/evidence/scanner";
import type { DirectoryEntryLike, EvidenceFileSystem } from "../src/evidence/types";

describe("evidence contracts", () => {
  it.each([5, 6, 7])("reads batch schema v%i in the library", (version) => {
    const summary = summarizeEvidenceRecord("batch.json", "batch/batch.json", {
      schema_version: version,
      batch_id: "named-delivery",
      name_template: version >= 6 ? "{name}-{width}x{height}" : null,
      items: [],
    });
    expect(summary).toMatchObject({ id: "named-delivery", kind: "batch", schemaVersion: version });
  });
  it("refuses batch schema v8 in the library", () => {
    expect(() =>
      summarizeEvidenceRecord("batch.json", "batch/batch.json", {
        schema_version: 8,
        batch_id: "future",
      }),
    ).toThrow(/version future 8 refusée/u);
  });
  it.each([6, 7])("reads run schema v%i in the library", (version) => {
    const summary = summarizeEvidenceRecord("run.json", "runs/run.json", {
      schema_version: version,
      run_id: "named-run",
    });
    expect(summary).toMatchObject({ id: "named-run", kind: "run", schemaVersion: version });
  });
  it("refuses native16-conversion receipts as library runs", () => {
    expect(() =>
      summarizeEvidenceRecord("native16-conversion.json", "native16-conversion.json", {
        document_type: "native16-conversion",
      }),
    ).toThrow(/pas un run IA/);
  });
  it("reads a supported historical record", () => {
    const summary = summarizeEvidenceRecord("session.json", "benchmarks/demo/session.json", {
      schema_version: 1,
      session_id: "demo",
      created_at: "2026-08-20T09:00:00Z",
      model_id: "mflux-seedvr2-3b",
      device: "mlx",
      dtype: "q8",
      run_ids: ["run-1"],
    });
    expect(summary).toMatchObject({ id: "demo", kind: "session", schemaVersion: 1, itemCount: 1 });
  });

  it("refuses an unknown future schema", () => {
    expect(() =>
      summarizeEvidenceRecord("run.json", "run.json", { schema_version: 8, run_id: "future" }),
    ).toThrow(/version future 8 refusée/);
  });

  it("normalizes legacy Windows separators without allowing traversal", () => {
    expect(normalizePortablePath("artifacts\\preview.png")).toBe("artifacts/preview.png");
    expect(() => normalizePortablePath("../answer-key.json")).toThrow(/traversée/);
    expect(() => normalizePortablePath("C:\\private\\image.png")).toThrow(/absolus/);
  });

  it("exposes only confined declared artifacts", () => {
    expect(
      collectArtifacts({
        artifacts: {
          preview: "artifacts/preview.png",
          answer: "../answer-key.json",
          absolute: "/tmp/leak.png",
        },
      }),
    ).toEqual([{ key: "preview", relativePath: "artifacts/preview.png", previewable: true }]);
  });

  it("keeps metric axes separate", () => {
    expect(
      collectMetricRows({ metrics: { psnr_db: 30.1 }, timing: { inference_seconds: 17.2 } }),
    ).toEqual([
      { key: "metrics.psnr_db", value: "30.1000" },
      { key: "timing.inference_seconds", value: "17.2000" },
    ]);
  });
});

describe("bounded scanner", () => {
  it("retains valid records and reports future versions", async () => {
    const files: Record<string, string> = {
      "/root/session.json": JSON.stringify({ schema_version: 1, session_id: "local" }),
      "/root/runs/run.json": JSON.stringify({ schema_version: 8, run_id: "future" }),
    };
    const directories: Record<string, DirectoryEntryLike[]> = {
      "/root": [
        { name: "session.json", isFile: true, isDirectory: false, isSymlink: false },
        { name: "runs", isFile: false, isDirectory: true, isSymlink: false },
      ],
      "/root/runs": [{ name: "run.json", isFile: true, isDirectory: false, isSymlink: false }],
    };
    const fs: EvidenceFileSystem = {
      readDir: async (path) => directories[path] ?? [],
      readTextFile: async (path) => files[path],
      readFile: async () => new Uint8Array(),
      stat: async (path) => ({ size: files[path]?.length ?? 0 }),
      join: async (...parts) => parts.join("/").replaceAll("//", "/"),
    };

    const result = await scanEvidenceRoot("/root", fs);
    expect(result.records.map((record) => record.id)).toEqual(["local"]);
    expect(result.warnings[0]?.message).toMatch(/version future 8 refusée/);
  });
});
