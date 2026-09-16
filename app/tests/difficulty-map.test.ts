import { describe, expect, it } from "vitest";

import {
  DIFFICULTY_MAP_LEGEND,
  difficultyCalibrationCopy,
  difficultyOverlayVisible,
  difficultyRoiCopy,
  difficultyRoiOverlayStyle,
  verifiedDifficultyMap,
} from "../src/upscale/difficultyMap";
import type { DifficultyMap, DifficultySignal } from "../src/upscale/types";

function signal(overrides: Partial<DifficultySignal> = {}): DifficultySignal {
  return {
    signalId: "face_art_residual_hf",
    category: "face_art",
    label: "Haute fréquence / artefact portrait",
    valueLabel: "0.42",
    unit: "code-value",
    protocol: "portrait-artifact-v1",
    calibration: "uncalibrated",
    availability: "observed",
    limitation: "Proxy structurel de ROI, pas un détecteur de visage ni un verdict.",
    ...overrides,
  };
}

function map(overrides: Partial<DifficultyMap> = {}): DifficultyMap {
  return {
    signals: [signal()],
    rois: [
      {
        roiId: "lashes",
        label: "Cils",
        x: 48,
        y: 12,
        width: 64,
        height: 48,
        readings: [
          { signalId: "face_art_residual_hf", valueLabel: "0.51" },
          { signalId: "reference_psnr_db", valueLabel: "28.1" },
        ],
      },
    ],
    ...overrides,
  };
}

describe("verifiedDifficultyMap", () => {
  it("keeps allowlisted clipping, redgrad and ROI geometry without inventing a score", () => {
    const verified = verifiedDifficultyMap(
      map({
        signals: [
          signal({
            signalId: "clipping_total_delta_from_input",
            category: "clipping",
            label: "Clipping fraction delta from input",
            valueLabel: "0.02",
            unit: "fraction",
            protocol: "encoded-rgb-clipping-reference-free-v1",
            limitation: "Les extrema RGB encodés peuvent être intentionnels.",
          }),
          signal({
            signalId: "redgrad_input_mae_rgb",
            category: "redgradation",
            label: "Redgradation MAE",
            valueLabel: "10.3",
            protocol: "redgradation-cycle-v1",
            limitation: "La consistance de cycle n’est pas un score d’hallucination calibré.",
          }),
          signal({
            signalId: "reference_psnr_db",
            category: "geometry",
            label: "PSNR",
            valueLabel: "31.2",
            unit: "dB",
            protocol: "reference-psnr-v1",
            limitation: "Référence.",
          }),
          signal(),
        ],
      }),
    );
    expect(verified?.signals.map((entry) => entry.signalId)).toEqual([
      "clipping_total_delta_from_input",
      "redgrad_input_mae_rgb",
      "face_art_residual_hf",
    ]);
    expect(verified?.rois).toEqual([
      {
        roiId: "lashes",
        label: "Cils",
        x: 48,
        y: 12,
        width: 64,
        height: 48,
        readings: [{ signalId: "face_art_residual_hf", valueLabel: "0.51" }],
      },
    ]);
    expect(difficultyRoiCopy(verified!.rois[0]!)).toBe("Cils · 48, 12 · 64 × 48 px sortie");
    expect(difficultyCalibrationCopy("uncalibrated")).toBe("non calibré");
    expect(difficultyRoiOverlayStyle(verified!.rois[0]!, { width: 640, height: 480 })).toEqual({
      left: "7.5%",
      top: "2.5%",
      width: "10%",
      height: "10%",
    });
    const encoded = JSON.stringify(verified).toLowerCase();
    expect(encoded).not.toMatch(/best|recommend|advisor|lancer/);
    expect(DIFFICULTY_MAP_LEGEND).toMatch(/pas un masque de mixage/);
  });

  it("hides the overlay outside Lab, on a master crop, and on the RGB difference", () => {
    expect(difficultyOverlayVisible({ workspaceMode: "lab" })).toBe(true);
    expect(difficultyOverlayVisible({ workspaceMode: "simple" })).toBe(false);
    expect(difficultyOverlayVisible({ workspaceMode: "lab", previewMasterCrop: true })).toBe(false);
    expect(difficultyOverlayVisible({ workspaceMode: "lab", difference: true })).toBe(false);
  });

  it("drops an incomplete payload instead of filling a recommendation", () => {
    expect(
      verifiedDifficultyMap(
        map({
          signals: [signal({ limitation: "" })],
          rois: [],
        }),
      ),
    ).toBeNull();
  });
});
