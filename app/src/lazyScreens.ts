import { lazy } from "react";

import { isEvidenceScreen, type Screen } from "./navigation";

export type LazyScreenKind = "queue" | "models" | "evidence";

export interface LazyScreenFailureCopy {
  title: string;
  body: string;
  retry: string;
}

export function lazyScreenKind(screen: Screen): LazyScreenKind | null {
  if (screen === "queue") return "queue";
  if (screen === "models") return "models";
  if (isEvidenceScreen(screen)) return "evidence";
  return null;
}

export function lazyScreenFailureCopy(screenTitle: string): LazyScreenFailureCopy {
  return {
    title: `${screenTitle} indisponible`,
    body: "Cet écran local n’a pas pu se charger. Upscale et la navigation restent disponibles. Réessaie sans quitter l’app.",
    retry: "Réessayer",
  };
}

export function bumpLazyGeneration(
  current: Record<LazyScreenKind, number>,
  kind: LazyScreenKind,
): Record<LazyScreenKind, number> {
  return { ...current, [kind]: current[kind] + 1 };
}

export function createLazyBatchQueueScreen() {
  return lazy(async () => {
    const module = await import("./upscale/BatchQueueScreen");
    return { default: module.BatchQueueScreen };
  });
}

export function createLazyModelManagerScreen() {
  return lazy(async () => {
    const module = await import("./models/ModelManagerScreen");
    return { default: module.ModelManagerScreen };
  });
}

export function createLazyEvidenceLibraryScreen() {
  return lazy(async () => {
    const module = await import("./evidence/EvidenceLibraryScreen");
    return { default: module.EvidenceLibraryScreen };
  });
}

export function createInitialLazyScreens() {
  return {
    queue: { generation: 0, Screen: createLazyBatchQueueScreen() },
    models: { generation: 0, Screen: createLazyModelManagerScreen() },
    evidence: { generation: 0, Screen: createLazyEvidenceLibraryScreen() },
  };
}

export function replaceLazyScreen(
  current: ReturnType<typeof createInitialLazyScreens>,
  kind: LazyScreenKind,
): ReturnType<typeof createInitialLazyScreens> {
  const Screen =
    kind === "queue"
      ? createLazyBatchQueueScreen()
      : kind === "models"
        ? createLazyModelManagerScreen()
        : createLazyEvidenceLibraryScreen();
  return {
    ...current,
    [kind]: { generation: current[kind].generation + 1, Screen },
  };
}
