export type WorkspaceMode = "simple" | "lab";

export const WORKSPACE_MODE_KEY = "raster-upscale:workspace-mode:v1";

type PreferenceStorage = Pick<Storage, "getItem" | "setItem">;

export function readWorkspaceMode(storage?: PreferenceStorage): WorkspaceMode {
  try {
    const value = (storage ?? window.localStorage).getItem(WORKSPACE_MODE_KEY);
    return value === "lab" ? "lab" : "simple";
  } catch {
    return "simple";
  }
}

export function persistWorkspaceMode(mode: WorkspaceMode, storage?: PreferenceStorage): void {
  try {
    (storage ?? window.localStorage).setItem(WORKSPACE_MODE_KEY, mode);
  } catch {
    // Preference persistence must never block a local image workflow.
  }
}
