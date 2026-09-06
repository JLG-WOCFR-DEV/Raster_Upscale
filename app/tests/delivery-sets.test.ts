import { describe, expect, it } from "vitest";
import {
  deliveryError,
  deliveryRequest,
  latestDeliveryPointer,
  newDeliveryTarget,
  storeDeliveryPointer,
  targetErrors,
  type DeliveryReceipt,
} from "../src/upscale/deliverySets";

const result = { runId: "source-run", runDirectory: "/tmp/output/.raster-upscale-evidence/batch" };
const receipt = {
  record_path: "/tmp/export/.raster-upscale-evidence/delivery-1/delivery-set.json",
  record: { plan: { intent: { master: { run_id: result.runId } } } },
} as DeliveryReceipt;

describe("multiple deliveries", () => {
  it("starts with a lossless master-sized target and binds only local delivery settings", () => {
    const target = newDeliveryTarget();
    expect(target.format).toBe("png");
    expect(target.geometry.mode).toBe("restore-1x");
    expect(deliveryRequest(result, "/tmp/export", [target])).toEqual({
      ...result,
      batchDirectory: result.runDirectory,
      runDirectory: undefined,
      outputDirectory: "/tmp/export",
      targets: [
        {
          id: target.id,
          format: "png",
          geometry: { mode: "restore-1x" },
          name_template: target.nameTemplate,
          quality: null,
          bit_depth: 8,
        },
      ],
    });
  });
  it("requires one to eight valid targets and validates lossy quality", () => {
    const target = { ...newDeliveryTarget(), format: "jpeg" as const, quality: "0" };
    expect(targetErrors(target).quality).toBeTruthy();
    expect(deliveryRequest(result, "/tmp", [target])).toBeNull();
    target.quality = "88";
    expect(deliveryRequest(result, "/tmp", [target])?.targets[0].quality).toBe(88);
    target.quality = "1.5";
    expect(targetErrors(target).quality).toBeTruthy();
    expect(deliveryRequest(result, "/tmp", [])).toBeNull();
    expect(
      deliveryRequest(result, "/tmp", Array.from({ length: 9 }, newDeliveryTarget)),
    ).toBeNull();
    expect(deliveryRequest(result, "", [newDeliveryTarget()])).toBeNull();
    expect(
      deliveryRequest(result, "/tmp", [{ ...newDeliveryTarget(), nameTemplate: "../escape" }]),
    ).toBeNull();
  });
  it("refuses jpeg and physical geometry for 16-bit deliveries", () => {
    const target = newDeliveryTarget(16);
    expect(target.bitDepth).toBe(16);
    expect(targetErrors({ ...target, format: "jpeg" }).format).toMatch(/PNG et TIFF/);
    expect(
      targetErrors({ ...target, geometry: { ...target.geometry, mode: "physical" } }).format,
    ).toMatch(/physiques/);
  });
  it("stores only journal pointers, isolated by run and batch, and bounds the index", () => {
    let raw: string | null = null;
    const storage = {
      getItem: () => raw,
      setItem: (_key: string, value: string) => {
        raw = value;
      },
    };
    expect(latestDeliveryPointer(storage, result)).toBeNull();
    storeDeliveryPointer(storage, result, receipt);
    expect(latestDeliveryPointer(storage, result)).toBe(receipt.record_path);
    expect(latestDeliveryPointer(storage, { ...result, runDirectory: "/another" })).toBeNull();
    expect(JSON.parse(raw!)).toEqual([
      { runId: result.runId, batchDirectory: result.runDirectory, path: receipt.record_path },
    ]);
    expect(() => storeDeliveryPointer(storage, { ...result, runId: "other" }, receipt)).toThrow(
      "autre résultat",
    );
    for (let index = 0; index < 25; index++)
      storeDeliveryPointer(storage, { ...result, runDirectory: `/batch/${index}` }, receipt);
    expect(JSON.parse(raw!)).toHaveLength(20);
    raw = "{";
    expect(() => latestDeliveryPointer(storage, result)).toThrow(/.+/u);
    raw = JSON.stringify([{ runId: 123 }]);
    expect(() => latestDeliveryPointer(storage, result)).toThrow("illisible");
    raw = "x".repeat(200_001);
    expect(() => latestDeliveryPointer(storage, result)).toThrow("volumineux");
  });
  it("explains stale confirmation and unsupported alpha without suggesting new inference", () => {
    expect(deliveryError(new Error("plan changed"))).toContain("Vérifie à nouveau");
    expect(deliveryError("JPEG cannot preserve alpha")).toContain("transparence");
    expect(deliveryError("WebP does not preserve PPI")).toContain("impression");
  });
});
