import { describe, expect, it, vi } from "vitest";
import { summarizeEvidenceRecord } from "../src/evidence/contracts";
import {
  deliveryRecordPath,
  deliveryReference,
  verifyLibraryDelivery,
} from "../src/evidence/libraryDeliveries";
import { scanEvidenceRoot } from "../src/evidence/scanner";
import type { EvidenceFileSystem } from "../src/evidence/types";
import type { DeliveryReceipt } from "../src/upscale/deliverySets";

function record(status = "partial") {
  return {
    schema_version: 1,
    document_type: "delivery-set",
    set_id: "delivery-test",
    status,
    created_at: "2026-09-05T21:30:00Z",
    plan: {
      intent: {
        master: { run_id: "run-test", source_name: "portrait" },
        targets: [{ id: "one" }, { id: "two" }],
      },
    },
    items: [
      { id: "one", status: "succeeded" },
      { id: "two", status: "cancelled" },
    ],
  };
}
const relativePath = "output/.raster-upscale-evidence/delivery-test/delivery-set.json";
const summary = () => summarizeEvidenceRecord("delivery-set.json", relativePath, record());
const receipt = () =>
  ({ record_path: `/root/${relativePath}`, record: record() }) as unknown as DeliveryReceipt;

describe("library delivery records", () => {
  it("indexes delivery-set schema v2 without treating conversion receipts as runs", () => {
    const v2 = summarizeEvidenceRecord("delivery-set.json", relativePath, {
      ...record(),
      schema_version: 2,
    });
    expect(v2.schemaVersion).toBe(2);
    expect(v2.delivery?.runId).toBe("run-test");
  });
  it("distinguishes same-source deliveries by date and compact set identity", () => {
    const first = { ...summary(), id: "delivery-12345678aaaa" };
    const second = { ...summary(), id: "delivery-87654321bbbb" };
    expect(deliveryReference(first)).toMatch(/05\/09\/2026.*12345678/);
    expect(deliveryReference(second)).toMatch(/87654321/);
    expect(deliveryReference(first)).not.toBe(deliveryReference(second));
    expect(deliveryReference({ ...first, createdAt: "invalid" })).toBe("Date inconnue · 12345678");
  });
  it("indexes source, counts and partial status without claiming file verification", () => {
    expect(summary()).toMatchObject({
      kind: "delivery",
      id: "delivery-test",
      status: "partial",
      itemCount: 2,
      delivery: { sourceName: "portrait", runId: "run-test", succeededCount: 1 },
      modelId: null,
      device: null,
    });
    expect(
      summarizeEvidenceRecord("delivery-set.json", relativePath, record("cancelled")).status,
    ).toBe("interrupted");
  });
  it.each([
    { schema_version: 3 },
    { schema_version: undefined },
    { document_type: "batch" },
    { set_id: "" },
    { status: "invented" },
    { plan: null },
    { items: [] },
    {
      items: [
        { id: "one", status: "succeeded" },
        { id: "one", status: "pending" },
      ],
    },
    {
      items: [
        { id: "one", status: "succeeded" },
        { id: "two", status: "invented" },
      ],
    },
  ])("rejects malformed/future delivery records: %j", (change) => {
    expect(() =>
      summarizeEvidenceRecord("delivery-set.json", relativePath, { ...record(), ...change }),
    ).toThrow(/version future|identifiant requis|journal de livraisons/);
  });
  it("confines the selected record path before invoking inspection", async () => {
    expect(deliveryRecordPath(summary())).toBe(relativePath);
    const read = vi.fn<(path: string) => Promise<DeliveryReceipt>>();
    await expect(
      verifyLibraryDelivery({ ...summary(), relativePath: "../delivery-set.json" }, read),
    ).rejects.toThrow(/traversée/);
    await expect(
      verifyLibraryDelivery({ ...summary(), relativePath: "/private/delivery-set.json" }, read),
    ).rejects.toThrow(/absolus/);
    await expect(verifyLibraryDelivery({ ...summary(), kind: "run" }, read)).rejects.toThrow(
      /journal/,
    );
    expect(read).not.toHaveBeenCalled();
  });
  it("uses the newly inspected receipt and rejects changed identity or verification failure", async () => {
    const fresh = receipt();
    await expect(verifyLibraryDelivery(summary(), async () => fresh)).resolves.toBe(fresh);
    const changed = receipt();
    changed.record.set_id = "other";
    await expect(verifyLibraryDelivery(summary(), async () => changed)).rejects.toThrow(/changé/);
    const otherRun = receipt();
    otherRun.record.plan.intent.master.run_id = "other-run";
    await expect(verifyLibraryDelivery(summary(), async () => otherRun)).rejects.toThrow(/changé/);
    const running = receipt();
    running.record.status = "running";
    await expect(verifyLibraryDelivery(summary(), async () => running)).rejects.toThrow(
      /pas terminé/,
    );
    await expect(
      verifyLibraryDelivery(summary(), async () => ({
        ...fresh,
        inspection_error: "hash mismatch",
      })),
    ).rejects.toThrow(/hash mismatch/);
    await expect(
      verifyLibraryDelivery(summary(), async () => {
        throw new Error("missing output");
      }),
    ).rejects.toThrow(/missing output/);
  });
  it("discovers a delivery set in an evidence root without reading its images", async () => {
    const readFile = vi.fn<EvidenceFileSystem["readFile"]>();
    const fs: EvidenceFileSystem = {
      readDir: async () => [
        { name: "delivery-set.json", isFile: true, isDirectory: false, isSymlink: false },
      ],
      readTextFile: async () => JSON.stringify(record()),
      readFile,
      stat: async () => ({ size: 1000 }),
      join: async (...parts) => parts.join("/"),
    };
    const result = await scanEvidenceRoot("/chosen/.raster-upscale-evidence/delivery-test", fs);
    expect(result.records[0]).toMatchObject({ kind: "delivery", status: "partial" });
    expect(result.warnings).toEqual([]);
    expect(readFile).not.toHaveBeenCalled();
  });
});
