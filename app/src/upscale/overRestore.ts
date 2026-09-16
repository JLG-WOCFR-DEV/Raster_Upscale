import type { WorkspaceMode } from "../workspaceMode";
import type { UpscaleDomain } from "./types";

export const OVER_RESTORE_PROTOCOL = "over-restore-reading-v1";

export const OVER_RESTORE_LIMITATION =
  "Lecture des faits déjà choisis (domaine, échelle, extension). Pas un juge OCR. Pas un changement de géométrie.";

export interface OverRestoreNotice {
  title: string;
  body: string;
  limitation: string;
  protocol: string;
}

export function jpegSourceExtension(extension: string): boolean {
  const normalized = extension.trim().toLowerCase();
  return normalized === "jpg" || normalized === "jpeg";
}

export function documentStillReadableDomain(domain: UpscaleDomain): boolean {
  return domain === "document-text" || domain === "illustration-screen";
}

export function scaleLooksTwoX(input: {
  effectiveScaleX?: number | null;
  effectiveScaleY?: number | null;
  geometryMode: string;
  scale: 2 | 4;
}): boolean {
  if (input.geometryMode === "scale") return input.scale === 2;
  return input.effectiveScaleX === 2 && input.effectiveScaleY === 2;
}

export function creativeEngineBlockedForDocument(domain: UpscaleDomain): boolean {
  return documentStillReadableDomain(domain);
}

export function overRestoreNotice(input: {
  domain: UpscaleDomain;
  effectiveScaleX?: number | null;
  effectiveScaleY?: number | null;
  geometryMode: string;
  scale: 2 | 4;
  sourceExtension: string;
  workspaceMode: WorkspaceMode;
}): OverRestoreNotice | null {
  if (input.workspaceMode !== "lab") return null;
  if (!documentStillReadableDomain(input.domain)) return null;
  if (!scaleLooksTwoX(input)) return null;
  const jpeg = jpegSourceExtension(input.sourceExtension);
  return {
    protocol: OVER_RESTORE_PROTOCOL,
    title: "Trop restaurer",
    body: jpeg
      ? "JPEG ×2 : le neural peut empirer une lecture encore possible. Reste sur Fidèle / Texte. Tester une zone plutôt que Créatif IA. Aucun pré-downscale n’est appliqué."
      : "×2 sur un document encore lisible : SeedVR2 peut empirer l’OCR. Reste sur Fidèle / Texte. Tester une zone plutôt que Créatif IA. Aucun pré-downscale n’est appliqué.",
    limitation: OVER_RESTORE_LIMITATION,
  };
}
