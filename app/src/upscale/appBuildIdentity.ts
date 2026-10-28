import type { AppBuildIdentity } from "./types";

export type AppBuildIdentityState =
  | { status: "outside-app" }
  | { status: "loading" }
  | { status: "ready"; identity: AppBuildIdentity }
  | { status: "unavailable" };

// Le libellé vient du Rust tel quel : l'interface ne reformate jamais
// l'identité, pour qu'elle concorde avec l'export support et le reçu.
export function appBuildIdentityCopy(state: AppBuildIdentityState): string {
  if (state.status === "outside-app") return "Disponible dans l’app macOS";
  if (state.status === "loading") return "Lecture…";
  if (state.status === "unavailable") return "non lisible";
  return state.identity.label;
}
