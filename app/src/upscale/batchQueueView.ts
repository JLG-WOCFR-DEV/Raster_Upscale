import type { PreparedImage } from "./types";

export type BatchConsultationSort = "queue" | "name" | "relative";

export function isBatchExecutionOrderView(query: string, sort: BatchConsultationSort): boolean {
  return sort === "queue" && query.trim() === "";
}

function consultationKey(image: PreparedImage): string {
  return `${image.relativeSource ?? ""} ${image.fileName} ${image.path}`;
}

export function batchConsultationView(
  images: readonly PreparedImage[],
  query: string,
  sort: BatchConsultationSort,
): PreparedImage[] {
  const needle = query.trim().toLocaleLowerCase("fr-FR");
  const filtered = needle
    ? images.filter((image) => consultationKey(image).toLocaleLowerCase("fr-FR").includes(needle))
    : [...images];
  if (sort === "queue") return filtered;
  const copy = [...filtered];
  copy.sort((left, right) => {
    const leftKey = sort === "name" ? left.fileName : (left.relativeSource ?? left.fileName);
    const rightKey = sort === "name" ? right.fileName : (right.relativeSource ?? right.fileName);
    const ranked = leftKey.localeCompare(rightKey, "fr", { sensitivity: "accent" });
    return ranked === 0 ? left.path.localeCompare(right.path, "fr") : ranked;
  });
  return copy;
}
