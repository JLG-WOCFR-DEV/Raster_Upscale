import { describe, expect, it } from "vitest";

import {
  applyRestorePicker,
  classifyBatchRestoreFailure,
  forgetLastBatchShortcut,
  isBatchLaunchCommand,
  rememberLastBatchShortcut,
} from "../src/upscale/batchRestore";
import { batchResultFormatSummary } from "../src/upscale/batchItemIdentity";
import { LAST_BATCH_KEY } from "../src/upscale/useBatchRunRequest";

function memoryStorage(initial: Record<string, string> = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem(key: string) {
      return values.get(key) ?? null;
    },
    setItem(key: string, value: string) {
      values.set(key, value);
    },
    removeItem(key: string) {
      values.delete(key);
    },
    values,
  };
}

describe("batch restore after a failed last-batch read", () => {
  it("explains a moved folder without dropping the shortcut until forget", () => {
    const issue = classifyBatchRestoreFailure(
      "/tmp/evidence/.raster-upscale-evidence/batch-a",
      "file d’attente locale inaccessible : No such file or directory (os error 2)",
    );
    expect(issue.kind).toBe("moved");
    expect(issue.title).toMatch(/introuvable/i);
    expect(issue.detail).toContain("batch-a");
    expect(issue.detail).not.toMatch(/supprim/i);
  });

  it("explains a permission denial", () => {
    const issue = classifyBatchRestoreFailure(
      "/tmp/locked-batch",
      "file d’attente locale inaccessible : Permission denied (os error 13)",
    );
    expect(issue.kind).toBe("permission");
    expect(issue.detail).toMatch(/permissions/i);
  });

  it("explains invalid JSON", () => {
    const issue = classifyBatchRestoreFailure(
      "/tmp/broken-batch",
      "preuve batch invalide : expected value at line 1 column 1",
    );
    expect(issue.kind).toBe("invalid");
    expect(issue.detail).toMatch(/journal/i);
  });

  it("explains an altered proof tree", () => {
    const issue = classifyBatchRestoreFailure(
      "/tmp/moved-root",
      "la file et sa racine de preuve ne concordent pas",
    );
    expect(issue.kind).toBe("altered");
    expect(issue.detail).toMatch(/raccourci/i);
  });

  it("explains a missing batch.json as an unreadable journal", () => {
    const issue = classifyBatchRestoreFailure(
      "/tmp/empty-batch",
      "preuve batch inaccessible : No such file or directory (os error 2)",
    );
    expect(issue.kind).toBe("invalid");
  });

  it("keeps the previous notice when a relocate picker is cancelled", () => {
    const previous = classifyBatchRestoreFailure(
      "/tmp/batch-a",
      "file d’attente locale inaccessible : No such file or directory",
    );
    const cancelled = applyRestorePicker(previous, null);
    const picked = applyRestorePicker(previous, "/tmp/batch-b");
    expect(cancelled).toEqual({ action: "cancelled", issue: previous });
    expect(picked).toEqual({ action: "picked", path: "/tmp/batch-b" });
  });

  it("never treats last-batch inspection as a launch command", () => {
    expect(isBatchLaunchCommand("inspect_upscale_batch")).toBe(false);
    expect(isBatchLaunchCommand("inspect_upscale_run")).toBe(false);
    expect(isBatchLaunchCommand("run_upscale_batch")).toBe(true);
  });

  it("keeps mixed delivery formats when a restored queue is readable", () => {
    expect(
      batchResultFormatSummary([{ outputFormat: "png" }, { outputFormat: "jpeg" }], "png"),
    ).toBe("formats mixtes");
  });

  it("forgets only the shortcut and never claims files were deleted", () => {
    const storage = memoryStorage({ [LAST_BATCH_KEY]: "/tmp/batch-a" });
    rememberLastBatchShortcut("/tmp/batch-b", storage);
    expect(storage.getItem(LAST_BATCH_KEY)).toBe("/tmp/batch-b");
    forgetLastBatchShortcut(storage);
    expect(storage.getItem(LAST_BATCH_KEY)).toBeNull();
    expect(storage.values.size).toBe(0);
  });
});
