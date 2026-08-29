import type { OutputFormat } from "./types";

const IMAGE_EXTENSIONS = new Set(["bmp", "jpeg", "jpg", "png", "tif", "tiff", "webp"]);
const OUTPUT_EXTENSIONS: Record<OutputFormat, string> = {
  png: "png",
  jpeg: "jpg",
  webp: "webp",
  tiff: "tif",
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
  return `${(bytes / (1_024 * 1_024)).toFixed(1)} Mo`;
}

export function formatDuration(milliseconds: number): string {
  if (milliseconds < 1_000) return `${milliseconds} ms`;
  return `${(milliseconds / 1_000).toFixed(milliseconds < 10_000 ? 1 : 0)} s`;
}

export function fileName(path: string): string {
  return path.split(/[\\/]/).pop() ?? path;
}

export function outputFileName(inputName: string, scale: 2 | 4, format: OutputFormat): string {
  const separator = inputName.lastIndexOf(".");
  const stem = separator > 0 ? inputName.slice(0, separator) : inputName;
  return `${stem}-upscaled-${scale}x.${OUTPUT_EXTENSIONS[format]}`;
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
