import { formatBytes } from "./format";
import type { OutputFormat } from "./types";

export interface SingleImageLaunchBrief {
  summary: string;
  limits: string;
  exception: string | null;
  color: string | null;
}

const FORMAT_LABEL: Record<OutputFormat, string> = {
  png: "PNG",
  jpeg: "JPEG",
  webp: "WebP",
  tiff: "TIFF",
};

export function singleImageLaunchBrief({
  width,
  height,
  format,
  bitDepth,
  destinationLabel,
  workingSetBytes,
  sourceIccSha256,
  colorKnown,
  reducesImage,
  aspectChanged,
}: {
  width: number | null;
  height: number | null;
  format: OutputFormat;
  bitDepth: 8 | 16 | null;
  destinationLabel: string;
  workingSetBytes: number | null;
  sourceIccSha256: string | null;
  colorKnown: boolean;
  reducesImage: boolean;
  aspectChanged: boolean;
}): SingleImageLaunchBrief {
  const size = width && height ? `${width} × ${height} px` : "dimensions après vérification";
  const depth = bitDepth ? `${bitDepth} bits` : "profondeur inconnue";
  const summary = `1 image · ${size} · ${FORMAT_LABEL[format]} · ${depth} · ${destinationLabel}`;
  const limits = workingSetBytes
    ? `Taille du fichier et durée non estimées. Mémoire de travail minimale : ${formatBytes(workingSetBytes)}. Moteur et caches exclus.`
    : "Taille du fichier et durée non estimées.";
  return {
    summary,
    limits,
    exception: launchException({ bitDepth, format, reducesImage, aspectChanged }),
    color: colorLine(colorKnown, sourceIccSha256),
  };
}

export function batchLaunchException(
  images: readonly { bitDepth?: number; width?: number; height?: number }[],
  format: OutputFormat,
): string | null {
  if (images.length === 0) return null;
  if (images.some((image) => image.bitDepth === 16) && (format === "jpeg" || format === "webp")) {
    return "Une source 16 bits est dans la file. JPEG et WebP sont refusés : PNG ou TIFF seulement.";
  }
  const unknown = images.filter((image) => !image.width || !image.height).length;
  if (unknown === 1) {
    return "1 image n’a pas de dimensions connues. Elle n’entre pas dans la sortie prévue.";
  }
  if (unknown > 1) {
    return `${unknown} images n’ont pas de dimensions connues. Elles n’entrent pas dans la sortie prévue.`;
  }
  return null;
}

export function verifiedFileSentence(sha256: string | null): string {
  if (!sha256) {
    return "Empreinte locale du fichier. Ce n’est pas une fidélité ni une qualité certifiée.";
  }
  return `Empreinte ${sha256.slice(0, 12)}…. Ce n’est pas une fidélité ni une qualité certifiée.`;
}

function launchException({
  bitDepth,
  format,
  reducesImage,
  aspectChanged,
}: {
  bitDepth: 8 | 16 | null;
  format: OutputFormat;
  reducesImage: boolean;
  aspectChanged: boolean;
}): string | null {
  if (bitDepth === 16 && (format === "jpeg" || format === "webp")) {
    return "JPEG et WebP sont refusés pour un master 16 bits. PNG ou TIFF seulement.";
  }
  if (reducesImage) return "Cette cible réduit l’image.";
  if (aspectChanged) return "Les proportions seront modifiées.";
  return null;
}

function colorLine(colorKnown: boolean, sourceIccSha256: string | null): string | null {
  if (!colorKnown) return null;
  if (!sourceIccSha256 || !/^[0-9a-f]{64}$/.test(sourceIccSha256)) {
    return "Aucun profil couleur source.";
  }
  return `Profil couleur source : empreinte ${sourceIccSha256.slice(0, 8)}. La conservation se vérifie sur le fichier créé.`;
}
