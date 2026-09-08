import { acceptsImageName } from "./format";

export const SINGLE_IMAGE_DROP_MESSAGE = "Dépose une seule image à la fois.";
export const UNSUPPORTED_IMAGE_FORMAT_MESSAGE =
  "Format non pris en charge. Utilise PNG, JPEG, WebP, TIFF ou BMP.";

export function nativeDropPath(paths: readonly string[]): { path: string } | { message: string } {
  if (paths.length !== 1) return { message: SINGLE_IMAGE_DROP_MESSAGE };
  return { path: paths[0] };
}

export function browserDropFile(file: File | null): { file: File } | { message: string } | null {
  if (!file) return null;
  if (!acceptsImageName(file.name)) return { message: UNSUPPORTED_IMAGE_FORMAT_MESSAGE };
  return { file };
}
