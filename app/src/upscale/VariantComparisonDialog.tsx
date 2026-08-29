import { Dialog } from "@base-ui/react/dialog";
import * as stylex from "@stylexjs/stylex";
import { GalleryHorizontal, X } from "lucide-react";
import { type RefObject, type UIEvent, useCallback, useId, useRef, useState } from "react";

import { fileName, formatDuration } from "./format";
import { presetLabelForRecipe } from "./presets";
import type { UpscaleVariant } from "./types";
import { variantComparisonStyles as styles } from "./variantComparisonStyles";

function technicalLabel(variant: UpscaleVariant): string {
  const runtime = variant.result.runtime;
  return [runtime.runtimeId ?? runtime.provider ?? "runtime local", runtime.device]
    .filter(Boolean)
    .join(" · ");
}

export function VariantComparisonDialog({
  onClose,
  portalContainer,
  sourceFileName,
  trigger,
  variants,
}: {
  onClose: () => void;
  portalContainer: RefObject<HTMLDivElement | null>;
  sourceFileName: string;
  trigger: HTMLButtonElement | null;
  variants: UpscaleVariant[];
}) {
  const closeButton = useRef<HTMLButtonElement>(null);
  const viewports = useRef<Array<HTMLDivElement | null>>([]);
  const syncingScroll = useRef(false);
  const [zoom, setZoom] = useState(100);
  const zoomId = useId();

  const synchronizeScroll = useCallback((event: UIEvent<HTMLDivElement>, sourceIndex: number) => {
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
  }, []);

  if (!trigger || variants.length < 2) return null;
  const comparisonVariants = variants.slice(0, 4);
  const gridStyle =
    comparisonVariants.length === 2
      ? styles.twoPaneGrid
      : comparisonVariants.length === 3
        ? styles.threePaneGrid
        : styles.fourPaneGrid;

  return (
    <Dialog.Root open onOpenChange={(open) => !open && onClose()}>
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
              <span {...stylex.props(styles.syncNote)}>Zone commune</span>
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
                  onChange={(event) => setZoom(Number(event.currentTarget.value))}
                />
                <output {...stylex.props(styles.zoomValue)}>{zoom} %</output>
              </div>
            </div>

            <div {...stylex.props(styles.body)}>
              <div {...stylex.props(styles.grid, gridStyle)}>
                {comparisonVariants.map((variant, index) => {
                  const result = variant.result;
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
                      <div
                        ref={(element) => {
                          viewports.current[index] = element;
                        }}
                        {...stylex.props(styles.imageViewport)}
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
                      </div>
                    </figure>
                  );
                })}
              </div>
            </div>

            <footer {...stylex.props(styles.footer)}>
              <p {...stylex.props(styles.footerNote)}>
                Comparaison visuelle locale. Les temps et la mémoire restent des mesures propres à
                ce Mac, jamais une équivalence avec un GPU NVIDIA.
              </p>
              <Dialog.Close {...stylex.props(styles.footerClose)}>Fermer</Dialog.Close>
            </footer>
          </Dialog.Popup>
        </Dialog.Viewport>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
