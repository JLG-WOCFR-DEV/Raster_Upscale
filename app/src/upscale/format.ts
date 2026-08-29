const IMAGE_EXTENSIONS = new Set(["bmp", "jpeg", "jpg", "png", "tif", "tiff", "webp"]);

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
