import {
  type FormEvent,
  type RefObject,
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";

import {
  captureComparisonRoi,
  comparisonRoiScrollPosition,
  MAX_COMPARISON_ROI_LABEL_LENGTH,
  MAX_NAMED_COMPARISON_ROIS,
  type NamedComparisonRoi,
  viewportGeometry,
} from "./comparisonRois";

function newRoiId(): string {
  return typeof globalThis.crypto?.randomUUID === "function"
    ? globalThis.crypto.randomUUID()
    : `roi-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

export function useNamedComparisonRois({
  namedRois,
  onNamedRoisChange,
  setZoom,
  viewports,
  zoom,
}: {
  namedRois: readonly NamedComparisonRoi[];
  onNamedRoisChange: (rois: readonly NamedComparisonRoi[]) => void;
  setZoom: (zoom: number) => void;
  viewports: RefObject<Array<HTMLElement | null>>;
  zoom: number;
}) {
  const nameTrigger = useRef<HTMLButtonElement>(null);
  const nameInput = useRef<HTMLInputElement>(null);
  const roiButtons = useRef<Array<HTMLButtonElement | null>>([]);
  const applyingRoi = useRef(false);
  const [activeRoiId, setActiveRoiId] = useState<string | null>(null);
  const [namingRoi, setNamingRoi] = useState(false);
  const [roiError, setRoiError] = useState<string | null>(null);
  const [roiLabel, setRoiLabel] = useState("");
  const roiErrorId = useId();
  const roiHelpId = useId();
  const roiTitleId = useId();

  useEffect(() => {
    if (namingRoi) nameInput.current?.focus({ preventScroll: true });
  }, [namingRoi]);

  const cancelNaming = useCallback(() => {
    setNamingRoi(false);
    setRoiError(null);
    setRoiLabel("");
    window.requestAnimationFrame(() => nameTrigger.current?.focus({ preventScroll: true }));
  }, []);

  const beginNaming = useCallback(() => {
    setRoiError(null);
    setNamingRoi(true);
  }, []);

  const applyNamedRoi = useCallback(
    (roi: NamedComparisonRoi) => {
      applyingRoi.current = true;
      setZoom(roi.zoom);
      window.requestAnimationFrame(() => {
        for (const viewport of viewports.current) {
          if (!viewport) continue;
          const position = comparisonRoiScrollPosition(roi, viewportGeometry(viewport));
          viewport.scrollLeft = position.left;
          viewport.scrollTop = position.top;
        }
        window.requestAnimationFrame(() => {
          applyingRoi.current = false;
          setActiveRoiId(roi.id);
        });
      });
    },
    [setZoom, viewports],
  );

  const saveNamedRoi = useCallback(
    (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const label = roiLabel.trim();
      if (!label) {
        setRoiError("Donnez un nom à cette zone.");
        nameInput.current?.focus();
        return;
      }
      if (label.length > MAX_COMPARISON_ROI_LABEL_LENGTH) {
        setRoiError(`Utilisez ${MAX_COMPARISON_ROI_LABEL_LENGTH} caractères au maximum.`);
        nameInput.current?.focus();
        return;
      }
      if (
        namedRois.some((roi) => roi.label.localeCompare(label, "fr", { sensitivity: "base" }) === 0)
      ) {
        setRoiError("Ce nom est déjà utilisé dans cette comparaison.");
        nameInput.current?.focus();
        return;
      }
      if (namedRois.length >= MAX_NAMED_COMPARISON_ROIS) {
        setRoiError(`Cette comparaison contient déjà ${MAX_NAMED_COMPARISON_ROIS} zones.`);
        nameInput.current?.focus();
        return;
      }
      const viewport = viewports.current[0];
      if (!viewport) {
        setRoiError("La zone commune n’est pas encore disponible.");
        return;
      }
      const roi = captureComparisonRoi(newRoiId(), label, zoom, viewportGeometry(viewport));
      onNamedRoisChange([...namedRois, roi]);
      setActiveRoiId(roi.id);
      cancelNaming();
    },
    [cancelNaming, namedRois, onNamedRoisChange, roiLabel, viewports, zoom],
  );

  const removeNamedRoi = useCallback(
    (index: number) => {
      const removed = namedRois[index];
      const next = namedRois.filter((_, roiIndex) => roiIndex !== index);
      onNamedRoisChange(next);
      if (removed?.id === activeRoiId) setActiveRoiId(null);
      window.requestAnimationFrame(() => {
        const nextIndex = Math.min(index, next.length - 1);
        if (nextIndex >= 0) roiButtons.current[nextIndex]?.focus({ preventScroll: true });
        else nameTrigger.current?.focus({ preventScroll: true });
      });
    },
    [activeRoiId, namedRois, onNamedRoisChange],
  );

  const changeZoom = useCallback(
    (nextZoom: number) => {
      setActiveRoiId(null);
      setZoom(nextZoom);
    },
    [setZoom],
  );

  const markFreeNavigation = useCallback(() => {
    if (!applyingRoi.current) setActiveRoiId(null);
  }, []);

  const cancelNamingIfOpen = useCallback(() => {
    if (!namingRoi) return false;
    cancelNaming();
    return true;
  }, [cancelNaming, namingRoi]);

  const attachNameTrigger = useCallback((element: HTMLButtonElement | null) => {
    nameTrigger.current = element;
  }, []);

  const attachNameInput = useCallback((element: HTMLInputElement | null) => {
    nameInput.current = element;
  }, []);

  const attachRoiButton = useCallback((index: number, element: HTMLButtonElement | null) => {
    roiButtons.current[index] = element;
  }, []);

  return {
    activeRoiId,
    applyNamedRoi,
    attachNameInput,
    attachNameTrigger,
    attachRoiButton,
    beginNaming,
    cancelNaming,
    cancelNamingIfOpen,
    changeZoom,
    markFreeNavigation,
    namingRoi,
    removeNamedRoi,
    roiError,
    roiErrorId,
    roiHelpId,
    roiLabel,
    roiTitleId,
    saveNamedRoi,
    setRoiError,
    setRoiLabel,
  };
}
