import type { AuditionPixelRect } from "./types";

export const MAX_NAMED_COMPARISON_ROIS = 8;
export const MAX_COMPARISON_ROI_LABEL_LENGTH = 40;
export const DEFAULT_AUDITION_COMPARISON_ROI_LABEL = "Zone testée";
export const AUDITION_COMPARISON_ROI_ZOOM = 100;

export interface NamedComparisonRoi {
  id: string;
  label: string;
  centerX: number;
  centerY: number;
  zoom: number;
}

export interface ComparisonViewportGeometry {
  clientHeight: number;
  clientWidth: number;
  scrollHeight: number;
  scrollLeft: number;
  scrollTop: number;
  scrollWidth: number;
}

function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(maximum, Math.max(minimum, value));
}

function isFiniteUnit(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1;
}

function isValidZoom(value: unknown): value is number {
  return (
    typeof value === "number" &&
    Number.isFinite(value) &&
    Number.isInteger(value) &&
    value >= 1 &&
    value <= 800
  );
}

function isValidLabel(value: unknown): value is string {
  return (
    typeof value === "string" &&
    value.length > 0 &&
    value.length <= MAX_COMPARISON_ROI_LABEL_LENGTH &&
    value.trim() === value
  );
}

function isValidId(value: unknown): value is string {
  return typeof value === "string" && value.length > 0 && value.length <= 80;
}

export function parseNamedComparisonRois(value: unknown): NamedComparisonRoi[] {
  if (value === undefined) return [];
  if (!Array.isArray(value) || value.length > MAX_NAMED_COMPARISON_ROIS) return [];
  const rois: NamedComparisonRoi[] = [];
  const ids = new Set<string>();
  for (const candidate of value) {
    if (!candidate || typeof candidate !== "object") return [];
    const roi = candidate as Partial<NamedComparisonRoi>;
    if (
      !isValidId(roi.id) ||
      ids.has(roi.id) ||
      !isValidLabel(roi.label) ||
      !isFiniteUnit(roi.centerX) ||
      !isFiniteUnit(roi.centerY) ||
      !isValidZoom(roi.zoom)
    ) {
      return [];
    }
    ids.add(roi.id);
    rois.push({
      id: roi.id,
      label: roi.label,
      centerX: roi.centerX,
      centerY: roi.centerY,
      zoom: roi.zoom,
    });
  }
  return rois;
}

export function captureComparisonRoi(
  id: string,
  label: string,
  zoom: number,
  geometry: ComparisonViewportGeometry,
): NamedComparisonRoi {
  const normalizedLabel = label.trim();
  if (!isValidId(id) || !isValidLabel(normalizedLabel) || !isValidZoom(zoom)) {
    throw new Error("La zone d’inspection n’est pas valide.");
  }
  const centerX =
    geometry.scrollWidth > geometry.clientWidth
      ? (geometry.scrollLeft + geometry.clientWidth / 2) / geometry.scrollWidth
      : 0.5;
  const centerY =
    geometry.scrollHeight > geometry.clientHeight
      ? (geometry.scrollTop + geometry.clientHeight / 2) / geometry.scrollHeight
      : 0.5;
  return {
    id,
    label: normalizedLabel,
    centerX: clamp(centerX, 0, 1),
    centerY: clamp(centerY, 0, 1),
    zoom,
  };
}

export function comparisonRoiScrollPosition(
  roi: NamedComparisonRoi,
  geometry: ComparisonViewportGeometry,
): { left: number; top: number } {
  const maximumLeft = Math.max(0, geometry.scrollWidth - geometry.clientWidth);
  const maximumTop = Math.max(0, geometry.scrollHeight - geometry.clientHeight);
  return {
    left: clamp(roi.centerX * geometry.scrollWidth - geometry.clientWidth / 2, 0, maximumLeft),
    top: clamp(roi.centerY * geometry.scrollHeight - geometry.clientHeight / 2, 0, maximumTop),
  };
}

export function viewportGeometry(element: HTMLElement): ComparisonViewportGeometry {
  return {
    clientHeight: element.clientHeight,
    clientWidth: element.clientWidth,
    scrollHeight: element.scrollHeight,
    scrollLeft: element.scrollLeft,
    scrollTop: element.scrollTop,
    scrollWidth: element.scrollWidth,
  };
}

