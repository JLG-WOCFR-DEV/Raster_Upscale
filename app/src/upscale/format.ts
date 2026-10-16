import type { OutputFormat } from "./types";

const IMAGE_EXTENSIONS = new Set(["bmp", "jpeg", "jpg", "png", "tif", "tiff", "webp"]);
const OUTPUT_EXTENSIONS: Record<OutputFormat, string> = {
  png: "png",
  jpeg: "jpg",
  webp: "webp",
  tiff: "tif",
};

const PROGRESS_PHASES: Record<string, { label: string; detail: string }> = {
  launch: { label: "Démarrage", detail: "Ouverture du moteur local." },
  "batch-files": { label: "Traitement", detail: "Préparation de l’image et de sa sortie." },
  "model-load": { label: "Moteur local", detail: "Initialisation du moteur sur ce Mac." },
  prepare: { label: "Préparation", detail: "Lecture et normalisation de l’image source." },
  inference: {
    label: "Agrandissement",
    detail: "Création des nouveaux pixels avec le moteur sélectionné.",
  },
  metrics: { label: "Vérification", detail: "Contrôle des dimensions et du fichier produit." },
  report: { label: "Preuve locale", detail: "Construction du rapport reproductible." },
  finalize: { label: "Enregistrement", detail: "Publication de la preuve du traitement." },
  "batch-finalize": {
    label: "Livraison",
    detail: "Vérification et enregistrement du fichier final.",
  },
  "audition-candidates": {
    label: "Comparaison locale",
    detail: "Chaque traitement de la zone est calculé à tour de rôle.",
  },
};

export function acceptsImageName(name: string): boolean {
  const extension = name.split(".").pop()?.toLocaleLowerCase("en");
  return extension ? IMAGE_EXTENSIONS.has(extension) : false;
}

export function fileExtension(name: string): string {
  return name.split(".").pop()?.toLocaleLowerCase("en") ?? "";
}

export function formatBytes(bytes: number): string {
  if (bytes < 1_024) return `${bytes} o`;
  if (bytes < 1_024 * 1_024) return `${(bytes / 1_024).toFixed(1)} Ko`;
  if (bytes >= 1_024 ** 3) return `${(bytes / 1_024 ** 3).toFixed(1)} Go`;
  return `${(bytes / (1_024 * 1_024)).toFixed(1)} Mo`;
}

export function formatFrenchCount(count: number, singular: string, plural: string): string {
  return `${count} ${count === 1 ? singular : plural}`;
}

export function formatDuration(milliseconds: number): string {
  if (!Number.isFinite(milliseconds) || milliseconds <= 0) return "non enregistrée";
  if (milliseconds < 1_000) return `${milliseconds} ms`;
  return `${(milliseconds / 1_000).toFixed(milliseconds < 10_000 ? 1 : 0)} s`;
}

export function formatProgressDuration(seconds: number): string {
  if (seconds < 60) return `${Math.max(0, Math.round(seconds))} s`;
  const minutes = Math.floor(seconds / 60);
  const remainder = Math.round(seconds % 60);
  return `${minutes} min ${remainder.toString().padStart(2, "0")} s`;
}

export function progressPhase(phase: string | null): { label: string; detail: string } {
  if (!phase) return PROGRESS_PHASES.launch;
  return (
    PROGRESS_PHASES[phase] ?? {
      label: "Traitement local",
      detail: "Le moteur poursuit le traitement sur ce Mac.",
    }
  );
}

export function progressPercentage(current: number | null, total: number | null): number | null {
  if (current === null || total === null || total <= 0) return null;
  return Math.min(100, Math.max(0, Math.round((current / total) * 100)));
}

export function fileName(path: string): string {
  return path.split(/[\\/]/).pop() ?? path;
}

export function outputFileName(inputName: string, scale: 2 | 4, format: OutputFormat): string {
  const separator = inputName.lastIndexOf(".");
  const stem = separator > 0 ? inputName.slice(0, separator) : inputName;
  return `${stem}-upscaled-${scale}x.${OUTPUT_EXTENSIONS[format]}`;
}

export function previewBatchDeliveryName(
  inputName: string,
  batchScale: 2 | 4,
  format: OutputFormat,
): string {
  return outputFileName(inputName, batchScale, format);
}

export function collidingPreviewNames(
  images: readonly { path: string; fileName: string }[],
  batchScale: 2 | 4,
  batchFormat: OutputFormat,
  formatOverlays: ReadonlyMap<string, OutputFormat>,
): Set<string> {
  const names = images.map((image) =>
    previewBatchDeliveryName(
      image.fileName,
      batchScale,
      formatOverlays.get(image.path) ?? batchFormat,
    ),
  );
  const counts = new Map<string, number>();
  for (const name of names) {
    counts.set(name, (counts.get(name) ?? 0) + 1);
  }
  return new Set(
    images.filter((_, index) => (counts.get(names[index]) ?? 0) > 1).map((image) => image.path),
  );
}

export function scaledDimensions(
  dimensions: { width: number; height: number } | null,
  scale: 2 | 4,
): { width: number; height: number; megapixels: number } | null {
  if (!dimensions) return null;
  const width = dimensions.width * scale;
  const height = dimensions.height * scale;
  return { width, height, megapixels: (width * height) / 1_000_000 };
}
