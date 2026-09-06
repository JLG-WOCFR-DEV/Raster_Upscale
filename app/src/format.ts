import type { EvidenceKind, EvidenceStatus } from "./evidence/types";

const dateFormatter = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "medium",
  timeStyle: "short",
});

export function formatDate(value: string | null): string {
  if (!value) return "Non enregistré";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? value : dateFormatter.format(date);
}

export function kindLabel(kind: EvidenceKind): string {
  return {
    session: "Session",
    run: "Run",
    batch: "Batch",
    job: "Job",
    workspace: "Comparaison",
    delivery: "Livraisons",
  }[kind];
}

export function statusLabel(status: EvidenceStatus): string {
  return {
    succeeded: "Réussi",
    failed: "Échec",
    running: "En cours",
    interrupted: "Interrompu",
    partial: "Partiel",
    pending: "En attente",
    unknown: "Non renseigné",
  }[status];
}
