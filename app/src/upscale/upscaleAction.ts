import type { RuntimeState, UpscaleEngineProbe } from "./types";

export function upscaleLaunchRefusal(tauri: boolean, runtime: RuntimeState): string | null {
  if (!tauri) {
    return "L’aperçu navigateur ne lance pas de processus local. Ouvre l’app macOS.";
  }
  if (runtime.status === "checking") return "Runtime en cours de vérification.";
  if (runtime.status !== "ready") return runtime.detail;
  return null;
}

export function upscaleActionDisabled({
  tauri,
  engineAvailable,
  isRunning,
  recipeBusy,
  runtimeReady,
}: {
  tauri: boolean;
  engineAvailable: boolean;
  isRunning: boolean;
  recipeBusy: boolean;
  runtimeReady: boolean;
}): boolean {
  return !tauri || !runtimeReady || !engineAvailable || isRunning || recipeBusy;
}

export function upscaleActionExplanation({
  tauri,
  recipeBusy,
  runtime,
  selectedEngine,
}: {
  tauri: boolean;
  recipeBusy: boolean;
  runtime: RuntimeState;
  selectedEngine: UpscaleEngineProbe | undefined;
}): string | null {
  if (!tauri) return "Le traitement réel est disponible dans l’app macOS.";
  if (recipeBusy) return "Import ou export de recette locale en cours…";
  if (runtime.status === "checking") return "Vérification du runtime local en cours…";
  if (runtime.status === "unavailable") return runtime.detail;
  if (!selectedEngine?.available) {
    return selectedEngine?.detail ?? "Ce moteur n’est pas disponible sur ce Mac.";
  }
  return null;
}
