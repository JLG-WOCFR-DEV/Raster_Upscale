import { Dialog } from "@base-ui/react/dialog";
import * as stylex from "@stylexjs/stylex";
import { GalleryHorizontal, X } from "lucide-react";
import {
  type ReactNode,
  type RefObject,
  type UIEvent,
  useCallback,
  useId,
  useRef,
  useState,
} from "react";

import type { WorkspaceMode } from "../workspaceMode";
import { MAX_NAMED_COMPARISON_ROIS, type NamedComparisonRoi } from "./comparisonRois";
import { fileName, formatDuration } from "./format";
import { NamedRoiShelf, NamedRoiTrigger } from "./NamedComparisonRoiControls";
import { presetLabelForRecipe } from "./presets";
import type { UpscaleVariant } from "./types";
import { useDragToPan } from "./useDragToPan";
import { useNamedComparisonRois } from "./useNamedComparisonRois";
import { variantComparisonStyles as styles } from "./variantComparisonStyles";

function technicalLabel(variant: UpscaleVariant): string {
  const runtime = variant.result.runtime;
  return [runtime.runtimeId ?? runtime.provider ?? "runtime local", runtime.device]
    .filter(Boolean)
    .join(" · ");
}

function formatMetricValue(value: number): string {
  const absolute = Math.abs(value);
  if ((absolute > 0 && absolute < 0.0001) || absolute >= 100_000) {
    return value.toExponential(3);
  }
  return value.toLocaleString("fr-FR", { maximumFractionDigits: 6 });
}

