import { useCallback, useEffect, useRef, useState, type RefObject } from "react";

import {
  clampCustomZoom,
  nextZoomStep,
  normalizedViewportCenter,
  scrollPositionForCenter,
  type InspectorZoom,
  type NormalizedPoint,
} from "./imageInspector";

function geometry(element: HTMLElement) {
  return {
    clientHeight: element.clientHeight,
    clientWidth: element.clientWidth,
    scrollHeight: element.scrollHeight,
    scrollLeft: element.scrollLeft,
    scrollTop: element.scrollTop,
    scrollWidth: element.scrollWidth,
  };
}

function viewportZoom(element: HTMLElement | null, fallback: number): number {
  const value = Number(element?.dataset.inspectorZoomPercent);
  return Number.isFinite(value) && value > 0 ? value : fallback;
}

export function useInspectorView(
  viewports: RefObject<Array<HTMLElement | null>>,
  initial: InspectorZoom = { mode: "fit", percent: 100 },
) {
  const [zoom, setZoomState] = useState<InspectorZoom>(initial);
  const [effectiveZoom, setEffectiveZoom] = useState(initial.percent);
  const restoreFrame = useRef<number | null>(null);

  const cancelPendingCenterRestore = useCallback(() => {
    if (restoreFrame.current === null) return;
    window.cancelAnimationFrame(restoreFrame.current);
    restoreFrame.current = null;
  }, []);

  useEffect(
    () => () => {
      cancelPendingCenterRestore();
    },
    [cancelPendingCenterRestore],
  );

  const restoreCenters = useCallback(
    (centers: Array<NormalizedPoint | null>) => {
      cancelPendingCenterRestore();
      restoreFrame.current = window.requestAnimationFrame(() => {
        restoreFrame.current = window.requestAnimationFrame(() => {
          for (const [index, viewport] of viewports.current.entries()) {
            const center = centers[index] ?? centers[0];
            if (!viewport || !center) continue;
            const position = scrollPositionForCenter(center, geometry(viewport));
            viewport.scrollLeft = position.left;
            viewport.scrollTop = position.top;
          }
          restoreFrame.current = null;
        });
      });
    },
    [cancelPendingCenterRestore, viewports],
  );

  const changeZoom = useCallback(
    (next: InspectorZoom, preserveCenter = true) => {
      const centers = preserveCenter
        ? viewports.current.map((viewport) =>
            viewport ? normalizedViewportCenter(geometry(viewport)) : null,
          )
        : [];
      setZoomState(
        next.mode === "custom" ? { mode: "custom", percent: clampCustomZoom(next.percent) } : next,
      );
      if (preserveCenter) restoreCenters(centers);
    },
    [restoreCenters, viewports],
  );

  const preserveCentersAfter = useCallback(
    (update: () => void) => {
      const centers = viewports.current.map((viewport) =>
        viewport ? normalizedViewportCenter(geometry(viewport)) : null,
      );
      update();
      restoreCenters(centers);
    },
    [restoreCenters, viewports],
  );

  const setFit = useCallback(() => changeZoom({ mode: "fit", percent: 100 }), [changeZoom]);
  const setOneToOne = useCallback(
    () => changeZoom({ mode: "one-to-one", percent: 100 }),
    [changeZoom],
  );
  const setCustomZoom = useCallback(
    (percent: number) => changeZoom({ mode: "custom", percent }),
    [changeZoom],
  );
  const setCustomZoomDirect = useCallback(
    (percent: number) => changeZoom({ mode: "custom", percent }, false),
    [changeZoom],
  );
  const stepZoom = useCallback(
    (direction: -1 | 1, viewport?: HTMLElement | null) => {
      const fallback =
        zoom.mode === "custom" ? zoom.percent : zoom.mode === "one-to-one" ? 100 : effectiveZoom;
      setCustomZoom(
        nextZoomStep(viewportZoom(viewport ?? viewports.current[0], fallback), direction),
      );
    },
    [effectiveZoom, setCustomZoom, viewports, zoom],
  );
  const reportEffectiveZoom = useCallback((index: number, percent: number) => {
    if (index !== 0 || !Number.isFinite(percent)) return;
    setEffectiveZoom((current) => (Math.abs(current - percent) < 0.05 ? current : percent));
  }, []);

  return {
    cancelPendingCenterRestore,
    changeZoom,
    effectiveZoom,
    preserveCentersAfter,
    reportEffectiveZoom,
    setCustomZoom,
    setCustomZoomDirect,
    setFit,
    setOneToOne,
    stepZoom,
    zoom,
  };
}
