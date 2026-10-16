import { invoke } from "@tauri-apps/api/core";
import * as stylex from "@stylexjs/stylex";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
  type ReactNode,
  type UIEvent,
  type WheelEvent,
} from "react";

import {
  clamp,
  inspectorArrowScroll,
  imagePixelAtPoint,
  intrinsicDisplaySize,
  navigatorRect,
  relativeLuminance,
  resolveZoomPercent,
  type InspectorSize,
  type InspectorZoom,
  type NavigatorRect,
  type PixelProbe,
} from "./imageInspector";
import { imageInspectorStyles as styles } from "./imageInspectorStyles";
import { useDragToPan } from "./useDragToPan";

interface ProbeValue extends PixelProbe {
  color: [number, number, number, number] | null;
  luminance: number | null;
}

const fullNavigator: NavigatorRect = { x: 0, y: 0, width: 1, height: 1 };

function elementGeometry(element: HTMLElement) {
  return {
    clientHeight: element.clientHeight,
    clientWidth: element.clientWidth,
    scrollHeight: element.scrollHeight,
    scrollLeft: element.scrollLeft,
    scrollTop: element.scrollTop,
    scrollWidth: element.scrollWidth,
  };
}

function responseBytes(value: ArrayBuffer | number[]): Uint8Array<ArrayBuffer> {
  return value instanceof ArrayBuffer
    ? Uint8Array.from(new Uint8Array(value))
    : Uint8Array.from(value);
}

function samplePixel(image: CanvasImageSource, point: PixelProbe): ProbeValue {
  try {
    const canvas = document.createElement("canvas");
    canvas.width = 1;
    canvas.height = 1;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    if (!context) return { ...point, color: null, luminance: null };
    context.imageSmoothingEnabled = false;
    context.drawImage(image, point.x, point.y, 1, 1, 0, 0, 1, 1);
    const [red, green, blue, alpha] = context.getImageData(0, 0, 1, 1).data;
    return {
      ...point,
      color: [red, green, blue, alpha],
      luminance: relativeLuminance(red, green, blue),
    };
  } catch {
    return { ...point, color: null, luminance: null };
  }
}

