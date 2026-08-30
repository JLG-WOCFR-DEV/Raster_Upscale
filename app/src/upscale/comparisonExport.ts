import { invoke } from "@tauri-apps/api/core";

export type ComparisonDisplayMode = "versions" | "differences";

export interface ComparisonCapturePane {
  detail: string;
  differenceReference: HTMLImageElement | null;
  differenceReferencePath: string | null;
  image: HTMLImageElement;
  imagePath: string;
  label: string;
  runId: string;
  viewport: HTMLElement;
}

export interface ComparisonCaptureRequest {
  mode: ComparisonDisplayMode;
  panes: ComparisonCapturePane[];
  sourceFileName: string;
  zoom: number;
}

const EXPORT_GAP = 12;
const EXPORT_PADDING = 24;
const EXPORT_HEADER_HEIGHT = 82;
const EXPORT_CAPTION_HEIGHT = 70;
const EXPORT_FOOTER_HEIGHT = 48;
const MAX_EXPORT_WIDTH = 3_200;

export function comparisonExportGrid(count: number): { columns: number; rows: number } {
  if (count === 2) return { columns: 2, rows: 1 };
  if (count === 3) return { columns: 3, rows: 1 };
  if (count === 4) return { columns: 2, rows: 2 };
  throw new Error("L’export attend deux à quatre versions.");
}

export function comparisonPaneLabel(index: number, mode: ComparisonDisplayMode): string {
  if (mode === "versions") return `Version ${index + 1}`;
  return index === 0 ? "Version 1 · Référence" : `Version ${index + 1} · Différence avec version 1`;
}

function portableStem(sourceFileName: string): string {
  const withoutExtension = sourceFileName.replace(/\.[^.]+$/, "");
  const normalized = withoutExtension
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 64);
  return normalized || "image";
}

export function comparisonExportFileName(
  sourceFileName: string,
  mode: ComparisonDisplayMode,
): string {
  return `${portableStem(sourceFileName)}-comparaison-${mode}.png`;
}

function context2d(canvas: HTMLCanvasElement): CanvasRenderingContext2D {
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Le moteur de capture PNG n’est pas disponible.");
  return context;
}

function fitText(context: CanvasRenderingContext2D, value: string, maximumWidth: number): string {
  if (context.measureText(value).width <= maximumWidth) return value;
  let shortened = value;
  while (shortened.length > 1 && context.measureText(`${shortened}…`).width > maximumWidth) {
    shortened = shortened.slice(0, -1);
  }
  return `${shortened}…`;
}

async function readyImage(image: HTMLImageElement): Promise<void> {
  if (!image.complete || image.naturalWidth === 0) {
    await new Promise<void>((resolve, reject) => {
      image.addEventListener("load", () => resolve(), { once: true });
      image.addEventListener("error", () => reject(new Error("Une version est illisible.")), {
        once: true,
      });
    });
  }
  if (typeof image.decode === "function") await image.decode();
}

function responseBytes(value: ArrayBuffer | number[]): Uint8Array<ArrayBuffer> {
  return value instanceof ArrayBuffer
    ? Uint8Array.from(new Uint8Array(value))
    : Uint8Array.from(value);
}

async function safeNativeImages(
  panes: ComparisonCapturePane[],
): Promise<{ close: () => void; images: Map<string, ImageBitmap> }> {
  const images = new Map<string, ImageBitmap>();
  if (!("__TAURI_INTERNALS__" in window)) return { close: () => {}, images };
  const paths = new Set(
    panes.flatMap((pane) => [
      pane.imagePath,
      ...(pane.differenceReferencePath ? [pane.differenceReferencePath] : []),
    ]),
  );
  try {
    await Promise.all(
      [...paths].map(async (path) => {
        const value = await invoke<ArrayBuffer | number[]>("read_comparison_image", { path });
        const bytes = responseBytes(value);
        images.set(path, await createImageBitmap(new Blob([bytes.buffer])));
      }),
    );
  } catch (error) {
    for (const image of images.values()) image.close();
    throw error;
  }
  return {
    close: () => {
      for (const image of images.values()) image.close();
    },
    images,
  };
}

