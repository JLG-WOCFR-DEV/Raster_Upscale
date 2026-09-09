import { itemEffectiveFormat } from "./batchItemIdentity";
import { collidingPreviewNames } from "./format";
import type { OutputFormat, PreparedImage } from "./types";

export type BatchPreflightSeverity = "blocking" | "warning";

export type BatchPreflightCode = "alpha-jpeg" | "palette-jpeg" | "name-collision";

export interface BatchPreflightIssue {
  path: string;
  fileName: string;
  severity: BatchPreflightSeverity;
  code: BatchPreflightCode;
  message: string;
  action: string;
}

export function sourceHasAlpha(image: Pick<PreparedImage, "mode">): boolean {
  return image.mode === "RGBA" || image.mode === "LA";
}

export function batchDraftPreflight({
  images,
  batchScale,
  batchFormat,
  formatOverlays,
}: {
  images: readonly PreparedImage[];
  batchScale: 2 | 4;
  batchFormat: OutputFormat;
  formatOverlays: ReadonlyMap<string, OutputFormat>;
}): BatchPreflightIssue[] {
  const issues: BatchPreflightIssue[] = [];
  const colliding = collidingPreviewNames(images, batchScale, batchFormat, formatOverlays);
  for (const image of images) {
    const format = itemEffectiveFormat(image.path, batchFormat, formatOverlays);
    if (format === "jpeg" && sourceHasAlpha(image)) {
      issues.push({
        path: image.path,
        fileName: image.fileName,
        severity: "blocking",
        code: "alpha-jpeg",
        message: "JPEG refuse une source avec canal alpha.",
        action: "Choisis PNG, WebP ou TIFF pour cette image, ou retire-la de la file.",
      });
    } else if (format === "jpeg" && image.mode === "P") {
      issues.push({
        path: image.path,
        fileName: image.fileName,
        severity: "warning",
        code: "palette-jpeg",
        message: "Un PNG paletté peut porter de la transparence.",
        action:
          "Si le lancement refuse l’image, passe en PNG, WebP ou TIFF. Les autres images restent préparées.",
      });
    }
    if (colliding.has(image.path)) {
      issues.push({
        path: image.path,
        fileName: image.fileName,
        severity: "blocking",
        code: "name-collision",
        message: "Ce nom de livrable entre en collision avec une autre image de la file.",
        action: "Renomme la source ou change le format d’une des images.",
      });
    }
  }
  return issues;
}

export function blockingPreflightReason(issues: readonly BatchPreflightIssue[]): string | null {
  const blocking = issues.filter((issue) => issue.severity === "blocking");
  if (!blocking.length) return null;
  const first = blocking[0];
  const others = blocking.length - 1;
  const lead = `${first.message} ${first.action}`;
  if (!others) return lead;
  return `${lead} ${others} autre${others > 1 ? "s" : ""} blocage${others > 1 ? "s" : ""} restent affichés dans la file.`;
}
