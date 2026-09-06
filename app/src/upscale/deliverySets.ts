import type { DeliveryPlan, DeliverySetRecord } from "../generated/delivery-schema";
import { nameTemplateError } from "./deliveryPresets";
import { geometryDraft, parseGeometryDraft, type GeometryDraft } from "./outputGeometry";
import type { OutputFormat, OutputGeometry, UpscaleResult } from "./types";

export type { DeliveryPlan, DeliverySetRecord };
export interface DeliveryTargetDraft {
  id: string;
  format: OutputFormat;
  geometry: GeometryDraft;
  nameTemplate: string;
  quality: string;
  bitDepth: 8 | 16;
}
export interface DeliveryRequest {
  batchDirectory: string;
  runId: string;
  outputDirectory: string;
  targets: Array<{
    id: string;
    format: OutputFormat;
    geometry: OutputGeometry;
    name_template: string;
    quality: number | null;
    bit_depth: 8 | 16;
  }>;
}
export interface DeliveryReceipt {
  record_path: string;
  record: DeliverySetRecord;
  inspection_error?: string;
}

export function newDeliveryTarget(bitDepth: 8 | 16 = 8): DeliveryTargetDraft {
  return {
    id: crypto.randomUUID(),
    format: "png",
    geometry: geometryDraft({ mode: "restore-1x" }),
    nameTemplate: "{name}-{width}x{height}-{index}",
    quality: "95",
    bitDepth,
  };
}

export function targetErrors(target: DeliveryTargetDraft) {
  const geometry = parseGeometryDraft(target.geometry);
  const quality = Number(target.quality.trim());
  return {
    geometry: geometry.geometry ? null : "Vérifie les dimensions de ce livrable.",
    nameTemplate: nameTemplateError(target.nameTemplate),
    quality:
      ["jpeg", "webp"].includes(target.format) &&
      (!target.quality.trim() || !Number.isInteger(quality) || quality < 1 || quality > 100)
        ? "Indique une qualité entière de 1 à 100."
        : null,
    format:
      target.bitDepth === 16 && ["jpeg", "webp"].includes(target.format)
        ? "Les livraisons 16 bits n’admettent que PNG et TIFF."
        : target.bitDepth === 16 && target.geometry.mode === "physical"
          ? "Les livraisons 16 bits n’admettent pas de dimensions physiques / PPI."
          : null,
  };
}

export function deliveryRequest(
  result: Pick<UpscaleResult, "runDirectory" | "runId">,
  outputDirectory: string,
  targets: DeliveryTargetDraft[],
): DeliveryRequest | null {
  if (
    !outputDirectory ||
    targets.length < 1 ||
    targets.length > 8 ||
    targets.some((target) => Object.values(targetErrors(target)).some(Boolean))
  )
    return null;
  return {
    batchDirectory: result.runDirectory,
    runId: result.runId,
    outputDirectory,
    targets: targets.map((target) => ({
      id: target.id,
      format: target.format,
      geometry: parseGeometryDraft(target.geometry).geometry!,
      name_template: target.nameTemplate,
      quality: ["jpeg", "webp"].includes(target.format) ? Number(target.quality) : null,
      bit_depth: target.bitDepth,
    })),
  };
}

export function deliveryError(reason: unknown): string {
  const message = reason instanceof Error ? reason.message : String(reason);
  if (/plan changed|plan confirmé/.test(message))
    return "La source, les réglages ou les noms ont changé. Vérifie à nouveau les livrables avant de confirmer.";
  if (/JPEG.*alpha/.test(message))
    return "Le master contient de la transparence. Choisis PNG, TIFF ou WebP à la place du JPEG.";
  if (/WebP.*PPI/.test(message))
    return "WebP ne conserve pas les PPI vérifiés. Choisis PNG, TIFF ou JPEG pour l’impression.";
  if (/preserve.*alpha/.test(message))
    return "L’encodeur n’a pas conservé le canal alpha. Aucun livrable n’a été publié pour cette cible ; choisis PNG ou TIFF.";
  if (/100 MP/.test(message) || /16,777,216/.test(message) || /16777216/.test(message))
    return "Le master 8 bits reste sous 100 mégapixels ; le master 16 bits sous 16,78 mégapixels.";
  if (/insufficient free disk/.test(message))
    return "L’espace disque disponible est insuffisant. Libère de la place ou choisis un autre dossier.";
  return message;
}

const RECEIPTS_KEY = "raster.delivery-receipts.v1";
interface ReceiptPointer {
  runId: string;
  batchDirectory: string;
  path: string;
}
function pointers(storage: Pick<Storage, "getItem">): ReceiptPointer[] {
  const raw = storage.getItem(RECEIPTS_KEY);
  if (!raw) return [];
  if (raw.length > 200_000) throw new Error("L’index des livrables est trop volumineux.");
  const values: unknown = JSON.parse(raw);
  if (
    !Array.isArray(values) ||
    values.length > 20 ||
    values.some(
      (value) =>
        !value ||
        typeof value !== "object" ||
        !["runId", "batchDirectory", "path"].every(
          (key) =>
            typeof value[key] === "string" && value[key].length > 0 && value[key].length <= 4096,
        ),
    )
  )
    throw new Error(
      "L’index des livrables est illisible. Les fichiers exportés restent dans leur dossier.",
    );
  return values as ReceiptPointer[];
}
export function latestDeliveryPointer(
  storage: Pick<Storage, "getItem">,
  result: Pick<UpscaleResult, "runDirectory" | "runId">,
): string | null {
  return (
    pointers(storage).find(
      (value) => value.runId === result.runId && value.batchDirectory === result.runDirectory,
    )?.path ?? null
  );
}
export function storeDeliveryPointer(
  storage: Pick<Storage, "getItem" | "setItem">,
  result: Pick<UpscaleResult, "runDirectory" | "runId">,
  receipt: DeliveryReceipt,
): void {
  if (receipt.record.plan.intent.master.run_id !== result.runId)
    throw new Error("La preuve de livraison appartient à un autre résultat.");
  const kept = pointers(storage).filter(
    (value) => value.runId !== result.runId || value.batchDirectory !== result.runDirectory,
  );
  storage.setItem(
    RECEIPTS_KEY,
    JSON.stringify(
      [
        { runId: result.runId, batchDirectory: result.runDirectory, path: receipt.record_path },
        ...kept,
      ].slice(0, 20),
    ),
  );
}
