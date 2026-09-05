import { describe, expect, it } from "vitest";
import {
  nameTemplateError,
  parseDeliveryPresets,
  storeDeliveryPresets,
  type DeliveryPreset,
} from "../src/upscale/deliveryPresets";

const preset: DeliveryPreset = {
  id: "test-1",
  name: "Web 1600",
  geometry: { mode: "long-edge", long_edge: 1600 },
  outputFormat: "jpeg",
  outputRoot: "/tmp/exports",
  nameTemplate: "{name}-{width}x{height}",
};
const raw = (presets: unknown[]) => JSON.stringify({ schemaVersion: 1, presets });

describe("local delivery presets", () => {
  it("round trips delivery settings without storing source, engine or approval", () => {
    const saved = parseDeliveryPresets(raw([preset]));
    expect(saved).toEqual([preset]);
    expect(parseDeliveryPresets(null)).toEqual([]);
  });
  it.each([
    { geometry: { mode: "scale", scale: 3 } },
    { geometry: { mode: "dimensions", width: 0 } },
    { geometry: { mode: "unknown" } },
    { geometry: { mode: "physical", ppi: 300, physical_width: 2, physical_unit: "px" } },
    { name: "" },
    { outputFormat: "gif" },
    { outputRoot: "a\u0000b" },
    { nameTemplate: "../{name}" },
    { nameTemplate: "" },
    { geometry: null },
  ])("rejects malformed stored settings: %j", (change) => {
    expect(() => parseDeliveryPresets(raw([{ ...preset, ...change }]))).toThrow(/.+/u);
  });
  it("rejects duplicates, newer versions and an oversized registry", () => {
    expect(() => parseDeliveryPresets(raw([preset, preset]))).toThrow("invalide");
    expect(() => parseDeliveryPresets(raw([preset, { ...preset, id: "different" }]))).toThrow(
      "invalide",
    );
    expect(() => parseDeliveryPresets(JSON.stringify({ schemaVersion: 2, presets: [] }))).toThrow(
      "Version",
    );
    expect(() =>
      parseDeliveryPresets(
        raw(Array.from({ length: 21 }, (_, i) => ({ ...preset, id: `${i}`, name: `${i}` }))),
      ),
    ).toThrow("Version");
  });
  it("does not overwrite a registry changed by another window", () => {
    let value: string | null = null;
    const storage = {
      getItem: () => value,
      setItem: (_key: string, next: string) => {
        value = next;
      },
    };
    const saved = storeDeliveryPresets(storage, null, [preset]);
    expect(value).toBe(saved);
    expect(() => storeDeliveryPresets(storage, null, [])).toThrow("autre fenêtre");
    expect(value).toBe(saved);
    storeDeliveryPresets(storage, saved, []);
    expect(parseDeliveryPresets(value)).toEqual([]);
  });
  it("reports denied storage writes instead of success", () => {
    expect(() =>
      storeDeliveryPresets(
        {
          getItem: () => null,
          setItem: () => {
            throw new Error("Quota exceeded");
          },
        },
        null,
        [preset],
      ),
    ).toThrow("Quota exceeded");
  });
  it("validates syntax but leaves final filenames and rounding to the core", () => {
    expect(nameTemplateError(null)).toBeNull();
    expect(nameTemplateError("{name}-{width}x{height}-{index}")).toBeNull();
    for (const template of [
      "",
      "{name.foo}",
      "{name:04}",
      "{other}",
      "a/b",
      "{name}.",
      "é".repeat(101),
    ])
      expect(nameTemplateError(template)).not.toBeNull();
  });
});