function drawVisibleImage({
  context,
  layoutImage,
  scale,
  sourceImage,
  viewport,
  x,
  y,
}: {
  context: CanvasRenderingContext2D;
  layoutImage: HTMLImageElement;
  scale: number;
  sourceImage: HTMLImageElement | ImageBitmap;
  viewport: HTMLElement;
  x: number;
  y: number;
}) {
  const viewportRect = viewport.getBoundingClientRect();
  const imageRect = layoutImage.getBoundingClientRect();
  const sourceWidth = "naturalWidth" in sourceImage ? sourceImage.naturalWidth : sourceImage.width;
  const sourceHeight =
    "naturalHeight" in sourceImage ? sourceImage.naturalHeight : sourceImage.height;
  context.drawImage(
    sourceImage,
    0,
    0,
    sourceWidth,
    sourceHeight,
    x + (imageRect.left - viewportRect.left) * scale,
    y + (imageRect.top - viewportRect.top) * scale,
    imageRect.width * scale,
    imageRect.height * scale,
  );
}

function drawPaneImage({
  captureHeight,
  cellWidth,
  context,
  mode,
  pane,
  safeImages,
  scale,
  x,
  y,
}: {
  captureHeight: number;
  cellWidth: number;
  context: CanvasRenderingContext2D;
  mode: ComparisonDisplayMode;
  pane: ComparisonCapturePane;
  safeImages: Map<string, ImageBitmap>;
  scale: number;
  x: number;
  y: number;
}) {
  const viewportWidth = pane.viewport.clientWidth * scale;
  const viewportHeight = pane.viewport.clientHeight * scale;
  const offsetX = x + (cellWidth - viewportWidth) / 2;
  const offsetY = y + (captureHeight - viewportHeight) / 2;
  context.save();
  context.beginPath();
  context.rect(offsetX, offsetY, viewportWidth, viewportHeight);
  context.clip();
  context.fillStyle = mode === "differences" && pane.differenceReference ? "#000000" : "#17130f";
  context.fillRect(offsetX, offsetY, viewportWidth, viewportHeight);
  if (mode === "differences" && pane.differenceReference) {
    drawVisibleImage({
      context,
      layoutImage: pane.differenceReference,
      scale,
      sourceImage:
        (pane.differenceReferencePath ? safeImages.get(pane.differenceReferencePath) : undefined) ??
        pane.differenceReference,
      viewport: pane.viewport,
      x: offsetX,
      y: offsetY,
    });
    context.globalCompositeOperation = "difference";
  }
  drawVisibleImage({
    context,
    layoutImage: pane.image,
    scale,
    sourceImage: safeImages.get(pane.imagePath) ?? pane.image,
    viewport: pane.viewport,
    x: offsetX,
    y: offsetY,
  });
  context.restore();
}

function canvasPng(canvas: HTMLCanvasElement): Promise<Uint8Array> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      async (blob) => {
        if (!blob) {
          reject(new Error("La vue comparative n’a pas pu être convertie en PNG."));
          return;
        }
        resolve(new Uint8Array(await blob.arrayBuffer()));
      },
      "image/png",
      1,
    );
  });
}

