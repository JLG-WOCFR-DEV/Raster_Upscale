import type { PreparedImage } from "./types";

export type BatchMoveDirection = "up" | "down";

export function moveBatchImage(
  images: PreparedImage[],
  path: string,
  direction: BatchMoveDirection,
): PreparedImage[] {
  const index = images.findIndex((image) => image.path === path);
  const target = direction === "up" ? index - 1 : index + 1;
  if (index < 0 || target < 0 || target >= images.length) return images;

  const reordered = [...images];
  [reordered[index], reordered[target]] = [reordered[target], reordered[index]];
  return reordered;
}
