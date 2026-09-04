import type { WorkspaceMode } from "./workspaceMode";

export type TechnicalEvidenceScreen = "sessions" | "jobs" | "compare" | "history";
export type EvidenceScreen = "library" | TechnicalEvidenceScreen;
export type LocalScreen = "upscale" | "queue" | "models";
export type Screen = LocalScreen | EvidenceScreen;

const SIMPLE_NAVIGATION: readonly Screen[] = ["upscale", "queue", "library", "models"];
const LAB_NAVIGATION: readonly Screen[] = [
  "upscale",
  "queue",
  "models",
  "sessions",
  "jobs",
  "compare",
  "history",
];

export function isEvidenceScreen(screen: Screen): screen is EvidenceScreen {
  return (
    screen === "library" ||
    screen === "sessions" ||
    screen === "jobs" ||
    screen === "compare" ||
    screen === "history"
  );
}

export function navigationScreens(mode: WorkspaceMode): readonly Screen[] {
  return mode === "simple" ? SIMPLE_NAVIGATION : LAB_NAVIGATION;
}

export function screenForWorkspaceMode(screen: Screen, mode: WorkspaceMode): Screen {
  if (mode === "simple" && isEvidenceScreen(screen)) return "library";
  if (mode === "lab" && screen === "library") return "history";
  return screen;
}
