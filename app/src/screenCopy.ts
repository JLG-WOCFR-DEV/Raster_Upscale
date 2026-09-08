import type { Screen } from "./navigation";

export const SCREEN_COPY: Record<Screen, { title: string; empty: string }> = {
  upscale: { title: "Upscale", empty: "" },
  queue: { title: "File d’attente", empty: "" },
  library: { title: "Bibliothèque", empty: "Aucune preuve reconnue dans cette racine." },
  models: { title: "Modèles", empty: "" },
  sessions: { title: "Sessions", empty: "Aucune session, run ou batch reconnu dans cette racine." },
  jobs: { title: "Journaux", empty: "Aucun journal local reconnu dans cette racine." },
  compare: {
    title: "Comparaisons",
    empty: "Aucun workspace de comparaison reconnu dans cette racine.",
  },
  history: { title: "Historique", empty: "Aucune preuve reconnue dans cette racine." },
};
