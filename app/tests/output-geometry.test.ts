import { describe, expect, it } from "vitest";
import {
  geometryDraft,
  geometryFromResult,
  parseGeometryDraft,
} from "../src/upscale/outputGeometry";
import type { OutputGeometry } from "../src/upscale/types";
import { outputPlanKey } from "../src/upscale/useOutputPlan";

describe("output sizing contract", () => {
  const geometries: OutputGeometry[] = [
    { mode: "scale", scale: 2 },
    { mode: "scale", scale: 4 },
    { mode: "dimensions", width: 6 },
    { mode: "dimensions", height: 9 },
    { mode: "dimensions", width: 100, height: 100 },
    { mode: "long-edge", long_edge: 1000 },
    { mode: "megapixels", megapixels: 12.5 },
    { mode: "physical", physical_width: 21, physical_unit: "cm", ppi: 300 },
    { mode: "physical", physical_height: 12, physical_unit: "in", ppi: 150 },
    { mode: "restore-1x" },
  ];
  it.each(geometries)("restores and serializes $mode without recomputing pixels", (geometry) => {
    const draft = geometryDraft(geometry);
    const parsed = parseGeometryDraft(draft);
    expect(parsed.errors).toEqual({});
    expect(JSON.parse(JSON.stringify(parsed.geometry))).toEqual(geometry);
    expect(geometryFromResult({ geometry, scale: null, outputWidth: 12, outputHeight: 9 })).toEqual(
      geometry,
    );
  });
  it.each(["", "0", "-2", "1.5", "NaN", "Infinity", "4294967296"])(
    "rejects invalid pixel input %s",
    (width) => {
      const draft = { ...geometryDraft(), mode: "dimensions" as const, width };
      const parsed = parseGeometryDraft(draft);
      expect(parsed.geometry).toBeNull();
      expect(parsed.errors.width).toBeTruthy();
    },
  );
  it("accepts a French decimal without converting it to a target pixel guess", () => {
    expect(
      parseGeometryDraft({ ...geometryDraft(), mode: "megapixels", megapixels: "12,5" }).geometry,
    ).toEqual({ mode: "megapixels", megapixels: 12.5 });
  });
  it("requires a physical dimension and valid PPI", () => {
    const parsed = parseGeometryDraft({ ...geometryDraft(), mode: "physical", ppi: "0" });
    expect(parsed.geometry).toBeNull();
    expect(parsed.errors.physicalWidth).toBeTruthy();
    expect(parsed.errors.ppi).toBeTruthy();
  });
  it("retains legacy factors but never invents 2x for a custom result", () => {
    expect(geometryFromResult({ scale: 4, outputWidth: 640, outputHeight: 480 })).toEqual({
      mode: "scale",
      scale: 4,
    });
    expect(geometryFromResult({ scale: null, outputWidth: 6, outputHeight: 4 })).toEqual({
      mode: "dimensions",
      width: 6,
      height: 4,
    });
  });
  it("invalidates approval across execution and recovery states", () => {
    expect(outputPlanKey(null, "ready")).not.toBe(outputPlanKey(null, "failed"));
    expect(outputPlanKey(null, "ready")).not.toBe(outputPlanKey(null, "running"));
  });
});
