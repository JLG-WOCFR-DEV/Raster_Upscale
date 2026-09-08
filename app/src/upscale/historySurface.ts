import type { HistoryHandoff } from "../evidence/historyReplay";
import { presetIdForRecipe, type UpscalePresetId } from "./presets";
import type { ImageSource, UpscaleSession, UpscaleVariant } from "./types";

export function errorMessage(reason: unknown): string {
  if (reason instanceof Error) return reason.message;
  if (typeof reason === "string") return reason;
  return "Le traitement local a échoué sans détail exploitable.";
}

export function sourceFromSession(session: UpscaleSession): ImageSource | null {
  if (
    session.status === "ready" ||
    session.status === "running" ||
    session.status === "succeeded" ||
    session.status === "cancelled"
  )
    return session.source;
  return session.status === "failed" ? session.source : null;
}

export function initialHistorySurface(
  handoff: HistoryHandoff | null,
  imageUrl: (path: string) => string,
): {
  notice: string | null;
  presetId: UpscalePresetId | undefined;
  session: UpscaleSession;
  variants: UpscaleVariant[];
} {
  if (!handoff) {
    return { notice: null, presetId: undefined, session: { status: "empty" }, variants: [] };
  }
  const { inspection } = handoff;
  const source: ImageSource = {
    kind: "tauri",
    image: inspection.source,
    previewUrl: imageUrl(inspection.source.path),
  };
  const presetId = presetIdForRecipe(
    inspection.result.engineId,
    inspection.result.domain,
    inspection.result.intent,
  );
  if (handoff.action === "prepare-again") {
    return {
      notice:
        "Recette préparée depuis l’historique. Vérifie les réglages puis lance le traitement manuellement.",
      presetId,
      session: { status: "ready", source },
      variants: [],
    };
  }
  const outputPreviewUrl = imageUrl(inspection.result.outputPath);
  return {
    notice:
      "Résultat rouvert depuis l’historique après vérification de la source, de la sortie et des empreintes.",
    presetId,
    session: {
      status: "succeeded",
      source,
      outputRoot: inspection.outputRoot,
      result: inspection.result,
      outputPreviewUrl,
    },
    variants: [{ result: inspection.result, previewUrl: outputPreviewUrl }],
  };
}
