import { describe, expect, it } from "vitest";

import {
  isUpscalePresetAvailable,
  presetEngineProbe,
  presetIdForRecipe,
  upscalePreset,
} from "../src/upscale/presets";
import { auditionProfileForLabel, displayAuditionProfileLabel } from "../src/upscale/useAudition";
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
  it("keeps Lanczos presets choosable when no engine probe has arrived yet", () => {
    expect(isUpscalePresetAvailable(upscalePreset("text-illustration"), null)).toBe(true);
    expect(isUpscalePresetAvailable(upscalePreset("faithful"), null)).toBe(true);
    expect(isUpscalePresetAvailable(upscalePreset("photo"), null)).toBe(false);
    expect(isUpscalePresetAvailable(upscalePreset("faithful"), lanczos)).toBe(true);
    expect(
      isUpscalePresetAvailable(upscalePreset("photo"), { ...lanczos, available: false }, true),
    ).toBe(false);
  });

  it("maps every explicit choice to a frozen engine, intent and domain", () => {
    expect(upscalePreset("faithful")).toMatchObject({
      engineId: "lanczos",
      intent: "faithful",
      domain: "photo",
      treatmentProfile: "lanczos-faithful",
    });
    expect(upscalePreset("restore")).toMatchObject({
      engineId: "lanczos",
      intent: "restore",
      domain: "photo",
      treatmentProfile: "lanczos-crisp",
    });
    expect(upscalePreset("photo")).toMatchObject({
      engineId: "mflux-seedvr2-3b",
      intent: "creative-experimental",
      domain: "photo",
      treatmentProfile: "seedvr2-balanced",
      experimental: true,
    });
    expect(upscalePreset("text-illustration")).toMatchObject({
      engineId: "lanczos",
      intent: "faithful",
      domain: "illustration-screen",
      treatmentProfile: "lanczos-faithful",
    });
  });

  it("never substitutes Lanczos when the Photo engine is absent", () => {
    expect(presetEngineProbe(upscalePreset("photo"), [lanczos])).toBeNull();
  });

  it("restores the visible choice from durable recipe facts", () => {
    expect(presetIdForRecipe("lanczos", "document-text")).toBe("text-illustration");
    expect(presetIdForRecipe("lanczos", "photo")).toBe("faithful");
    expect(presetIdForRecipe("lanczos", "photo", "restore")).toBe("restore");
    expect(presetIdForRecipe("mflux-seedvr2-3b", "photo")).toBe("photo");
  });

  it("shows intention labels without using them as durable identity", () => {
    expect(upscalePreset("faithful")).toMatchObject({
      id: "faithful",
      label: "Fidèle",
      engineId: "lanczos",
    });
    expect(upscalePreset("restore")).toMatchObject({
      id: "restore",
      label: "Netteté douce",
      treatmentProfile: "lanczos-crisp",
    });
    expect(upscalePreset("photo")).toMatchObject({
      id: "photo",
      label: "Créatif IA",
      engineId: "mflux-seedvr2-3b",
    });
    expect(upscalePreset("faithful").description).toBe("Rééchantillonne. N’invente aucun détail.");
    expect(upscalePreset("restore").description).toBe(
      "Toujours Lanczos, avec un peu plus de contraste local.",
    );
    expect(upscalePreset("photo").description).toBe(
      "Peut inventer texture, texte ou structure. Photos seulement.",
    );
    expect(upscalePreset("text-illustration").description).toMatch(/pas une restauration OCR/i);
  });

  it("maps historical audition labels to the current display without changing profiles", () => {
    expect(auditionProfileForLabel("Net")).toBe("lanczos-crisp");
    expect(auditionProfileForLabel("Restauration")).toBe("lanczos-crisp");
    expect(auditionProfileForLabel("Photo IA")).toBe("seedvr2-balanced");
    expect(displayAuditionProfileLabel("Net")).toBe("Netteté douce");
    expect(displayAuditionProfileLabel("Photo IA")).toBe("Créatif IA");
    expect(displayAuditionProfileLabel("Créatif IA")).toBe("Créatif IA");
  });
});
