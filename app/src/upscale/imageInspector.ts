export const MIN_CUSTOM_ZOOM = 10;
export const MAX_INSPECTOR_ZOOM = 800;
export const INSPECTOR_ZOOM_STEPS = [25, 50, 75, 100, 125, 150, 200, 300, 400, 600, 800] as const;

export type InspectorZoomMode = "fit" | "one-to-one" | "custom";

export interface InspectorZoom {
  mode: InspectorZoomMode;
  percent: number;
}

export interface InspectorSize {
  height: number;
  width: number;
}

export interface InspectorViewportGeometry {
  clientHeight: number;
  clientWidth: number;
  scrollHeight: number;
  scrollLeft: number;
  scrollTop: number;
  scrollWidth: number;
}

export interface NormalizedPoint {
  x: number;
  y: number;
}

export interface PixelProbe {
  x: number;
  y: number;
}

export interface NavigatorRect {
  height: number;
  width: number;
  x: number;
  y: number;
}

function finitePositive(value: number, fallback = 1): number {
  return Number.isFinite(value) && value > 0 ? value : fallback;
}

export function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(maximum, Math.max(minimum, value));
}

export const INSPECTOR_ARROW_HINT = "Flèches : 1 px de l’image. Maj : 10 px. Option : pas large.";

export function inspectorArrowScroll(
  zoomPercent: number,
  modifiers: { altKey?: boolean; shiftKey?: boolean },
): number {
  if (modifiers.altKey) return modifiers.shiftKey ? 160 : 40;
  const imagePixels = modifiers.shiftKey ? 10 : 1;
  const cssPixels = (finitePositive(zoomPercent, 100) / 100) * imagePixels;
  return cssPixels >= 1 ? cssPixels : 1;
}

export function clampCustomZoom(value: number): number {
  return Math.round(clamp(finitePositive(value, 100), MIN_CUSTOM_ZOOM, MAX_INSPECTOR_ZOOM));
}

export function fitZoomPercent(viewport: InspectorSize, image: InspectorSize): number {
  const width = finitePositive(image.width);
  const height = finitePositive(image.height);
  const horizontal = finitePositive(viewport.width) / width;
  const vertical = finitePositive(viewport.height) / height;
  return clamp(Math.min(horizontal, vertical) * 100, 0.1, MAX_INSPECTOR_ZOOM);
}

export function resolveZoomPercent(
  zoom: InspectorZoom,
  viewport: InspectorSize,
  image: InspectorSize,
): number {
  if (zoom.mode === "fit") return fitZoomPercent(viewport, image);
  if (zoom.mode === "one-to-one") return 100;
  return clampCustomZoom(zoom.percent);
}

export function intrinsicDisplaySize(
  image: InspectorSize,
  zoomPercent: number,
  devicePixelRatio = 1,
): InspectorSize & { physicalHeight: number; physicalWidth: number } {
  const scale = finitePositive(zoomPercent, 100) / 100;
  const ratio = finitePositive(devicePixelRatio);
  const width = finitePositive(image.width) * scale;
  const height = finitePositive(image.height) * scale;
  return {
    width,
    height,
    physicalWidth: width * ratio,
    physicalHeight: height * ratio,
  };
}

export function nextZoomStep(current: number, direction: -1 | 1): number {
  const value = clampCustomZoom(current);
  const candidates =
    direction > 0
      ? INSPECTOR_ZOOM_STEPS.filter((step) => step > value)
      : [...INSPECTOR_ZOOM_STEPS].reverse().filter((step) => step < value);
  return candidates[0] ?? (direction > 0 ? MAX_INSPECTOR_ZOOM : MIN_CUSTOM_ZOOM);
}

export function normalizedViewportCenter(geometry: InspectorViewportGeometry): NormalizedPoint {
  return {
    x:
      geometry.scrollWidth > geometry.clientWidth
        ? clamp((geometry.scrollLeft + geometry.clientWidth / 2) / geometry.scrollWidth, 0, 1)
        : 0.5,
    y:
      geometry.scrollHeight > geometry.clientHeight
        ? clamp((geometry.scrollTop + geometry.clientHeight / 2) / geometry.scrollHeight, 0, 1)
        : 0.5,
  };
}

export function scrollPositionForCenter(
  center: NormalizedPoint,
  geometry: InspectorViewportGeometry,
): { left: number; top: number } {
  const maximumLeft = Math.max(0, geometry.scrollWidth - geometry.clientWidth);
  const maximumTop = Math.max(0, geometry.scrollHeight - geometry.clientHeight);
  return {
    left: clamp(center.x * geometry.scrollWidth - geometry.clientWidth / 2, 0, maximumLeft),
    top: clamp(center.y * geometry.scrollHeight - geometry.clientHeight / 2, 0, maximumTop),
  };
}

export function navigatorRect(geometry: InspectorViewportGeometry): NavigatorRect {
  const width = clamp(geometry.clientWidth / finitePositive(geometry.scrollWidth), 0, 1);
  const height = clamp(geometry.clientHeight / finitePositive(geometry.scrollHeight), 0, 1);
  return {
    x: clamp(geometry.scrollLeft / finitePositive(geometry.scrollWidth), 0, 1 - width),
    y: clamp(geometry.scrollTop / finitePositive(geometry.scrollHeight), 0, 1 - height),
    width,
    height,
  };
}

export function imagePixelAtPoint({
  image,
  imageHeight,
  imageWidth,
  pointerX,
  pointerY,
}: {
  image: { height: number; left: number; top: number; width: number };
  imageHeight: number;
  imageWidth: number;
  pointerX: number;
  pointerY: number;
}): PixelProbe | null {
  if (
    pointerX < image.left ||
    pointerY < image.top ||
    pointerX >= image.left + image.width ||
    pointerY >= image.top + image.height ||
    image.width <= 0 ||
    image.height <= 0 ||
    imageWidth <= 0 ||
    imageHeight <= 0
  ) {
    return null;
  }
  return {
    x: clamp(Math.floor(((pointerX - image.left) / image.width) * imageWidth), 0, imageWidth - 1),
    y: clamp(Math.floor(((pointerY - image.top) / image.height) * imageHeight), 0, imageHeight - 1),
  };
}

function linearSrgb(channel: number): number {
  const normalized = clamp(channel, 0, 255) / 255;
  return normalized <= 0.04045 ? normalized / 12.92 : Math.pow((normalized + 0.055) / 1.055, 2.4);
}

export function relativeLuminance(red: number, green: number, blue: number): number {
  return 0.2126 * linearSrgb(red) + 0.7152 * linearSrgb(green) + 0.0722 * linearSrgb(blue);
}
