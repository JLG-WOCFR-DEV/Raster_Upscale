import { LAST_BATCH_KEY, batchQueueErrorMessage } from "./useBatchRunRequest";
import { fileName } from "./format";

export type BatchRestoreKind = "moved" | "permission" | "invalid" | "altered" | "unknown";

export interface BatchRestoreIssue {
  kind: BatchRestoreKind;
  path: string;
  title: string;
  detail: string;
}

function reasonText(reason: unknown): string {
  return batchQueueErrorMessage(reason);
}

export function classifyBatchRestoreFailure(path: string, reason: unknown): BatchRestoreIssue {
  const message = reasonText(reason);
  const folded = message.toLocaleLowerCase("fr-FR");
  const location = fileName(path);

  if (
    folded.includes("permission") ||
    folded.includes("operation not permitted") ||
    folded.includes("eacces") ||
    folded.includes("refus")
  ) {
    return {
      kind: "permission",
      path,
      title: "Lecture de la file refusée",
      detail: `macOS n’autorise pas la lecture de « ${location} ». Relocaliser le dossier ou réessayer après avoir vérifié les permissions. Les preuves restent intactes.`,
    };
  }
  if (
    folded.includes("invalide") ||
    folded.includes("json") ||
    folded.includes("expected") ||
    folded.includes("syntax") ||
    folded.includes("preuve batch") ||
    folded.includes("journal de file")
  ) {
    return {
      kind: "invalid",
      path,
      title: "Journal de file illisible",
      detail: `Le dossier « ${location} » n’a pas un journal batch.json lisible. Relocaliser un dossier de file intact, ou oublier ce raccourci. Aucun livrable n’est supprimé.`,
    };
  }
  if (
    folded.includes("ne concordent pas") ||
    folded.includes("altér") ||
    folded.includes("empreinte") ||
    folded.includes("hash")
  ) {
    return {
      kind: "altered",
      path,
      title: "Preuve de file altérée",
      detail: `Le raccourci vers « ${location} » ne correspond plus à une preuve cohérente. Relocaliser le dossier déplacé, ou oublier uniquement le raccourci.`,
    };
  }
  if (
    folded.includes("inaccessible") ||
    folded.includes("no such file") ||
    folded.includes("not found") ||
    folded.includes("n’existe") ||
    folded.includes("n'existe") ||
    folded.includes("doit être un dossier")
  ) {
    return {
      kind: "moved",
      path,
      title: "File introuvable à l’emplacement précédent",
      detail: `Le dossier « ${location} » n’est plus accessible ici. Relocaliser la file, réessayer, ou oublier le raccourci. Les résultats et preuves déjà écrits ne sont pas effacés.`,
    };
  }
  return {
    kind: "unknown",
    path,
    title: "Dernière file indisponible",
    detail: `${message} Relocaliser, réessayer ou oublier uniquement le raccourci.`,
  };
}

export function forgetLastBatchShortcut(
  storage: Pick<Storage, "removeItem"> = window.localStorage,
): void {
  storage.removeItem(LAST_BATCH_KEY);
}

export function rememberLastBatchShortcut(
  path: string,
  storage: Pick<Storage, "setItem"> = window.localStorage,
): void {
  storage.setItem(LAST_BATCH_KEY, path);
}

export type RestorePickerDecision =
  | { action: "cancelled"; issue: BatchRestoreIssue }
  | { action: "picked"; path: string };

export function applyRestorePicker(
  previous: BatchRestoreIssue,
  pickedPath: string | null,
): RestorePickerDecision {
  if (!pickedPath) return { action: "cancelled", issue: previous };
  return { action: "picked", path: pickedPath };
}

export function isBatchLaunchCommand(command: string): boolean {
  return command === "run_upscale_batch" || command === "run_upscale";
}
