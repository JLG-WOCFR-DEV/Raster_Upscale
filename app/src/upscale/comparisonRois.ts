export const MAX_NAMED_COMPARISON_ROIS = 8;
export const MAX_COMPARISON_ROI_LABEL_LENGTH = 40;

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
    value >= 100 &&
    value <= 300 &&
    (value - 100) % 25 === 0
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