export function newComparisonRoiId(): string {
  return typeof globalThis.crypto?.randomUUID === "function"
    ? globalThis.crypto.randomUUID()
    : `roi-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

function labelsCollide(left: string, right: string): boolean {
  return left.localeCompare(right, "fr", { sensitivity: "base" }) === 0;
}

export function uniqueComparisonRoiLabel(
  existing: readonly NamedComparisonRoi[],
  base = DEFAULT_AUDITION_COMPARISON_ROI_LABEL,
): string | null {
  const normalized = base.trim();
  if (!isValidLabel(normalized) || existing.length >= MAX_NAMED_COMPARISON_ROIS) return null;
  const used = (label: string) => existing.some((roi) => labelsCollide(roi.label, label));
  if (!used(normalized)) return normalized;
  for (let index = 2; index <= MAX_NAMED_COMPARISON_ROIS; index += 1) {
    const label = `${normalized} ${index}`;
    if (!isValidLabel(label)) return null;
    if (!used(label)) return label;
  }
  return null;
}

export function namedComparisonRoiFromAudition({
  id,
  label,
  roi,
  sourceHeight,
  sourceWidth,
  zoom = AUDITION_COMPARISON_ROI_ZOOM,
}: {
  id: string;
  label: string;
  roi: AuditionPixelRect;
  sourceHeight: number;
  sourceWidth: number;
  zoom?: number;
}): NamedComparisonRoi | null {
  if (
    !Number.isFinite(sourceWidth) ||
    !Number.isFinite(sourceHeight) ||
    sourceWidth <= 0 ||
    sourceHeight <= 0 ||
    !Number.isFinite(roi.x) ||
    !Number.isFinite(roi.y) ||
    !Number.isFinite(roi.width) ||
    !Number.isFinite(roi.height) ||
    roi.width < 32 ||
    roi.height < 32
  ) {
    return null;
  }
  const parsed = parseNamedComparisonRois([
    {
      id,
      label: label.trim(),
      centerX: clamp((roi.x + roi.width / 2) / sourceWidth, 0, 1),
      centerY: clamp((roi.y + roi.height / 2) / sourceHeight, 0, 1),
      zoom,
    },
  ]);
  return parsed[0] ?? null;
}

export function mergeNamedComparisonRois(
  current: readonly NamedComparisonRoi[],
  incoming: readonly NamedComparisonRoi[],
): NamedComparisonRoi[] {
  const next: NamedComparisonRoi[] = [];
  for (const roi of [...current, ...incoming]) {
    if (next.length >= MAX_NAMED_COMPARISON_ROIS) break;
    if (next.some((item) => item.id === roi.id || labelsCollide(item.label, roi.label))) continue;
    next.push(roi);
  }
  return next;
}

export function namedComparisonRoisForSource(
  storedSourcePath: string | null,
  storedRois: readonly NamedComparisonRoi[],
  pendingSourcePath: string | null,
  pendingRois: readonly NamedComparisonRoi[],
  sourcePath: string,
): NamedComparisonRoi[] {
  return mergeNamedComparisonRois(
    storedSourcePath === sourcePath ? storedRois : [],
    pendingSourcePath === sourcePath ? pendingRois : [],
  );
}

export type RetainAuditionComparisonRoiResult =
  | { status: "retained"; roi: NamedComparisonRoi; rois: NamedComparisonRoi[] }
  | { status: "full" }
  | { status: "duplicate" }
  | { status: "invalid" };

export function retainAuditionComparisonRoi(
  current: readonly NamedComparisonRoi[],
  input: {
    id?: string;
    label?: string;
    roi: AuditionPixelRect;
    sourceHeight: number;
    sourceWidth: number;
  },
): RetainAuditionComparisonRoiResult {
  if (current.length >= MAX_NAMED_COMPARISON_ROIS) return { status: "full" };
  const requested = input.label?.trim() ?? "";
  const label = requested
    ? isValidLabel(requested)
      ? requested
      : null
    : uniqueComparisonRoiLabel(current);
  if (!label) return { status: "invalid" };
  if (current.some((roi) => labelsCollide(roi.label, label))) return { status: "duplicate" };
  const roi = namedComparisonRoiFromAudition({
    id: input.id ?? newComparisonRoiId(),
    label,
    roi: input.roi,
    sourceHeight: input.sourceHeight,
    sourceWidth: input.sourceWidth,
  });
  if (!roi) return { status: "invalid" };
  const rois = mergeNamedComparisonRois(current, [roi]);
  if (rois.length === current.length) return { status: "full" };
  return { status: "retained", roi, rois };
}
