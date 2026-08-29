import { describe, expect, it } from "vitest";

import { presetEngineProbe, presetIdForRecipe, upscalePreset } from "../src/upscale/presets";
import type { UpscaleEngineProbe } from "../src/upscale/types";

const lanczos: UpscaleEngineProbe = {
  engineId: "lanczos",
  label: "Fidèle · Lanczos",
  available: true,
  experimental: false,
  runtimeId: "pillow-lanczos",
  provider: "pillow-cpu",
  device: "cpu",
  dtype: "uint8",
  detail: "Prêt",
};

describe("upscale presets", () => {
  it("maps every explicit choice to a frozen engine, intent and domain", () => {
    expect(upscalePreset("faithful")).toMatchObject({
      engineId: "lanczos",
      intent: "faithful",
      domain: "photo",
    });
    expect(upscalePreset("photo")).toMatchObject({
      engineId: "mflux-seedvr2-3b",
      intent: "creative-experimental",
      domain: "photo",
      experimental: true,
    });
    expect(upscalePreset("text-illustration")).toMatchObject({
      engineId: "lanczos",
      intent: "faithful",
      domain: "illustration-screen",
    });
  });

  it("never substitutes Lanczos when the Photo engine is absent", () => {
    expect(presetEngineProbe(upscalePreset("photo"), [lanczos])).toBeNull();
  });

  it("restores the visible choice from durable recipe facts", () => {
    expect(presetIdForRecipe("lanczos", "document-text")).toBe("text-illustration");
    expect(presetIdForRecipe("lanczos", "photo")).toBe("faithful");
    expect(presetIdForRecipe("mflux-seedvr2-3b", "photo")).toBe("photo");
  });
});
