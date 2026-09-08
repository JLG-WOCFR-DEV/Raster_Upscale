import { describe, expect, it } from "vitest";

import {
  upscaleActionDisabled,
  upscaleActionExplanation,
  upscaleLaunchRefusal,
} from "../src/upscale/upscaleAction";
import type { RuntimeState, UpscaleEngineProbe } from "../src/upscale/types";

const checking: RuntimeState = { status: "checking", action: "check" };
const unavailable: RuntimeState = { status: "unavailable", detail: "Helper Python absent." };
const ready: RuntimeState = {
  status: "ready",
  probe: {
    available: true,
    version: "0.5.0",
    interpreter: null,
    source: null,
    totalMemoryBytes: null,
    detail: "ok",
    controller: {
      available: true,
      protocolVersion: 1,
      coreVersion: "0.5.0",
      generation: 1,
      restartCount: 0,
      recovered: false,
    },
    engines: [],
  },
};

function engine(available: boolean, detail = "SeedVR2 non installé"): UpscaleEngineProbe {
  return {
    engineId: "mflux-seedvr2-3b",
    label: "SeedVR2",
    available,
    experimental: true,
    runtimeId: "mlx",
    provider: "mflux",
    device: "gpu",
    dtype: "float16",
    detail,
  };
}

describe("upscale launch and action gating", () => {
  it("refuses a browser preview launch without starting a local process", () => {
    expect(upscaleLaunchRefusal(false, ready)).toBe(
      "L’aperçu navigateur ne lance pas de processus local. Ouvre l’app macOS.",
    );
    expect(upscaleLaunchRefusal(true, checking)).toBe("Runtime en cours de vérification.");
    expect(upscaleLaunchRefusal(true, unavailable)).toBe("Helper Python absent.");
    expect(upscaleLaunchRefusal(true, ready)).toBeNull();
  });

  it("keeps the primary action disabled until a real local engine can run", () => {
    expect(
      upscaleActionDisabled({
        tauri: true,
        runtimeReady: true,
        engineAvailable: true,
        isRunning: false,
        recipeBusy: false,
      }),
    ).toBe(false);
    expect(
      upscaleActionDisabled({
        tauri: false,
        runtimeReady: true,
        engineAvailable: true,
        isRunning: false,
        recipeBusy: false,
      }),
    ).toBe(true);
    expect(
      upscaleActionDisabled({
        tauri: true,
        runtimeReady: true,
        engineAvailable: false,
        isRunning: false,
        recipeBusy: false,
      }),
    ).toBe(true);
  });

  it("explains the blocked action without claiming a treatment started", () => {
    expect(
      upscaleActionExplanation({
        tauri: false,
        recipeBusy: false,
        runtime: ready,
        selectedEngine: engine(true),
      }),
    ).toBe("Le traitement réel est disponible dans l’app macOS.");
    expect(
      upscaleActionExplanation({
        tauri: true,
        recipeBusy: true,
        runtime: ready,
        selectedEngine: engine(true),
      }),
    ).toBe("Import ou export de recette locale en cours…");
    expect(
      upscaleActionExplanation({
        tauri: true,
        recipeBusy: false,
        runtime: ready,
        selectedEngine: engine(false),
      }),
    ).toBe("SeedVR2 non installé");
    expect(
      upscaleActionExplanation({
        tauri: true,
        recipeBusy: false,
        runtime: ready,
        selectedEngine: undefined,
      }),
    ).toBe("Ce moteur n’est pas disponible sur ce Mac.");
  });
});