export async function renderComparisonPng({
  mode,
  panes,
  sourceFileName,
  zoom,
}: ComparisonCaptureRequest): Promise<Uint8Array> {
  if (panes.length < 2 || panes.length > 4) {
    throw new Error("La vue comparative doit contenir deux à quatre versions.");
  }
  const nativeImages = await safeNativeImages(panes);
  try {
    await Promise.all(
      panes.flatMap((pane) => [
        readyImage(pane.image),
        ...(pane.differenceReference ? [readyImage(pane.differenceReference)] : []),
      ]),
    );
    const { columns, rows } = comparisonExportGrid(panes.length);
    const maximumViewportWidth = Math.max(...panes.map((pane) => pane.viewport.clientWidth));
    const maximumViewportHeight = Math.max(...panes.map((pane) => pane.viewport.clientHeight));
    if (maximumViewportWidth <= 0 || maximumViewportHeight <= 0) {
      throw new Error("La zone visible n’a pas de dimensions exportables.");
    }
    const maximumScale =
      (MAX_EXPORT_WIDTH - 2 * EXPORT_PADDING - (columns - 1) * EXPORT_GAP) /
      (columns * maximumViewportWidth);
    const scale = Math.max(1, Math.min(2, maximumScale));
    const cellWidth = Math.round(maximumViewportWidth * scale);
    const captureHeight = Math.round(maximumViewportHeight * scale);
    const captionHeight = Math.round(EXPORT_CAPTION_HEIGHT * scale);
    const headerHeight = Math.round(EXPORT_HEADER_HEIGHT * scale);
    const footerHeight = Math.round(EXPORT_FOOTER_HEIGHT * scale);
    const gap = Math.round(EXPORT_GAP * scale);
    const padding = Math.round(EXPORT_PADDING * scale);
    const cellHeight = captionHeight + captureHeight;
    const canvas = document.createElement("canvas");
    canvas.width = padding * 2 + columns * cellWidth + (columns - 1) * gap;
    canvas.height = headerHeight + rows * cellHeight + (rows - 1) * gap + footerHeight;
    const context = context2d(canvas);
    context.fillStyle = "#f4f1ec";
    context.fillRect(0, 0, canvas.width, canvas.height);

    context.fillStyle = "#211c17";
    context.font = `700 ${Math.round(18 * scale)}px -apple-system, BlinkMacSystemFont, sans-serif`;
    context.fillText(
      fitText(context, `Comparaison · ${sourceFileName}`, canvas.width - padding * 2),
      padding,
      Math.round(30 * scale),
    );
    context.fillStyle = "#6d6258";
    context.font = `500 ${Math.round(10 * scale)}px ui-monospace, Menlo, monospace`;
    const modeLabel =
      mode === "differences" ? "différences RVB écran · référence version 1" : "versions";
    context.fillText(
      `${panes.length} versions · ${modeLabel} · zoom ${zoom} %`,
      padding,
      Math.round(52 * scale),
    );

    for (const [index, pane] of panes.entries()) {
      const column = index % columns;
      const row = Math.floor(index / columns);
      const x = padding + column * (cellWidth + gap);
      const y = headerHeight + row * (cellHeight + gap);
      context.fillStyle = "#ffffff";
      context.fillRect(x, y, cellWidth, cellHeight);
      context.strokeStyle = "#c9c0b6";
      context.lineWidth = Math.max(1, scale);
      context.strokeRect(x, y, cellWidth, cellHeight);
      context.fillStyle = "#211c17";
      context.font = `650 ${Math.round(12 * scale)}px -apple-system, BlinkMacSystemFont, sans-serif`;
      context.fillText(
        fitText(context, pane.label, cellWidth - Math.round(20 * scale)),
        x + Math.round(10 * scale),
        y + Math.round(21 * scale),
      );
      context.fillStyle = "#6d6258";
      context.font = `500 ${Math.round(9 * scale)}px ui-monospace, Menlo, monospace`;
      context.fillText(
        fitText(context, pane.detail, cellWidth - Math.round(20 * scale)),
        x + Math.round(10 * scale),
        y + Math.round(40 * scale),
      );
      context.fillStyle = "#95887b";
      context.font = `500 ${Math.round(8 * scale)}px ui-monospace, Menlo, monospace`;
      context.fillText(
        fitText(context, `run ${pane.runId}`, cellWidth - Math.round(20 * scale)),
        x + Math.round(10 * scale),
        y + Math.round(56 * scale),
      );
      drawPaneImage({
        captureHeight,
        cellWidth,
        context,
        mode,
        pane,
        safeImages: nativeImages.images,
        scale,
        x,
        y: y + captionHeight,
      });
    }

    context.fillStyle = "#6d6258";
    context.font = `500 ${Math.round(9 * scale)}px -apple-system, BlinkMacSystemFont, sans-serif`;
    context.fillText(
      "Aperçu local de la zone visible · images et preuves inchangées · aucune mesure de performance",
      padding,
      canvas.height - Math.round(18 * scale),
    );
    return await canvasPng(canvas);
  } finally {
    nativeImages.close();
  }
}

export async function saveComparisonPng(request: ComparisonCaptureRequest): Promise<string | null> {
  const pngBytes = await renderComparisonPng(request);
  const suggestedName = comparisonExportFileName(request.sourceFileName, request.mode);
  if ("__TAURI_INTERNALS__" in window) {
    return invoke<string | null>("export_comparison_png", {
      pngBytes: Array.from(pngBytes),
      suggestedName,
    });
  }
  const blob = new Blob([Uint8Array.from(pngBytes).buffer], { type: "image/png" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = suggestedName;
  link.click();
  URL.revokeObjectURL(url);
  return suggestedName;
}