function VariantViewport({
  children,
  hintId,
  index,
  onScroll,
  viewportRef,
}: {
  children: ReactNode;
  hintId: string;
  index: number;
  onScroll: (event: UIEvent<HTMLElement>) => void;
  viewportRef: (element: HTMLElement | null) => void;
}) {
  const { dragging, panProps } = useDragToPan({ enabled: true });
  return (
    <section
      ref={viewportRef}
      {...stylex.props(
        styles.imageViewport,
        styles.pannableViewport,
        dragging && styles.draggingViewport,
      )}
      {...panProps}
      aria-label={`Déplacer la version ${index + 1}`}
      aria-describedby={hintId}
      onScroll={onScroll}
    >
      {children}
    </section>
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
  const closeButton = useRef<HTMLButtonElement>(null);
  const viewports = useRef<Array<HTMLElement | null>>([]);
  const syncingScroll = useRef(false);
  const [zoom, setZoom] = useState(100);
  const zoomId = useId();
  const panHintId = useId();
  const {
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
  } = useNamedComparisonRois({
    namedRois,
    onNamedRoisChange,
    setZoom,
    viewports,
    zoom,
  });

  const synchronizeScroll = useCallback(
    (event: UIEvent<HTMLElement>, sourceIndex: number) => {
      markFreeNavigation();
      if (syncingScroll.current) return;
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
    [markFreeNavigation],
  );

  if (!trigger || variants.length < 2) return null;
  const comparisonVariants = variants.slice(0, 4);
  const gridStyle =
    comparisonVariants.length === 2
      ? styles.twoPaneGrid
      : comparisonVariants.length === 3
        ? styles.threePaneGrid
        : styles.fourPaneGrid;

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
            initialFocus={closeButton}
          >
            <header {...stylex.props(styles.header)}>
              <span {...stylex.props(styles.headerGlyph)} aria-hidden="true">
                <GalleryHorizontal size={19} />
              </span>
              <div {...stylex.props(styles.headerCopy)}>
                <Dialog.Title {...stylex.props(styles.title)}>
                  Comparer {comparisonVariants.length} versions
                </Dialog.Title>
                <Dialog.Description {...stylex.props(styles.description)}>
                  {sourceFileName} · même zone relative, zoom et déplacement synchronisés
                </Dialog.Description>
              </div>
              <Dialog.Close
                ref={closeButton}
                {...stylex.props(styles.closeButton)}
                aria-label="Fermer la comparaison des versions"
              >
                <X aria-hidden="true" size={18} />
              </Dialog.Close>
            </header>

            <div {...stylex.props(styles.toolbar)}>
              <div {...stylex.props(styles.toolbarGuidance)}>
                <span {...stylex.props(styles.syncNote)}>Zone commune</span>
                <span id={panHintId} {...stylex.props(styles.panHint)}>
                  Glisser l’image · Espace + glisser
                </span>
              </div>
              <div {...stylex.props(styles.toolbarActions)}>
                <NamedRoiTrigger
                  disabled={namedRois.length >= MAX_NAMED_COMPARISON_ROIS}
                  onBeginNaming={beginNaming}
                  triggerRef={attachNameTrigger}
                />
                <div {...stylex.props(styles.zoomControl)}>
                  <label htmlFor={zoomId}>Zoom</label>
                  <input
                    id={zoomId}
                    {...stylex.props(styles.zoomInput)}
                    type="range"
                    min="100"
                    max="300"
                    step="25"
                    value={zoom}
                    onChange={(event) => changeZoom(Number(event.currentTarget.value))}
                  />
                  <output {...stylex.props(styles.zoomValue)}>{zoom} %</output>
                </div>
              </div>
            </div>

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

            <div {...stylex.props(styles.body)}>
              <div {...stylex.props(styles.grid, gridStyle)}>
                {comparisonVariants.map((variant, index) => {
                  const result = variant.result;
                  const metricRows = Object.entries(result.qualityMetrics).sort(([left], [right]) =>
                    left.localeCompare(right),
                  );
                  return (
                    <figure key={result.runId} {...stylex.props(styles.pane)}>
                      <figcaption {...stylex.props(styles.caption)}>
                        <span {...stylex.props(styles.variantName)}>
                          Version {index + 1} ·{" "}
                          {presetLabelForRecipe(result.engineId, result.domain)}
                        </span>
                        <span {...stylex.props(styles.variantMeta)}>
                          {result.scale}× · {result.outputWidth} × {result.outputHeight} px ·{" "}
                          {formatDuration(result.durationMs)}
                        </span>
                        <span {...stylex.props(styles.variantRuntime)}>
                          {technicalLabel(variant)}
                        </span>
                      </figcaption>
                      <VariantViewport
                        viewportRef={(element) => {
                          viewports.current[index] = element;
                        }}
                        index={index}
                        hintId={panHintId}
                        onScroll={(event) => synchronizeScroll(event, index)}
                      >
                        <div {...stylex.props(styles.imagePlane)} style={{ width: `${zoom}%` }}>
                          <img
                            {...stylex.props(styles.image)}
                            src={variant.previewUrl}
                            alt={`Version ${index + 1} : ${fileName(result.outputPath)}`}
                            draggable={false}
                          />
                        </div>
                      </VariantViewport>
                      {workspaceMode === "lab" ? (
                        <details {...stylex.props(styles.qualityDetails)}>
                          <summary {...stylex.props(styles.qualitySummary)}>
                            Axes bruts enregistrés · {metricRows.length || "aucun"}
                          </summary>
                          {metricRows.length ? (
                            <dl {...stylex.props(styles.qualityList)}>
                              {metricRows.map(([name, value]) => (
                                <div key={name} {...stylex.props(styles.qualityRow)}>
                                  <dt {...stylex.props(styles.qualityTerm)}>{name}</dt>
                                  <dd {...stylex.props(styles.qualityValue)}>
                                    {formatMetricValue(value)}
                                  </dd>
                                </div>
                              ))}
                            </dl>
                          ) : (
                            <p {...stylex.props(styles.qualityEmpty)}>
                              Aucun axe scalaire n’a été calculé pour ce run.
                            </p>
                          )}
                        </details>
                      ) : null}
                    </figure>
                  );
                })}
              </div>
            </div>

            <footer {...stylex.props(styles.footer)}>
              <p {...stylex.props(styles.footerNote)}>
                Comparaison visuelle locale. Les axes du Lab restent séparés, sans score global. Les
                temps et la mémoire sont propres à ce Mac, jamais une équivalence avec un GPU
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
