import type { WorkspaceMode } from "../workspaceMode";
import type { DifficultyMap, DifficultyRoi, DifficultySignal } from "./types";

export const MAX_DIFFICULTY_ROIS = 8;

const SIGNAL_IDS = new Set([
  "clipping_low_fraction",
  "clipping_high_fraction",
  "clipping_total_delta_from_input",
  "redgrad_input_mae_rgb",
  "redgrad_input_ssim",
  "redgrad_input_mae_std",
  "face_art_residual_hf",
  "face_art_index",
  "face_art_oversharpen",
  "face_art_oversmooth",
  "face_art_clip_delta",
  "face_art_chroma_mae",
]);

const CATEGORIES = new Set(["clipping", "redgradation", "face_art"]);

function finiteBox(value: number): boolean {
  return typeof value === "number" && Number.isFinite(value) && value >= 0;
}

function verifiedSignal(signal: DifficultySignal | null | undefined): DifficultySignal | null {
  if (
    !signal ||
    !SIGNAL_IDS.has(signal.signalId) ||
    !CATEGORIES.has(signal.category) ||
    signal.availability !== "observed" ||
    signal.label.trim().length === 0 ||
    signal.valueLabel.trim().length === 0 ||
    signal.unit.trim().length === 0 ||
    signal.protocol.trim().length === 0 ||
    signal.limitation.trim().length === 0
  ) {
    return null;
  }
  return signal;
}

function verifiedRoi(roi: DifficultyRoi | null | undefined): DifficultyRoi | null {
  if (
    !roi ||
    roi.roiId.trim().length === 0 ||
    roi.roiId.length > 80 ||
    roi.label.trim().length === 0 ||
    roi.label.length > 80 ||
    !finiteBox(roi.x) ||
    !finiteBox(roi.y) ||
    !Number.isFinite(roi.width) ||
    !Number.isFinite(roi.height) ||
    roi.width <= 0 ||
    roi.height <= 0
  ) {
    return null;
  }
  return {
    ...roi,
    readings: roi.readings.filter(
      (reading) => SIGNAL_IDS.has(reading.signalId) && reading.valueLabel.trim().length > 0,
    ),
  };
}

export function verifiedDifficultyMap(
  value: DifficultyMap | null | undefined,
): DifficultyMap | null {
  if (!value) return null;
  const signals = value.signals
    .map(verifiedSignal)
    .filter((signal): signal is DifficultySignal => Boolean(signal));
  const rois = value.rois
    .map(verifiedRoi)
    .filter((roi): roi is DifficultyRoi => Boolean(roi))
    .slice(0, MAX_DIFFICULTY_ROIS);
  if (signals.length === 0 && rois.length === 0) return null;
  return { signals, rois };
}

export function difficultyOverlayVisible(input: {
  difference?: boolean;
  previewMasterCrop?: boolean;
  workspaceMode: WorkspaceMode;
}): boolean {
  return input.workspaceMode === "lab" && !input.previewMasterCrop && !input.difference;
}

export function difficultyCalibrationCopy(calibration: string): string {
  if (calibration === "descriptive") return "descriptif";
  if (calibration === "human-calibrated") return "calibré humain";
  return "non calibré";
}

export function difficultyRoiCopy(roi: DifficultyRoi): string {
  return `${roi.label} · ${roi.x}, ${roi.y} · ${roi.width} × ${roi.height} px sortie`;
}

export function difficultyRoiOverlayStyle(
  roi: DifficultyRoi,
  image: { height: number; width: number },
): { height: string; left: string; top: string; width: string } | null {
  if (image.width <= 0 || image.height <= 0) return null;
  return {
    left: `${(roi.x / image.width) * 100}%`,
    top: `${(roi.y / image.height) * 100}%`,
    width: `${(roi.width / image.width) * 100}%`,
    height: `${(roi.height / image.height) * 100}%`,
  };
}

export const DIFFICULTY_MAP_LEGEND =
  "Où un génératif est souvent tentant — lecture seule, non calibrée, pas un masque de mixage. Aucune action.";
