import { Dialog } from "@base-ui/react/dialog";
import * as stylex from "@stylexjs/stylex";
import { GalleryHorizontal, Hand, X } from "lucide-react";
import {
  type RefObject,
  type UIEvent,
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";

import type { WorkspaceMode } from "../workspaceMode";
import {
  MAX_NAMED_COMPARISON_ROIS,
  type NamedComparisonRoi,
  viewportGeometry,
} from "./comparisonRois";
import { ComparisonDisplayControls, ComparisonExportControl } from "./ComparisonDisplayControls";
import { INSPECTOR_ARROW_HINT } from "./imageInspector";
import type { ComparisonDisplayMode } from "./comparisonExport";
import {
  ComparisonPreviewFailure,
  ComparisonPreviewNotice,
  ComparisonPreviewPending,
} from "./ComparisonPreviewGate";
import { ImageInspectorControls } from "./ImageInspectorControls";
import { MasterCropControl } from "./MasterCropControl";
import {
  masterCropsBelongToVariants,
  needsMasterCrop,
  visibleMasterCropRequest,
} from "./masterCrop";
import { NamedRoiShelf, NamedRoiTrigger } from "./NamedComparisonRoiControls";
import type { UpscaleVariant } from "./types";
import { useComparisonExport } from "./useComparisonExport";
import { useComparisonPreviews } from "./useComparisonPreviews";
import { useInspectorView } from "./useInspectorView";
import { useMasterCrops } from "./useMasterCrops";
import { useNamedComparisonRois } from "./useNamedComparisonRois";
import { preventSpaceScroll, useSpacePressed } from "./useDragToPan";
import { VariantComparisonPane } from "./VariantComparisonPane";
import { variantComparisonStyles as styles } from "./variantComparisonStyles";

function VariantPanHint({ id }: { id: string }) {
  const spacePressed = useSpacePressed();

  return (
    <span
      id={id}
      {...stylex.props(styles.panHint, spacePressed && styles.panHintActive)}
      aria-label={`Déplacer les images : zoomez, puis glissez directement. Vous pouvez aussi maintenir Espace, puis glisser. ${INSPECTOR_ARROW_HINT}`}
    >
      <Hand aria-hidden="true" size={14} />
      <strong {...stylex.props(styles.panHintLabel)}>Déplacer</strong>
      {spacePressed ? (
        <span {...stylex.props(styles.panHintInstruction)}>
          <strong {...stylex.props(styles.panHintStatus)}>Main active</strong>
          <span aria-hidden="true">·</span>
          <span>glissez l’image</span>
        </span>
      ) : (
        <span {...stylex.props(styles.panHintInstruction)}>
          <span>Après le zoom, glissez une image</span>
          <span aria-hidden="true">·</span>
          <span {...stylex.props(styles.panHintShortcut)}>
            Maintenez <kbd {...stylex.props(styles.panHintKey)}>Espace</kbd>
          </span>
          <span>puis glissez</span>
          <span aria-hidden="true">·</span>
          <span>{INSPECTOR_ARROW_HINT}</span>
        </span>
      )}
    </span>
  );
}

export function VariantComparisonDialog({
  namedRois,
  onClose,
  onNamedRoisChange,
  portalContainer,
  sourceFileName,
  trigger,
  variants,
  workspaceMode,
}: {
  namedRois: readonly NamedComparisonRoi[];
  onClose: () => void;
  onNamedRoisChange: (rois: readonly NamedComparisonRoi[]) => void;
  portalContainer: RefObject<HTMLDivElement | null>;
  sourceFileName: string;
  trigger: HTMLButtonElement | null;
  variants: UpscaleVariant[];
  workspaceMode: WorkspaceMode;
}) {
  const title = useRef<HTMLHeadingElement>(null);
  const viewports = useRef<Array<HTMLElement | null>>([]);
  const syncingScroll = useRef(false);
  const [displayMode, setDisplayMode] = useState<ComparisonDisplayMode>("versions");
  const [synchronized, setSynchronized] = useState(true);
  const panHintId = useId();
  const requestedVariants = useMemo(() => variants.slice(0, 4), [variants]);
  const { retry: retryPreviews, state: previewState } = useComparisonPreviews(requestedVariants);
  const previewsReady = previewState.status === "ready";
  const comparisonVariants = previewsReady ? previewState.variants : requestedVariants;
  const {
    cancelPendingCenterRestore,
    effectiveZoom,
    preserveCentersAfter,
    reportEffectiveZoom,
    setCustomZoom,
    setCustomZoomDirect,
    setFit,
    setOneToOne,
    stepZoom,
    zoom,
  } = useInspectorView(viewports);
  const {
    inspect: inspectMaster,
    restore: restoreMaster,
    state: cropState,
  } = useMasterCrops(comparisonVariants);
  const viewingVariants =
    cropState.status === "ready" && masterCropsBelongToVariants(cropState.crops, comparisonVariants)
      ? cropState.variants
      : comparisonVariants;
  const previousCropStatus = useRef(cropState.status);
  useEffect(() => {
    if (previousCropStatus.current !== "ready" && cropState.status === "ready") {
      setOneToOne();
    }
    previousCropStatus.current = cropState.status;
  }, [cropState.status, setOneToOne]);
  const {
    attachDifferenceReference,
    attachImage,
    exportCurrentView,
    exportState,
    resetExportState,
  } = useComparisonExport({
    mode: displayMode,
    sourceFileName,
    variants: viewingVariants,
    viewports,
    zoom: Math.max(1, Math.round(effectiveZoom)),
  });
  const {
    activeRoiId,
    applyNamedRoi,
    attachNameInput,
    attachNameTrigger,
    attachRoiButton,
    beginNaming,
    cancelNaming,
    cancelNamingIfOpen,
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
  } = useNamedComparisonRois({
    namedRois,
    onNamedRoisChange,
    setZoom: setCustomZoomDirect,
    viewports,
    zoom: Math.max(1, Math.round(effectiveZoom)),
  });
  const restoredFrame = useRef(false);
  useEffect(() => {
    if (restoredFrame.current || !previewsReady) return;
    restoredFrame.current = true;
    const roi = namedRois[namedRois.length - 1];
    if (roi) applyNamedRoi(roi);
  }, [applyNamedRoi, namedRois, previewsReady]);

  useEffect(() => {
    resetExportState();
  }, [cropState.status, displayMode, effectiveZoom, previewState.status, resetExportState]);

  const inspectVisibleMaster = useCallback(() => {
    const variant = comparisonVariants[0];
    if (!variant) return;
    const viewport = viewports.current[0];
    const roi = namedRois.find((item) => item.id === activeRoiId);
    void inspectMaster(
      visibleMasterCropRequest({
        centerX: roi?.centerX,
        centerY: roi?.centerY,
        previewHeight: variant.previewHeight ?? variant.result.outputHeight,
        previewWidth: variant.previewWidth ?? variant.result.outputWidth,
        sourceHeight: variant.previewSourceHeight ?? variant.result.outputHeight,
        sourceWidth: variant.previewSourceWidth ?? variant.result.outputWidth,
        viewport: viewport ? viewportGeometry(viewport) : null,
        zoomPercent: effectiveZoom,
      }),
    );
  }, [activeRoiId, comparisonVariants, effectiveZoom, inspectMaster, namedRois]);

  const synchronizeScroll = useCallback(
    (event: UIEvent<HTMLElement>, sourceIndex: number) => {
      markFreeNavigation();
      resetExportState();
      if (!synchronized || syncingScroll.current) return;
      const source = event.currentTarget;
      const sourceMaxX = source.scrollWidth - source.clientWidth;
      const sourceMaxY = source.scrollHeight - source.clientHeight;
      const ratioX = sourceMaxX > 0 ? source.scrollLeft / sourceMaxX : 0;
      const ratioY = sourceMaxY > 0 ? source.scrollTop / sourceMaxY : 0;
      syncingScroll.current = true;
      for (const [index, target] of viewports.current.entries()) {
        if (!target || index === sourceIndex) continue;
        target.scrollLeft = ratioX * (target.scrollWidth - target.clientWidth);
        target.scrollTop = ratioY * (target.scrollHeight - target.clientHeight);
      }
      window.requestAnimationFrame(() => {
        syncingScroll.current = false;
      });
    },
    [markFreeNavigation, resetExportState, synchronized],
  );

  if (!trigger || variants.length < 2) return null;
  const gridStyle =
    comparisonVariants.length === 2
      ? styles.twoPaneGrid
      : comparisonVariants.length === 3
        ? styles.threePaneGrid
        : styles.fourPaneGrid;
  const optimizedPreviews = comparisonVariants.some((variant) => variant.previewOptimized);
  const canInspectMaster = comparisonVariants.some(needsMasterCrop);
  const previewNotice =
    cropState.status === "ready"
      ? cropState.notice
      : previewState.status === "ready"
        ? previewState.notice
        : null;
  const oneToOneScope =
    cropState.status === "ready" ? "master" : optimizedPreviews ? "aperçu" : "image";

  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (open) return;
        if (!cancelNamingIfOpen()) onClose();
      }}
    >
      <Dialog.Portal container={portalContainer}>
        <Dialog.Backdrop {...stylex.props(styles.backdrop)} />
        <Dialog.Viewport {...stylex.props(styles.dialogViewport)}>
          <Dialog.Popup
            {...stylex.props(styles.dialogPopup)}
            finalFocus={() => trigger}
            initialFocus={() => title.current}
          >
            <header {...stylex.props(styles.header)}>
              <span {...stylex.props(styles.headerGlyph)} aria-hidden="true">
                <GalleryHorizontal size={19} />
              </span>
              <div {...stylex.props(styles.headerCopy)}>
                <Dialog.Title
                  ref={title}
                  {...stylex.props(styles.title)}
                  tabIndex={-1}
                  onKeyDown={preventSpaceScroll}
                >
                  Comparer {comparisonVariants.length} versions
                </Dialog.Title>
                <Dialog.Description {...stylex.props(styles.description)}>
                  {sourceFileName} · même zone relative, zoom et déplacement synchronisés
                  {namedRois.length
                    ? ` · ${namedRois.length === 1 ? "1 zone retrouvée" : `${namedRois.length} zones retrouvées`} pour cette image`
                    : ""}
                </Dialog.Description>
              </div>
              <Dialog.Close
                {...stylex.props(styles.closeButton)}
                aria-label="Fermer la comparaison des versions"
              >
                <X aria-hidden="true" size={18} />
              </Dialog.Close>
            </header>

            <div {...stylex.props(styles.toolbar)}>
              <div {...stylex.props(styles.toolbarGuidance)}>
                <ComparisonDisplayControls
                  mode={displayMode}
                  onModeChange={(nextMode) => preserveCentersAfter(() => setDisplayMode(nextMode))}
                />
                <div {...stylex.props(styles.panGuidance)}>
                  <span {...stylex.props(styles.syncNote)}>Zone commune</span>
                  <VariantPanHint id={panHintId} />
                </div>
              </div>
              <div {...stylex.props(styles.toolbarActions)}>
                <NamedRoiTrigger
                  disabled={!previewsReady || namedRois.length >= MAX_NAMED_COMPARISON_ROIS}
                  onBeginNaming={beginNaming}
                  triggerRef={attachNameTrigger}
                />
                <MasterCropControl
                  available={previewsReady && canInspectMaster}
                  onInspect={inspectVisibleMaster}
                  onRestore={restoreMaster}
                  state={cropState}
                />
                <ComparisonExportControl
                  disabled={!previewsReady || cropState.status === "preparing"}
                  disabledReason={
                    previewState.status === "preparing"
                      ? "Aperçus en préparation."
                      : previewState.status === "failed"
                        ? "Aperçus indisponibles."
                        : cropState.status === "preparing"
                          ? "Crop master en cours."
                          : undefined
                  }
                  state={exportState}
                  onExport={exportCurrentView}
                />
              </div>
              <div {...stylex.props(styles.inspectorControlsRow)}>
                <ImageInspectorControls
                  effectiveZoom={effectiveZoom}
                  oneToOneScope={oneToOneScope}
                  onFit={setFit}
                  onOneToOne={setOneToOne}
                  onSyncChange={(nextSynchronized) => {
                    cancelPendingCenterRestore();
                    setSynchronized(nextSynchronized);
                  }}
                  onZoomChange={setCustomZoom}
                  synchronized={synchronized}
                  zoom={zoom}
                />
              </div>
            </div>

            {previewsReady ? (
              <NamedRoiShelf
                activeRoiId={activeRoiId}
                error={roiError}
                errorId={roiErrorId}
                helpId={roiHelpId}
                inputRef={attachNameInput}
                label={roiLabel}
                namedRois={namedRois}
                naming={namingRoi}
                onApply={applyNamedRoi}
                onAttachRoiButton={attachRoiButton}
                onCancel={cancelNaming}
                onLabelChange={(label) => {
                  setRoiLabel(label);
                  if (roiError) setRoiError(null);
                }}
                onRemove={removeNamedRoi}
                onSave={saveNamedRoi}
                titleId={roiTitleId}
              />
            ) : null}

            {previewNotice ? <ComparisonPreviewNotice text={previewNotice} /> : null}

            <div {...stylex.props(styles.body)}>
              {previewState.status === "preparing" ? (
                <ComparisonPreviewPending
                  count={comparisonVariants.length}
                  showActivity={previewState.showActivity}
                />
              ) : previewState.status === "failed" ? (
                <ComparisonPreviewFailure message={previewState.message} onRetry={retryPreviews} />
              ) : (
                <div {...stylex.props(styles.grid, gridStyle)}>
                  {viewingVariants.map((variant, index) => (
                    <VariantComparisonPane
                      key={variant.result.runId}
                      attachDifferenceReference={attachDifferenceReference}
                      attachImage={attachImage}
                      hintId={panHintId}
                      index={index}
                      mode={displayMode}
                      onEffectiveZoomChange={reportEffectiveZoom}
                      onFit={setFit}
                      onNavigationStart={cancelPendingCenterRestore}
                      onOneToOne={setOneToOne}
                      onScroll={(event) => synchronizeScroll(event, index)}
                      onZoomChange={setCustomZoom}
                      onZoomStep={stepZoom}
                      referenceVariant={viewingVariants[0]}
                      variant={variant}
                      viewportRef={(element) => {
                        viewports.current[index] = element;
                      }}
                      workspaceMode={workspaceMode}
                      zoom={zoom}
                    />
                  ))}
                </div>
              )}
            </div>

            <footer {...stylex.props(styles.footer)}>
              <p {...stylex.props(styles.footerNote)}>
                {displayMode === "differences"
                  ? "Les différences RVB comparent le rendu écran à la version 1. Ce n’est ni un score qualité ni une mesure native16. "
                  : "Comparaison visuelle locale. Les axes du Lab restent séparés, sans score global. "}
                {cropState.status === "ready"
                  ? "Le crop 1:1 est un extrait écran du master, pas une copie 3 072 px ni une mesure. "
                  : "L’aperçu ImageIO n’est pas le master. "}
                Les temps et la mémoire sont propres à ce Mac, jamais une équivalence avec un GPU
                NVIDIA.
              </p>
              <Dialog.Close {...stylex.props(styles.footerClose)}>Fermer</Dialog.Close>
            </footer>
          </Dialog.Popup>
        </Dialog.Viewport>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