export function ImageInspectorViewport({
  ariaLabel,
  children,
  describedBy,
  dimensions,
  difference = false,
  imagePath,
  imageUrl,
  index,
  onEffectiveZoomChange,
  onFit,
  onNavigationStart,
  onOneToOne,
  onScroll,
  onViewportRef,
  onZoomChange,
  onZoomStep,
  panEnabled = true,
  sampleOrigin,
  coordinateSpace = "aperçu",
  zoom,
}: {
  ariaLabel: string;
  children: ReactNode;
  coordinateSpace?: "aperçu" | "master";
  describedBy: string;
  dimensions: InspectorSize;
  difference?: boolean;
  imagePath?: string;
  imageUrl: string;
  index: number;
  onEffectiveZoomChange: (index: number, percent: number) => void;
  onFit: () => void;
  onNavigationStart: () => void;
  onOneToOne: () => void;
  onScroll?: (event: UIEvent<HTMLElement>) => void;
  onViewportRef: (element: HTMLElement | null) => void;
  onZoomChange: (percent: number) => void;
  onZoomStep: (direction: -1 | 1, viewport: HTMLElement) => void;
  panEnabled?: boolean;
  sampleOrigin?: { x: number; y: number };
  zoom: InspectorZoom;
}) {
  const viewportElement = useRef<HTMLElement | null>(null);
  const nativeProbeImage = useRef<ImageBitmap | null>(null);
  const [viewportReady, setViewportReady] = useState(false);
  const [viewportSize, setViewportSize] = useState<InspectorSize>({ width: 1, height: 1 });
  const [probe, setProbe] = useState<ProbeValue | null>(null);
  const [navigator, setNavigator] = useState<NavigatorRect>(fullNavigator);
  const probeFrame = useRef<number | null>(null);
  const viewportRefCallback = useRef(onViewportRef);
  const { dragging, panProps } = useDragToPan({ enabled: panEnabled });
  const effectiveZoom = resolveZoomPercent(zoom, viewportSize, dimensions);
  const displaySize = intrinsicDisplaySize(dimensions, effectiveZoom);

  const attachViewport = useCallback((element: HTMLElement | null) => {
    viewportElement.current = element;
    setViewportReady(Boolean(element));
    viewportRefCallback.current(element);
  }, []);

  useLayoutEffect(() => {
    viewportRefCallback.current = onViewportRef;
  }, [onViewportRef]);

  const updateNavigator = useCallback((element: HTMLElement | null) => {
    if (!element) return;
    setNavigator(navigatorRect(elementGeometry(element)));
  }, []);

  useLayoutEffect(() => {
    const viewport = viewportElement.current;
    if (!viewport) return;
    const measure = () => {
      setViewportSize({ width: viewport.clientWidth, height: viewport.clientHeight });
      updateNavigator(viewport);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(viewport);
    return () => observer.disconnect();
  }, [updateNavigator, viewportReady]);

  useEffect(() => {
    onEffectiveZoomChange(index, effectiveZoom);
    const frame = window.requestAnimationFrame(() => updateNavigator(viewportElement.current));
    return () => window.cancelAnimationFrame(frame);
  }, [effectiveZoom, index, onEffectiveZoomChange, updateNavigator]);

  useEffect(
    () => () => {
      if (probeFrame.current !== null) window.cancelAnimationFrame(probeFrame.current);
    },
    [],
  );

  useEffect(() => {
    let cancelled = false;
    let bitmap: ImageBitmap | null = null;
    nativeProbeImage.current?.close();
    nativeProbeImage.current = null;
    if (!("__TAURI_INTERNALS__" in window) || !imagePath) return;
    void invoke<ArrayBuffer | number[]>("read_comparison_image", { path: imagePath })
      .then(responseBytes)
      .then((bytes) => createImageBitmap(new Blob([bytes.buffer])))
      .then((decoded) => {
        bitmap = decoded;
        if (cancelled) decoded.close();
        else nativeProbeImage.current = decoded;
      })
      .catch(() => {
        // The coordinate probe remains useful if a local file disappears mid-session.
      });
    return () => {
      cancelled = true;
      if (nativeProbeImage.current === bitmap) nativeProbeImage.current = null;
      bitmap?.close();
    };
  }, [imagePath]);

  const inspectPointer = useCallback((event: PointerEvent<HTMLElement>) => {
    const image = event.currentTarget.querySelector<HTMLImageElement>(
      "[data-inspector-probe-image='true']",
    );
    if (!image || !image.complete || image.naturalWidth === 0) return;
    const point = imagePixelAtPoint({
      image: image.getBoundingClientRect(),
      imageWidth: image.naturalWidth,
      imageHeight: image.naturalHeight,
      pointerX: event.clientX,
      pointerY: event.clientY,
    });
    if (probeFrame.current !== null) window.cancelAnimationFrame(probeFrame.current);
    probeFrame.current = window.requestAnimationFrame(() => {
      setProbe(point ? samplePixel(nativeProbeImage.current ?? image, point) : null);
      probeFrame.current = null;
    });
  }, []);

  const handleKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    panProps.onKeyDown(event);
    if (event.defaultPrevented) return;
    const amount = inspectorArrowScroll(effectiveZoom, {
      altKey: event.altKey,
      shiftKey: event.shiftKey,
    });
    if (
      !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "+", "=", "-", "0", "1"].includes(
        event.key,
      )
    ) {
      return;
    }
    onNavigationStart();
    if (event.key === "ArrowLeft") event.currentTarget.scrollBy({ left: -amount });
    else if (event.key === "ArrowRight") event.currentTarget.scrollBy({ left: amount });
    else if (event.key === "ArrowUp") event.currentTarget.scrollBy({ top: -amount });
    else if (event.key === "ArrowDown") event.currentTarget.scrollBy({ top: amount });
    else if (event.key === "+" || event.key === "=") onZoomStep(1, event.currentTarget);
    else if (event.key === "-") onZoomStep(-1, event.currentTarget);
    else if (event.key === "0") onFit();
    else if (event.key === "1") onOneToOne();
    event.preventDefault();
  };

  const handleWheel = (event: WheelEvent<HTMLElement>) => {
    onNavigationStart();
    if (!event.ctrlKey && !event.metaKey) return;
    event.preventDefault();
    const multiplier = Math.exp(-event.deltaY * 0.003);
    onZoomChange(clamp(effectiveZoom * multiplier, 10, 800));
  };

  const navigateFromPointer = (event: PointerEvent<HTMLButtonElement>) => {
    const viewport = viewportElement.current;
    if (!viewport) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const x = clamp((event.clientX - rect.left) / rect.width, 0, 1);
    const y = clamp((event.clientY - rect.top) / rect.height, 0, 1);
    viewport.scrollLeft = x * viewport.scrollWidth - viewport.clientWidth / 2;
    viewport.scrollTop = y * viewport.scrollHeight - viewport.clientHeight / 2;
    updateNavigator(viewport);
  };

  const handleScroll = (event: UIEvent<HTMLElement>) => {
    updateNavigator(event.currentTarget);
    onScroll?.(event);
  };

  const color = probe?.color;
  const probeX = (probe?.x ?? 0) + (sampleOrigin?.x ?? 0);
  const probeY = (probe?.y ?? 0) + (sampleOrigin?.y ?? 0);
  const probeSpace = coordinateSpace === "master" ? " · px master" : "";
  const probeLabel = probe
    ? color
      ? `x ${probeX} · y ${probeY}${probeSpace} · RGBA ${color.join(" / ")} · L ${(probe.luminance! * 100).toFixed(1)} %`
      : `x ${probeX} · y ${probeY}${probeSpace} · couleur non lisible`
    : "Survolez l’image pour lire un pixel";
  const swatch = color
    ? `rgba(${color[0]}, ${color[1]}, ${color[2]}, ${color[3] / 255})`
    : undefined;

  return (
    <>
      {/* oxlint-disable jsx-a11y/no-noninteractive-element-interactions, jsx-a11y/no-noninteractive-tabindex -- a two-dimensional application viewport owns pointer, wheel and keyboard navigation */}
      <div
        ref={attachViewport}
        {...stylex.props(styles.viewport, dragging && styles.viewportDragging)}
        {...panProps}
        data-inspector-mode={zoom.mode}
        data-inspector-zoom-percent={effectiveZoom.toFixed(3)}
        aria-label={ariaLabel}
        aria-describedby={describedBy}
        role="application"
        tabIndex={0}
        onKeyDown={handleKeyDown}
        onPointerDown={(event) => {
          onNavigationStart();
          panProps.onPointerDown(event);
        }}
        onPointerMove={(event) => {
          panProps.onPointerMove(event);
          inspectPointer(event);
        }}
        onPointerLeave={() => !dragging && setProbe(null)}
        onScroll={handleScroll}
        onWheel={handleWheel}
      >
        <div
          {...stylex.props(styles.plane)}
          style={{
            width: `max(100%, ${displaySize.width}px)`,
            height: `max(100%, ${displaySize.height}px)`,
          }}
        >
          <div
            {...stylex.props(styles.surface, difference && styles.surfaceDifference)}
            data-inspector-surface="true"
            style={{ width: `${displaySize.width}px`, height: `${displaySize.height}px` }}
          >
            {children}
          </div>
        </div>
      </div>
      {/* oxlint-enable jsx-a11y/no-noninteractive-element-interactions, jsx-a11y/no-noninteractive-tabindex */}
      <output {...stylex.props(styles.hud)} aria-label="Sonde du pixel sous le pointeur">
        <span
          {...stylex.props(styles.swatch)}
          style={{ backgroundColor: swatch }}
          aria-hidden="true"
        />
        {probeLabel}
      </output>
      <button
        {...stylex.props(styles.navigator)}
        type="button"
        data-space-pan-control="true"
        aria-label="Déplacer la vue avec le mini-navigateur"
        onPointerDown={(event) => {
          onNavigationStart();
          event.currentTarget.setPointerCapture(event.pointerId);
          navigateFromPointer(event);
        }}
        onPointerMove={(event) => {
          if (event.currentTarget.hasPointerCapture(event.pointerId)) navigateFromPointer(event);
        }}
        onPointerUp={(event) => {
          if (event.currentTarget.hasPointerCapture(event.pointerId)) {
            event.currentTarget.releasePointerCapture(event.pointerId);
          }
        }}
      >
        <img {...stylex.props(styles.navigatorImage)} src={imageUrl} alt="" draggable={false} />
        <span
          {...stylex.props(styles.navigatorRect)}
          aria-hidden="true"
          style={{
            left: `${navigator.x * 100}%`,
            top: `${navigator.y * 100}%`,
            width: `${navigator.width * 100}%`,
            height: `${navigator.height * 100}%`,
          }}
        />
      </button>
    </>
  );
}
